"""Validate published tram and ferry layers against their GHSL boundary and catalogs."""

import json
from pathlib import Path
import unittest

from shapely.geometry import shape

from extract_surface import include_route

PUBLIC = Path(__file__).resolve().parents[1] / "public" / "data"


def load(path):
    return json.loads(path.read_text())


class SurfaceTests(unittest.TestCase):
    def test_route_classification(self):
        idfm = {"route_namespace": "idfm"}
        njt = {"route_namespace": "njt"}
        self.assertTrue(include_route("tram", idfm, {"route_type": "0", "route_short_name": "T3b"}, "RATP"))
        self.assertFalse(include_route("tram", idfm, {"route_type": "0", "route_short_name": "ORLYVAL"}, "RATP"))
        self.assertFalse(include_route("tram", idfm, {"route_type": "6", "route_short_name": "C1"}, "IDFM"))
        self.assertTrue(include_route("tram", njt, {"route_type": "0", "route_short_name": "HBLR"}, "NJ Transit"))
        self.assertTrue(include_route("ferry", {}, {"route_type": "4", "route_short_name": "SIF"}, "NYC DOT"))
        self.assertFalse(include_route("ferry", {}, {"route_type": "3", "route_short_name": "Shuttle"}, "NYC Ferry"))

    def test_published_shapes_stops_patterns_and_gateways(self):
        counts = {
            ("new-york", "tram"): (2, 42, 46, 0),
            ("new-york", "ferry"): (20, 40, 111, 101),
            ("paris", "tram"): (14, 542, 135, 10),
            ("paris", "ferry"): (1, 9, 1, 0),
            ("chennai", "tram"): (0, 0, 0, 0),
            ("chennai", "ferry"): (0, 0, 0, 0),
        }
        for (city, mode), expected in counts.items():
            with self.subTest(city=city, mode=mode):
                city_path = PUBLIC / city
                boundary_record = load(city_path / "boundary.geojson")
                boundary = shape(boundary_record["geometry"])
                path = city_path / mode
                summary = load(path / "analysis.json")
                catalog = load(path / "catalog.json")
                self.assertEqual(catalog["boundary_id"], boundary_record["id"])
                self.assertEqual(summary["coverage"], catalog["coverage"])
                metrics = summary["metrics"]
                self.assertEqual((metrics["routes"], metrics["boarding_points"], summary["patterns"],
                                  metrics["gateways"]), expected)
                if city == "chennai":
                    self.assertEqual(catalog["coverage"]["status"], "no-service")
                if city == "new-york" and mode == "ferry":
                    self.assertEqual(catalog["coverage"]["status"], "partial")
                routes = {row["id"]: row for row in catalog["routes"]}
                network = load(path / "routes.geojson")["features"]
                self.assertEqual({row["properties"]["route_id"] for row in network}, set(routes))
                for row in network:
                    line = shape(row["geometry"])
                    self.assertTrue(line.is_valid and not line.is_empty and line.length > 0)
                    self.assertTrue(boundary.buffer(0.00000001).covers(line), row["id"])
                points = {row["id"]: row for row in load(path / "stops.geojson")["features"]}
                self.assertEqual(len(points), metrics["boarding_points"])
                for point in points.values():
                    self.assertTrue(boundary.covers(shape(point["geometry"])))
                    self.assertTrue(set(json.loads(point["properties"]["route_ids"])) <= routes.keys())
                gateway_records = {row["id"]: row for row in load(path / "gateways.json")}
                gateway_display = load(path / "gateways.geojson")["features"]
                self.assertEqual(len(gateway_records), metrics["gateways"])
                self.assertEqual(set(gateway_records), {row["id"] for row in gateway_display})
                for row in gateway_display:
                    self.assertLess(boundary.boundary.distance(shape(row["geometry"])), 0.00001)
                    associations = {link["route_id"] for link in gateway_records[row["id"]]["associations"]}
                    self.assertTrue(associations <= routes.keys())
                    self.assertEqual(associations, set(json.loads(row["properties"]["route_ids"])))
                self.check_patterns(path, routes, points, summary["patterns"])

    def check_patterns(self, path, routes, points, expected_patterns):
        pattern_count = 0
        for filename in {row["details_file"] for row in routes.values()}:
            data = load(path / "details" / filename)
            for route, patterns in data["routes"].items():
                self.assertEqual(routes[route]["patterns"], len(patterns))
                pattern_count += len(patterns)
                for pattern in patterns:
                    order = [sequence for sequence, _ in pattern["stops"]]
                    self.assertEqual(order, sorted(set(order)))
                    for _, index in pattern["stops"]:
                        stop = data["stops"][index]
                        self.assertTrue(stop["name"] and stop["coordinates"])
                        if stop["inside"]:
                            self.assertIn(stop["marker_id"], points)
                            self.assertIn(route, json.loads(points[stop["marker_id"]]["properties"]["route_ids"]))
        self.assertEqual(pattern_count, expected_patterns)

    def test_misaligned_seastreak_shapes_keep_their_ordered_stops(self):
        path = PUBLIC / "new-york" / "ferry"
        detail = load(path / "details" / "00.json")
        patterns = detail["routes"]["seastreak:211"]
        flagged = [item for item in patterns if item.get("max_stop_offset_m", 0) > 1000]
        self.assertEqual(len(flagged), 3)
        self.assertTrue(all(item["geometry"] == "unmapped" and item["stops"] for item in flagged))
        gateways = load(path / "gateways.json")
        self.assertFalse({item["shape_id"] for item in flagged} &
                         {link["shape_id"] for gateway in gateways for link in gateway["associations"]
                          if link["route_id"] == "seastreak:211"})
