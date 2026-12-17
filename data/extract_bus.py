"""Build static bus map layers and metrics from pinned GTFS snapshots."""

import argparse
from collections import defaultdict
import json
from datetime import date, timedelta
from itertools import groupby
from math import isfinite
from pathlib import Path
import re
import unicodedata
from urllib.request import urlopen
from zipfile import ZipFile

from pyproj import Geod
from shapely import line_merge, prepare, set_precision, union_all
from shapely.geometry import LineString, MultiLineString, Point, shape

from bus_patterns import alignment_audit, service_patterns
from extract_boundary import cache_file, verify_file
from extract_subway import gtfs_rows, write_json
from rail_gateways import Gateways, crossings
from subway_geometry import collection, feature, lines_only
from subway_sources import sha256
from summarize_rail import mapped_km, read_json

DATA = Path(__file__).resolve().parent
CITIES = DATA.parent / "public" / "data"
MANIFEST = DATA / "cities" / "bus-sources.json"
GEOD = Geod(ellps="WGS84")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
# Approximately four metres in latitude. Keep full source precision for the metrics.
RENDER_TOLERANCE = 0.000035


def enabled_services(bundle, first, last):
    days = [(first + timedelta(days=index)).strftime("%Y%m%d") for index in range((last - first).days + 1)]
    active = defaultdict(set)
    if "calendar.txt" in bundle.namelist():
        for row in gtfs_rows(bundle, "calendar"):
            for index, day in enumerate(days):
                if row["start_date"] <= day <= row["end_date"] and row[WEEKDAYS[(first.weekday() + index) % 7]] == "1":
                    active[row["service_id"]].add(day)
    if "calendar_dates.txt" in bundle.namelist():
        for row in gtfs_rows(bundle, "calendar_dates"):
            day = row["date"]
            if day not in days:
                continue
            dates = active[row["service_id"]]
            if row["exception_type"] == "1":
                dates.add(day)
            elif row["exception_type"] == "2":
                dates.discard(day)
    return {key for key, dates in active.items() if dates}


def normalized_words(text):
    clean = "".join(letter for letter in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(letter))
    return " ".join(re.findall(r"[a-z0-9]+", clean))


def scheduled_bus(row, operator):
    mode = int(row["route_type"])
    if mode != 3 and not (700 <= mode < 800 and mode not in {714, 715}):
        return False
    name = normalized_words(f"{row['route_short_name']} {row['route_long_name']} {operator}")
    return not re.search(r"\b(tad|t a d|transport a la demande|pam francilien)\b", name)


def source_routes(bundle, source, include=scheduled_bus):
    agencies = {row.get("agency_id", ""): row["agency_name"].strip() for row in gtfs_rows(bundle, "agency")}
    only_agency = next(iter(agencies.values())) if len(agencies) == 1 else None
    routes = {}
    for row in gtfs_rows(bundle, "routes"):
        operator = agencies.get(row.get("agency_id", ""), only_agency)
        if not operator:
            raise ValueError(f"Unknown agency for {row['route_id']} in {source['file']}")
        if not include(row, operator):
            continue
        raw = row["route_id"]
        number = row["route_short_name"].strip() or source.get("route_labels", {}).get(raw, "")
        name = row["route_long_name"].strip() or row.get("route_desc", "").strip() or number or raw
        color = row.get("route_color", "").strip()
        routes[raw] = {
            "id": f"{source['route_namespace']}:{raw}", "number": number or name, "name": name,
            "operator": operator, "gtfs_id": raw, "agency_id": row.get("agency_id", ""),
            "description": row.get("route_desc", "").strip(), "color": f"#{color}" if re.fullmatch(r"[\da-fA-F]{6}", color) else None,
        }
    return routes


def coordinate(row, lon, lat):
    try:
        x, y = float(row[lon]), float(row[lat])
    except (TypeError, ValueError):
        return None
    return (x, y) if isfinite(x) and isfinite(y) and -180 <= x <= 180 and -90 <= y <= 90 else None


