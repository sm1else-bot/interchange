"""Build Paris Métro, RER and Transilien overlays from official IDFM data."""

import argparse
from collections import Counter, defaultdict
import csv
from io import TextIOWrapper
from pathlib import Path
import re
from zipfile import ZipFile

import geopandas as gpd
import shapely
from shapely.geometry import Point, shape

from commuter_gtfs import dates, stop_coordinates
from extract_commuter_rail import publish_network, read_json
from extract_subway import gtfs_rows, require, write_json
from paris_sources import acquire
from rail_gateways import Gateways
from subway_geometry import collection, feature, render_routes, shape_catalog
from subway_sources import sha256, verify_snapshot

BOUNDARY = Path(__file__).resolve().parents[1] / "public/data/paris/boundary.geojson"
NETWORKS = {
    "paris:metro": {"name": "Paris Métro", "label": "Métro", "category": "subway", "original_mode": "metro"},
    "paris:rer": {"name": "RER", "label": "RER", "category": "commuter_rail", "original_mode": "local"},
    "paris:transilien": {"name": "Transilien", "label": "Transilien", "category": "commuter_rail", "original_mode": "suburbanRailway"},
}


def reference_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream, delimiter=";")


def network_for(reference):
    mode = reference["transportmode"]
    if mode == "metro":
        return "paris:metro"
    if mode == "rail":
        return {"RER": "paris:rer", "Transilien": "paris:transilien"}.get(reference["networkname"])
    return None


def route_catalog(bundle, lines):
    routes = {}
    for row in gtfs_rows(bundle, "routes"):
        raw = row["route_id"]
        line_id = raw.removeprefix("IDFM:")
        reference = lines.get(line_id)
        network = network_for(reference) if reference else None
        if not network:
            continue
        require(row["route_type"] == ("1" if network == "paris:metro" else "2"), f"Conflicting GTFS mode for {raw}.")
        short = reference["shortname_line"]
        badge = {"3B": "3bis", "7B": "7bis"}.get(short, short) if network == "paris:metro" else short
        name = f"RER {badge}" if network == "paris:rer" else f"Ligne {badge}"
        color = "#" + reference["colourweb_hexa"].upper()
        text = "#" + reference["textcolourweb_hexa"].upper()
        require(all(re.fullmatch(r"#[0-9A-F]{6}", value) for value in (color, text)), f"Invalid IDFM line color {raw}.")
        routes[raw] = {
            "id": f"{network}:route:{line_id}", "network_id": network, "gtfs_id": raw, "line_id": line_id,
            "name": name, "official_line_name": reference["name_line"], "gtfs_long_name": row["route_long_name"],
            "short_name": badge, "source_route_ids": [f"{network}:source-route:{raw}"],
            "original_gtfs_route_type": int(row["route_type"]), "original_transport_submode": reference["transportsubmode"],
            "gtfs_color": "#" + row["route_color"].upper(), "color": color, "text_color": text,
            "color_source": "IDFM Référentiel des lignes", "bullet": badge, "express_bullet": False,
            "official_symbol": reference["picto"] or None,
            "operators": [value for value in [reference["operatorname"], reference["additionaloperators"]] if value],
        }
    return routes


