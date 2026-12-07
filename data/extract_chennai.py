"""Build Chennai's clipped rail networks from pinned, ODbL community GTFS snapshots."""

import argparse
from collections import defaultdict
from itertools import pairwise
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

from pyproj import Transformer
from shapely import line_merge, prepare, transform, union_all
from shapely.geometry import LineString, Point, shape

from commuter_gtfs import stop_coordinates
from extract_boundary import cache_file, verify_file
from extract_subway import gtfs_rows, indexed, require, write_json
from rail_gateways import Gateways, crossings
from subway_geometry import collection, export_shapes, feature, render_routes, shape_catalog
from subway_sources import sha256
from summarize_rail import read_json

DATA = Path(__file__).resolve().parent
CITY = DATA.parent / "public" / "data" / "chennai"
SOURCES = DATA / "cities" / "chennai-rail-sources.json"
NETWORKS = {
    "metro": {"name": "Chennai Metro Rail", "label": "Chennai Metro", "mode": "subway", "original_mode": "metro"},
    "suburban": {"name": "Southern Railway suburban", "label": "Southern Railway", "mode": "commuter-rail", "original_mode": "rail"},
    "mrts": {"name": "Chennai MRTS", "label": "MRTS", "mode": "commuter-rail", "original_mode": "rail"},
}
LINE_LABELS = {
    "blue": ("Blue Line", "1", "#1565C0"),
    "green": ("Green Line", "2", "#2E9D4F"),
    "yellow": ("Yellow Line", "4", "#E2B100"),
    "north": ("North Line", "N", "#4679C9"),
    "west": ("West Line", "W", "#9D57A7"),
    "south": ("South Line", "S", "#BF5045"),
    "outer": ("Arakkonam–Chengalpattu", "AC", "#537F60"),
    "mrts": ("MRTS", "M", "#C08742"),
}
SUBURBAN_SERIES = {
    "40": "south", "42": "north", "43": "west", "44": "outer",
    "45": "south", "46": "south", "47": "south", "49": "south",
}
# Match the MRTS boarding areas to the Southern Railway station register. Station
# codes are namespaced by operator, so Metro facilities stay separate.
MRTS_CODES = {
    "chennai_beach": "MSB", "chennai_fort": "MSF", "central:mrts": "MPKT",
    "chintadripet": "MCPT", "chepauk": "MCPK", "thiruvallikeni": "MTCN",
    "lighthouse": "MLHS", "mundakakanni_amman_koil": "MKAK", "thirumayilai": "MTMY",
    "mandaveli": "MNDY", "greenways_road_mrts": "GWYR", "kotturpuram": "KTPM",
    "kasturba_nagar": "KTBR", "indira_nagar": "INDR", "thiruvanmiyur": "TYMR",
    "taramani_mrts": "TRMN", "perungudi_mrts": "PRGD", "velachery": "VLCY",
    "puzhuthivakkam": "PZV", "st_thomas_mount": "STM",
}
INTERCHANGES = {
    "Chennai Central": {("metro", "central"), ("suburban", "MAS"), ("mrts", "MPKT")},
    "Chennai Egmore": {("metro", "egmore"), ("suburban", "MS")},
    "St. Thomas Mount": {("metro", "st_thomas_mount"), ("suburban", "STM"), ("mrts", "STM")},
}
NICE_NAMES = {"PZV": "Puzhuthivakkam", "MAS": "Chennai Central Suburban", "MSB": "Chennai Beach",
              "MSF": "Chennai Fort", "MPKT": "Chennai Park Town", "STM": "St. Thomas Mount"}
TO_METRES = Transformer.from_crs(4326, 32644, always_xy=True).transform


def acquire_feeds(manifest, snapshot):
    files = {}
    for key, source in manifest["feeds"].items():
        if snapshot:
            path = snapshot / source["file"]
            verify_file(path, source["sha256"])
        else:
            cache = DATA / ".cache" / "chennai" / source["revision"]
            cache.mkdir(parents=True, exist_ok=True)
            path = cache_file(cache / source["file"], source["sha256"],
                              lambda: urlopen(source["url"], timeout=45))
        files[key] = path
    return files


def read_feed(path):
    with ZipFile(path) as bundle:
        info = next(gtfs_rows(bundle, "feed_info"))
        routes = indexed(gtfs_rows(bundle, "routes"), "route_id")
        stops = indexed(gtfs_rows(bundle, "stops"), "stop_id")
        trips = indexed(gtfs_rows(bundle, "trips"), "trip_id")
        shape_refs, shapes = shape_catalog(gtfs_rows(bundle, "shapes"), {trip["shape_id"] for trip in trips.values()})
        calls = defaultdict(list)
        for row in gtfs_rows(bundle, "stop_times"):
            boarding = row.get("pickup_type") != "1" or row.get("drop_off_type") != "1"
            calls[row["trip_id"]].append((int(row["stop_sequence"]), row["stop_id"], boarding))
    require(calls.keys() == trips.keys(), f"Missing or unknown trip stop times in {path}.")
    return info, routes, stops, trips, calls, shape_refs, shapes


