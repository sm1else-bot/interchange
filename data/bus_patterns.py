"""Preserve ordered passenger calls and audit the published bus alignments."""

from collections import defaultdict
import csv
from functools import lru_cache
from io import TextIOWrapper
from itertools import groupby, pairwise

from pyproj import Transformer
from shapely import transform
from shapely.geometry import Point


def stop_times(bundle, trips):
    with bundle.open("stop_times.txt") as member, TextIOWrapper(member, encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        fields = next(rows)
        trip, stop, sequence = (fields.index(key) for key in ("trip_id", "stop_id", "stop_sequence"))
        pickup = fields.index("pickup_type") if "pickup_type" in fields else None
        dropoff = fields.index("drop_off_type") if "drop_off_type" in fields else None
        for row in rows:
            trip_id = row[trip]
            if trip_id in trips and (pickup is None or dropoff is None or row[pickup] != "1" or row[dropoff] != "1"):
                yield trip_id, (int(row[sequence]), row[stop])


def group_calls(bundle, trips, grouped):
    if grouped:
        for trip, rows in groupby(stop_times(bundle, trips), key=lambda row: row[0]):
            yield trip, [call for _, call in rows]
    else:
        calls = defaultdict(list)
        for trip, call in stop_times(bundle, trips):
            calls[trip].append(call)
        yield from calls.items()


def service_patterns(bundle, trips, inside, mapped_shapes, stops):
    """Keep GTFS stop sequence and deduplicate trips with the same route, shape and calls."""
    for grouped in (True, False):
        by_route, calls = defaultdict(dict), defaultdict(set)
        seen = set()
        missing_stops, ambiguous_order = set(), 0
        for trip, itinerary in group_calls(bundle, trips, grouped):
            if trip in seen:
                break  # Some providers interleave stop times.
            seen.add(trip)
            route, shape_id, direction, headsign = trips[trip]
            ordered = tuple(sorted(set(itinerary)))
            for _, stop in ordered:
                if stop in inside:
                    calls[stop].add(route)
            if shape_id not in mapped_shapes and not any(stop in inside for _, stop in ordered):
                continue
            if len({seq for seq, _ in ordered}) != len(ordered):
                ambiguous_order += 1
                continue
            missing_stops.update(stop for _, stop in ordered if stop not in stops)
            itinerary_key = (shape_id, direction, headsign, ordered)
            patterns = by_route[route]
            patterns[itinerary_key] = patterns.get(itinerary_key, 0) + 1
        else:
            return by_route, calls, {
                "active_trips_without_passenger_calls": len(trips.keys() - seen),
                "trips_with_ambiguous_stop_sequence": ambiguous_order,
                "unresolved_stop_ids": sorted(missing_stops),
            }
    raise ValueError(f"Could not assemble bus stop times in {bundle.filename}.")


def alignment_audit(full_shapes, stops, patterns, centre):
    """Check source shape segments and nearest boarding points in the local UTM CRS."""
    longitude, latitude = centre
    zone = int((longitude + 180) // 6) + 1
    projection = Transformer.from_crs(4326, (32600 if latitude >= 0 else 32700) + zone, always_xy=True).transform
    lines = {key: transform(line, projection, interleaved=False) for key, line in full_shapes.items()}

    @lru_cache(maxsize=None)
    def stop_point(key):
        return Point(projection(*stops[key][0]))

    @lru_cache(maxsize=None)
    def offset(shape_id, stop):
        line = lines[shape_id]
        point = stop_point(stop)
        return line.distance(point), line.project(point)

    largest_gap = 0
    long_shapes = []
    for key, line in lines.items():
        gap = max(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 for (x1, y1), (x2, y2) in pairwise(line.coords))
        largest_gap = max(gap, largest_gap)
        if gap > 3000:
            long_shapes.append(key)

    maximum_offset, distant_patterns, reversed_patterns, checked_patterns = 0, 0, 0, 0
    flags = defaultdict(dict)
    for route, variants in patterns.items():
        for variant in variants:
            shape_id, _, _, itinerary = variant
            if shape_id not in lines:
                continue
            values = [offset(shape_id, stop) for _, stop in itinerary if stop in stops]
            if not values:
                continue
            checked_patterns += 1
            farthest = max(distance for distance, _ in values)
            maximum_offset = max(maximum_offset, farthest)
            backward = any(a - b > 150 for (_, a), (_, b) in pairwise(values))
            distant_patterns += farthest > 150
            reversed_patterns += backward
            if farthest > 150 or backward:
                flags[route][variant] = {"max_stop_offset_m": round(farthest, 1), "backward_projection": backward}
    return {
        "checked_mapped_patterns": checked_patterns,
        "patterns_with_stop_offset_over_150_m": distant_patterns,
        "patterns_with_backward_projection_over_150_m": reversed_patterns,
        "max_stop_offset_m": round(maximum_offset, 1),
        "max_shape_segment_m": round(largest_gap, 1),
        "source_shapes_with_segment_over_3000_m": sorted(long_shapes),
    }, flags
