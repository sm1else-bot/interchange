"""Summarize the published, GHSL-clipped rail snapshot without fetching source data."""

import json
from pathlib import Path

from shapely.geometry import shape

MODES = ("subway", "commuter-rail")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_mode(directory):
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
    }
    gateways = {gateway["id"] for gateway in network.get("gateways", [])}
    return {
        "lines": mapped_routes,
        "stations": stations,
        "gateways": gateways,
        "geometries": list(geometries.values()),
    }