def classify(source, route_id):
    if source == "metro_and_mrts":
        require(route_id in {"blue", "green", "yellow", "mrts"}, f"Unrecognized Metro/MRTS line {route_id}.")
        return ("mrts" if route_id == "mrts" else "metro"), route_id
    if route_id.startswith("41"):
        return None                 # The separately audited MRTS feed is authoritative for this integration.
    require(route_id.isdecimal() and route_id[:2] in SUBURBAN_SERIES, f"Unclassified suburban service {route_id}.")
    return "suburban", SUBURBAN_SERIES[route_id[:2]]


def station_key(network, raw, stations):
    stop = stations[raw]
    parent = stop["parent_station"] or raw
    station = stations[parent]
    if network == "metro":
        return parent, station
    if network == "mrts":
        require(parent in MRTS_CODES, f"Unmatched MRTS station {parent}.")
        return MRTS_CODES[parent], station
    code = station.get("stop_code") or ("PZV" if parent == "S00056" else "")
    require(code, f"Missing Southern Railway station code for {parent}.")
    return code, station


def metric_geometry(geometry):
    return transform(geometry, TO_METRES, interleaved=False)


def validate_alignment(line, itinerary):
    points = [metric_geometry(Point(position)) for position in itinerary]
    maximum = max(line.distance(point) for point in points)
    measures = [line.project(point) for point in points]
    sign = 1 if measures[-1] > measures[0] else -1
    require(maximum <= 150 and all((b - a) * sign >= -10 for a, b in pairwise(measures)),
            f"Rail shape fails the 150 m station and order checks (max distance {maximum:.1f} m).")
    return maximum


def display_name(network, key, stop):
    name = stop["stop_name"].strip()
    return name if network == "metro" else NICE_NAMES.get(key, name.title())


def route_record(network, key, source_ids):
    name, badge, color = LINE_LABELS[key]
    return {
        "id": f"chennai:{network}:line:{key}", "network_id": f"chennai:{network}",
        "gtfs_id": key, "name": name, "short_name": badge, "bullet": badge,
        "express_bullet": False, "color": color, "text_color": "#172431" if key == "yellow" else "#FFFFFF",
        "color_source": "India Metro feed palette" if network == "metro" else "Interchange corridor palette",
        "source_route_ids": sorted(source_ids),
    }


def normalized_route_id(network, key):
    return f"chennai:{network}:line:{key}"


def normalize(source, feed):
    info, raw_routes, stops, trips, calls, refs, coordinates = feed
    patterns, stations, routes = {}, {}, defaultdict(set)
    by_geometry = {}
    source_stops = {}
    distances = {}
    lines = {}
    for trip_id, trip in sorted(trips.items()):
        raw_route = trip["route_id"]
        require(raw_route in raw_routes, f"Missing route definition for {trip_id}.")
        assigned = classify(source, raw_route)
        if not assigned:
            continue
        network, key = assigned
        identifier = normalized_route_id(network, key)
        route_sources = routes[network, key]
        route_sources.add(raw_route)
        itinerary = sorted(calls[trip_id])
        require(len(itinerary) == len({index for index, _, _ in itinerary}), f"Repeated stop sequence for {trip_id}.")
        geokey, reversed_shape = refs[trip["shape_id"]]
        geometry_id = f"chennai:{network}:shape:{geokey}"
        by_geometry[geometry_id] = coordinates[geokey]
        if geometry_id not in lines:
            lines[geometry_id] = metric_geometry(LineString(coordinates[geokey]))

        boarding_keys, positions, ordered_stops = [], [], []
        for _, raw, boarding in itinerary:
            code, root = station_key(network, raw, stops)
            sid = f"chennai:{network}:station:{code}"
            rid = f"chennai:{network}:stop:{raw}"
            position = stop_coordinates(root)
            source_stops[rid] = {
                "id": rid, "station_id": sid, "source_stop_id": raw,
                "source_parent_id": stops[raw].get("parent_station") or None,
                "coordinates": stop_coordinates(stops[raw]),
            }
            ordered_stops.append(rid)
            if not boarding:
                continue
            boarding_keys.append(sid)
            positions.append(position)
            physical = "metro" if network == "metro" else "southern-railway"
            station = stations.setdefault(sid, {
                "id": sid, "name": display_name(network, code, root), "station_code": code,
                "network_id": f"chennai:{network}", "physical_station_id": f"chennai:{physical}:station:{code}",
                "coordinates": position, "route_ids": set(), "source_stop_ids": set(),
                "interchange": next((name for name, members in INTERCHANGES.items() if (network, code) in members), ""),
            })
            station["route_ids"].add(identifier)
            station["source_stop_ids"].add(rid)
        require(len(boarding_keys) >= 2, f"Too few passenger calls in {trip_id}.")
        check_key = (geometry_id, tuple(boarding_keys))
        if check_key not in distances:
            distances[check_key] = validate_alignment(lines[geometry_id], positions)
        pattern_key = (identifier, geometry_id, tuple(ordered_stops), trip.get("direction_id", ""), reversed_shape)
        pattern = patterns.setdefault(pattern_key, {
            "route_id": identifier, "geometry_id": geometry_id, "shape_reversed": reversed_shape,
            "direction_id": trip.get("direction_id", ""), "stop_ids": ordered_stops,
            "station_ids": boarding_keys, "trip_count": 0, "source_trip_ids": [],
        })
        pattern["trip_count"] += 1
        pattern["source_trip_ids"].append(trip_id)

    route_rows = [route_record(network, key, ids) for (network, key), ids in routes.items()]
    for station in stations.values():
        for field in ("route_ids", "source_stop_ids"):
            station[field] = sorted(station[field])
    return {
        "routes": route_rows, "stations": list(stations.values()), "stops": list(source_stops.values()),
        "patterns": list(patterns.values()), "shapes": by_geometry, "feed_info": info,
        "alignment_checks": len(distances), "max_stop_offset_m": round(max(distances.values()), 2),
    }


