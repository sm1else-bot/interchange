"""Load published boarding sites, directed ride patterns and transfer evidence."""

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from pyproj import Geod, Transformer
from shapely import STRtree, points, transform

from subway_sources import sha256
from summarize_rail import read_json

MODES = ("subway", "commuter-rail", "bus", "tram", "ferry")
LIMIT_METRES = 250
GEODESIC = Geod(ellps="WGS84")


@dataclass
class PublishedGraph:
    sites: dict = field(default_factory=dict)
    modes: dict = field(default_factory=dict)
    runs: set = field(default_factory=set)
    links: dict = field(default_factory=dict)
    prohibited: set = field(default_factory=set)
    inputs: dict = field(default_factory=dict)

    def record_site(self, key, coordinates):
        if coordinates is None:
            return
        self.sites.setdefault(key, tuple(coordinates))

    def add_run(self, mode, route, itinerary):
        """A missing call breaks the run. Known exterior calls are passed through before this step."""
        segment = []
        for site in (*itinerary, None):
            if site is None:
                if segment:
                    self.runs.add((mode, route, tuple(segment)))
                segment = []
            elif not segment or segment[-1] != site:
                segment.append(site)

    def link(self, source, destination, kind):
        if source != destination:
            self.links.setdefault((source, destination), set()).add(kind)

    def connect_group(self, sites, kind):
        for left, right in combinations(sorted(set(sites)), 2):
            self.link(left, right, kind)
            self.link(right, left, kind)


def rail_identity(mode, station):
    """Retain official physical IDs across network aliases without merging by name."""
    physical = station.get("physical_station_id")
    return physical or f"{mode}:{station['id']}"


def rail_runs(graph, mode, network):
    ids = {}
    for station in sorted(network["stations"], key=lambda row: row["id"]):
        key = rail_identity(mode, station)
        ids[station["id"]] = key
        graph.record_site(key, station["coordinates"])
    stops = {row["id"]: row["station_id"] for row in network["stops"]}
    for pattern in network["patterns"]:
        order = pattern.get("boarding_stop_ids", pattern["stop_ids"])
        if "station_ids" in pattern:
            # Chennai publishes boarding stations in order, including exterior ones.
            calls = (ids[station] for station in pattern["station_ids"] if station in ids)
        else:
            calls = (ids.get(stops.get(stop)) for stop in order)
        graph.add_run(mode, pattern["route_id"], tuple(calls))
    return ids


def surface_runs(graph, mode, directory, catalog, load):
    index = {route["id"]: route for route in catalog["routes"]}
    for detail_file in sorted({row["details_file"] for row in index.values()}):
        detail = load(directory / "details" / detail_file)
        stops = detail["stops"]
        for route, patterns in detail["routes"].items():
            for pattern in patterns:
                itinerary = []
                for _, position in pattern["stops"]:
                    stop = stops[position]
                    if not stop["inside"]:
                        if stop["coordinates"] is None:
                            itinerary.append(None)
                        continue
                    key = stop["marker_id"]
                    if key is not None and stop["coordinates"] is not None:
                        # A normalized feed-scoped ID can be shared by two surface modes.
                        graph.record_site(key, stop["coordinates"])
                    itinerary.append(key if key in graph.sites else None)
                graph.add_run(mode, route, itinerary)


def published_transfers(graph, city, rail, identities):
    groups = {}
    entries = set()
    for mode, network in rail.items():
        comb = identities[mode]
        for row in network.get("station_complexes", []):
            groups[f"subway:complex:{row['id']}"] = {comb[key] for key in row["station_ids"] if key in comb}
        for row in network.get("official_transfers", []):
            entries.add((row["from_station_id"], row["to_station_id"], row["gtfs_transfer_type"]))
    for members in groups.values():
        graph.connect_group(members, "complex")
    lookup = {key: site for table in identities.values() for key, site in table.items()}
    for network in rail.values():
        for row in network.get("interchanges", []):
            sites = set()
            for member in row["members"]:
                sites.update(groups.get(member, ()))
                if member in lookup:
                    sites.add(lookup[member])
            graph.connect_group(sites, "published")
    for left, right, kind in sorted(entries):
        if left not in lookup or right not in lookup:
            continue
        source, destination = lookup[left], lookup[right]
        if kind == 3 and source != destination:
            graph.prohibited.add((source, destination))
        elif kind in (0, 1, 2):
            graph.link(source, destination, "published")

    # These named Chennai relationships are explicitly curated in the pinned city model.
    if city == "chennai":
        by_name = defaultdict(set)
        for mode, network in rail.items():
            for station in network["stations"]:
                if station.get("interchange"):
                    by_name[station["interchange"]].add(identities[mode][station["id"]])
        for sites in by_name.values():
            graph.connect_group(sites, "published")


def load_graph(directory):
    graph = PublishedGraph()
    rail, identities = {}, {}

    def load(path):
        value = read_json(path)
        graph.inputs[str(path.relative_to(directory))] = sha256(path)
        return value

    city = directory.name
    for mode in MODES:
        path = directory / mode
        try:
            if mode in MODES[:2]:
                network = load(path / "network.json")
                rail[mode] = network
                identities[mode] = rail_runs(graph, mode, network)
                status, note = ("partial", "Community-mapped rail snapshot.") if city == "chennai" else ("available", "")
            else:
                if mode in ("tram", "ferry"):
                    coverage = load(path / "analysis.json")["coverage"]
                    status, note = coverage["status"], coverage["note"]
                elif city == "new-york":
                    status, note = "partial", "The published bus network omits some smaller operators and private carriers."
                elif city == "chennai":
                    status, note = "partial", "Community-published MTC bus snapshot."
                else:
                    status, note = "available", ""
                surface_runs(graph, mode, path, load(path / "catalog.json"), load)
        except FileNotFoundError:
            status, note = "unavailable", "A required network or pattern file is missing."
            graph.runs = {run for run in graph.runs if run[0] != mode}
        if status == "available" and not any(run[0] == mode for run in graph.runs):
            status, note = "unavailable", "No usable ordered boarding-point patterns."
        graph.modes[mode] = {"status": status, "note": note}
    published_transfers(graph, city, rail, identities)
    return graph


def walking_pairs(coordinates, limit=LIMIT_METRES):
    """Find unordered nearby locations. Metric shortlist, then WGS84 ellipsoid distance."""
    if len(coordinates) < 2:
        return []
    lon, lat = coordinates[0]
    zone = int((lon + 180) // 6) + 1
    to_metres = Transformer.from_crs(4326, (32600 if lat >= 0 else 32700) + zone, always_xy=True)
    projected = transform(points(coordinates), to_metres.transform, interleaved=False)
    a, b = STRtree(projected).query(projected, predicate="dwithin", distance=limit * 1.01)
    keep = a < b
    a, b = a[keep], b[keep]
    if not len(a):
        return []
    left = [coordinates[i] for i in a]
    right = [coordinates[i] for i in b]
    _, _, distances = GEODESIC.inv(*zip(*left), *zip(*right))
    return [(int(i), int(j)) for i, j, distance in zip(a, b, distances, strict=True) if distance <= limit]
