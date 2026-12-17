"""Compare a common GTFS weekday using the existing pinned transit inputs."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
from io import TextIOWrapper
from itertools import groupby, pairwise
from pathlib import Path
from statistics import median
from zipfile import ZipFile

from shapely import prepare
from shapely.geometry import Point, shape

from extract_bus import CITIES, DATA, acquire, coordinate, enabled_services
from extract_subway import gtfs_rows, write_json
from subway_sources import sha256
from summarize_rail import read_json

MODES = ("subway", "commuter-rail", "bus", "tram", "ferry")
REFERENCE_DAY = date(2026, 12, 16)
ZONES = {"new-york": "America/New_York", "paris": "Europe/Paris", "chennai": "Asia/Kolkata"}
PERIODS = {"peak": ((7, 10), (16, 19)), "off_peak": ((10, 16),)}
SECONDS = 3600
CHENNAI_RAIL_NOTE = "Community conversion of public operator and Chennai One timetables. The suburban calendar is aggregated."
CHENNAI_BUS_NOTE = "Chennai One timetable records in a community feed with one recurring calendar and no date exceptions. Identical timestamps under distinct trip IDs are retained."
PARIS_FERRY_NOTE = "Batobus publishes a route map and approximate intervals. The pinned source has no complete dated timetable or exact GTFS departures."


def time_seconds(value):
    """GTFS hours above 24 remain on the declared service day."""
    try:
        hour, minute, second = map(int, value.split(":"))
    except (ValueError, AttributeError):
        return None
    if hour >= 0 and 0 <= minute < 60 and 0 <= second < 60:
        return hour * SECONDS + minute * 60 + second
    return None


def frequency_rows(bundle, active_trips):
    frequencies = defaultdict(list)
    if "frequencies.txt" not in bundle.namelist():
        return frequencies
    for row in gtfs_rows(bundle, "frequencies"):
        trip = row["trip_id"]
        if trip not in active_trips:
            continue
        start, end = (time_seconds(row[field]) for field in ("start_time", "end_time"))
        step = int(row["headway_secs"])
        exact = row.get("exact_times", "") or "0"
        if start is None or end is None or start >= end or step <= 0 or exact not in ("0", "1"):
            raise ValueError(f"Invalid frequencies row for {trip}.")
        frequencies[trip].append((start, end, step, exact == "1"))
    for trip, windows in frequencies.items():
        windows.sort()
        if any(end > next_start for (_, end, _, _), (next_start, _, _, _) in pairwise(windows)):
            raise ValueError(f"Overlapping frequency windows for {trip}.")
    return frequencies


def stop_time_rows(bundle, active):
    with bundle.open("stop_times.txt") as member, TextIOWrapper(member, encoding="utf-8-sig", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows)
        required = [header.index(key) for key in ("trip_id", "stop_id", "stop_sequence", "departure_time")]
        trip_index, stop_index, order_index, time_index = required
        optional = {key: header.index(key) if key in header else None for key in
                    ("pickup_type", "drop_off_type", "note_id", "start_pickup_drop_off_window")}
        pickup, dropoff, note, window = optional.values()
        for row in rows:
            trip = row[trip_index]
            if trip in active:
                yield trip, (int(row[order_index]), row[stop_index], time_seconds(row[time_index]),
                             pickup is None or row[pickup] in ("", "0"),
                             dropoff is None or row[dropoff] != "1",
                             note is not None and row[note] == "B",
                             window is not None and bool(row[window]))


def trip_groups(bundle, active, grouped):
    rows = stop_time_rows(bundle, active)
    if grouped:
        for key, group in groupby(rows, key=lambda item: item[0]):
            yield key, [call for _, call in group]
    else:
        calls = defaultdict(list)
        for key, call in rows:
            calls[key].append(call)
        yield from calls.items()


class Service:
    def __init__(self):
        self.departures = 0
        self.first = None
        self.last = None
        self.anchors = defaultdict(lambda: [[], []])
        self.audit = Counter()

    def add_span(self, first, last):
        self.first = first if self.first is None else min(self.first, first)
        self.last = last if self.last is None else max(self.last, last)

    def add_trip(self, inside, stops, direction, windows):
        ordered = sorted(stops)
        if len({row[0] for row in ordered}) != len(ordered):
            self.audit["invalid_stop_sequence"] += 1
            return
        # Require an onward alighting call. Never count a terminal-only arrival as a departure.
        last_drop = max((index for index, row in enumerate(ordered) if row[4]), default=-1)
        calls = [(key, time) for _, key, time, pickup, _, _, window in ordered[:last_drop]
                 if pickup and not window and key in inside]
        if not calls or last_drop < 1:
            return
        if any(time is None for _, time in calls):
            self.audit["missing_boarding_time"] += 1
        calls = [(key, time) for key, time in calls if time is not None]
        if not calls:
            return
        if not direction:
            # A directed terminal pair preserves opposing services when the feed omits direction_id.
            origin, terminal = ordered[0][1], ordered[last_drop][1]
            direction = (origin, ordered[1][1] if origin == terminal else terminal)
        times = [time for _, time in calls]
        if times != sorted(times):
            self.audit["non_monotonic_boarding_times"] += 1
            return
        # Deduplicate repeat visits to a stop within one trip for headways.
        boardings = {}
        for key, time in calls:
            boardings.setdefault(key, time)
        if not windows:
            self.departures += 1
            self.add_span(times[0], times[-1])
            for key, time in boardings.items():
                self.anchors[direction, key][0].append(time)
            return
        baseline = ordered[0][2]
        if baseline is None or baseline > times[0]:
            self.audit["invalid_frequency_template"] += 1
            return
        for start, end, step, exact in windows:
            if exact:
                departures = range(start, end, step)
                self.departures += len(departures)
                self.add_span(start + times[0] - baseline, departures[-1] + times[-1] - baseline)
                for key, time in boardings.items():
                    self.anchors[direction, key][0].extend(t + time - baseline for t in departures)
            else:
                self.audit["headway_only_windows"] += 1
                self.add_span(start + times[0] - baseline, end + times[-1] - baseline)
                for key, time in boardings.items():
                    offset = time - baseline
                    self.anchors[direction, key][1].append((start + offset, end + offset, step))

    def anchors_by_direction(self):
        selected = {}
        for (direction, stop), (times, windows) in self.anchors.items():
            # The busiest in-boundary boarding stop represents each direction.
            weight = len(times) + sum((end - start) / step for start, end, step in windows)
            rank = (-weight, stop)
            if direction not in selected or rank < selected[direction][0]:
                selected[direction] = rank, times, windows
        return selected.values()

    def gaps(self):
        by_period = {period: [] for period in PERIODS}
        for _, times, windows in self.anchors_by_direction():
            for period, blocks in PERIODS.items():
                for lower, upper in blocks:
                    start, end = lower * SECONDS, upper * SECONDS
                    timed = sorted(t for t in times if start <= t < end)
                    by_period[period].extend(b - a for a, b in pairwise(timed))
                    # Published nominal headways contribute only where a full interval lies in the period.
                    for opening, closing, step in windows:
                        count = max(0, (min(end, closing) - max(start, opening)) // step)
                        by_period[period].extend([step] * count)
        return by_period

    def merge(self, other):
        self.departures += other.departures
        self.audit.update(other.audit)
        if other.first is not None:
            self.add_span(other.first, other.last)
        for key, (times, windows) in other.anchors.items():
            self.anchors[key][0].extend(times)
            self.anchors[key][1].extend(windows)


def read_schedule(path, mapping, boundary, zone, day, replacement_bus_notes=False):
    with ZipFile(path) as bundle:
        zones = {row["agency_timezone"] for row in gtfs_rows(bundle, "agency")}
        if zones != {zone}:
            raise ValueError(f"Unexpected agency time zone for {path.name}: {zones}")
        active_ids = enabled_services(bundle, day, day)
        if not active_ids:
            raise ValueError(f"No active service calendar for {path.name} on {day}.")
        active = {}
        for trip in gtfs_rows(bundle, "trips"):
            if trip["route_id"] in mapping and trip["service_id"] in active_ids:
                active[trip["trip_id"]] = (trip["route_id"], trip.get("direction_id", ""))
        inside = set()
        for stop in gtfs_rows(bundle, "stops"):
            point = coordinate(stop, "stop_lon", "stop_lat")
            if point and boundary.covers(Point(point)):
                inside.add(stop["stop_id"])
        windows = frequency_rows(bundle, active)
        info = next(gtfs_rows(bundle, "feed_info"), {}) if "feed_info.txt" in bundle.namelist() else {}
        for grouped in (True, False):
            seen = set()
            result = defaultdict(Service)
            for trip_id, calls in trip_groups(bundle, active, grouped):
                if trip_id in seen:
                    break
                seen.add(trip_id)
                raw, direction = active[trip_id]
                route = mapping[raw]
                if replacement_bus_notes and any(call[5] for call in calls):
                    continue
                result[route["id"]].add_trip(inside, calls, direction, windows.get(trip_id, ()))
            else:
                for trip_id in active.keys() - seen:
                    raw, _ = active[trip_id]
                    result[mapping[raw]["id"]].audit["missing_stop_times"] += 1
                return result, {"feed_info": info, "active_service_ids": len(active_ids),
                                "selected_trips": len(active), "frequency_templates": len(windows)}
    raise ValueError(f"Could not group stop times in {path.name}.")


def catalog(city, modes):
    directory = CITIES / city
    results = {}
    for mode in modes:
        data = read_json(directory / mode / ("metadata.json" if mode in MODES[:2] else "catalog.json"))
        names = {network["id"]: network["name"] for network in data.get("networks", ())}
        results[mode] = [{**route, "operator": route.get("operator") or names.get(route.get("network_id"))}
                         for route in data["routes"]]
    return results


def source_records(city):
    """Reuse existing route classifications and provenance. Each archive is read once per city."""
    catalogs = catalog(city, MODES)
    bus = read_json(DATA / "cities" / "bus-sources.json")["cities"][city]
    surface = read_json(DATA / "cities" / "surface-sources.json")["cities"][city]

    def scheduled_mapping(mode, source):
        return {r["gtfs_id"]: {**r, "mode": mode} for r in catalogs[mode]
                if r["id"].startswith(source["route_namespace"] + ":") and r["gtfs_id"] is not None}

    def rail_mapping(mode, routes, namespaced=False):
        return {raw.rsplit(":", 1)[-1] if namespaced else raw: {**r, "mode": mode}
                for r in routes for raw in r.get("source_route_ids", [r["gtfs_id"]])}

    if city == "paris":
        source = bus[0]
        mapping = {r["gtfs_id"]: {**r, "mode": mode} for mode in MODES[:2] for r in catalogs[mode]}
        mapping.update(scheduled_mapping("bus", source))
        mapping.update(scheduled_mapping("tram", surface["tram"]["sources"][0]))
        yield "bus", source, mapping, False
        return

    if city == "new-york":
        directory = CITIES / city
        subway = read_json(directory / "subway" / "metadata.json")["sources"]["gtfs"]
        yield "mta", subway, rail_mapping("subway", catalogs["subway"]), False
        for network, feed in read_json(directory / "commuter-rail" / "metadata.json")["sources"].items():
            if network in {"lirr", "metro-north", "nj-transit", "path"}:
                mapping = rail_mapping("commuter-rail", (r for r in catalogs["commuter-rail"] if r["network_id"] == network), True)
                yield "commuter-rail", feed, mapping, network == "metro-north"
        for mode in ("tram", "ferry"):
            for feed in surface[mode]["sources"]:
                yield "surface", feed, scheduled_mapping(mode, feed), False

    if city == "chennai":
        rail = read_json(DATA / "cities" / "chennai-rail-sources.json")
        metro = rail_mapping("subway", catalogs["subway"])
        metro.update(rail_mapping("commuter-rail", (r for r in catalogs["commuter-rail"] if r["network_id"] == "chennai:mrts")))
        suburban = rail_mapping("commuter-rail", (r for r in catalogs["commuter-rail"] if r["network_id"] == "chennai:suburban"))
        for key, mapping in (("metro_and_mrts", metro), ("suburban", suburban)):
            yield "chennai", {**rail["feeds"][key], "retrieved_date": rail["snapshot_date"]}, mapping, False

    for feed in bus:
        yield "bus", feed, scheduled_mapping("bus", feed), False


def archive(bucket, source, snapshot):
    if snapshot:
        return acquire(source, snapshot / bucket)
    cache = DATA / ".cache" / bucket
    for candidate in sorted(cache.rglob(source["file"])):
        if sha256(candidate) == source["sha256"]:
            return candidate
    return acquire(source, None, f"frequency/{bucket}")


def city_coverage(city, mode):
    if city == "paris" and mode == "ferry":
        return "unavailable", PARIS_FERRY_NOTE
    if city == "chennai" and mode in ("tram", "ferry"):
        return "no-service", "No regular operating service in this mode was identified in the infrastructure source review."
    if city == "chennai" and mode in MODES[:2]:
        return "partial", CHENNAI_RAIL_NOTE
    if city == "chennai" and mode == "bus":
        return "partial", CHENNAI_BUS_NOTE
    if city == "new-york" and mode == "bus":
        return "partial", "Some smaller operators and private carriers are outside the published bus network."
    if city == "new-york" and mode == "ferry":
        return "partial", "The Trust for Governors Island and Liberty Landing lack pinned timetables. The NY Waterway archive has timed trips on only three mapped routes on this date."
    return "available", ""


def rounded_median(samples):
    return round(median(samples) / 60, 3) if samples else None


def profile(city, archive_records, population):
    routes = {mode: [] for mode in MODES}
    summary = {}
    for mode in MODES:
        status, note = city_coverage(city, mode)
        combined_gaps = {key: [] for key in PERIODS}
        services = archive_records[mode]
        departures = 0
        first, last = [], []
        audit = Counter()
        for route, service in sorted(services.values(), key=lambda entry: (entry[0]["name"], entry[0]["id"])):
            audit.update(service.audit)
            gaps = service.gaps()
            for key in PERIODS:
                combined_gaps[key].extend(gaps[key])
            if service.first is None:
                continue
            first.append(service.first)
            last.append(service.last)
            departures += service.departures
            routes[mode].append({
                "id": route["id"], "name": route["name"], "operator": route.get("operator"),
                "number": route.get("short_name") or route.get("number"),
                "departures": service.departures if service.departures or not service.audit["headway_only_windows"] else None,
                "first_seconds": service.first, "last_seconds": service.last,
                "peak_headway": rounded_median(gaps["peak"]), "off_peak_headway": rounded_median(gaps["off_peak"]),
                "anchor_directions": len(service.anchors_by_direction()),
                "headway_only_windows": service.audit["headway_only_windows"],
            })
        if audit and status == "available":
            status = "partial"
            note = "Some scheduled trips lacked usable boarding times or supplied headways without exact departures. See the source audit."
        # Zero is known only when the archives establish that no timed service ran.
        count = None if status == "unavailable" or (departures == 0 and audit) else departures
        summary[mode] = {
            "status": status, "note": note, "departures": count,
            "per_100k": round(count * 100_000 / population, 3) if count is not None else None,
            "first_seconds": min(first, default=None), "last_seconds": max(last, default=None),
            "span_hours": round((max(last) - min(first)) / SECONDS, 4) if first else None,
            "peak_headway": rounded_median(combined_gaps["peak"]),
            "off_peak_headway": rounded_median(combined_gaps["off_peak"]),
            "peak_intervals": len(combined_gaps["peak"]), "off_peak_intervals": len(combined_gaps["off_peak"]),
            "routes": len(routes[mode]), "audit": dict(audit),
        }
    return summary, routes


def build(city, snapshot, output):
    directory = CITIES / city
    metadata = read_json(directory / "metadata.json")
    boundary_record = read_json(directory / "boundary.geojson")
    boundary = shape(boundary_record["geometry"])
    if metadata["urban_centre_id"] != boundary_record["id"] or not boundary.is_valid:
        raise ValueError(f"Invalid or inconsistent GHSL boundary for {city}.")
    prepare(boundary)
    records = {mode: {} for mode in MODES}
    feeds = []
    for bucket, source, mapping, replacements in source_records(city):
        if not mapping:
            continue  # No routes from this feed in the published GHSL network.
        path = archive(bucket, source, snapshot)
        scheduled, audit = read_schedule(path, mapping, boundary, ZONES[city], REFERENCE_DAY, replacements)
        modes = sorted({r["mode"] for r in mapping.values()})
        sources_by_id = {v["id"]: v for v in mapping.values()}
        for route_id, service in scheduled.items():
            route = sources_by_id[route_id]
            row = records[route["mode"]].setdefault(route_id, (route, Service()))
            row[1].merge(service)
        feeds.append({**source, "snapshot_folder": bucket, "modes": modes, **audit})
        print(f"{city} / {path.name}: {sum(s.departures for s in scheduled.values()):,} timed departures", flush=True)
    population = metadata["population"]["value"]
    summary, routes = profile(city, records, population)
    target = output / city if output else directory
    target.mkdir(parents=True, exist_ok=True)
    write_json(target / "frequency.json", {
        "city_id": city, "name": metadata["name"], "boundary_id": boundary_record["id"],
        "boundary_sha256": sha256(directory / "boundary.geojson"), "service_date": REFERENCE_DAY.isoformat(),
        "timezone": ZONES[city], "population": population, "modes": summary, "feeds": feeds,
    }, pretty=True)
    write_json(target / "frequency-routes.json", {"city_id": city, "modes": routes})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cities", nargs="+", choices=tuple(ZONES))
    parser.add_argument("--snapshot", type=Path, help="Root directory with archives in their source-group folders.")
    parser.add_argument("--output", type=Path, help="Output root; defaults to public/data.")
    args = parser.parse_args()
    for city in args.cities:
        build(city, args.snapshot, args.output)


if __name__ == "__main__":
    main()
