"""Build an NYC subway snapshot from official MTA data and the city's GHSL boundary."""

import argparse
from collections import defaultdict
import csv
from io import TextIOWrapper
import json
from pathlib import Path
import re
from zipfile import ZipFile

import shapely
from shapely.geometry import LineString, Point, shape

from rail_gateways import Gateways, crossings

from subway_geometry import collection, export_shapes, feature, render_routes, shape_catalog
from subway_sources import acquire, sha256, verify_snapshot

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BOUNDARY = ROOT / "public" / "data" / "new-york" / "boundary.geojson"
SUBWAY = "nyc-subway"
SIR = "staten-island-railway"
NETWORKS = [
    {"id": SUBWAY, "name": "New York City Subway", "mode": "subway"},
    {"id": SIR, "name": "Staten Island Railway", "mode": "subway"},
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def indexed(rows, field):
    records = {}
    for row in rows:
        key = row[field]
        require(key and key not in records, f"Missing or duplicate {field}: {key}")
        records[key] = row
    return records


def gtfs_rows(bundle, name):
    with bundle.open(f"{name}.txt") as binary, TextIOWrapper(binary, encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def open_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def split_ids(values):
    return [value.strip() for value in values.split(";") if value.strip()]


def make_catalog(route_rows, color_rows):
    colors = {
        service.strip(): row["hex_color"].upper()
        for row in color_rows
        if row["operator"] in {"New York City Subway", "Staten Island Railway"}
        for service in row["service"].split(",")
    }
    catalog = {}
    for route_id, row in sorted(route_rows.items(), key=lambda pair: int(pair[1]["route_sort_order"])):
        sir = row["route_long_name"] == "Staten Island Railway"
        require(row["route_type"] == ("2" if sir else "1"), f"Unexpected GTFS route type: {route_id}")
        network_id = SIR if sir else SUBWAY
        short = row["route_short_name"]
        express = len(short) == 2 and short.endswith("X")
        color_ref = "Staten Island Railway" if sir else short.removesuffix("X") if express else short
        color = colors.get(color_ref)
        require(color and re.fullmatch(r"#[0-9A-F]{6}", color), f"Missing MTA Colors entry for {route_id}")
        require(color == "#" + row["route_color"].upper(), f"MTA Colors differs from GTFS for {route_id}.")
        text = "#" + row["route_text_color"].upper()
        require(re.fullmatch(r"#[0-9A-F]{6}", text), f"Invalid GTFS text color for {route_id}.")
        catalog[route_id] = {
            "id": f"{network_id}:{route_id}", "gtfs_id": route_id, "network_id": network_id,
            "short_name": short, "name": row["route_long_name"], "url": row["route_url"],
            "color": color, "text_color": text, "color_source_service": color_ref,
            "bullet": short.removesuffix("X") if express else short, "express_bullet": express,
        }
    return catalog


def read_gtfs(path, colors):
    with ZipFile(path) as bundle:
        feed = next(gtfs_rows(bundle, "feed_info"))
        routes = make_catalog(indexed(gtfs_rows(bundle, "routes"), "route_id"), colors)
        trips = indexed(gtfs_rows(bundle, "trips"), "trip_id")
        stops = indexed(gtfs_rows(bundle, "stops"), "stop_id")
        shape_refs, shapes = shape_catalog(gtfs_rows(bundle, "shapes"), {trip["shape_id"] for trip in trips.values()})
        sequences = defaultdict(list)
        calls = 0
        for call in gtfs_rows(bundle, "stop_times"):
            trip_id, stop_id = call["trip_id"], call["stop_id"]
            require(trip_id in trips and stop_id in stops, f"Unknown trip or stop in stop_times: {trip_id}, {stop_id}")
            # Preserve all itinerary stops. Exclude non-boarding and non-alighting calls from station service.
            passenger = call.get("pickup_type") != "1" or call.get("drop_off_type") != "1"
            sequences[trip_id].append((int(call["stop_sequence"]), stop_id, passenger))
            calls += 1
    return feed, routes, trips, stops, shape_refs, shapes, sequences, calls


def load_places(station_rows, complex_rows, stops):
    stations, complexes = {}, {}
    stop_to_station = {}
    for row in station_rows.values():
        station_id, parent = row["station_id"], row["gtfs_stop_id"]
        point = (float(row["gtfs_longitude"]), float(row["gtfs_latitude"]))
        gtfs = stops.get(parent)
        require(gtfs and gtfs["location_type"] == "1", f"MTA station {station_id} has no GTFS parent {parent}.")
        require(parent not in stop_to_station, f"Duplicate station for GTFS stop {parent}.")
        require(point == (float(gtfs["stop_lon"]), float(gtfs["stop_lat"])), f"Station {station_id} coordinates differ from GTFS.")
        identity = {
            "id": station_id, "complex_id": row["complex_id"], "name": row["stop_name"],
            "network_id": SIR if row["division"] == "SIR" else SUBWAY, "coordinates": point,
        }
        station = stations.setdefault(station_id, {**identity, "platforms": []})
        require(all(station[key] == value for key, value in identity.items()),
                f"Conflicting records for MTA physical station {station_id}.")
        station["platforms"].append({
            "gtfs_stop_id": parent, "division": row["division"], "line": row["line"],
            "daytime_routes": row["daytime_routes"].split(),
        })
        stop_to_station[parent] = station_id

    joined = defaultdict(set)
    for station in stations.values():
        joined[station["complex_id"]].add(station["id"])
    require(joined.keys() == complex_rows.keys(), "Station and complex tables contain different complex IDs.")
    for complex_id, row in complex_rows.items():
        members = sorted(joined[complex_id], key=int)
        parent_ids = {platform["gtfs_stop_id"] for member in members for platform in stations[member]["platforms"]}
        require(
            set(split_ids(row["station_ids"])) == set(members)
            and set(split_ids(row["gtfs_stop_ids"])) == parent_ids
            and int(row["number_of_stations_in_complex"]) == len(parent_ids),
            f"Station and complex membership disagree for complex {complex_id}.",
        )
        complexes[complex_id] = {
            "id": complex_id, "name": row["stop_name"],
            "coordinates": (float(row["longitude"]), float(row["latitude"])),
            "station_ids": members, "daytime_routes": row["daytime_routes"].split(),
            "is_complex": row["is_complex"] == "true",
        }
    return stations, complexes, stop_to_station


def build_patterns(trips, stops, sequences, routes, shape_refs, stop_to_station, stations):
    variants, service = {}, defaultdict(set)
    for trip_id, trip in trips.items():
        route = routes[trip["route_id"]]
        ordered = sorted(sequences[trip_id])
        require(ordered and len({call[0] for call in ordered}) == len(ordered), f"Bad stop sequence for {trip_id}.")
        shape_id, reversed_shape = shape_refs[trip["shape_id"]]
        itinerary = tuple(stop_id for _, stop_id, _ in ordered)
        key = (route["id"], shape_id, reversed_shape, trip["direction_id"], itinerary)
        variant = variants.setdefault(key, {
            "route_id": route["id"], "shape_id": shape_id, "shape_reversed": reversed_shape,
            "direction_id": trip["direction_id"], "stop_ids": itinerary,
            "source_shape_ids": set(), "service_ids": set(), "headsigns": set(), "trip_count": 0,
        })
        variant["source_shape_ids"].add(trip["shape_id"])
        variant["service_ids"].add(trip["service_id"])
        variant["headsigns"].add(trip["trip_headsign"])
        variant["trip_count"] += 1
        for _, stop_id, passenger in ordered:
            parent = stops[stop_id]["parent_station"] or stop_id
            station_id = stop_to_station.get(parent)
            require(station_id, f"Scheduled stop {stop_id} does not join to an MTA station.")
            require(stations[station_id]["network_id"] == route["network_id"], f"Network mismatch at stop {stop_id}.")
            if passenger:
                service[station_id].add(route["id"])

    patterns = []
    for index, key in enumerate(sorted(variants), start=1):
        variant = variants[key]
        for field in ("source_shape_ids", "service_ids", "headsigns"):
            variant[field] = sorted(variant[field])
        patterns.append({"id": f"pattern-{index}", **variant})
    return patterns, service


def place_features(stations, complexes, services, routes, boundary):
    order = {route["id"]: index for index, route in enumerate(routes)}
    features = []
    for complex_id, place in sorted(complexes.items(), key=lambda item: int(item[0])):
        members = [stations[station_id] for station_id in place["station_ids"]]
        in_boundary = [station for station in members if boundary.covers(Point(station["coordinates"]))]
        route_ids = sorted(set().union(*(services[station["id"]] for station in in_boundary)), key=order.get)
        point = Point(place["coordinates"])
        if in_boundary and boundary.covers(point):
            marker_id = f"complex:{complex_id}"
            features.append(feature(
                marker_id, point, marker_id=marker_id, complex_id=complex_id, name=place["name"],
                route_ids=route_ids, constituent_count=len(members), kind="complex",
                network_id=in_boundary[0]["network_id"],
            ))
        # Only add a separate platform marker where it adds information. Singleton complexes already mark their station.
        for station in in_boundary:
            if len(members) > 1 or not boundary.covers(point) or not point.equals(Point(station["coordinates"])):
                station_id = station["id"]
                marker_id = f"station:{station_id}"
                features.append(feature(
                    marker_id, Point(station["coordinates"]), marker_id=marker_id, complex_id=complex_id,
                    station_id=station_id, name=station["name"], route_ids=sorted(services[station_id], key=order.get),
                    kind="station", network_id=station["network_id"],
                ))
    return collection(features)


def boundary_gateways(shapes, route_shapes, routes, boundary, boundary_id):
    border = boundary.boundary
    locations = Gateways()
    by_shape = defaultdict(list)
    for route_id, shape_id in sorted(route_shapes):
        by_shape[shape_id].append(route_id)
    networks = {route["id"]: route["network_id"] for route in routes}
    for shape_id, coordinates in sorted(shapes.items()):
        for index, (point, outside) in enumerate(crossings(LineString(coordinates), boundary, border), start=1):
            for route in by_shape[shape_id]:
                locations.add(point, {
                    "geometry_id": shape_id, "route_id": route, "network_id": networks[route],
                    "crossing_index": index, "outside_toward": f"canonical shape {outside}",
                })
    return [{**row, "id": "subway:" + row["id"]} for row in locations.records(boundary_id)]


def write_json(path, value, pretty=False):
    separators = None if pretty else (",", ":")
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2 if pretty else None,
                               separators=separators) + "\n", encoding="utf-8")


