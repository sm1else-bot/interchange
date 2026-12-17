"""Measure weak structure and sample directed, minimum-reboarding connections."""

from collections import Counter, defaultdict
from itertools import combinations, pairwise, product
import random
from statistics import median

from connectivity_graph import LIMIT_METRES, MODES, walking_pairs

SAMPLE_ORIGINS = 16
SAMPLE_DESTINATIONS = 24
SAMPLE_SEED = 20261217


class Components:
    def __init__(self, sites):
        self.parent = {site: site for site in sites}
        self.size = dict.fromkeys(sites, 1)

    def root(self, site):
        while self.parent[site] != site:
            self.parent[site] = self.parent[self.parent[site]]
            site = self.parent[site]
        return site

    def connect(self, left, right):
        a, b = self.root(left), self.root(right)
        if a == b:
            return
        if self.size[a] < self.size[b]:
            a, b = b, a
        self.parent[b] = a
        self.size[a] += self.size.pop(b)


def route_pairs(pairs, left, right=None):
    if right is None:
        pairs.update(combinations(sorted(left), 2))
    else:
        pairs.update((min(a, b), max(a, b)) for a, b in product(left, right) if a != b)


def is_transfer(left, right):
    return bool(left and right) and (len(left) > 1 or len(right) > 1 or left != right)


def sample_pairs(sites):
    """Fixed uniform origin sample, then uniformly drawn distinct targets for each origin."""
    if len(sites) < 2:
        return []
    generator = random.Random(SAMPLE_SEED)
    pairs = []
    for origin_index in generator.sample(range(len(sites)), min(SAMPLE_ORIGINS, len(sites))):
        destinations = generator.sample(range(len(sites) - 1), min(SAMPLE_DESTINATIONS, len(sites) - 1))
        pairs.append((sites[origin_index], {sites[index + (index >= origin_index)] for index in destinations}))
    return pairs


class DirectedRideSearch:
    def __init__(self, runs, transfers):
        self.runs = runs
        self.transfers = transfers
        self.boarding_choices = defaultdict(list)
        for index, run in enumerate(runs):
            for position, site in enumerate(run[:-1]):
                self.boarding_choices[site].append((index, position))
        self.last_index = [len(run) - 1 for run in runs]

    def minimum_transfers(self, origin, targets):
        """Expand one ride at a time, with at most one transfer link between rides."""
        cursors = self.last_index.copy()
        visited = {origin}
        arrivals = {origin}
        remaining = set(targets)
        found = {}
        transfers_used = 0
        while arrivals and remaining:
            candidates = set(arrivals)
            if transfers_used:
                for site in arrivals:
                    candidates.update(self.transfers.get(site, ()))
            arrivals = set()
            for site in candidates:
                for index, position in self.boarding_choices.get(site, ()):
                    prev = cursors[index]
                    if position < prev:
                        # The later suffix was already reachable using no more boardings.
                        arrivals.update(self.runs[index][position + 1:prev + 1])
                        cursors[index] = position
            arrivals.difference_update(visited)
            reached = arrivals & remaining
            found.update(dict.fromkeys(reached, transfers_used))
            remaining.difference_update(reached)
            visited.update(arrivals)
            transfers_used += 1
        return found


def distribution(runs, links, samples):
    graph = DirectedRideSearch(runs, links)
    transfers = []
    count = 0
    for start, targets in samples:
        transfers.extend(graph.minimum_transfers(start, targets).values())
        count += len(targets)
    buckets = Counter(min(4, value) for value in transfers)
    return {
        "sampled_pairs": count,
        "transfer_bins": [buckets[index] for index in range(5)] + [count - len(transfers)],
        "median_transfers": median(transfers) if transfers else None,
    }


class ConnectivityMetrics:
    def __init__(self, graph):
        self.graph = graph
        self.site_keys = sorted(graph.sites)
        sites = {key: index for index, key in enumerate(self.site_keys)}
        routes = sorted({(mode, route) for mode, route, _ in graph.runs})
        self.route_modes = [mode for mode, _ in routes]
        route_ids = {key: index for index, key in enumerate(routes)}
        self.runs = [
            (mode, route_ids[(mode, route)], tuple(sites[key] for key in sequence))
            for mode, route, sequence in sorted(graph.runs) if all(key in sites for key in sequence)
        ]
        self.documented = [(sites[a], sites[b], kinds) for (a, b), kinds in sorted(graph.links.items())
                           if (a, b) not in graph.prohibited and a in sites and b in sites]
        # Never replace a documented or prohibited transfer with an inferred link.
        excluded = {(min(sites[a], sites[b]), max(sites[a], sites[b]))
                    for a, b in graph.links.keys() | graph.prohibited if a in sites and b in sites}
        self.walking = [pair for pair in walking_pairs([graph.sites[key] for key in self.site_keys], LIMIT_METRES)
                        if pair not in excluded]

    def results(self, modes):
        routes_by_site = defaultdict(set)
        ride_runs = set()
        for mode, route, sequence in self.runs:
            if mode in modes:
                for site in sequence:
                    routes_by_site[site].add(route)
                if len(sequence) > 1:
                    ride_runs.add(sequence)
        if not routes_by_site:
            return None
        sites = sorted(routes_by_site)
        components = Components(sites)
        locations = Components(sites)
        pairs = set()
        for route_ids in routes_by_site.values():
            route_pairs(pairs, route_ids)
        for sequence in ride_runs:
            for left, right in pairwise(sequence):
                components.connect(left, right)
        samples = sample_pairs(sites)
        links = defaultdict(set)
        types = Counter()
        for left, right, kinds in self.documented:
            left_routes, right_routes = routes_by_site.get(left), routes_by_site.get(right)
            if not is_transfer(left_routes, right_routes):
                continue
            links[left].add(right)
            components.connect(left, right)
            locations.connect(left, right)
            route_pairs(pairs, left_routes, right_routes)
            types.update(kinds)

        grouped_routes = defaultdict(set)
        for site, route_ids in routes_by_site.items():
            grouped_routes[locations.root(site)].update(route_ids)
        interchange_sites = sum(len(route_ids) > 1 for route_ids in grouped_routes.values())
        multimodal_sites = sum(len({self.route_modes[route] for route in route_ids}) > 1 for route_ids in grouped_routes.values())

        def profile(walking_links):
            largest = max(components.size.values())
            return {
                "boarding_points": len(sites), "components": len(components.size),
                "largest_component_points": largest, "largest_component_share": 100 * largest / len(sites),
                "interchanges": interchange_sites, "multimodal_interchanges": multimodal_sites,
                "same_site_interchanges": sum(len(route_ids) > 1 for route_ids in routes_by_site.values()),
                "documented_links": sum(map(len, known.values())),
                "complex_links": types["complex"], "published_links": types["published"],
                "walking_links": walking_links, "route_pairs": len(pairs),
                **distribution(sorted(ride_runs), links, samples),
            }

        # Separate the baseline from the optional straight-line walking links.
        known = {left: set(right) for left, right in links.items()}
        baseline = profile(0)
        walking_count = 0
        for left, right in self.walking:
            left_routes, right_routes = routes_by_site.get(left), routes_by_site.get(right)
            if not is_transfer(left_routes, right_routes):
                continue
            walking_count += 1
            links[left].add(right)
            links[right].add(left)
            components.connect(left, right)
            route_pairs(pairs, left_routes, right_routes)
        return {"documented": baseline, "walking": profile(walking_count) if walking_count else baseline}
