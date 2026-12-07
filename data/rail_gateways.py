"""Find true transitions on an ordered rail shape and group coincident gateways."""

from collections import defaultdict
from itertools import pairwise
from math import floor

from shapely.geometry import LineString, Point

from rail_centerlines import meters


def contact_positions(geometry, edge):
    if geometry.is_empty:
        return
    if geometry.geom_type == "Point":
        yield edge.project(geometry)
    elif geometry.geom_type == "LineString":
        yield edge.project(Point(geometry.coords[0]))
        yield edge.project(Point(geometry.coords[-1]))
    else:
        for part in geometry.geoms:
            yield from contact_positions(part, edge)


def crossings(line, polygon, border):
    """Return (point, outside side) in shape order. Boundary-only runs are neutral."""
    if polygon.covers(line) or not polygon.intersects(line):
        return

    previous = None
    previous_end = None
    for a, b in pairwise(line.coords):
        if a == b:
            continue
        edge = LineString((a, b))
        contacts = contact_positions(border.intersection(edge), edge) if border.intersects(edge) else ()
        positions = sorted({0, edge.length, *contacts})
        for start, end in pairwise(positions):
            if end - start < 1e-12:
                continue
            midpoint = edge.interpolate((start + end) / 2)
            if border.distance(midpoint) < 1e-12:
                continue
            state = polygon.contains(midpoint)
            if previous is not None and state != previous:
                # On a neutral boundary run use its inside-facing end for both travel directions.
                if previous:
                    yield previous_end, "end"
                else:
                    yield tuple(edge.interpolate(start).coords[0]), "start"
            previous = state
            previous_end = tuple(edge.interpolate(end).coords[0])


class Gateways:
    """Merge transitions within one metre while retaining every source association."""

    def __init__(self):
        self.groups = []
        self.cells = defaultdict(list)

    def add(self, coordinates, association):
        # In the New York region, cells span more than one metre on both axes.
        x, y = (floor(value / 0.00002) for value in coordinates)
        nearby = (index for dx in (-1, 0, 1) for dy in (-1, 0, 1) for index in self.cells[x + dx, y + dy])
        match = next((index for index in sorted(nearby) if meters(self.groups[index]["coordinates"], coordinates) <= 1), None)
        if match is None:
            match = len(self.groups)
            self.cells[x, y].append(match)
            self.groups.append({"coordinates": coordinates, "associations": []})
        self.groups[match]["associations"].append({**association, "coordinates": coordinates})

    def records(self, boundary_id, mode="rail"):
        for index, group in enumerate(self.groups, 1):
            yield {
                "id": f"ghsl:{boundary_id}:{mode}-gateway:{index:03}",
                "boundary_id": boundary_id,
                "coordinates": group["coordinates"],
                "associations": group["associations"],
            }
