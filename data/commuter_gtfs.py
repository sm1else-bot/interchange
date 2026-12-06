"""Normalize the four official commuter rail GTFS feeds."""

from collections import defaultdict
from functools import lru_cache
from itertools import groupby
import re
from zipfile import ZipFile

from shapely.geometry import LineString, Point
from shapely.ops import substring

from extract_subway import gtfs_rows, indexed, require
from rail_centerlines import CenterlinePaths, meadowlands_centerlines, path_centerlines, path_parents
from subway_geometry import canonical_shape, shape_catalog

FALLBACKS = {"lirr": "#56A6D8", "metro-north": "#42B89A", "nj-transit": "#B68CE3", "path": "#EF695F"}
NJT_VARIANTS = {"3": "2", "12": "11"}
NJT_STATION_NAMES = {
    "63": "Hoboken Terminal", "105": "New York Penn Station", "107": "Newark Penn Station",
    "38174": "Secaucus Junction",
}
MTA_STATION_NAMES = {("lirr", "GCT"): "Grand Central Madison", ("metro-north", "0NY"): "Grand Central Terminal"}
MNR_WEST = {"port jervis", "pascack valley"}

# Compact route labels in the map; route names and original IDs are preserved in the catalog.
BULLETS = {
    "lirr": ["BAB", "HEM", "OYS", "RON", "MON", "LB", "FR", "WH", "PW", "PJ", "BEL", "CTZ", "GRN"],
    "metro-north": ["HUD", "HAR", "NH", "NC", "DAN", "WAT"],
    "nj-transit": {"2": "MBO", "5": "M/B", "6": "PJ", "7": "M&E", "8": "GL", "9": "MDW",
                   "10": "NEC", "11": "NC", "14": "PV", "16": "RV"},
    "path": {"ATW": "JSQ", "BLU": "HOB", "GRE": "HOB", "RED": "NWK", "YEL": "JSQ"},
}


def catalog(network, route_rows, mta_colors):
    routes, aliases, excluded = {}, {}, []
    for row in route_rows:
        identifier, route_type = row["route_id"], row["route_type"]
        name = row["route_long_name"].strip()
        west = network == "metro-north" and name.lower().removesuffix(" line") in MNR_WEST
        if route_type != ("1" if network == "path" else "2") or west:
            excluded.append({"source_id": f"{network}:{identifier}", "name": name,
                             "reason": "Published under NJ Transit" if west else "Outside milestone modes"})
            continue
        primary = NJT_VARIANTS.get(identifier, identifier) if network == "nj-transit" else identifier
        aliases[identifier] = f"{network}:{primary}"
        if primary != identifier:
            continue
        color = "#" + row.get("route_color", "").strip().upper().removeprefix("#")
        operator = {"lirr": "Long Island Rail Road", "metro-north": "Metro-North Railroad"}.get(network)
        published = mta_colors.get((operator, name)) or mta_colors.get((operator, name + " Line"))
        source = "GTFS routes.txt"
        if not re.fullmatch(r"#[0-9A-F]{6}", color):
            color, source = (published, "MTA Colors") if published else (FALLBACKS[network], "Interchange network fallback")
        text_color = "#" + row.get("route_text_color", "").strip().upper().removeprefix("#")
        if not re.fullmatch(r"#[0-9A-F]{6}", text_color):
            brightness = sum(int(color[offset:offset+2], 16) * weight
                             for offset, weight in ((1, 0.299), (3, 0.587), (5, 0.114)))
            text_color = "#101827" if brightness > 145 else "#FFFFFF"
        gtfs_short = row.get("route_short_name", "").strip()
        short = gtfs_short
        shorthand = BULLETS.get(network)
        if isinstance(shorthand, list):
            short = shorthand[int(identifier) - 1] if identifier.isdecimal() and 0 < int(identifier) <= len(shorthand) else short
        elif shorthand:
            short = shorthand.get(identifier, short)
        route = {
            "id": aliases[identifier], "network_id": network, "gtfs_id": identifier, "name": name,
            "gtfs_short_name": gtfs_short, "short_name": short or name,
            "bullet": short or name[:3].upper(), "express_bullet": False,
            "color": color, "text_color": text_color, "color_source": source,
            "published_palette_color": published, "original_gtfs_route_type": int(route_type),
            "source_route_ids": [],
        }
        if network == "nj-transit" and identifier in {"6", "14"}:
            route["partner_network_ids"] = ["metro-north"]
        routes[route["id"]] = route
    for source_id, identifier in aliases.items():
        require(identifier in routes, f"Missing canonical route {identifier}.")
        routes[identifier]["source_route_ids"].append(f"{network}:{source_id}")
    return routes, aliases, excluded


