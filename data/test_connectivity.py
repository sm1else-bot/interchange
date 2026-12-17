"""Exercise directed ride patterns, transfer evidence and incomplete coverage."""

import json
from pathlib import Path
import unittest

from connectivity_graph import PublishedGraph, rail_identity, walking_pairs
from connectivity_metrics import ConnectivityMetrics, DirectedRideSearch, sample_pairs
from extract_connectivity import resolve_modes

PUBLIC = Path(__file__).resolve().parents[1] / "public" / "data"


class ConnectivityTests(unittest.TestCase):
    def test_graph_preserves_order_and_breaks_on_unknown_points(self):
        graph = PublishedGraph()
        graph.add_run("bus", "route", ("a", "a", "b", None, "c"))
        self.assertEqual(graph.runs, {("bus", "route", ("a", "b")), ("bus", "route", ("c",))})
        rail = {"id": "legacy-alias", "physical_station_id": "shared-station"}
        self.assertEqual(rail_identity("subway", rail), rail_identity("commuter-rail", rail))

    def test_minimum_reboarding_uses_direction_and_same_site_transfer(self):
        finder = DirectedRideSearch([(0, 1, 2), (1, 3), (3, 4)], {})
        self.assertEqual(finder.minimum_transfers(0, {1, 2, 3, 4}), {1: 0, 2: 0, 3: 1, 4: 2})
        self.assertEqual(finder.minimum_transfers(2, {0, 1, 3}), {})

    def test_walking_is_a_single_link_between_transit_legs(self):
        rides = [(0, 1), (2, 3), (4, 5), (6, 7)]
        finder = DirectedRideSearch(rides, {1: {2, 6}, 3: {4}, 6: {4}})
        self.assertEqual(finder.minimum_transfers(0, {2, 3, 4, 5, 7}), {3: 1, 5: 2, 7: 1})
        self.assertEqual(finder.minimum_transfers(1, {3, 5}), {})

    def test_walk_threshold_weak_components_and_documented_links(self):
        graph = PublishedGraph()
        coords = [(0, 0), (0.001, 0), (0.0032, 0), (0.004, 0), (0.05, 0)]
        for key, coord in zip("abcde", coords, strict=True):
            graph.record_site(key, coord)
        graph.add_run("bus", "b1", ("a", "b"))
        graph.add_run("tram", "t1", ("c", "d"))
        graph.add_run("bus", "b2", ("e",))
        self.assertIn((1, 2), walking_pairs(coords))
        self.assertNotIn((0, 2), walking_pairs(coords))
        metrics = ConnectivityMetrics(graph).results({"bus", "tram"})
        self.assertEqual(metrics["documented"]["components"], 3)
        self.assertEqual(metrics["walking"]["components"], 2)
        self.assertEqual(metrics["walking"]["largest_component_points"], 4)
        self.assertEqual(metrics["walking"]["walking_links"], 1)
        self.assertEqual(metrics["walking"]["route_pairs"], 1)
        graph.link("b", "c", "published")
        metrics = ConnectivityMetrics(graph).results({"bus", "tram"})
        self.assertEqual(metrics["documented"]["components"], 2)
        self.assertEqual(metrics["documented"]["interchanges"], 1)
        self.assertEqual(metrics["documented"]["multimodal_interchanges"], 1)
        self.assertEqual(metrics["walking"]["walking_links"], 0)
        self.assertEqual(metrics["documented"]["documented_links"], 1)
        self.assertEqual(metrics["documented"]["transfer_bins"], [2, 1, 0, 0, 0, 17])
        graph.prohibited.add(("b", "c"))
        metrics = ConnectivityMetrics(graph).results({"bus", "tram"})
        self.assertEqual(metrics["walking"]["components"], 3)

    def test_partial_and_unavailable_modes_differ_from_no_service(self):
        coverage = {"bus": {"status": "partial"}, "tram": {"status": "no-service"},
                    "ferry": {"status": "unavailable"}, "subway": {"status": "available"}}
        self.assertEqual(resolve_modes({"bus", "tram"}, coverage), ({"bus"}, "partial"))
        self.assertEqual(resolve_modes({"subway", "ferry"}, coverage), ({"subway"}, "partial"))
        self.assertEqual(resolve_modes({"ferry"}, coverage), (set(), "unavailable"))
        self.assertEqual(resolve_modes({"tram"}, coverage), (set(), "no-service"))

    def test_sample_is_repeatable_and_has_no_self_pairs(self):
        sample = sample_pairs(list(range(80)))
        self.assertEqual(sample, sample_pairs(list(range(80))))
        self.assertEqual(sum(len(targets) for _, targets in sample), 384)
        self.assertTrue(all(origin not in targets for origin, targets in sample))

    def test_published_profiles_reconcile(self):
        for city in ("new-york", "paris", "chennai"):
            path = PUBLIC / city / "connectivity.json"
            summary = json.loads(path.read_text())
            boundary = json.loads((path.parent / "boundary.geojson").read_text())
            self.assertEqual(summary["city_id"], city)
            self.assertEqual(summary["boundary_id"], boundary["id"])
            self.assertEqual(len(summary["selections"]), 31)
            self.assertEqual(summary["walking_metres"], 250)
            for scenarios in summary["profiles"].values():
                documented, walking = scenarios["documented"], scenarios["walking"]
                self.assertEqual(walking["boarding_points"], documented["boarding_points"])
                self.assertEqual(walking["sampled_pairs"], documented["sampled_pairs"])
                self.assertEqual(walking["interchanges"], documented["interchanges"])
                self.assertLessEqual(walking["components"], documented["components"])
                self.assertGreaterEqual(walking["largest_component_share"], documented["largest_component_share"])
                self.assertGreaterEqual(walking["route_pairs"], documented["route_pairs"])
                self.assertLessEqual(walking["transfer_bins"][-1], documented["transfer_bins"][-1])
                for item in scenarios.values():
                    self.assertTrue(0 < item["largest_component_points"] <= item["boarding_points"])
                    self.assertEqual(sum(item["transfer_bins"]), item["sampled_pairs"])