def selected_stop_times(bundle, trips):
    calls = defaultdict(list)
    with bundle.open("stop_times.txt") as member, TextIOWrapper(member, encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        fields = next(reader)
        trip, stop, seq, pickup, dropoff = (fields.index(name) for name in (
            "trip_id", "stop_id", "stop_sequence", "pickup_type", "drop_off_type",
        ))
        for row in reader:
            trip_id = row[trip]
            if trip_id in trips:
                calls[trip_id].append((int(row[seq]), row[stop], row[pickup] != "1" or row[dropoff] != "1"))
    return calls


def station_tables(stops, refs, areas, network, calls):
    parents = {}
    stations = {}
    by_area = defaultdict(list)
    fallback = set()
    for raw in sorted({stop for itinerary in calls for _, stop, _ in itinerary}):
        row = stops[raw]
        source_id = raw.removeprefix("IDFM:")
        area_id = source_id.removeprefix("monomodalStopPlace:") if source_id.startswith("monomodalStopPlace:") else refs.get(source_id)
        if area_id not in areas:
            parent = row["parent_station"]
            require(parent and parent in stops, f"No official IDFM stop area or parent for {raw}.")
            area_id = f"gtfs-parent:{parent}"
            fallback.add(raw)
        area_key = f"area:{area_id}"
        parents[raw] = area_key
        by_area[area_key].append(raw)

    registered = {key: areas[key.removeprefix("area:")] for key in by_area if key.removeprefix("area:") in areas}
    geocoded = {key: row for key, row in registered.items() if row["zdaxepsg2154"] and row["zdayepsg2154"]}
    points = gpd.points_from_xy(
        [float(row["zdaxepsg2154"]) for row in geocoded.values()],
        [float(row["zdayepsg2154"]) for row in geocoded.values()], crs=2154,
    ).to_crs(4326)
    coords = {key: (point.x, point.y) for key, point in zip(geocoded, points)}

    for key, members in by_area.items():
        representative = stops[members[0]]
        area = registered.get(key)
        if area:
            name, complex_id = area["zdaname"], area["zdcid"]
        else:
            parent = representative["parent_station"]
            name = stops[parent]["stop_name"]
            complex_id = parent.removeprefix("IDFM:") if parent.startswith("IDFM:") else ""
        stations[key] = {
            "id": f"{network}:{key}", "network_id": network, "name": name,
            "physical_station_id": f"paris:physical-station:{key}",
            "coordinates": coords.get(key, stop_coordinates(representative)),
            "stop_area_id": key.removeprefix("area:"), "complex_id": f"paris:complex:{complex_id}" if complex_id else None,
            "station_code": key.removeprefix("area:"), "source_stop_ids": [f"{network}:stop:{raw}" for raw in members],
        }
    return parents, stations, sorted(fallback)


def prepare_network(network, routes, trips, calls, stops, refs, areas, shape_refs, shapes):
    route_ids = {raw: route for raw, route in routes.items() if route["network_id"] == network}
    trips = {key: row for key, row in trips.items() if row["route_id"] in route_ids}
    valid = {}
    for trip, row in trips.items():
        itinerary = tuple(sorted(calls[trip]))
        if sum(board for _, _, board in itinerary) >= 2:
            require(len(itinerary) == len({seq for seq, _, _ in itinerary}), f"Duplicate stop sequence in {trip}.")
            valid[trip] = itinerary
    parents, stations, fallback = station_tables(stops, refs, areas, network, valid.values())
    patterns = {}
    station_routes = defaultdict(set)
    canonical = {}
    for trip, sequence in valid.items():
        row = trips[trip]
        route = route_ids[row["route_id"]]["id"]
        geometry, reverse = shape_refs[row["shape_id"]]
        geometry_id = f"{network}:shape:{geometry}"
        canonical[geometry_id] = shapes[geometry]
        # New York's publisher prefixes raw stop keys with the network ID.
        calls_key = tuple((f"stop:{stop}", board) for _, stop, board in sequence)
        key = (route, geometry_id, reverse, row["direction_id"], calls_key)
        pattern = patterns.setdefault(key, {
            "route_id": route, "geometry_id": geometry_id, "shape_reversed": reverse,
            "direction_id": row["direction_id"], "calls": calls_key, "trip_count": 0,
            "headsigns": set(), "service_ids": set(), "source_shape_ids": set(), "geometry_source": "IDFM GTFS shapes.txt",
        })
        pattern["trip_count"] += 1
        pattern["headsigns"].add(row["trip_headsign"])
        pattern["service_ids"].add(f"{network}:service:{row['service_id']}")
        pattern["source_shape_ids"].add(f"{network}:source-shape:{row['shape_id']}")
        for _, stop, board in sequence:
            if board:
                station_routes[parents[stop]].add(route)
    # A station passed only on a non-boarding call has no public service relationship.
    stations = {key: row for key, row in stations.items() if key in station_routes}
    return (
        {"source_trips": len(trips), "included_trips": len(valid), "stops_with_gtfs_parent_fallback": fallback},
        {route["id"]: route for route in route_ids.values()},
        {f"stop:{key}": stops[key] for key in parents}, {f"stop:{key}": value for key, value in parents.items()},
        stations, station_routes, sorted(patterns.items()), canonical,
    )


def area_interchanges(stations, names):
    members = defaultdict(list)
    for station in stations:
        if station["complex_id"]:
            members[station["complex_id"]].append(station)
    return [
        {
            "id": key, "name": names.get(key.removeprefix("paris:complex:")) or stations[0]["name"],
            "members": sorted(station["id"] for station in stations),
            "source": "IDFM Zones de correspondance via zone d’arrêts",
        }
        for key, stations in sorted(members.items())
    ]


def gtfs_transfers(archive, published_stops, station_by_id):
    stop_stations = defaultdict(set)
    for stop in published_stops:
        _, _, raw = stop["id"].partition(":stop:")
        stop_stations[raw].add(stop["station_id"])
    connections = defaultdict(set)
    with ZipFile(archive) as bundle:
        for row in gtfs_rows(bundle, "transfers"):
            for left in stop_stations.get(row["from_stop_id"], ()):
                for right in stop_stations.get(row["to_stop_id"], ()):
                    if station_by_id[left]["physical_station_id"] != station_by_id[right]["physical_station_id"]:
                        key = (left, right, int(row["transfer_type"]))
                        delays = connections[key]
                        if delay := row["min_transfer_time"]:
                            delays.add(int(delay))
    return [
        {"from_station_id": left, "to_station_id": right, "gtfs_transfer_type": kind,
         "published_min_transfer_seconds": sorted(delays)}
        for (left, right, kind), delays in sorted(connections.items())
    ]


def write_category(output, keys, results, source_data, boundary_info, interchanges, transfers, gateways, boundary):
    output.mkdir(parents=True, exist_ok=True)

    def rows(name):
        return [row for key in keys for row in results[key][name]]

    networks = [{"id": key, "mode": info["category"], **info} for key, info in NETWORKS.items() if key in keys]
    routes = sorted(rows("routes"), key=lambda r: (
        list(NETWORKS).index(r["network_id"]),
        int(m.group()) if (m := re.match(r"\d+", r["short_name"])) else 99,
        r["short_name"],
    ))
    stations = rows("stations")
    names = {record["id"]: record["name"] for record in interchanges}
    related = {record["id"] for record in interchanges if len(record["members"]) > 1}
    station_features = []
    metro = keys == ["paris:metro"]
    grouped = defaultdict(list)
    for station in stations:
        grouped[station["physical_station_id"]].append(station)
    for physical_id, members in sorted(grouped.items()):
        station = members[0]
        marker = f"complex:{station['id']}" if metro else physical_id
        fields = {"complex_id": station["id"], "kind": "complex", "constituent_count": 1} if metro else {
            "kind": "station", "network_ids": sorted({member["network_id"] for member in members}),
        }
        complex_id = station["complex_id"]
        station_features.append(feature(
            marker, Point(station["coordinates"]), marker_id=marker, name=station["name"],
            network_id=station["network_id"], route_ids=sorted({route for member in members for route in member["route_ids"]}),
            interchange=names[complex_id] if complex_id in related else "", **fields,
        ))

    category_gateways = []
    gateway_features = []
    for gateway in gateways:
        associations = [row for row in gateway["associations"] if row["network_id"] in keys]
        if not associations:
            continue
        category_gateways.append({**gateway, "associations": associations})
        network_ids = sorted({row["network_id"] for row in associations})
        terminals = sorted({name for row in associations for name in row["external_terminals"]})
        outside = sorted({name for row in associations for name in row["outside_stops_on_patterns"]})
        gateway_features.append(feature(
            gateway["id"], Point(gateway["coordinates"]), marker_id=gateway["id"], kind="gateway",
            name="Boundary gateway", network_id=network_ids[0], network_ids=network_ids,
            route_ids=sorted({row["route_id"] for row in associations}), continuation=terminals or outside,
        ))

    patterns = rows("patterns")
    render_geometry = collection(rows("render_geometry"))
    if metro:
        shapes = results[keys[0]]["canonical"]
        render_geometry, _ = render_routes(shapes, {(r["route_id"], r["geometry_id"]) for r in patterns}, boundary, routes)
    shared = {"schema_version": 1, "city_id": "paris", "boundary": boundary_info, "networks": networks, "routes": routes}
    write_json(output / "metadata.json", {
        **shared, **source_data, "gateways": len(category_gateways),
        "counts": {key: results[key]["summary"] for key in keys},
        "feed_by_network": {key: results[key]["feed"] for key in keys},
    }, pretty=True)
    write_json(output / "network.json", {
        **shared, "stations": stations, "stops": rows("stops"), "patterns": patterns,
        "interchanges": interchanges, "official_transfers": transfers, "gateways": category_gateways,
    })
    write_json(output / "routes.geojson", render_geometry)
    write_json(output / "shapes.geojson", collection(rows("shapes")))
    write_json(output / ("stations.geojson" if metro else "places.geojson"), collection(station_features + gateway_features))


def build(snapshot, boundary_path, output):
    sources = verify_snapshot(snapshot)
    boundary_record = read_json(boundary_path)
    require(boundary_record["properties"]["city_id"] == "paris", "Expected the verified Paris GHSL boundary.")
    boundary = shape(boundary_record["geometry"])
    require(boundary.is_valid and not boundary.is_empty, "Invalid Paris GHSL boundary.")
    border = boundary.boundary
    shapely.prepare(boundary)
    shapely.prepare(border)

    def csv_rows(key):
        return reference_rows(snapshot / sources[key]["file"])

    lines = {row["id_line"]: row for row in csv_rows("lines")}
    refs = {row["arrid"]: row["zdaid"] for row in csv_rows("stops")}
    areas = {row["zdaid"]: row for row in csv_rows("areas")}
    names = {row["zdcid"]: row["zdcname"] for row in csv_rows("complexes")}
    with ZipFile(snapshot / sources["gtfs"]["file"]) as bundle:
        routes = route_catalog(bundle, lines)
        trips = {row["trip_id"]: row for row in gtfs_rows(bundle, "trips") if row["route_id"] in routes}
        used_shapes = {row["shape_id"] for row in trips.values()}
        require("" not in used_shapes, "A selected IDFM trip lacks a shape. Check the official line traces before publishing.")
        shape_refs, shapes = shape_catalog(gtfs_rows(bundle, "shapes"), used_shapes)
        calls = selected_stop_times(bundle, trips)
        stops = {row["stop_id"]: row for row in gtfs_rows(bundle, "stops")}
        feed = {**dates(bundle), "version": "sha256:" + sources["gtfs"]["sha256"], "version_source": "archive digest"}

    gateways = Gateways()
    results = {}
    for key in NETWORKS:
        network = prepare_network(key, routes, trips, calls, stops, refs, areas, shape_refs, shapes)
        results[key] = publish_network(key, network, boundary, border, gateways)
        if key == "paris:metro":
            results[key]["canonical"] = network[-1]
    all_stations = [station for result in results.values() for station in result["stations"]]
    interchanges = area_interchanges(all_stations, names)
    transfers = gtfs_transfers(
        snapshot / sources["gtfs"]["file"], [stop for result in results.values() for stop in result["stops"]],
        {station["id"]: station for station in all_stations},
    )
    boundary_id = boundary_record["id"]
    boundary_info = {"urban_centre_id": boundary_id, "sha256": sha256(boundary_path)}
    records = [{**row, "id": "paris:" + row["id"]} for row in gateways.records(boundary_id)]
    counts = Counter(network for record in records for network in {r["network_id"] for r in record["associations"]})
    for key, result in results.items():
        result["summary"]["gateways"] = counts[key]
    source_data = {
        "sources": sources, "feed": feed,
        "licenses": {"gtfs": "Licence Mobilité", "lines": "ODbL (French version)",
                     "station_references": "Licence Ouverte v2.0 (Etalab)"},
        "physical_stations_citywide": len({row["physical_station_id"] for row in all_stations}),
        "published_gtfs_transfer_links": len(transfers),
        "unpublished_lines": [row["id"] for row in routes.values()
                              if not any(row["id"] in {r["id"] for r in result["routes"]} for result in results.values())],
    }
    write_category(output / "subway", ["paris:metro"], results, source_data, boundary_info, interchanges, transfers, records, boundary)
    write_category(output / "commuter-rail", ["paris:rer", "paris:transilien"], results, source_data, boundary_info, interchanges, transfers, records, boundary)
    print({key: result["summary"] for key, result in results.items()})
    print(f"{len(records)} gateway markers, {len(interchanges)} official interchange zones")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--boundary", type=Path, default=BOUNDARY)
    parser.add_argument("--output", type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--refresh", action="store_true")
    source.add_argument("--snapshot", type=Path)
    args = parser.parse_args()
    try:
        build(args.snapshot or acquire(args.refresh), args.boundary, args.output or args.boundary.parent)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f"Paris extraction failed: {error}\n")


if __name__ == "__main__":
    main()
