"""Commuter rail gateway and published data regression checks."""

from collections import Counter
import json
from pathlib import Path
import unittest

from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box, shape

from rail_gateways import Gateways, crossings
from subway_sources import sha256

CITY = Path(__file__).resolve().parents[1] / "public" / "data" / "new-york"


class GatewayTests(unittest.TestCase):
    def test_multipart_and_hole(self):
        polygon = MultiPolygon([
            Polygon([(0, 0), (4, 0), (4, 4), (0, 4)], [[(1, 1), (3, 1), (3, 3), (1, 3)]]),
            box(6, 0, 8, 4),
        ])
        line = LineString([(-1, 2), (9, 2)])
        self.assertEqual(list(crossings(line, polygon, polygon.boundary)), [
            ((0, 2), "start"), ((1, 2), "end"), ((3, 2), "start"),
            ((4, 2), "end"), ((6, 2), "start"), ((8, 2), "end"),
        ])

    def test_tangent_and_boundary_follow_without_transition(self):
        polygon = box(0, 0, 4, 4)
        for line in (LineString([(-1, 1), (0, 0), (1, -1)]),
                     LineString([(-1, 0), (5, 0)]),
                     LineString([(1, 1), (2, 0), (3, 0), (3, 2)])):
            self.assertEqual(list(crossings(line, polygon, polygon.boundary)), [])

    def test_boundary_follow_with_transition_is_reverse_invariant(self):
        polygon = box(0, 0, 4, 4)
        coords = [(2, 2), (2, 0), (3, 0), (5, 0)]
        for direction, side in ((coords, "end"), (coords[::-1], "start")):
            with self.subTest(side=side):
                line = LineString(direction)
                self.assertEqual(list(crossings(line, polygon, polygon.boundary)), [((2, 0), side)])

    def test_repeated_visits_and_coincident_associations(self):
        polygon = box(0, 0, 4, 4)
        line = LineString([(2, 2), (5, 2), (2, 2), (5, 2)])
        self.assertEqual(list(crossings(line, polygon, polygon.boundary)),
                         [((4, 2), "end"), ((4, 2), "start"), ((4, 2), "end")])
        gateways = Gateways()
        gateways.add((-73.9, 40.9), {"route_id": "lirr:1"})
        gateways.add((-73.900001, 40.9), {"route_id": "lirr:2"})
        gateways.add((-73.9001, 40.9), {"route_id": "lirr:3"})
        first, second = list(gateways.records(8099))
        self.assertEqual(first["boundary_id"], 8099)
        self.assertEqual([row["route_id"] for row in first["associations"]], ["lirr:1", "lirr:2"])
        self.assertEqual(len(second["associations"]), 1)


def read(path):
    return json.loads((CITY / path).read_text(encoding="utf-8"))


class CommuterSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = read("commuter-rail/network.json")
        cls.boundary = shape(read("boundary.geojson")["geometry"])
        cls.shapes = read("commuter-rail/shapes.geojson")["features"]
        cls.routes = read("commuter-rail/routes.geojson")["features"]
        cls.places = read("commuter-rail/places.geojson")["features"]

    def test_clipping_and_gateway_points(self):
        self.assertEqual(self.data["boundary"]["sha256"], sha256(CITY / "boundary.geojson"))
        geometries = {row["id"]: shape(row["geometry"]) for row in self.shapes + self.routes}
        for geometry in geometries.values():
            self.assertTrue(geometry.is_valid and not geometry.is_empty)
            self.assertLess(geometry.difference(self.boundary).length, 1e-10)
        counts = Counter()
        for gateway in self.data["gateways"]:
            point = Point(gateway["coordinates"])
            self.assertLess(self.boundary.boundary.distance(point), 1e-10)
            for item in gateway["associations"]:
                contact = Point(item["coordinates"])
                self.assertLess(geometries[item["geometry_id"]].distance(contact), 1e-10)
                self.assertLess(self.boundary.boundary.distance(contact), 1e-10)
                counts[item["geometry_id"]] += 1
        self.assertGreater(max(counts.values()), 2)
        self.assertEqual(sum(row["properties"]["kind"] == "station" for row in self.places), len(self.data["stations"]))
        for station in self.data["stations"]:
            self.assertTrue(self.boundary.covers(Point(station["coordinates"])))

    def test_source_references_and_station_identity(self):
        for column in ("routes", "stations", "stops", "patterns", "gateways"):
            records = self.data[column]
            self.assertEqual(len({x["id"] for x in records}), len(records))
            self.assertTrue(all(":" in row["id"] for row in records))
        stations = {row["id"]: row for row in self.data["stations"]}
        stops = {row["id"]: row for row in self.data["stops"]}
        geometry_ids = {row["id"] for row in self.shapes}
        for row in self.data["patterns"]:
            self.assertIn(row["geometry_id"], geometry_ids)
            self.assertTrue(set(row["stop_ids"]) <= stops.keys())
        self.assertTrue(all(row["station_id"] in stations for row in stops.values()))
        self.assertEqual(stops["nj-transit:38174"]["station_id"], stops["nj-transit:38187"]["station_id"])
        self.assertEqual(len([row for row in stations.values() if row["name"] == "Journal Square"]), 1)
        grand = next(row for row in self.data["interchanges"] if row["id"] == "grand-central")
        self.assertTrue({"lirr:349", "metro-north:1"} <= set(grand["members"]))

    def test_modes_and_joint_services(self):
        rail = {row["id"]: row for row in self.data["routes"]}
        self.assertEqual({row["category"] for row in self.data["networks"]}, {"commuter_rail"})
        self.assertEqual({row["original_gtfs_route_type"] for row in rail.values() if row["network_id"] == "path"}, {1})
        for route in ["Port Jervis Line", "Pascack Valley Line"]:
            matches = [row for row in rail.values() if row["name"] == route]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0]["network_id"], "nj-transit")
            self.assertEqual(matches[0]["partner_network_ids"], ["metro-north"])
        self.assertEqual(set(rail["nj-transit:2"]["source_route_ids"]), {"nj-transit:2", "nj-transit:3"})
        self.assertEqual(set(rail["nj-transit:11"]["source_route_ids"]), {"nj-transit:11", "nj-transit:12"})
        self.assertFalse(any("Light Rail" in row["name"] for row in rail.values()))
        metadata = read("commuter-rail/metadata.json")
        self.assertGreater(metadata["feeds"]["metro-north"]["removed_bus_trips"], 0)
        self.assertGreater(len([shape for shape in self.shapes if shape["id"].startswith("path:")]), 0)

    def test_meadowlands_uses_published_centerlines(self):
        patterns = [row for row in self.data["patterns"] if row["route_id"] == "nj-transit:9"]
        self.assertTrue(patterns)
        self.assertTrue(all("centerlines" in row["geometry_source"] for row in patterns))
        geometries = {
            row["id"]: shape(row["geometry"]) for row in self.shapes
            if "nj-transit:9" in row["properties"]["route_ids"]
        }
        self.assertTrue(all(shape_id in geometries for shape_id in {row["geometry_id"] for row in patterns}))
        self.assertTrue(all(len(geometry.coords) > 20 for geometry in geometries.values()))


if __name__ == "__main__":
    unittest.main()
