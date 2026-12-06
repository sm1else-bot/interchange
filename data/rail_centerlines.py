"""Assemble service shapes from official rail centerlines and scheduled stops."""

from collections import defaultdict
from heapq import heappop, heappush
from itertools import pairwise
from math import cos, radians

import shapely
from shapely.geometry import Point, shape
from shapely.ops import substring

from subway_geometry import lines_only

# The publisher's coordinate seams are sub-decimetre. Match them on this grid.
CENTERLINE_GRID = 0.000001


def meters(left, right):
    latitude = radians((left[1] + right[1]) / 2)
    return 111_320 * (((left[0] - right[0]) * cos(latitude)) ** 2 + (left[1] - right[1]) ** 2) ** 0.5


def stop_key(row):
    return row["stop_name"], float(row["stop_lon"]), float(row["stop_lat"])


def path_parents(stops):
    # PATH publishes explicit place_* records, but leaves parent_station blank.
    places = {stop_key(stop): key for key, stop in stops.items() if key.startswith("place_")}
    if len(places) != sum(key.startswith("place_") for key in stops):
        raise ValueError("Ambiguous official PATH place records.")
    return {key: places[stop_key(stop)] for key, stop in stops.items()}


class CenterlinePaths:
    def __init__(self, centerlines, places):
        lines = lines_only(shapely.union_all(centerlines, grid_size=CENTERLINE_GRID))
        if not lines:
            raise ValueError("The official rail centerline layer contains no linework.")
        splits = defaultdict(dict)
        self.nodes = {}
        self.snap_distances = {}
        self.graph = defaultdict(list)
        self.paths = {}

        for place_id, coordinates in sorted(places.items()):
            point = Point(coordinates)
            index, line = min(enumerate(lines), key=lambda item: item[1].distance(point))
            location = line.project(point)
            station_projection = tuple(line.interpolate(location).coords[0])
            distance = meters(coordinates, station_projection)
            if distance > 150:
                raise ValueError(f"Station {place_id} is {distance:.0f} m from the official centerlines.")
            self.snap_distances[place_id] = distance
            self.nodes[place_id] = station_projection
            splits[index][location] = station_projection

        for index, line in enumerate(lines):
            positions = {0: tuple(line.coords[0]), line.length: tuple(line.coords[-1]), **splits[index]}
            for start, end in pairwise(sorted(positions)):
                geometry = tuple(substring(line, start, end).coords)
                # Share the indexed endpoint exactly, including interpolated station projections.
                geometry = (positions[start], *geometry[1:-1], positions[end])
                weight = sum(meters(a, b) for a, b in pairwise(geometry))
                self.graph[geometry[0]].append((geometry[-1], weight, geometry))
                self.graph[geometry[-1]].append((geometry[0], weight, geometry[::-1]))

    def between(self, source_id, destination_id):
        key = (source_id, destination_id)
        if key not in self.paths:
            path = self.shortest(self.nodes[source_id], self.nodes[destination_id])
            self.paths[key] = path
            self.paths[key[::-1]] = path[::-1]
        return self.paths[key]

    def shortest(self, start, end):
        queue = [(0.0, start)]
        distance = {start: 0.0}
        back = {}
        while queue:
            weight, current = heappop(queue)
            if current == end:
                break
            if weight != distance[current]:
                continue
            for neighbor, cost, coordinates in self.graph[current]:
                candidate = weight + cost
                if candidate < distance.get(neighbor, float("inf")):
                    distance[neighbor] = candidate
                    back[neighbor] = coordinates
                    heappush(queue, (candidate, neighbor))
        else:
            raise ValueError(f"Official centerlines do not connect {start} and {end}.")

        pieces = []
        while end != start:
            edge = back[end]
            pieces.append(edge)
            end = edge[0]
        return tuple(point for edge in reversed(pieces) for point in edge)

    def geometry(self, places):
        return (point for left, right in pairwise(places) for point in self.between(left, right))


def path_centerlines(data):
    features = data["features"]
    if not features or any(row["properties"].get("RAIL_ID") != "PATH" for row in features):
        raise ValueError("Expected the official PATH-only centerline layer.")
    return [shape(row["geometry"]) for row in features]


def meadowlands_centerlines(data):
    # Published NJ TRANSIT corridors used between Hoboken, Secaucus and Meadowlands.
    lines = {"MAIN_M", "PVL__M", "MDWL_M", "MORR_M", "HOBT_M", "WEWY_M", "BCL__M"}
    return [
        shape(row["geometry"]) for row in data["features"] if row["geometry"]
        and row["properties"]["RR_ID"] in lines and row["properties"]["RR_STATUS"] == "1"
    ]