def stop_coordinates(stop):
    point = (float(stop["stop_lon"]), float(stop["stop_lat"]))
    require(-180 <= point[0] <= 180 and -90 <= point[1] <= 90, f"Invalid stop coordinate at {stop['stop_id']}.")
    return point


def physical_stop_lookup(network, stops):
    if network == "path":
        return path_parents(stops)
    parents = {}
    for key, stop in stops.items():
        parent = stop.get("parent_station") or key
        require(parent in stops, f"Unknown GTFS parent station {parent}.")
        parents[key] = "38174" if network == "nj-transit" and parent == "38187" and "38174" in stops else parent
    return parents


def station_record(network, source, supplement):
    key, code = source["stop_id"], source.get("stop_code", "").strip()
    catalog_place = supplement.get((network, code))
    coords = (float(catalog_place["longitude"]), float(catalog_place["latitude"])) if catalog_place else stop_coordinates(source)
    name = catalog_place["station_name"] if catalog_place else source["stop_name"].strip()
    name = MTA_STATION_NAMES.get((network, code), name)
    if network == "nj-transit":
        name = NJT_STATION_NAMES.get(key, name.title())
    if network == "path" and key == "place_NWK":
        name = "Newark Penn Station"
    return {
        "id": f"{network}:{key}", "network_id": network, "gtfs_station_id": key,
        "station_code": code or None, "name": name, "coordinates": coords,
        "gtfs_coordinates": stop_coordinates(source), "gtfs_name": source["stop_name"].strip(),
        "coordinate_source": "MTA Rail Stations" if catalog_place else "GTFS stops.txt",
        "station_url": catalog_place["station_url"] if catalog_place else source.get("stop_url") or None,
    }


def dates(bundle):
    spans = []
    if "calendar.txt" in bundle.namelist():
        spans.extend(value for row in gtfs_rows(bundle, "calendar") for value in (row["start_date"], row["end_date"]))
    if "calendar_dates.txt" in bundle.namelist():
        spans.extend(row["date"] for row in gtfs_rows(bundle, "calendar_dates") if row["exception_type"] == "1")
    return {"service_start": min(spans, default=None), "service_end": max(spans, default=None)}


def feed_tables(bundle, network, mta_colors):
    info = next(gtfs_rows(bundle, "feed_info"), {}) if "feed_info.txt" in bundle.namelist() else {}
    agency = list(gtfs_rows(bundle, "agency"))
    routes, aliases, excluded = catalog(network, gtfs_rows(bundle, "routes"), mta_colors)
    stops = indexed(gtfs_rows(bundle, "stops"), "stop_id")
    trips = {row["trip_id"]: row for row in gtfs_rows(bundle, "trips") if row["route_id"] in aliases}
    sequences = defaultdict(list)
    bus_trips = set()
    for row in gtfs_rows(bundle, "stop_times"):
        trip_id = row["trip_id"]
        if trip_id not in trips:
            continue
        if network == "metro-north" and row.get("note_id") == "B":
            bus_trips.add(trip_id)
        passenger = row.get("pickup_type") != "1" or row.get("drop_off_type") != "1"
        sequences[trip_id].append((int(row["stop_sequence"]), row["stop_id"], passenger))
    for trip_id in bus_trips:
        del trips[trip_id]
    used = {trip["shape_id"] for trip in trips.values() if trip["shape_id"]}
    refs, shapes = shape_catalog(gtfs_rows(bundle, "shapes"), used) if used else ({}, {})
    feed = {**dates(bundle), "feed_info": info, "agency": agency,
            "excluded_routes": excluded, "removed_bus_trips": len(bus_trips), "scheduled_rail_trips": len(trips),
            "used_source_shape_ids": len(used)}
    return feed, routes, aliases, stops, trips, sequences, refs, shapes


