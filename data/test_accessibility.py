"""Test disjoint proximity accounting and published GHSL results."""

import json
from pathlib import Path
import unittest

import numpy as np
from shapely.geometry import box
from rasterio.features import rasterize
from rasterio.transform import from_origin

from extract_accessibility import DISTANCES, MODES, population_and_land_by_mask

PUBLIC = Path(__file__).resolve().parents[1] / "public" / "data"


class AccessibilityTests(unittest.TestCase):
    def test_fractional_weights_clip_pixels_and_count_overlap_once(self):
        masks = np.array([[1, 3, 0, 2], [255, 255, 2, 2]], dtype="uint8")
        population = np.array([[80, 40]], dtype="float64")
        land = np.array([[0.01, 0.005]], dtype="float64")
        residents, area = population_and_land_by_mask(masks, population, land, 2)
        self.assertAlmostEqual(residents.sum(), 80)
        self.assertEqual(residents[:4].tolist(), [10, 20, 30, 20])
        self.assertAlmostEqual(residents[1] + residents[2] + residents[3], 70)
        self.assertAlmostEqual(area.sum(), 0.01)
        self.assertAlmostEqual(area[1] + area[2] + area[3], 0.00875)

    def test_sampling_leaves_boundary_holes_out(self):
        boundary = box(0, 0, 100, 100).difference(box(20, 20, 80, 80))
        sample = rasterize([boundary], out_shape=(5, 5), transform=from_origin(0, 100, 20, 20))
        people, land = population_and_land_by_mask(np.where(sample, 1, 255), np.array([[100]]), np.array([[0.01]]), 5)
        self.assertEqual(people[1], 64)
        self.assertAlmostEqual(land[1], 0.0064)

    def test_published_metadata_and_monotonic_distance(self):
        for city in ("new-york", "paris", "chennai"):
            with self.subTest(city=city):
                path = PUBLIC / city / "accessibility"
                summary = json.loads((path / "analysis.json").read_text())
                boundary = json.loads((path.parent / "boundary.geojson").read_text())
                self.assertEqual(summary["boundary_id"], boundary["id"])
                self.assertEqual(summary["mode_order"], list(MODES))
                self.assertEqual(summary["raster"]["population"]["year"], 2025)
                self.assertEqual(summary["raster"]["population"]["resolution_m"], 100)
                self.assertTrue((path / "population.png").exists())
                self.assertGreater(summary["totals"]["population"], 0)
                for index, mode in enumerate((*MODES, "combined")):
                    for key, total in (("population", "population"), ("land_km2", "land_km2")):
                        values = []
                        for distance in DISTANCES:
                            blocks = summary["coverage_masks"][str(distance)][key]
                            self.assertAlmostEqual(sum(blocks), summary["totals"][total], delta=0.0001)
                            matched = sum(v for mask, v in enumerate(blocks) if mask and
                                          (mode == "combined" or mask & (1 << index)))
                            self.assertLessEqual(matched, summary["totals"][total] + .0001)
                            values.append(matched)
                            self.assertTrue((path / f"catchment-{distance}.png").exists())
                        self.assertEqual(values, sorted(values))
                        if mode != "combined" and summary["modes"][mode]["status"] == "no-service":
                            self.assertEqual(values, [0, 0, 0])
