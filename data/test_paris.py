"""Paris authority, normalized identities and geographic regression checks."""

import json
from pathlib import Path
import unittest

from shapely.geometry import Point, shape

from subway_sources import sha256

PARIS = Path(__file__).resolve().parents[1] / "public/data/paris"


def read(path):
    return json.loads((PARIS / path).read_text(encoding="utf-8"))


class ParisSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.boundary_feature = read("boundary.geojson")
        cls.boundary = shape(cls.boundary_feature["geometry"])
        cls.metro, cls.rail = [read(f"{category}/network.json") for category in ("subway", "commuter-rail")]

    def test_authoritative_boundary(self):
        metadata = read("metadata.json")
        self.assertEqual(self.boundary_feature["id"], 2878)
        self.assertEqual((metadata["name"], metadata["country"]), ("Paris", "France"))
        self.assertEqual(metadata["source"]["version"], "1.2")
        self.assertEqual(metadata["area_km2"]["value"], 1421)
        self.assertEqual(metadata["population"]["value"], 9328384.716)
        self.assertTrue(self.boundary.is_valid)
        self.assertTrue(self.boundary.covers(Point(metadata["centroid"])))
        self.assertTrue(self.boundary.covers(Point(2.3499, 48.853)))

    def test_networks_and_official_colors(self):
        expected = {
            "paris:metro": {"1", "2", "3", "3bis", "4", "5", "6", "7", "7bis", "8", "9", "10", "11", "12", "13", "14"},
            "paris:rer": set("ABCDE"),
            "paris:transilien": set("HJKLNPRUV"),
        }
        routes = self.metro["routes"] + self.rail["routes"]
        for network, lines in expected.items():
            self.assertEqual({r["short_name"] for r in routes if r["network_id"] == network}, lines)
        for route in routes:
            self.assertTrue(route["id"].startswith(route["network_id"] + ":route:"))
            self.assertEqual(route["color"], route["gtfs_color"])
            self.assertEqual(route["original_gtfs_route_type"], 1 if route["network_id"] == "paris:metro" else 2)

    def test_identity_and_official_transfers(self):
        stations = {r["id"]: r for r in self.metro["stations"] + self.rail["stations"]}
        self.assertEqual(len(stations), 584)
        self.assertEqual(len({r["physical_station_id"] for r in stations.values()}), 559)
        display_rail = read("commuter-rail/places.geojson")["features"]
        gare_du_nord = [row["properties"] for row in display_rail
                        if row["properties"]["marker_id"] == "paris:physical-station:area:462394"]
        self.assertEqual(len(gare_du_nord), 1)
        self.assertEqual(gare_du_nord[0]["network_ids"], ["paris:rer", "paris:transilien"])
        links = {(row["from_station_id"], row["to_station_id"]) for row in self.metro["official_transfers"]}
        self.assertIn(("paris:metro:area:42587", "paris:rer:area:45102"), links)
        self.assertIn(("paris:metro:area:462374", "paris:rer:area:58718"), links)
        self.assertEqual(stations["paris:metro:area:490775"]["name"], "Saint-Denis - Pleyel")
        for data in (self.metro, self.rail):
            for key in ("routes", "stops", "stations", "patterns"):
                records = data[key]
                self.assertTrue(all(r["id"].startswith("paris:") for r in records))
                self.assertEqual(len({r["id"] for r in records}), len(records))
            self.assertTrue(all(s["station_id"] in stations for s in data["stops"]))

    def test_clipping_and_gateway_references(self):
        for category, data in (("subway", self.metro), ("commuter-rail", self.rail)):
            self.assertEqual(data["boundary"]["sha256"], sha256(PARIS / "boundary.geojson"))
            for row in data["stations"]:
                self.assertTrue(self.boundary.covers(Point(row["coordinates"])))
            geometries = {r["id"]: shape(r["geometry"]) for r in read(f"{category}/shapes.geojson")["features"]}
            stops = {r["id"] for r in data["stops"]}
            for row in data["patterns"]:
                self.assertIn(row["geometry_id"], geometries)
                self.assertTrue(set(row["stop_ids"]) <= stops)
            for geometry in geometries.values():
                self.assertTrue(geometry.is_valid)
                self.assertLess(geometry.difference(self.boundary).length, 1e-10)
            for gateway in data["gateways"]:
                self.assertLess(self.boundary.boundary.distance(Point(gateway["coordinates"])), 1e-10)
                for assoc in gateway["associations"]:
                    self.assertLess(geometries[assoc["geometry_id"]].distance(Point(assoc["coordinates"])), 1e-10)
        self.assertEqual(len(self.metro["gateways"]), 0)
        self.assertEqual(len(self.rail["gateways"]), 87)
        self.assertTrue(any(len({r["network_id"] for r in g["associations"]}) == 2 for g in self.rail["gateways"]))


if __name__ == "__main__":
    unittest.main()
