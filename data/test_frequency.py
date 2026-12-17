"""Tests for reproducible service-day frequency accounting."""

from datetime import date
from io import BytesIO
import json
from pathlib import Path
import unittest
from zipfile import ZipFile

from extract_bus import enabled_services
from extract_frequency import PERIODS, Service, frequency_rows, profile, time_seconds


def call(sequence, stop, time, pickup=True, dropoff=True):
    return sequence, stop, time_seconds(time), pickup, dropoff, False, False


class FrequencyTests(unittest.TestCase):
    def test_wednesday_calendar_exceptions_override_regular_service(self):
        blob = BytesIO()
        with ZipFile(blob, "w") as bundle:
            bundle.writestr("calendar.txt", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                            "regular,1,1,1,1,1,0,0,20261201,20261231\n"
                            "still_on,1,1,1,1,1,0,0,20261201,20261231\n")
            bundle.writestr("calendar_dates.txt", "service_id,date,exception_type\nregular,20261216,2\nspecial,20261216,1\n")
        with ZipFile(blob) as bundle:
            self.assertEqual(enabled_services(bundle, date(2026, 12, 16), date(2026, 12, 16)), {"special", "still_on"})

    def test_counts_one_trip_and_uses_the_final_boarding_for_span(self):
        service = Service()
        service.add_trip({"A", "B", "D"}, [
            call(1, "C", "24:20:00"), call(2, "A", "24:33:00"),
            call(3, "B", "25:30:00"), call(4, "D", "25:40:00"),
        ], "0", ())
        self.assertEqual(service.departures, 1)
        self.assertEqual(service.first, time_seconds("24:33:00"))
        self.assertEqual(service.last, time_seconds("25:30:00"))
        self.assertEqual(service.gaps(), {period: [] for period in PERIODS})
        terminal_only = Service()
        terminal_only.add_trip({"D"}, [call(1, "Outside", "08:00:00"), call(2, "D", "08:15:00")], "", ())
        self.assertEqual(terminal_only.departures, 0)
        self.assertIsNone(terminal_only.first)

    def test_gaps_use_one_anchor_per_direction_and_stay_within_each_window(self):
        service = Service()
        for direction, times in [("0", ["07:00:00", "07:10:00", "09:55:00", "10:00:00", "10:15:00", "16:00:00"]),
                                 ("1", ["07:02:00", "07:22:00"])]:
            for time in times:
                service.add_trip({"A"}, [call(1, "A", time), call(2, "B", "20:00:00")], direction, ())
        self.assertEqual(service.gaps()["peak"], [600, 9900, 1200])
        self.assertEqual(service.gaps()["off_peak"], [900])

    def test_exact_frequencies_expand_and_headway_only_service_has_no_invented_count(self):
        schedules = [(25200, 27000, 600, True), (36000, 37800, 900, False)]
        service = Service()
        service.add_trip({"A"}, [call(1, "Outside", "00:00:00"), call(2, "A", "00:05:00"),
                                  call(3, "B", "00:09:00")], "", schedules)
        self.assertEqual(service.departures, 3)
        self.assertEqual(service.gaps(), {"peak": [600, 600], "off_peak": [900, 900]})
        self.assertEqual(service.first, 25500)
        self.assertEqual(service.last, 38100)
        self.assertEqual(service.audit["headway_only_windows"], 1)
        records = {key: {} for key in ("subway", "commuter-rail", "bus", "tram", "ferry")}
        headway_only = Service()
        headway_only.add_trip({"A"}, [call(1, "A", "00:00:00"), call(2, "B", "00:09:00")], "", schedules[1:])
        records["subway"]["sample"] = ({"id": "sample", "name": "Sample"}, headway_only)
        mode, routes = profile("new-york", records, 100000)
        self.assertIsNone(mode["subway"]["departures"])
        self.assertEqual(mode["subway"]["off_peak_headway"], 15)
        self.assertIsNone(routes["subway"][0]["departures"])
        broken = Service()
        broken.audit["missing_stop_times"] = 1
        records["subway"]["sample"] = ({"id": "sample", "name": "Sample"}, broken)
        mode, _ = profile("new-york", records, 100000)
        self.assertIsNone(mode["subway"]["departures"])

    def test_rejects_overlapping_frequency_windows(self):
        blob = BytesIO()
        with ZipFile(blob, "w") as bundle:
            bundle.writestr("frequencies.txt", "trip_id,start_time,end_time,headway_secs,exact_times\n"
                            "A,08:00:00,10:00:00,600,1\nA,09:00:00,11:00:00,600,0\n")
        with ZipFile(blob) as bundle:
            with self.assertRaisesRegex(ValueError, "Overlapping"):
                frequency_rows(bundle, {"A"})

    def test_published_frequencies_reconcile_with_route_counts(self):
        public = Path(__file__).resolve().parents[1] / "public" / "data"
        for city in ("new-york", "paris", "chennai"):
            with self.subTest(city=city):
                summary = json.loads((public / city / "frequency.json").read_text())
                routed = json.loads((public / city / "frequency-routes.json").read_text())
                self.assertEqual(summary["city_id"], routed["city_id"])
                self.assertEqual(summary["service_date"], "2026-12-16")
                for mode, metric in summary["modes"].items():
                    routes = routed["modes"][mode]
                    self.assertEqual(len(routes), metric["routes"])
                    if metric["departures"] is not None:
                        self.assertEqual(sum(route["departures"] or 0 for route in routes), metric["departures"])
                        self.assertAlmostEqual(metric["departures"] * 100000 / summary["population"], metric["per_100k"], places=3)
                    if routes:
                        self.assertEqual(min(route["first_seconds"] for route in routes), metric["first_seconds"])
                        self.assertEqual(max(route["last_seconds"] for route in routes), metric["last_seconds"])
                        self.assertGreaterEqual(metric["span_hours"], 0)
                    else:
                        self.assertIsNone(metric["span_hours"])
