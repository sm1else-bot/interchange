"""Deduplicate, clip and arrange official GTFS shapes for rendering."""

from collections import defaultdict
from hashlib import sha256
from itertools import groupby, pairwise
import json

import shapely
from shapely.geometry import LineString, MultiLineString, mapping


def feature(identifier, geometry, **properties):
    return {"type": "Feature", "id": identifier, "geometry": mapping(geometry), "properties": properties}


def collection(features):
    return {"type": "FeatureCollection", "features": features}


def canonical_shape(coordinates):
    coordinates = tuple(point for point, _ in groupby(coordinates))
    if len(coordinates) < 2:
        raise ValueError("A shape needs at least two distinct positions.")
    canonical = min(coordinates, coordinates[::-1])
    identifier = sha256(json.dumps(canonical, separators=(",", ":")).encode()).hexdigest()[:20]
    return identifier, canonical, coordinates != canonical


def shape_catalog(rows, used):
    points = defaultdict(list)
    for row in rows:
        if row["shape_id"] in used:
            point = (float(row["shape_pt_lon"]), float(row["shape_pt_lat"]))
            if not (-180 <= point[0] <= 180 and -90 <= point[1] <= 90):
                raise ValueError(f"Invalid coordinate in GTFS shape {row['shape_id']}.")
            points[row["shape_id"]].append((int(row["shape_pt_sequence"]), point))
    if missing := used - points.keys():
        raise ValueError(f"Missing GTFS shapes: {sorted(missing)}")

    references, shapes = {}, {}
    for source_id, vertices in sorted(points.items()):
        if len({sequence for sequence, _ in vertices}) != len(vertices):
            raise ValueError(f"Duplicate point sequence in GTFS shape {source_id}.")
        identifier, canonical, reversed_shape = canonical_shape(point for _, point in sorted(vertices))
        shapes.setdefault(identifier, canonical)
        references[source_id] = (identifier, reversed_shape)
    return references, shapes


def lines_only(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "LineString":
        return [geometry]
    if geometry.geom_type in {"MultiLineString", "GeometryCollection"}:
        return [line for part in geometry.geoms for line in lines_only(part)]
    return []


def clipped_lines(line, boundary):
    # Preserve ordering and every GTFS vertex where no clip is needed.
    return [line] if boundary.covers(line) else lines_only(boundary.intersection(line))


def export_shapes(shapes, boundary):
    features = []
    clipped = 0
    for identifier, coordinates in sorted(shapes.items()):
        line = LineString(coordinates)
        if not line.is_valid:
            raise ValueError(f"Invalid GTFS shape geometry {identifier}.")
        parts = clipped_lines(line, boundary)
        if not parts or not (len(parts) == 1 and parts[0] is line):
            clipped += 1
        if parts:
            geom = parts[0] if len(parts) == 1 else MultiLineString(parts)
            features.append(feature(identifier, geom))
    return collection(features), clipped


def render_routes(shapes, route_shapes, boundary, routes):
    # Coincident GTFS segments share a bundle. Its lanes are screen offsets only.
    edges = defaultdict(set)
    for route_id, shape_id in sorted(route_shapes):
        for start, end in pairwise(shapes[shape_id]):
            edges[tuple(sorted((start, end)))].add(route_id)
    order = {route["id"]: index for index, route in enumerate(routes)}
    bundled = defaultdict(list)
    for edge, services in sorted(edges.items()):
        members = tuple(sorted(services, key=order.get))
        bundled[members].append(edge)

    lanes = defaultdict(list)
    for members, segments in sorted(bundled.items()):
        merged = shapely.line_merge(MultiLineString(segments))
        for chain in lines_only(merged):
            # Point chains northward (then eastward) so related bundles use the same side.
            if chain.coords[-1][::-1] < chain.coords[0][::-1]:
                chain = shapely.reverse(chain)
            parts = clipped_lines(chain, boundary)
            for index, route_id in enumerate(members):
                lane = index - (len(members) - 1) / 2
                lanes[route_id, lane].extend(parts)

    catalog = {route["id"]: route for route in routes}
    features = []
    for (route_id, lane), parts in sorted(lanes.items()):
        if parts:
            route = catalog[route_id]
            features.append(feature(
                f"{route_id}:{lane:g}", MultiLineString(parts), route_id=route_id,
                color=route["color"], lane=lane, network_id=route["network_id"],
            ))
    return collection(features), {
        "coincident_source_segments": sum(len(services) > 1 for services in edges.values()),
        "max_services_per_exact_segment": max(map(len, edges.values())),
    }
