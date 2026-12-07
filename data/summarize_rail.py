"""Summarize the published, GHSL-clipped rail snapshot without fetching source data."""

import argparse
import hashlib
import json
from pathlib import Path

from pyproj import Geod
from shapely import prepare, union_all
from shapely.geometry import Point, shape

MODES = ("subway", "commuter-rail")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_mode(directory, boundary):
    network = read_json(directory / "network.json")
    collection = read_json(directory / "shapes.geojson")
    geometries = {}
    for feature in collection["features"]:
        geom = shape(feature["geometry"])
        if geom.geom_type not in {"LineString", "MultiLineString"} or geom.is_empty or not geom.is_valid:
            raise ValueError(f"Invalid mapped shape {feature['id']} in {directory}")
        if feature["id"] in geometries:
            raise ValueError(f"Duplicate shape identifier {feature['id']} in {directory}")
        geometries[feature["id"]] = geom

    # Use scheduled line IDs with published in-boundary geometry, including service variants.
    routes = {route["id"] for route in network["routes"]}
    mapped_routes = set()
    used_shapes = set()
    for pattern in network["patterns"]:
        route_id = pattern["route_id"]
        if route_id not in routes:
            raise ValueError(f"Unknown route {route_id} in {directory}")
        shape_id = pattern.get("geometry_id") or pattern["shape_id"]
        if shape_id in geometries:
            mapped_routes.add(route_id)
            used_shapes.add(shape_id)
    if used_shapes != geometries.keys():
        raise ValueError(f"Unreferenced mapped shapes in {directory}")

    # Published normalized stations differ from platforms, directional stops and interchanges.
    stations = {
        station.get("physical_station_id") or f"{station['network_id']}:station:{station['id']}"
        for station in network["stations"]
        if boundary.covers(Point(station["coordinates"]))
    }
    gateways = {gateway["id"] for gateway in network["gateways"]}
    return {
        "lines": mapped_routes,
        "stations": stations,
        "gateways": gateways,
        "geometries": list(geometries.values()),
    }


def mapped_km(geometries):
    # Topological union removes exact coincident segments, including reversed or split
    # segments. No snapping is applied to potentially distinct parallel alignments.
    if not geometries:
        return 0.0
    return Geod(ellps="WGS84").geometry_length(union_all(geometries)) / 1000


def summarize(sections, population, area):
    stations = len(set().union(*(section["stations"] for section in sections)))
    length = mapped_km([line for section in sections for line in section["geometries"]])
    return {
        "lines": len(set().union(*(section["lines"] for section in sections))),
        "stations": stations,
        "gateways": len(set().union(*(section["gateways"] for section in sections))),
        "mapped_km": round(length, 6),
        "stations_per_100_km2": round(stations / area * 100, 6),
        "stations_per_100k": round(stations / population * 100_000, 6),
        "mapped_km_per_100_km2": round(length / area * 100, 6),
        "mapped_km_per_100k": round(length / population * 100_000, 6),
    }


def build(city_directory):
    metadata = read_json(city_directory / "metadata.json")
    population = metadata["population"]["value"]
    area = metadata["area_km2"]["value"]
    if population <= 0 or area <= 0:
        raise ValueError(f"Invalid GHSL denominators in {city_directory}")
    boundary_feature = read_json(city_directory / "boundary.geojson")
    boundary = shape(boundary_feature["geometry"])
    if boundary_feature["id"] != metadata["urban_centre_id"] or boundary.is_empty or not boundary.is_valid:
        raise ValueError(f"Invalid or mismatched GHSL boundary in {city_directory}")
    prepare(boundary)
    mode_data = {mode: read_mode(city_directory / mode, boundary) for mode in MODES}
    inputs = ["metadata.json", "boundary.geojson"] + [
        f"{mode}/{file}" for mode in MODES for file in ("network.json", "shapes.geojson")
    ]
    return {
        "schema_version": 1,
        "city_id": city_directory.name,
        "name": metadata["name"],
        "urban_centre_id": metadata["urban_centre_id"],
        "boundary_year": metadata["boundary_year"],
        "population": metadata["population"],
        "area_km2": metadata["area_km2"],
        "people_per_km2": round(population / area, 6),
        "length_method": "geodesic_wgs84_exact_geometry_union",
        "modes": {mode: summarize([data], population, area) for mode, data in mode_data.items()},
        "combined": summarize(list(mode_data.values()), population, area),
        "input_sha256": {
            file: hashlib.sha256((city_directory / file).read_bytes()).hexdigest() for file in inputs
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cities", nargs="+", type=Path, help="Published city data directories")
    args = parser.parse_args()
    for directory in args.cities:
        result = build(directory)
        output = directory / "rail-analysis.json"
        output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(output)


if __name__ == "__main__":
    main()