def source_stops(bundle, boundary):
    stops, inside = {}, set()
    for row in gtfs_rows(bundle, "stops"):
        point = coordinate(row, "stop_lon", "stop_lat")
        if (row.get("location_type") or "0") == "0" and point:
            key = row["stop_id"]
            stops[key] = (point, row["stop_name"].strip() or key)
            if boundary.covers(Point(point)):
                inside.add(key)
    return stops, inside


def clipped_shape(coordinates, bounds):
    outer, boundary = bounds
    if len(coordinates) < 2:
        return []
    x, y = zip(*coordinates)
    west, south, east, north = outer
    if max(x) < west or min(x) > east or max(y) < south or min(y) > north:
        return []
    line = LineString(coordinates)
    if line.is_empty or not line.is_valid or line.length == 0:
        return []
    return [line] if boundary.covers(line) else lines_only(boundary.intersection(line))


def sorted_shape_points(rows):
    return [(int(row["shape_pt_sequence"]), coordinate(row, "shape_pt_lon", "shape_pt_lat")) for row in rows]


def grouped_shapes(bundle, used):
    groups = groupby(gtfs_rows(bundle, "shapes"), key=lambda row: row["shape_id"])
    for key, group in groups:
        if key in used:
            yield key, sorted_shape_points(group)


def ungrouped_shapes(bundle, used):
    # Some providers interleave shapes. Retain only positions referenced by active trips.
    groups = defaultdict(list)
    for row in gtfs_rows(bundle, "shapes"):
        key = row["shape_id"]
        if key in used:
            groups[key].append((int(row["shape_pt_sequence"]), coordinate(row, "shape_pt_lon", "shape_pt_lat")))
    return groups.items()


def clipped_shapes(bundle, used, boundary, full_shapes=None):
    if "shapes.txt" not in bundle.namelist():
        return {}, set(), 0
    bounds = (boundary.bounds, boundary)
    for method in (grouped_shapes, ungrouped_shapes):
        shapes, originals, seen = {}, {}, set()
        invalid = 0
        for key, points in method(bundle, used):
            if key in seen:
                break
            seen.add(key)
            # Exact duplicate rows are harmless. Different coordinates at one index are ambiguous.
            points = set(points)
            if len(points) < 2 or any(point is None for _, point in points) or len({index for index, _ in points}) != len(points):
                invalid += 1
                continue
            coordinates = tuple(point for _, point in sorted(points))
            parts = clipped_shape(coordinates, bounds)
            if parts:
                shapes[key] = parts[0] if len(parts) == 1 else MultiLineString(parts)
                if full_shapes is not None:
                    originals[key] = LineString(coordinates)
        else:
            if full_shapes is not None:
                full_shapes.update(originals)
            return shapes, seen, invalid
    raise ValueError(f"Could not group shape positions in {bundle.filename}.")


