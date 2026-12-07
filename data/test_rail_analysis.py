from pathlib import Path
import unittest

from pyproj import Geod
from shapely import prepare
from shapely.geometry import LineString, shape

from summarize_rail import build, mapped_km, read_json, summarize
from extract_subway import boundary_gateways


DATA = Path(__file__).resolve().parents[1] / "public" / "data"
GEOD = Geod(ellps="WGS84")


class RailAnalysisTests(unittest.TestCase):
    def test_shared_segments_and_reverse_directions_are_measured_once(self):
        first = LineString([(0, 0), (2, 0)])
        second = LineString([(3, 0), (2, 0), (1, 0)])
        reversed_first = LineString(list(first.coords)[::-1])
        expected = GEOD.inv(0, 0, 3, 0)[2] / 1000
        self.assertAlmostEqual(mapped_km([first, second, reversed_first]), expected, places=7)
        self.assertEqual(mapped_km([]), 0)

    def test_shared_station_and_gateway_ids_are_unioned_before_normalizing(self):
        first = {"lines": {"a"}, "stations": {"s1", "shared"}, "gateways": {"g"}, "geometries": []}
        second = {"lines": {"b"}, "stations": {"s3", "shared"}, "gateways": {"g"}, "geometries": []}
        result = summarize([first, second], population=200_000, area=500)
        self.assertEqual((result["lines"], result["stations"], result["gateways"]), (2, 3, 1))
        self.assertEqual(result["stations_per_100_km2"], 0.6)
        self.assertEqual(result["stations_per_100k"], 1.5)

    def test_subway_shape_crossings_share_gateways_across_services(self):
        boundary = shape({"type": "Polygon", "coordinates": [[(0, 0), (2, 0), (2, 2), (0, 2), (0, 0)]]})
        coords = {"shape": [(-1, 1), (3, 1)], "tangent": [(-1, 1), (0, 2), (1, 3)]}
        routes = [{"id": key, "network_id": "network"} for key in ("a", "b")]
        gateways = boundary_gateways(coords, {("a", "shape"), ("b", "shape"), ("a", "tangent")}, routes, boundary, 1)
        self.assertEqual([row["coordinates"] for row in gateways], [(0, 1), (2, 1)])
        self.assertTrue(all({route["route_id"] for route in row["associations"]} == {"a", "b"} for row in gateways))

    def test_published_summaries_rebuild_and_match_clipped_inputs(self):
        # Counts are cross-checked against the official-snapshot validations and the NYC subway gateway rebuild.
        expected = {
            "new-york": {"subway": (29, 493, 2), "commuter-rail": (31, 207, 35), "combined": (60, 700, 37)},
            "paris": {"subway": (16, 321, 0), "commuter-rail": (14, 238, 87), "combined": (30, 559, 87)},
        }
        for city, modes in expected.items():
            with self.subTest(city=city):
                directory = DATA / city
                result = build(directory)
                self.assertEqual(result, read_json(directory / "rail-analysis.json"))
                geo = shape(read_json(directory / "boundary.geojson")["geometry"]).buffer(1e-8)
                prepare(geo)
                area = result["area_km2"]["value"]
                population = result["population"]["value"]
                for mode, counts in modes.items():
                    values = result["combined"] if mode == "combined" else result["modes"][mode]
                    self.assertEqual(tuple(values[k] for k in ("lines", "stations", "gateways")), counts)
                    self.assertAlmostEqual(values["stations_per_100_km2"], values["stations"] * 100 / area, places=5)
                    self.assertAlmostEqual(values["stations_per_100k"], values["stations"] * 100_000 / population, places=5)
                    self.assertAlmostEqual(values["mapped_km_per_100_km2"], values["mapped_km"] * 100 / area, places=5)
                    self.assertAlmostEqual(values["mapped_km_per_100k"], values["mapped_km"] * 100_000 / population, places=5)
                    if mode != "combined":
                        features = read_json(directory / mode / "shapes.geojson")["features"]
                        geometries = [shape(row["geometry"]) for row in features]
                        self.assertTrue(all(geo.covers(line) for line in geometries))
                        raw_km = sum(GEOD.geometry_length(line) for line in geometries) / 1000
                        self.assertLess(values["mapped_km"], raw_km)
                self.assertLessEqual(result["combined"]["mapped_km"], sum(mode["mapped_km"] for mode in result["modes"].values()) + 1e-5)


if __name__ == "__main__":
    unittest.main()