def read_network(archive, network, mta_colors, mta_stations, centerlines):
    with ZipFile(archive) as bundle:
        feed, routes, aliases, stops, trips, sequences, refs, shapes = feed_tables(bundle, network, mta_colors)
    parents = physical_stop_lookup(network, stops)
    place_ids = {parents[stop_id] for trip in trips for _, stop_id, board in sequences[trip] if board}
    stations = {key: station_record(network, stops[key], mta_stations) for key in sorted(place_ids)}
    path = CenterlinePaths(
        path_centerlines(centerlines["path"]), {key: stop_coordinates(stops[key]) for key in place_ids},
    ) if network == "path" else None
    meadowlands = CenterlinePaths(
        meadowlands_centerlines(centerlines["nj-transit"]),
        {key: stop_coordinates(stops[key]) for key in ("63", "38174", "40570")},
    ) if network == "nj-transit" and "nj-transit:9" in routes else None
    if path:
        feed["max_gtfs_station_to_centerline_m"] = round(max(path.snap_distances.values()), 1)
    if meadowlands:
        feed["meadowlands_max_gtfs_station_to_centerline_m"] = round(max(meadowlands.snap_distances.values()), 1)

    canonical = {}

    @lru_cache(maxsize=None)
    def geometry(raw, origin, terminus, centerline_itinerary):
        if centerline_itinerary:
            reconstruction = path or meadowlands
            identifier, coordinates, reversed_shape = canonical_shape(reconstruction.geometry(centerline_itinerary))
        else:
            require(raw in refs, f"Missing official shape {raw!r} in {network}.")
            identifier, reversed_shape = refs[raw]
            coordinates = shapes[identifier]
            if network == "metro-north":
                # MNR publishes line-wide shapes. Trim them to the served part of each trip.
                line = LineString(coordinates)
                start, end = (line.project(Point(stop_coordinates(stops[key]))) for key in (origin, terminus))
                part = substring(line, start, end)
                require(part.geom_type == "LineString" and part.length > 0, f"Degenerate MNR trip on shape {raw}.")
                identifier, coordinates, reversed_shape = canonical_shape(part.coords)
        qualified = f"{network}:shape:{identifier}"
        canonical[qualified] = coordinates
        return qualified, reversed_shape

    patterns = {}
    station_routes = defaultdict(set)
    for trip_id, trip in trips.items():
        calls = sorted(sequences[trip_id])
        require(len({position for position, _, _ in calls}) == len(calls), f"Duplicate stop sequence at {trip_id}.")
        passenger = tuple(stop for _, stop, board in calls if board)
        if len(passenger) < 2:
            feed["trips_with_fewer_than_two_passenger_stops"] = feed.get("trips_with_fewer_than_two_passenger_stops", 0) + 1
            continue
        origin, terminus = passenger[0], passenger[-1]
        reconstruct = path and not trip["shape_id"]
        if meadowlands and trip["route_id"] == "9":
            reconstruct = len(shapes[refs[trip["shape_id"]][0]]) <= 3
        itinerary = tuple(key for key, _ in groupby(parents[stop] for stop in passenger)) if reconstruct else ()
        shape_id, reversed_shape = geometry(
            trip["shape_id"],
            origin if network == "metro-north" else "",
            terminus if network == "metro-north" else "",
            itinerary,
        )
        route_id = aliases[trip["route_id"]]
        key = (route_id, shape_id, reversed_shape, trip.get("direction_id", ""), tuple((stop, board) for _, stop, board in calls))
        pattern = patterns.setdefault(key, {
            "route_id": route_id, "geometry_id": shape_id, "shape_reversed": reversed_shape,
            "direction_id": key[3], "calls": key[4], "trip_count": 0, "source_route_ids": set(),
            "geometry_source": "official centerlines and stop sequence" if reconstruct else "GTFS shapes.txt",
            "source_shape_ids": set(), "headsigns": set(), "service_ids": set(),
        })
        pattern["trip_count"] += 1
        pattern["source_route_ids"].add(f"{network}:{trip['route_id']}")
        if trip["shape_id"]:
            pattern["source_shape_ids"].add(f"{network}:source-shape:{trip['shape_id']}")
        if headsign := trip.get("trip_headsign", "").strip():
            pattern["headsigns"].add(headsign)
        pattern["service_ids"].add(f"{network}:{trip['service_id']}")
        for stop_id in passenger:
            station_routes[parents[stop_id]].add(route_id)
    return feed, routes, stops, parents, stations, station_routes, sorted(patterns.items()), canonical
