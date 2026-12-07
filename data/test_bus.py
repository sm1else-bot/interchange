"""Tests for the fixed bus service window, clipping and published catalogs."""

from datetime import date
from io import BytesIO
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

from shapely import prepare
from shapely.geometry import Point, box, shape

from extract_bus import clipped_shapes, enabled_services, scheduled_bus
from summarize_rail import read_json
from subway_sources import sha256


DATA = Path(__file__).resolve().parents[1] / "public" / "data"


class BusSnapshotTests(unittest.TestCase):
    def test_service_exceptions_and_feed_with_no_weekly_calendar(self):
        zipped = BytesIO()
        with ZipFile(zipped, "w") as bundle:
            bundle.writestr("calendar_dates.txt", "service_id,date,exception_type\nA,20261207,1\nB,20261214,1\nC,20261208,2\n")
        with ZipFile(zipped) as bundle:
            self.assertEqual(enabled_services(bundle, date(2026, 12, 7), date(2026, 12, 13)), {"A"})

        zipped = BytesIO()
        with ZipFile(zipped, "w") as bundle:
            bundle.writestr("calendar.txt", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nA,1,0,0,0,0,0,0,20261201,20261231\n")
            bundle.writestr("calendar_dates.txt", "service_id,date,exception_type\nA,20261207,2\nB,20261210,1\n")
        with ZipFile(zipped) as bundle:
            self.assertEqual(enabled_services(bundle, date(2026, 12, 7), date(2026, 12, 13)), {"B"})

    def test_fixed_bus_modes_exclude_demand_response_and_replacements(self):
        route = {"route_type": "3", "route_short_name": "4", "route_long_name": "Crosstown"}
        self.assertTrue(scheduled_bus(route, "Operator"))
        self.assertTrue(scheduled_bus({**route, "route_type": "711"}, "Operator"))
        self.assertFalse(scheduled_bus({**route, "route_type": "2"}, "Operator"))
        self.assertFalse(scheduled_bus({**route, "route_type": "714"}, "Operator"))
        self.assertFalse(scheduled_bus({**route, "route_short_name": "TàD"}, "Operator"))

    def test_interleaved_shapes_clip_to_boundary_with_shape_order_preserved(self):
        zipped = BytesIO()
        with ZipFile(zipped, "w") as bundle:
            bundle.writestr("shapes.txt", "shape_id,shape_pt_sequence,shape_pt_lon,shape_pt_lat\na,2,2,0.5\nb,1,2,2\na,1,-1,0.5\nb,2,3,3\na,2,2,0.5\n")
        with ZipFile(zipped) as bundle:
            lines, seen, errors = clipped_shapes(bundle, {"a", "b"}, box(0, 0, 1, 1))
        self.assertEqual(seen, {"a", "b"})
        self.assertEqual(errors, 0)
        self.assertEqual(list(lines["a"].coords), [(0.0, 0.5), (1.0, 0.5)])
        self.assertNotIn("b", lines)

    def test_published_counts_routes_and_normalization(self):
        counts = {
            "new-york": (632, 26_756, "mta-nyct:M15"),
            "paris": (1_040, 18_787, "idfm:IDFM:C01083"),
            "chennai": (1_118, 2_599, "mtc:21G"),
        }
        for city, (route_count, stop_count, example) in counts.items():
            with self.subTest(city=city):
                base = DATA / city
                bus = base / "bus"
                catalog = read_json(bus / "catalog.json")
                analysis = read_json(bus / "analysis.json")
                boundary = read_json(base / "boundary.geojson")
                metadata = read_json(base / "metadata.json")
                metrics = analysis["metrics"]
                self.assertEqual(analysis["boundary_sha256"], sha256(base / "boundary.geojson"))
                self.assertEqual(catalog["boundary_id"], boundary["id"])
                self.assertEqual(analysis["service_week"], ["2026-12-07", "2026-12-13"])
                lines = read_json(bus / "routes.geojson")["features"]
                stops = read_json(bus / "stops.geojson")["features"]
                route_ids = {item["id"] for item in catalog["routes"]}
                self.assertIn(example, route_ids)
                self.assertEqual(metrics["routes"], route_count)
                self.assertEqual(metrics["boarding_points"], stop_count)
                self.assertEqual(len(stops), len({item["id"] for item in stops}))
                self.assertEqual(len(stops), stop_count)
                self.assertEqual(route_ids, {item["id"] for item in lines})
                self.assertAlmostEqual(metrics["boarding_points_per_100k"],
                                       stop_count * 100_000 / metadata["population"]["value"], places=5)
                self.assertAlmostEqual(metrics["mapped_km_per_100_km2"],
                                       metrics["mapped_km"] * 100 / metadata["area_km2"]["value"], places=5)
                coverage = shape(boundary["geometry"]).buffer(1e-8)
                prepare(coverage)
                for item in lines:
                    geometry = shape(item["geometry"])
                    self.assertTrue(geometry.is_valid and coverage.covers(geometry), item["id"])
                for item in stops:
                    self.assertEqual(item["id"], item["properties"]["stop_id"])
                    self.assertTrue(set(json.loads(item["properties"]["route_ids"])) <= route_ids)
                    self.assertTrue(coverage.covers(Point(item["geometry"]["coordinates"])), item["id"])


if __name__ == "__main__":
    unittest.main()