def network_id(network):
    return f"chennai:{network}"


def boundary_gateways(routes, shapes, patterns, boundary, boundary_id):
    associations = defaultdict(set)
    for pattern in patterns:
        associations[pattern["geometry_id"]].add(pattern["route_id"])
    network_ids = {route["id"]: route["network_id"] for route in routes}
    groups = Gateways()
    border = boundary.boundary
    for geometry_id, coordinates in sorted(shapes.items()):
        for index, (point, outside) in enumerate(crossings(LineString(coordinates), boundary, border), start=1):
            for route_id in sorted(associations[geometry_id]):
                groups.add(point, {
                    "geometry_id": geometry_id, "route_id": route_id, "network_id": network_ids[route_id],
                    "crossing_index": index, "outside_toward": f"canonical shape {outside}",
                })
    return [{**record, "id": f"chennai:{record['id']}"} for record in groups.records(boundary_id)]


def markers(stations, gateways, metro):
    groups = defaultdict(list)
    for station in stations:
        groups[station["physical_station_id"]].append(station)
    features = []
    for identifier, members in sorted(groups.items()):
        # Southern Railway's registered station locations take precedence at shared stops.
        station = next((row for row in members if row["network_id"] == network_id("suburban")), members[0])
        properties = {"kind": "complex", "complex_id": identifier, "constituent_count": 1} if metro else {
            "kind": "station", "network_ids": sorted({row["network_id"] for row in members}),
        }
        features.append(feature(
            identifier, Point(station["coordinates"]), marker_id=identifier,
            name=station["name"], network_id=station["network_id"], interchange=station["interchange"],
            route_ids=sorted({route for row in members for route in row["route_ids"]}), **properties,
        ))
    for gateway in gateways:
        networks = sorted({row["network_id"] for row in gateway["associations"]})
        features.append(feature(
            gateway["id"], Point(gateway["coordinates"]), marker_id=gateway["id"], kind="gateway",
            name="Boundary gateway", network_id=networks[0], network_ids=networks,
            route_ids=sorted({row["route_id"] for row in gateway["associations"]}), continuation=[],
        ))
    return collection(features)


def render_suburban(routes, route_shapes, clipped):
    by_route = defaultdict(list)
    for route_id, shape_id in sorted(route_shapes):
        by_route[route_id].append(clipped[shape_id])
    output = []
    for row in routes:
        geometry = line_merge(union_all(by_route[row["id"]]))
        require(geometry.is_valid and not geometry.is_empty, f"Invalid render geometry for {row['name']}.")
        output.append(feature(row["id"], geometry, route_id=row["id"], network_id=row["network_id"], color=row["color"]))
    return collection(output)