def build(snapshot, boundary_path, output):
    sources = verify_snapshot(snapshot)
    boundary_feature = json.loads(boundary_path.read_text(encoding="utf-8"))
    city_id = boundary_feature["properties"]["city_id"]
    boundary = shape(boundary_feature["geometry"])
    require(boundary.is_valid and not boundary.is_empty, "Expected a valid nonempty GHSL boundary.")
    shapely.prepare(boundary)
    colors = list(open_rows(snapshot / sources["colors"]["file"]))
    feed, route_index, trips, stops, shape_refs, shapes, sequences, calls = read_gtfs(
        snapshot / sources["gtfs"]["file"], colors,
    )
    station_rows = indexed(open_rows(snapshot / sources["stations"]["file"]), "gtfs_stop_id")
    complex_rows = indexed(open_rows(snapshot / sources["complexes"]["file"]), "complex_id")
    stations, complexes, stop_to_station = load_places(station_rows, complex_rows, stops)
    patterns, service = build_patterns(trips, stops, sequences, route_index, shape_refs, stop_to_station, stations)
    routes = list(route_index.values())
    route_shapes = {(variant["route_id"], variant["shape_id"]) for variant in patterns}
    shape_geojson, clipped = export_shapes(shapes, boundary)
    route_geojson, shared = render_routes(shapes, route_shapes, boundary, routes)
    gateways = boundary_gateways(shapes, route_shapes, routes, boundary, boundary_feature["id"])
    station_geojson = place_features(stations, complexes, service, routes, boundary)
    station_geojson["features"].extend(
        feature(gateway["id"], Point(gateway["coordinates"]), marker_id=gateway["id"], kind="gateway",
                route_ids=sorted({association["route_id"] for association in gateway["associations"]}))
        for gateway in gateways
    )
    shown = {feature["properties"]["route_id"] for feature in route_geojson["features"]}
    require(shown == {route["id"] for route in routes}, "Some scheduled routes are absent from the clipped GeoJSON.")
    require(all(shape(feature["geometry"]).is_valid for feature in shape_geojson["features"] + route_geojson["features"]),
            "The clipped route output contains invalid geometry.")

    order = {route["id"]: index for index, route in enumerate(routes)}
    for station_id, station in stations.items():
        station["route_ids"] = sorted(service[station_id], key=order.get)
    for place in complexes.values():
        place["route_ids"] = sorted(set().union(*(service[station] for station in place["station_ids"])), key=order.get)
    normalized = {
        "schema_version": 1, "city_id": city_id, "agency": feed["feed_publisher_name"],
        "networks": NETWORKS, "routes": routes, "patterns": patterns, "gateways": gateways,
        "station_complexes": sorted(complexes.values(), key=lambda item: int(item["id"])),
        "stations": sorted(stations.values(), key=lambda item: int(item["id"])),
        "stops": [
            {"id": stop_id, "name": row["stop_name"], "location_type": row["location_type"] or "0",
             "parent_station": row["parent_station"] or None, "station_id": stop_to_station.get(row["parent_station"] or stop_id),
             "coordinates": (float(row["stop_lon"]), float(row["stop_lat"]))}
            for stop_id, row in sorted(stops.items())
        ],
    }
    counts = {
        "routes": len(routes), "networks": len(NETWORKS), "source_trips": len(trips), "source_stop_times": calls,
        "source_gtfs_stops": len(stops), "source_shape_ids": len(shape_refs), "unique_shape_geometries": len(shapes),
        "shapes_intersected_by_boundary": clipped, "exported_shape_geometries": len(shape_geojson["features"]),
        "service_patterns": len(patterns), "gateways": len(gateways), "source_station_rows": len(station_rows),
        "physical_stations": len(stations), "station_complex_records": len(complexes),
        "multi_station_complexes": sum(len(place["station_ids"]) > 1 for place in complexes.values()),
        "station_route_pairs": sum(map(len, service.values())),
        "physical_stations_in_boundary": sum(boundary.covers(Point(station["coordinates"])) for station in stations.values()),
        "rendered_complex_markers": sum(row["properties"]["kind"] == "complex" for row in station_geojson["features"]),
        "rendered_constituent_markers": sum(row["properties"]["kind"] == "station" for row in station_geojson["features"]),
        "render_route_features": len(route_geojson["features"]),
        **shared,
    }
    counts["by_network"] = {
        network["id"]: {
            "routes": sum(route["network_id"] == network["id"] for route in routes),
            "stations": sum(station["network_id"] == network["id"] for station in stations.values()),
        }
        for network in NETWORKS
    }
    metadata = {
        "schema_version": 1, "city_id": city_id, "networks": NETWORKS, "routes": routes,
        "sources": sources, "gtfs_feed_info": feed,
        "boundary": {"urban_centre_id": boundary_feature["id"], "sha256": sha256(boundary_path)},
        "counts": counts,
        "method": {
            "schedule": "Regular static GTFS. Routes and stops represent any passenger service in the feed period.",
            "geometry": "Exact ordered shape coordinates deduplicated in either direction; clipped to GHSL in EPSG:4326.",
            "rendering": "Identical GTFS segments share display lanes. Offsets are applied in screen pixels only.",
            "infrastructure": "The outputs represent scheduled service patterns and carry no infrastructure length measure.",
            "places": "GTFS stop_times → stops.parent_station → MTA physical station by GTFS Stop ID → official complex by MRN.",
        },
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, value in {
        "metadata.json": metadata, "network.json": normalized, "shapes.geojson": shape_geojson,
        "routes.geojson": route_geojson, "stations.geojson": station_geojson,
    }.items():
        write_json(output / name, value, pretty=name == "metadata.json")
    print(json.dumps(counts, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", type=Path, default=DEFAULT_BOUNDARY)
    parser.add_argument("--output", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--refresh", action="store_true", help="Acquire a fresh official source snapshot.")
    source.add_argument("--snapshot", type=Path, help="Use an archived cache snapshot with its sources.json.")
    args = parser.parse_args()
    try:
        build(args.snapshot or acquire(args.refresh), args.boundary, args.output or args.boundary.parent / "subway")
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Subway extraction failed: {error}\n")


if __name__ == "__main__":
    main()
