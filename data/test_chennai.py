"""Validate Chennai's published layers and service coverage against source records."""

from pathlib import Path
import unittest

from shapely import prepare
from shapely.geometry import Point, shape

from extract_chennai import classify
from subway_sources import sha256
from summarize_rail import build, read_json

CITY = Path(__file__).resolve().parents[1] / "public" / "data" / "chennai"


class ChennaiSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metadata = read_json(CITY / "metadata.json")
        cls.boundary_data = read_json(CITY / "boundary.geojson")
        cls.boundary = shape(cls.boundary_data["geometry"])
        cls.networks = {mode: read_json(CITY / mode / "network.json") for mode in ("subway", "commuter-rail")}
        cls.stations = {row["id"]: row for network in cls.networks.values() for row in network["stations"]}

    def test_official_ghsl_record(self):
        self.assertEqual(self.boundary_data["id"], 10300)
        self.assertEqual((self.metadata["name"], self.metadata["country"], self.metadata["boundary_year"]),
                         ("Chennai", "India", 2025))
        self.assertEqual(self.metadata["population"]["value"], 11466400.34)
        self.assertEqual(self.metadata["area_km2"]["value"], 1052)
        self.assertTrue(self.boundary.is_valid and self.boundary.covers(Point(80.2744, 13.0828)))
        self.assertIsNone(self.metadata["validation"]["repair"])

    def test_clipped_routes_stations_and_boundary_crossings(self):
        epsilon_boundary = self.boundary.buffer(1e-8)
        prepare(epsilon_boundary)
        for mode, network in self.networks.items():
            with self.subTest(mode=mode):
                base = CITY / mode
                markers = read_json(base / ("stations.geojson" if mode == "subway" else "places.geojson"))["features"]
                lines = read_json(base / "routes.geojson")["features"]
                shapes = read_json(base / "shapes.geojson")["features"]
                route_ids = {route["id"] for route in network["routes"]}
                self.assertEqual(network["boundary"]["sha256"], sha256(CITY / "boundary.geojson"))
                self.assertEqual({row["properties"]["route_id"] for row in lines}, route_ids)
                self.assertEqual({row["geometry_id"] for row in network["patterns"]}, {row["id"] for row in shapes})
                known_stops = {stop["id"] for stop in network["stops"]}
                self.assertTrue(all(set(pattern["stop_ids"]) <= known_stops for pattern in network["patterns"]))
                for row in lines + shapes + markers:
                    with self.subTest(feature=row["id"]):
                        geometry = shape(row["geometry"])
                        self.assertTrue(geometry.is_valid and not geometry.is_empty)
                        self.assertTrue(epsilon_boundary.covers(geometry))
                for gateway in network["gateways"]:
                    self.assertLess(self.boundary.boundary.distance(Point(gateway["coordinates"])), 1e-10)
                    self.assertTrue(all(item["route_id"] in route_ids for item in gateway["associations"]))
                physical = {row["physical_station_id"] for row in network["stations"]}
                published = {row["id"] for row in markers if row["properties"]["kind"] != "gateway"}
                self.assertEqual(physical, published)

    def test_operating_yellow_and_mrts_extension(self):
        yellow = "chennai:metro:line:yellow"
        metro = [s for s in self.networks["subway"]["stations"] if yellow in s["route_ids"]]
        # The operator lists eleven stops on the open Yellow Line, including both terminals.
        self.assertEqual(len(metro), 11)
        self.assertTrue({"poonamallee_bypass", "vadapalani", "porur_junction"} <= {s["station_code"] for s in metro})
        self.assertEqual(set(self.stations["chennai:metro:station:vadapalani"]["route_ids"]),
                         {"chennai:metro:line:green", yellow})
        mrts = [s for s in self.networks["commuter-rail"]["stations"] if s["network_id"] == "chennai:mrts"]
        self.assertEqual(len(mrts), 20)
        self.assertTrue({"MSB", "VLCY", "PZV", "STM"} <= {s["station_code"] for s in mrts})
        self.assertNotIn("ABKM", {s["station_code"] for s in mrts})
        self.assertEqual(self.stations["chennai:mrts:station:STM"]["physical_station_id"],
                         self.stations["chennai:suburban:station:STM"]["physical_station_id"])
        self.assertNotEqual(self.stations["chennai:metro:station:st_thomas_mount"]["physical_station_id"],
                            self.stations["chennai:mrts:station:STM"]["physical_station_id"])

    def test_corridors_are_not_numbered_train_services(self):
        self.assertEqual(classify("suburban", "42001"), ("suburban", "north"))
        self.assertEqual(classify("suburban", "43001"), ("suburban", "west"))
        self.assertEqual(classify("suburban", "49001"), ("suburban", "south"))
        self.assertIsNone(classify("suburban", "41001"))
        with self.assertRaises(ValueError):
            classify("suburban", "99999")
        self.assertEqual({row["name"] for row in self.networks["commuter-rail"]["routes"]},
                         {"North Line", "West Line", "South Line", "MRTS"})

    def test_rail_analysis_rebuilds(self):
        summary = build(CITY)
        self.assertEqual(summary, read_json(CITY / "rail-analysis.json"))
        for scope, counts in (("subway", (3, 51, 0)), ("commuter-rail", (4, 73, 8)), ("combined", (7, 124, 8))):
            values = summary["combined"] if scope == "combined" else summary["modes"][scope]
            self.assertEqual(tuple(values[key] for key in ("lines", "stations", "gateways")), counts)
        self.assertAlmostEqual(summary["combined"]["mapped_km_per_100_km2"],
                               summary["combined"]["mapped_km"] / 1052 * 100, places=5)


if __name__ == "__main__":
    unittest.main()