def read_feed(path, source, boundary, first, last, include=scheduled_bus, mode="bus"):
    with ZipFile(path) as bundle:
        routes = source_routes(bundle, source, include)
        services = enabled_services(bundle, first, last)
        if not services:
            raise ValueError(f"{source['file']} has no service in the analysis week.")
        trips, shape_routes = {}, defaultdict(set)
        without_shape = 0
        for trip in gtfs_rows(bundle, "trips"):
            route = routes.get(trip["route_id"])
            if route and trip["service_id"] in services:
                key = trip.get("shape_id", "").strip()
                trips[trip["trip_id"]] = (route["id"], key, trip.get("direction_id", ""), trip.get("trip_headsign", "").strip())
                if key:
                    shape_routes[key].add(route["id"])
                else:
                    without_shape += 1
        full_shapes = {}
        shapes, seen, invalid = clipped_shapes(bundle, shape_routes, boundary, full_shapes)
        excluded = set(source.get("excluded_shape_ids", ()))
        by_route = defaultdict(list)
        for key, geom in shapes.items():
            if key in excluded:
                continue
            for route_id in shape_routes[key]:
                by_route[route_id].append(geom)
        locations, inside = source_stops(bundle, boundary)
        patterns, calls, stop_audit = service_patterns(bundle, trips, inside, shapes, locations)
        related = {route_id for route_ids in calls.values() for route_id in route_ids}
        active_routes = {route[0] for route in trips.values()}
        feed_info = next(gtfs_rows(bundle, "feed_info"), {}) if "feed_info.txt" in bundle.namelist() else {}
        audit, flags = alignment_audit(full_shapes, locations, patterns, boundary.centroid.coords[0])
        border = boundary.boundary
        transitions = [(key, index, point, outside) for key, line in sorted(full_shapes.items()) if key not in excluded
                       for index, (point, outside) in enumerate(crossings(line, boundary, border), 1)]
        return {
            "routes": {row["id"]: row for row in routes.values() if row["id"] in active_routes},
            "shapes": by_route, "calls": calls, "locations": locations, "related": related, "inside": inside,
            "patterns": patterns, "flags": flags, "shape_routes": shape_routes, "transitions": transitions,
            "seen_shapes": seen, "mapped_shapes": shapes.keys() - excluded,
            "audit": {f"active_{mode}_trips": len(trips), "trips_without_shape_id": without_shape,
                      "unreferenced_shape_ids": len(shape_routes.keys() - seen), "invalid_shapes": invalid,
                      "clipped_shapes": len(shapes), "feed_info": feed_info, **stop_audit, **audit},
        }


def acquire(source, snapshot, cache="bus"):
    if snapshot:
        path = snapshot / source["file"]
        verify_file(path, source["sha256"])
        return path
    directory = DATA / ".cache" / cache
    directory.mkdir(parents=True, exist_ok=True)
    return cache_file(directory / source["file"], source["sha256"], lambda: urlopen(source["url"], timeout=90))


def display_geometry(geometry, boundary):
    simplified = set_precision(geometry.simplify(RENDER_TOLERANCE, preserve_topology=False), 0.000001)
    parts = lines_only(boundary.intersection(simplified))
    # Clip again because simplification and rounding can move segments across the edge.
    return parts[0] if len(parts) == 1 else MultiLineString(parts)


def route_outputs(routes, geometries, stop_routes, boundary):
    catalog, route_features, exact = [], [], []
    assigned = defaultdict(int)
    for route_ids in stop_routes.values():
        for key in route_ids:
            assigned[key] += 1
    for key in sorted(geometries):
        variants = {g.normalize().wkb: g for g in geometries[key]}
        merged = line_merge(union_all(list(variants.values())))
        exact.append(merged)
        display = display_geometry(merged, boundary)
        row = routes[key]
        catalog.append({**row, "stops": assigned[key]})
        if not display.is_empty:
            route_features.append(feature(key, display, route_id=key))
    return catalog, collection(route_features), exact


def route_patterns(result, feed, marker_ids):
    """Normalize detail records without changing the published boarding-point identities."""
    for route, entries in sorted(result["patterns"].items()):
        for (shape_id, direction, headsign, sequence), count in sorted(entries.items()):
            stops = []
            for order, raw in sequence:
                stop = result["locations"].get(raw)
                stops.append({
                    "sequence": order, "source_stop_id": raw, "name": stop[1] if stop else raw,
                    "coordinates": stop[0] if stop else None, "inside": raw in result["inside"],
                    "marker_id": marker_ids.get(raw),
                })
            yield route, {
                "source": feed, "shape_id": shape_id or None, "direction_id": direction or None,
                "headsign": headsign, "trips": count,
                "geometry": ("mapped" if shape_id in result["mapped_shapes"] else
                             "unmapped" if shape_id in result["seen_shapes"] else "missing"),
                "stops": stops,
                **result["flags"].get(route, {}).get((shape_id, direction, headsign, sequence), {}),
            }


