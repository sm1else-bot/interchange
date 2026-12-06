"""Extract commuter rail service within the versioned New York GHSL urban centre."""

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

import shapely
from shapely.geometry import LineString, MultiLineString, Point, shape

from commuter_gtfs import read_network, stop_coordinates
from extract_subway import DEFAULT_BOUNDARY, open_rows, require, write_json
from rail_gateways import Gateways, crossings
from rail_sources import FEEDS, acquire
from subway_geometry import clipped_lines, collection, feature
from subway_sources import sha256, verify_snapshot

DEFAULT_INTERCHANGES = Path(__file__).resolve().parent / "cities" / "new-york-rail-interchanges.json"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def geometry_export(canonical, boundary, border):
    shapes, crossing_index = {}, {}
    for identifier, coordinates in sorted(canonical.items()):
        line = LineString(coordinates)
        require(line.is_valid and line.length > 0, f"Invalid source geometry {identifier}.")
        segments = clipped_lines(line, boundary)
        if not segments:
            continue
        geometry = segments[0] if len(segments) == 1 else MultiLineString(segments)
        require(geometry.is_valid, f"Invalid clipped geometry {identifier}.")
        shapes[identifier] = geometry
        crossing_index[identifier] = list(crossings(line, boundary, border))
    return shapes, crossing_index


def publish_network(network, source, boundary, border, gateways):
    feed, routes, stops, parents, stations, station_routes, pattern_rows, canonical = source
    kept = {key for key, station in stations.items() if boundary.covers(Point(station["coordinates"]))}
    clipped, crossing_index = geometry_export(canonical, boundary, border)
    geometry_routes = defaultdict(set)
    continuation = defaultdict(lambda: defaultdict(set))
    patterns, published_stop_ids = [], set()

    for _, row in pattern_rows:
        geometry_id, route_id = row["geometry_id"], row["route_id"]
        if geometry_id not in clipped:
            continue
        calls = row["calls"]
        retained = [(raw_id, boarding) for raw_id, boarding in calls if parents[raw_id] in kept]
        published_stop_ids.update(raw_id for raw_id, _ in retained)
        passengers = [parents[raw_id] for raw_id, boarding in calls if boarding]
        outside = {stations[place]["name"] for place in passengers if place not in kept}
        origin, terminus = passengers[0], passengers[-1]
        canonical_ends = (terminus, origin) if row["shape_reversed"] else (origin, terminus)
        context = continuation[geometry_id, route_id]
        context["outside_stops_on_patterns"].update(outside)
        for side, terminal in zip(("start", "end"), canonical_ends):
            if terminal not in kept:
                context[f"external_{side}_terminals"].add(stations[terminal]["name"])
        geometry_routes[geometry_id].add(route_id)
        patterns.append({
            **{key: sorted(value) if isinstance(value, set) else value for key, value in row.items() if key != "calls"},
            "id": f"{network}:pattern:{len(patterns) + 1}", "stop_ids": [f"{network}:{key}" for key, _ in retained],
            "boarding_stop_ids": [f"{network}:{key}" for key, boarding in retained if boarding],
            "external_stop_names": sorted(outside),
        })

    published_routes = set().union(*geometry_routes.values())
    route_geometries = defaultdict(list)
    for geometry_id, route_ids in sorted(geometry_routes.items()):
        for route_id in sorted(route_ids):
            route_geometries[route_id].append(clipped[geometry_id])
            context = continuation[geometry_id, route_id]
            for ordinal, (location, side) in enumerate(crossing_index[geometry_id], 1):
                gateways.add(location, {
                    "network_id": network, "route_id": route_id, "geometry_id": geometry_id, "crossing_index": ordinal,
                    "outside_toward": f"canonical shape {side}",
                    "external_terminals": sorted(context[f"external_{side}_terminals"]),
                    "outside_stops_on_patterns": sorted(context["outside_stops_on_patterns"]),
                })

    rail_features = []
    for route_id, geometries in sorted(route_geometries.items()):
        line = shapely.line_merge(shapely.union_all(geometries))
        require(line.is_valid and not line.is_empty, f"Invalid rendered commuter rail geometry {route_id}.")
        rail_features.append(feature(
            route_id, line, route_id=route_id, network_id=network, color=routes[route_id]["color"],
        ))

    retained_stations = []
    for key in sorted(kept):
        route_ids = sorted(station_routes[key] & published_routes)
        require(route_ids, f"Inside station {network}:{key} is unserved after clipping.")
        retained_stations.append({**stations[key], "route_ids": route_ids})

    stops_to_publish = published_stop_ids | (kept & stops.keys())
    retained_stops = [
        {"id": f"{network}:{key}", "station_id": f"{network}:{parents[key]}",
         "name": stops[key]["stop_name"].strip(), "coordinates": stop_coordinates(stops[key]),
         "source_location_type": stops[key].get("location_type") or "0"}
        for key in sorted(stops_to_publish)
    ]
    shape_features = [
        feature(key, clipped[key], network_id=network, route_ids=sorted(geometry_routes[key]))
        for key in sorted(geometry_routes)
    ]
    summary = {
        "routes": len(published_routes), "stations": len(retained_stations), "stops": len(retained_stops),
        "patterns": len(patterns), "geometries": len(shape_features),
        "unique_source_geometries": len(canonical), "source_routes": len(routes),
        "stations_outside_boundary": len(stations) - len(retained_stations),
        "boundary_crossing_geometries": sum(bool(crossing_index[key]) for key in geometry_routes),
        "multiple_crossing_geometries": sum(len(crossing_index[key]) > 1 for key in geometry_routes),
        "gateways": 0,
    }
    return {
        "feed": feed, "summary": summary, "routes": [routes[key] for key in sorted(published_routes)],
        "patterns": patterns, "stations": retained_stations, "stops": retained_stops,
        "render_geometry": rail_features, "shapes": shape_features,
    }


