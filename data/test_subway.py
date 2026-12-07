"""Regression checks on the published subway snapshot and its boundary."""

import json
from pathlib import Path
import unittest

from shapely.geometry import shape

from subway_sources import sha256

CITY = Path(__file__).resolve().parents[1] / "public" / "data" / "new-york"


def read(path):
    return json.loads((CITY / path).read_text(encoding="utf-8"))


class SubwaySnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metadata = read("subway/metadata.json")
        cls.network = read("subway/network.json")
        cls.shapes = read("subway/shapes.geojson")["features"]
        cls.routes = read("subway/routes.geojson")["features"]
        cls.markers = read("subway/stations.geojson")["features"]

    def test_geometry_and_route_cover(self):
        path = CITY / "boundary.geojson"
        self.assertEqual(sha256(path), self.metadata["boundary"]["sha256"])
        boundary = shape(read(path)["geometry"])
        for feature in self.shapes + self.routes + self.markers:
            with self.subTest(feature=feature["id"]):
                geom = shape(feature["geometry"])
                self.assertTrue(geom.is_valid and not geom.is_empty)
                if feature["properties"].get("kind") == "gateway":
                    self.assertLess(boundary.boundary.distance(geom), 1e-10)
                elif geom.geom_type == "Point":
                    self.assertTrue(boundary.covers(geom))
                elif not boundary.covers(geom):
                    self.assertLess(geom.difference(boundary).length, 1e-10)
        colors = {route["id"]: route["color"] for route in self.network["routes"]}
        self.assertEqual({route["properties"]["route_id"] for route in self.routes}, colors.keys())
        self.assertTrue(all(row["properties"]["color"] == colors[row["properties"]["route_id"]] for row in self.routes))
        self.assertTrue(any(row["properties"]["lane"] != 0 for row in self.routes))

    def test_gateway_markers_match_normalized_boundary_records(self):
        records = {row["id"]: row for row in self.network["gateways"]}
        marks = {row["id"]: row for row in self.markers if row["properties"].get("kind") == "gateway"}
        self.assertEqual(len(records), self.metadata["counts"]["gateways"])
        self.assertEqual(records.keys(), marks.keys())
        for identifier, row in records.items():
            self.assertEqual(row["coordinates"], marks[identifier]["geometry"]["coordinates"])
            self.assertEqual({item["route_id"] for item in row["associations"]}, {"nyc-subway:A"})

    def test_source_stop_and_complex_ids_remain_resolvable(self):
        stations = {row["id"]: row for row in self.network["stations"]}
        stops = {row["id"]: row for row in self.network["stops"]}
        parents = {row["gtfs_stop_id"]: station["id"] for station in stations.values() for row in station["platforms"]}
        complexes = {row["id"]: row for row in self.network["station_complexes"]}
        self.assertEqual(len(parents), self.metadata["counts"]["source_station_rows"])
        self.assertEqual({parent for parent, station in parents.items() if station == "461"}, {"718", "R09"})
        for stop in stops.values():
            self.assertEqual(stop["station_id"], parents[stop["parent_station"] or stop["id"]])
        for station in stations.values():
            self.assertIn(station["id"], complexes[station["complex_id"]]["station_ids"])

    def test_patterns_keep_branches_shuttles_and_express_service(self):
        stops = {row["id"]: row["name"] for row in self.network["stops"]}
        shapes = {feature["id"] for feature in self.shapes}
        routes = {route["id"]: route for route in self.network["routes"]}
        patterns = self.network["patterns"]
        self.assertTrue(all(row["shape_id"] in shapes and row["route_id"] in routes for row in patterns))
        self.assertEqual(sum(row["trip_count"] for row in patterns), self.metadata["counts"]["source_trips"])
        terminals = {
            stops[stop] for pattern in patterns if pattern["route_id"] == "nyc-subway:A"
            for stop in (pattern["stop_ids"][0], pattern["stop_ids"][-1])
        }
        self.assertTrue({"Far Rockaway-Mott Av", "Ozone Park-Lefferts Blvd", "Rockaway Park-Beach 116 St"} <= terminals)
        self.assertTrue({"nyc-subway:GS", "nyc-subway:FS", "nyc-subway:H", "staten-island-railway:SI"} <= routes.keys())
        for service in ("6X", "7X", "FX"):
            self.assertTrue(routes[f"nyc-subway:{service}"]["express_bullet"])

    def test_representative_interchanges(self):
        complexes = {row["id"]: row for row in self.network["station_complexes"]}
        expected = {
            "611": "1 2 3 7 7X A C E GS N Q R W",
            "617": "2 3 4 5 B D N Q R W",
            "621": "A C J L Z",
            "616": "7 7X E F FX M R",
            "58": "D F FX N Q",
        }
        for identifier, route_codes in expected.items():
            with self.subTest(complex_id=identifier):
                services = {route_id.split(":")[-1] for route_id in complexes[identifier]["route_ids"]}
                self.assertEqual(services, set(route_codes.split()))


if __name__ == "__main__":
    unittest.main()
