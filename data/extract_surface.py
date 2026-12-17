"""Build tram and ferry exports with the shared clipped transit pipeline."""

import argparse
from functools import partial
from html import unescape
import json
from pathlib import Path
import re

from shapely.geometry import LineString, MultiLineString, Point

from bus_patterns import alignment_audit
from extract_bus import DATA, acquire, build, clipped_shape, read_feed
from rail_gateways import crossings
from summarize_rail import read_json

MANIFEST = DATA / "cities" / "surface-sources.json"
MODES = ("tram", "ferry")


def include_route(mode, source, row, _operator):
    route_type = int(row["route_type"])
    short_name = row["route_short_name"].strip()
    if mode == "tram":
        if source["route_namespace"] == "idfm" and not re.fullmatch(r"T\d+[a-z]?", short_name, re.I):
            return False  # IDFM also codes airport automated people movers as type 0.
        return route_type == 0 or 900 <= route_type <= 906
    return route_type in {4, 1000, 1200}


def read_batobus(path, map_path, boundary):
    """Use the operator's published loop coordinates and boarding order."""
    marker_html = re.search(r"data-markers='(.*?)'", path.read_text(), re.S)
    if marker_html is None:
        raise ValueError("Batobus boarding markers are missing.")
    markers = json.loads(unescape(marker_html[1]))
    polyline = re.search(r"displayPolyline\(\w+\)\{const \w+=\[(.*?)\];", map_path.read_text(), re.S)
    if polyline is None:
        raise ValueError("Batobus alignment is missing.")
    coordinates = [(float(lon), float(lat)) for lat, lon in re.findall(
        r"new google\.maps\.LatLng\(([^,]+),([^)]+)\)", polyline[1],
    )]
    if len(coordinates) < 10 or len(markers) != 9:
        raise ValueError("Unexpected Batobus map or stop order.")
    line = LineString(coordinates)
    parts = clipped_shape(coordinates, (boundary.bounds, boundary))
    route_id = "batobus:loop"
    shape_id = "operator-map-loop"
    locations = {marker["marker"].rsplit("/", 1)[-1].removeprefix("marker-").removesuffix(".png"):
                 ((marker["lng"], marker["lat"]), marker["name"]) for marker in markers}
    inside = {key for key, (coords, _) in locations.items() if boundary.covers(Point(coords))}
    sequence = tuple(enumerate(locations, 1))
    patterns = {route_id: {(shape_id, "", "Seine loop", sequence): None}}
    audit, flags = alignment_audit({shape_id: line}, locations, patterns, boundary.centroid.coords[0])
    if audit["max_stop_offset_m"] > 150:
        raise ValueError("Batobus alignment does not match its boarding points.")
    transitions = [(shape_id, index, point, direction) for index, (point, direction)
                   in enumerate(crossings(line, boundary, boundary.boundary), 1)]
    mapped = parts[0] if len(parts) == 1 else MultiLineString(parts)
    return {
        "routes": {route_id: {"id": route_id, "number": "BAT", "name": "Batobus", "operator": "Batobus",
                             "source_id": "loop", "gtfs_id": None, "description": "Scheduled hop-on, hop-off Seine loop.",
                             "color": None}},
        "shapes": {route_id: [mapped]} if parts else {}, "calls": {key: {route_id} for key in inside},
        "locations": locations, "related": {route_id} if inside else set(), "inside": inside,
        "patterns": patterns, "flags": flags, "shape_routes": {shape_id: {route_id}},
        "transitions": transitions, "seen_shapes": {shape_id}, "mapped_shapes": {shape_id} if parts else set(),
        "audit": {"published_stop_count": len(locations), "published_shape_vertices": len(coordinates), **audit},
    }


def read_source(path, source, boundary, first, last, include, mode, *, snapshot):
    if source.get("format") == "operator-map":
        return read_batobus(path, acquire(source["alignment"], snapshot, "surface"), boundary)
    return read_feed(path, source, boundary, first, last, partial(include, source), mode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cities", nargs="+", choices=("new-york", "paris", "chennai"))
    parser.add_argument("--snapshot", type=Path, help="Directory containing the pinned source files.")
    parser.add_argument("--output", type=Path, help="Base directory for the generated city folders.")
    args = parser.parse_args()
    manifest = read_json(MANIFEST)
    for city in args.cities:
        for mode in MODES:
            entry = manifest["cities"][city][mode]
            build(city, {"service_week": manifest["service_week"], "cities": {city: entry["sources"]}},
                  args.snapshot, args.output / city if args.output else None, mode=mode,
                  include=partial(include_route, mode), reader=partial(read_source, snapshot=args.snapshot), coverage=entry["coverage"])


if __name__ == "__main__":
    main()