def interchange_records(path, stations, subway_path):
    candidates = read_json(path)
    rail_ids = {record["id"] for record in stations}
    subway_ids = {f"subway:complex:{row['id']}" for row in read_json(subway_path)["station_complexes"]}
    for record in candidates:
        require(set(record["members"]) <= (rail_ids | subway_ids), f"Unknown interchange member at {record['name']}.")
    return candidates


def build(snapshot, boundary_path, output, interchanges_path):
    sources = verify_snapshot(snapshot)
    boundary_feature = read_json(boundary_path)
    boundary = shape(boundary_feature["geometry"])
    require(boundary.is_valid and boundary.geom_type in {"Polygon", "MultiPolygon"}, "Invalid GHSL boundary geometry.")
    border = boundary.boundary
    shapely.prepare(boundary)
    shapely.prepare(border)
    city = boundary_feature["properties"]["city_id"]
    boundary_id = boundary_feature["id"]
    boundary_info = {"urban_centre_id": boundary_id, "sha256": sha256(boundary_path)}
    network_info = [
        {"id": key, "name": feed["name"], "label": feed["label"], "original_mode": feed["mode"], "category": "commuter_rail"}
        for key, feed in FEEDS.items()
    ]

    mta_stations = {
        ({"LIRR": "lirr", "MNR": "metro-north"}[row["railroad"]], row["code"]): row
        for row in open_rows(snapshot / sources["mta_stations"]["file"]) if row["railroad"] in {"LIRR", "MNR"}
    }
    mta_colors = {(row["operator"], row["service"]): row["hex_color"].upper()
                  for row in open_rows(snapshot / sources["mta_colors"]["file"])}
    centerlines = {
        "path": read_json(snapshot / sources["path_centerlines"]["file"]),
        "nj-transit": read_json(snapshot / sources["njt_centerlines"]["file"]),
    }
    gateways = Gateways()
    results = {}
    for key in FEEDS:
        source = read_network(snapshot / sources[key]["file"], key, mta_colors, mta_stations, centerlines)
        results[key] = publish_network(key, source, boundary, border, gateways)
        feed = results[key]["feed"]
        publisher_version = feed["feed_info"].get("feed_version")
        feed["version"] = publisher_version or "sha256:" + sources[key]["sha256"]
        feed["version_source"] = "GTFS feed_info.txt" if publisher_version else "archive digest"

    def rows(name):
        return [row for result in results.values() for row in result[name]]

    routes, stations = rows("routes"), rows("stations")
    interchange = interchange_records(interchanges_path, stations, boundary_path.parent / "subway" / "network.json")
    station_interchange = {member: record["name"] for record in interchange for member in record["members"]}
    gateway_records = list(gateways.records(boundary_id))
    network_names = {row["id"]: row["name"] for row in network_info}
    counts_by_network = Counter(
        network for row in gateway_records for network in {assoc["network_id"] for assoc in row["associations"]}
    )
    for key, result in results.items():
        result["summary"]["gateways"] = counts_by_network[key]

    station_features = [
        feature(station["id"], Point(station["coordinates"]), marker_id=station["id"],
                kind="station", network_id=station["network_id"], network_ids=[station["network_id"]],
                route_ids=station["route_ids"], name=station["name"], interchange=station_interchange.get(station["id"], ""))
        for station in stations
    ]
    gateway_features = []
    for gateway in gateway_records:
        assoc = gateway["associations"]
        network_ids = sorted({row["network_id"] for row in assoc})
        terminal_names = sorted(set().union(*(set(row["external_terminals"]) for row in assoc)))
        outside_names = sorted(set().union(*(set(row["outside_stops_on_patterns"]) for row in assoc)))
        gateway_features.append(feature(
            gateway["id"], Point(gateway["coordinates"]), marker_id=gateway["id"],
            kind="gateway", network_ids=network_ids, network_id=network_ids[0],
            name="Boundary gateway",
            route_ids=sorted({row["route_id"] for row in assoc}),
            continuation=terminal_names or outside_names,
        ))

    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "metadata.json", {
        "schema_version": 1, "city_id": city, "boundary": boundary_info,
        "networks": network_info, "routes": routes, "sources": sources,
        "feeds": {key: result["feed"] for key, result in results.items()},
        "counts": {
            "gateway_points": len(gateway_records),
            "gateway_associations": sum(len(row["associations"]) for row in gateway_records),
            "verified_interchanges": len(interchange),
            "by_network": {key: result["summary"] for key, result in results.items()},
        },
        "method": {
            "geometry": "Official route shapes or PATH centerlines clipped to the GHSL urban centre.",
            "path": "PATH GTFS stop order on NJ TRANSIT PATH centerlines, with 1e-6 degree junction grid.",
            "meadowlands": "Two- and three-point GTFS shapes replaced with NJ TRANSIT centerlines following scheduled stop order.",
            "gateway": "True inside/outside transitions, excluding tangencies, coalesced within one metre.",
            "west_of_hudson": "NJT is the operator and geometry source for the Port Jervis and Pascack Valley lines.",
        },
    }, pretty=True)
    write_json(output / "network.json", {
        "schema_version": 1, "city_id": city, "boundary": boundary_info, "networks": network_info, "routes": routes,
        "stations": stations, "stops": rows("stops"), "patterns": rows("patterns"),
        "interchanges": interchange, "gateways": gateway_records,
    })
    write_json(output / "routes.geojson", collection(rows("render_geometry")))
    write_json(output / "shapes.geojson", collection(rows("shapes")))
    write_json(output / "places.geojson", collection(station_features + gateway_features))
    print(json.dumps({
        **{network_names[key]: result["summary"] for key, result in results.items()},
        "distinct_gateways": len(gateway_records),
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", type=Path, default=DEFAULT_BOUNDARY)
    parser.add_argument("--interchanges", type=Path, default=DEFAULT_INTERCHANGES)
    parser.add_argument("--output", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--refresh", action="store_true")
    source.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    try:
        build(args.snapshot or acquire(args.refresh), args.boundary,
              args.output or args.boundary.parent / "commuter-rail", args.interchanges)
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"Commuter rail extraction failed: {error}\n")


if __name__ == "__main__":
    main()