def write_category(output, category, sources, results, raw_shapes, all_gateways, boundary, boundary_info):
    ids = {network_id(network) for network, item in NETWORKS.items() if item["mode"] == category}
    metro = category == "subway"
    networks = [{"id": network_id(key), **record} for key, record in NETWORKS.items() if network_id(key) in ids]
    rows = [route for result in results for route in result["routes"] if route["network_id"] in ids]
    route_ids = {row["id"] for row in rows}
    patterns = [row for result in results for row in result["patterns"] if row["route_id"] in route_ids]
    shape_ids = {item["geometry_id"] for item in patterns}
    shapes = {key: raw_shapes[key] for key in sorted(shape_ids)}
    shape_features, clipped_count = export_shapes(shapes, boundary)
    clipped = {item["id"]: shape(item["geometry"]) for item in shape_features["features"]}
    candidates = {row["route_id"] for row in patterns}
    patterns = [row for row in patterns if row["geometry_id"] in clipped]
    for index, pattern in enumerate(patterns, start=1):
        pattern["id"] = f"chennai:{category}:pattern:{index}"
    route_shapes = {(item["route_id"], item["geometry_id"]) for item in patterns}
    mapped_routes = {route for route, _ in route_shapes}
    routes = [row for row in rows if row["id"] in mapped_routes]
    outside_only = sorted(candidates - mapped_routes)

    accepted = {identifier for pattern in patterns for identifier in pattern["station_ids"]}
    stations = [row for result in results for row in result["stations"]
                if row["id"] in accepted and boundary.covers(Point(row["coordinates"]))]
    active_route_by_station = defaultdict(set)
    for pattern in patterns:
        for station in pattern["station_ids"]:
            active_route_by_station[station].add(pattern["route_id"])
    for station in stations:
        station["route_ids"] = sorted(active_route_by_station[station["id"]])
    stop_ids = {key for pattern in patterns for key in pattern["stop_ids"]}
    stops = [row for result in results for row in result["stops"] if row["id"] in stop_ids]

    gateways = []
    for record in all_gateways:
        matching = [row for row in record["associations"] if row["route_id"] in mapped_routes]
        if matching:
            gateways.append({**record, "associations": matching})
    render = (render_routes(shapes, route_shapes, boundary, routes)[0] if metro
              else render_suburban(routes, route_shapes, clipped))
    places = markers(stations, gateways, metro)
    counts = {
        "lines": len(routes), "physical_stations": len({row["physical_station_id"] for row in stations}),
        "gateways": len(gateways), "mapped_shapes": len(clipped), "shapes_touched_by_boundary": clipped_count,
        "mapped_service_patterns": len(patterns), "trips_on_mapped_patterns": sum(row["trip_count"] for row in patterns),
        "unmapped_outside_only_lines": outside_only,
    }
    shared = {"schema_version": 1, "city_id": "chennai", "boundary": boundary_info, "networks": networks, "routes": routes}
    validation = {
        key: {"feed_info": result["feed_info"], "alignment_checks": result["alignment_checks"],
              "max_stop_offset_m": result["max_stop_offset_m"]}
        for key, result in zip(sources["feeds"], results, strict=True) if key == "metro_and_mrts" or not metro
    }
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "metadata.json", {
        **shared, "sources": {**sources, "feeds": {key: item for key, item in sources["feeds"].items() if key in validation}},
        "validation": validation, "counts": counts,
    }, pretty=True)
    write_json(output / "network.json", {**shared, "stations": stations, "stops": stops, "patterns": patterns, "gateways": gateways})
    write_json(output / "shapes.geojson", shape_features)
    write_json(output / "routes.geojson", render)
    write_json(output / ("stations.geojson" if metro else "places.geojson"), places)
    return counts


def build(boundary_file, output, snapshot=None):
    manifest = read_json(SOURCES)
    boundary_feature = read_json(boundary_file)
    polygon = shape(boundary_feature["geometry"])
    boundary_id = boundary_feature["id"]
    require(boundary_id == 10300 and polygon.is_valid and not polygon.is_empty, "Expected the valid official Chennai urban centre.")
    prepare(polygon)
    source_paths = acquire_feeds(manifest, snapshot)
    results = [normalize(key, read_feed(path)) for key, path in source_paths.items()]
    shapes = {key: item for result in results for key, item in result["shapes"].items()}
    all_routes = [route for result in results for route in result["routes"]]
    all_patterns = [pattern for result in results for pattern in result["patterns"]]
    gateways = boundary_gateways(all_routes, shapes, all_patterns, polygon, boundary_id)
    boundary_info = {"urban_centre_id": boundary_id, "sha256": sha256(boundary_file)}
    for category in ("subway", "commuter-rail"):
        counts = write_category(output / category, category, manifest, results, shapes, gateways, polygon, boundary_info)
        print(f"{category}: {counts}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", type=Path, default=CITY / "boundary.geojson")
    parser.add_argument("--output", type=Path, default=CITY)
    parser.add_argument("--snapshot", type=Path, help="Read the pinned ZIP files from a local directory.")
    args = parser.parse_args()
    build(args.boundary, args.output, args.snapshot)


if __name__ == "__main__":
    main()