def route_details(target, catalog, patterns):
    """Write bounded route index files so a selection need not load a city's entire timetable."""
    details = target / "details"
    details.mkdir(parents=True, exist_ok=True)
    # Shard by catalogue position. Stop entries shared across patterns are stored once per shard.
    for offset in range(0, len(catalog), 40):
        bucket = catalog[offset:offset + 40]
        filename = f"{offset // 40:02}.json"
        records, stops, stop_index = {}, [], {}
        for row in bucket:
            route_id = row["id"]
            row["details_file"] = filename
            row["patterns"] = len(patterns[route_id])
            variants = sorted(patterns[route_id], key=lambda item: (-(item["trips"] or 0), item["headsign"]))
            packed = []
            for variant in variants:
                calls = []
                for stop in variant["stops"]:
                    key = variant["source"], stop["source_stop_id"]
                    if key not in stop_index:
                        stop_index[key] = len(stops)
                        stops.append({**{field: value for field, value in stop.items() if field != "sequence"},
                                      "source": variant["source"]})
                    calls.append([stop["sequence"], stop_index[key]])
                packed.append({**variant, "stops": calls})
            records[route_id] = packed
        write_json(details / filename, {"routes": records, "stops": stops})


def gateway_features(groups, boundary_id, mode="bus"):
    return collection([
        feature(record["id"], Point(record["coordinates"]), stop_id=record["id"],
                name=f"{mode.capitalize()} boundary gateway", kind="gateway",
                route_ids=json.dumps(sorted({link["route_id"] for link in record["associations"]}), separators=(",", ":")))
        for record in groups.records(boundary_id, mode=mode)
    ])


def build(city, manifest, snapshot=None, output=None, *, mode="bus", include=scheduled_bus,
          reader=read_feed, coverage=None):
    directory = CITIES / city
    input_boundary = directory / "boundary.geojson"
    metadata = read_json(directory / "metadata.json")
    boundary_feature = read_json(input_boundary)
    boundary = shape(boundary_feature["geometry"])
    if metadata["urban_centre_id"] != boundary_feature["id"] or not boundary.is_valid:
        raise ValueError(f"Invalid or inconsistent GHSL boundary for {city}.")
    prepare(boundary)
    first, last = map(date.fromisoformat, manifest["service_week"])
    routes, related, locations = {}, set(), {}
    shapes, calls, patterns = defaultdict(list), defaultdict(set), defaultdict(list)
    groups = Gateways()
    audits = []
    sources = manifest["cities"][city]
    for source in sources:
        result = reader(acquire(source, snapshot, source.get("cache", mode if mode == "bus" else "surface")),
                        source, boundary, first, last, include, mode)
        routes.update(result["routes"])
        for route, lines in result["shapes"].items():
            shapes[route].extend(lines)
        related.update(result["related"])
        separate, marker_ids = 0, {}
        for stop, ids in result["calls"].items():
            key = f"{source['stop_namespace']}:{stop}"
            position = result["locations"][stop]
            if key in locations and locations[key][0] != position[0]:
                distance = GEOD.inv(*locations[key][0], *position[0])[2]
                if distance > 12:
                    # One shared agency ID can describe different boarding points across snapshots.
                    key = f"{key}:{Path(source['file']).stem}"
                    separate += 1
            locations.setdefault(key, position)
            calls[key].update(ids)
            marker_ids[stop] = key
        for route, pattern in route_patterns(result, source["file"], marker_ids):
            patterns[route].append(pattern)
        for shape_id, index, point, outside in result["transitions"]:
            for route_id in sorted(result["shape_routes"][shape_id]):
                groups.add(point, {"route_id": route_id, "source": source["file"],
                                   "shape_id": shape_id, "crossing_index": index, "outside_toward": outside})
        audits.append({**source, **result["audit"], "split_conflicting_stop_ids": separate})
        print(f"{city} / {source['file']}: {len(result['shapes'])} routes intersect the boundary", flush=True)
    if not shapes and (coverage is None or (coverage["status"] == "available" and not related)):
        raise ValueError(f"No mapped service for {city} / {mode}.")
    stop_routes = {stop: mapped for stop, served in calls.items() if (mapped := served & shapes.keys())}
    catalog, route_features, exact = route_outputs(routes, shapes, calls, boundary)
    for key in sorted(related - shapes.keys()):
        catalog.append({**routes[key], "geometry": "unmapped", "stops": sum(key in ids for ids in calls.values())})
    gateways = gateway_features(groups, boundary_feature["id"], mode)
    route_gateways = defaultdict(int)
    for item in gateways["features"]:
        for route_id in json.loads(item["properties"]["route_ids"]):
            route_gateways[route_id] += 1
    for row in catalog:
        row.setdefault("geometry", "mapped")
        row["gateways"] = route_gateways[row["id"]]
    catalog.sort(key=lambda row: row["id"])
    stops = collection([
        feature(key, Point(locations[key][0]), stop_id=key, name=locations[key][1], kind="stop",
                route_ids=json.dumps(sorted(calls[key]), ensure_ascii=False, separators=(",", ":")))
        for key in sorted(calls)
    ])
    length = mapped_km(exact)
    population, area = metadata["population"]["value"], metadata["area_km2"]["value"]
    summary = {
        "city_id": city, "name": metadata["name"], "boundary_id": boundary_feature["id"],
        "boundary_sha256": sha256(input_boundary), "service_week": manifest["service_week"],
        "metrics": {
            "routes": len(shapes), "boarding_points": len(stop_routes), "mapped_km": round(length, 6),
            "gateways": len(gateways["features"]),
            "boarding_points_per_100_km2": round(len(stop_routes) * 100 / area, 6),
            "boarding_points_per_100k": round(len(stop_routes) * 100_000 / population, 6),
            "mapped_km_per_100_km2": round(length * 100 / area, 6),
            "mapped_km_per_100k": round(length * 100_000 / population, 6),
        },
        "scheduled_routes_with_in_boundary_stops_but_no_mapped_geometry": [
            {"id": key, "number": routes[key]["number"], "operator": routes[key]["operator"]}
            for key in sorted(related - shapes.keys())
        ],
        "published_routes": len(catalog),
        "published_boarding_points": len(calls),
        "patterns": sum(len(patterns[row["id"]]) for row in catalog),
        "feeds": audits,
    }
    if coverage is not None:
        summary["coverage"] = coverage
        if coverage["status"] == "unavailable":
            summary["metrics"] = None
    target = (output or directory) / mode
    target.mkdir(parents=True, exist_ok=True)
    route_details(target, catalog, patterns)
    index = {"city_id": city, "boundary_id": boundary_feature["id"], "routes": catalog}
    if coverage is not None:
        index["coverage"] = coverage
    write_json(target / "catalog.json", index)
    write_json(target / "routes.geojson", route_features)
    write_json(target / "stops.geojson", stops)
    write_json(target / "gateways.geojson", gateways)
    write_json(target / "gateways.json", list(groups.records(boundary_feature["id"], mode=mode)))
    write_json(target / "analysis.json", summary, pretty=True)
    print(f"{city}: {summary['metrics']}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cities", nargs="+", choices=("new-york", "paris", "chennai"))
    parser.add_argument("--snapshot", type=Path, help="Directory of pinned archives using the manifest filenames.")
    parser.add_argument("--output", type=Path, help="Base directory under which to write each city.")
    args = parser.parse_args()
    manifest = read_json(MANIFEST)
    for city in args.cities:
        build(city, manifest, args.snapshot, args.output / city if args.output else None)


if __name__ == "__main__":
    main()
