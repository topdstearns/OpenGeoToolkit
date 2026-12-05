import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from opengeotoolkit.coverage import compare_files
from opengeotoolkit.geodesic import geodesic_coverage


@unittest.skipUnless(importlib.util.find_spec("geographiclib"), "optional GeographicLib tests")
class GeodesicCoverageTests(unittest.TestCase):
    def test_equatorial_dateline_gap_brackets_ellipsoidal_offsets(self):
        full = [[(171, 0), (-171, 0)]]
        partial = [[(171, 0), (179.8, 0)], [(-179.8, 0), (-171, 0)]]
        result = geodesic_coverage([[], *full], partial, radius_m=25, min_fraction=0.99)
        self.assertEqual((result["decision"], result["ok"]), ("fail", False))
        metres = math.radians(1) * 6378137
        first = result["first"]
        self.assertAlmostEqual(first["length_m"], 18 * metres, delta=0.00001)
        low_gap, = first["lower"]["gaps"]
        high_gap, = first["upper"]["gaps"]
        self.assertEqual((low_gap["part"], high_gap["part"]), (2, 2))
        for lower, truth, upper in (
            (low_gap["start_m"], 8.8 * metres + 25, high_gap["start_m"]),
            (high_gap["end_m"], 9.2 * metres - 25, low_gap["end_m"]),
            (first["lower"]["fraction"], 1 - (0.4 * metres - 50) / (18 * metres), first["upper"]["fraction"]),
        ):
            self.assertLessEqual(lower, truth)
            self.assertLessEqual(truth, upper)
        self.assertLess(high_gap["start_m"] - low_gap["start_m"], 0.3)
        self.assertEqual(result["second"]["lower"]["fraction"], 1)
        swapped = geodesic_coverage(partial, [[], *full], radius_m=25, min_fraction=0.99)
        self.assertEqual((swapped["first"], swapped["second"]), (result["second"], first))

    def test_pole_duplicate_points_reversal_and_different_sampling(self):
        a = [[(0, 82), (180, 82)]]
        b = [[(180, 82), (180, 82), (180, 89), (-43, 90), (0, 86), (0, 82)]]
        result = geodesic_coverage(a, b, radius_m=1, min_fraction=1)
        self.assertTrue(result["ok"])
        self.assertAlmostEqual(result["first"]["length_m"], result["second"]["length_m"], delta=0.00001)
        self.assertEqual(result["first"]["lower"]["gaps"], [])

    def test_pass_fail_and_indeterminate_through_cli(self):
        from geographiclib.geodesic import Geodesic

        def feature(lat):
            return {"type": "Feature", "properties": {"name": "PRIVATE_TRACK_SENTINEL"},
                    "geometry": {"type": "LineString", "coordinates": [[-.002, lat], [.002, lat]]}}

        with tempfile.TemporaryDirectory() as directory:
            a, b = [Path(directory) / name for name in ("original.geojson", "export.geojson")]
            a.write_text(json.dumps(feature(0)), encoding="utf-8")
            for separation, radius_error, decision, code in ((24.5, .05, "pass", 0), (25.5, .05, "fail", 1),
                                                             (24.998, .05, "indeterminate", 3),
                                                             (24.998, .0001, "pass", 0),
                                                             (25.002, .0001, "fail", 1)):
                with self.subTest(separation=separation, chord_error=radius_error):
                    lat = Geodesic.WGS84.Direct(0, 0, 0, separation)["lat2"]
                    b.write_text(json.dumps(feature(lat)), encoding="utf-8")
                    cmd = [sys.executable, "-m", "opengeotoolkit", "coverage", str(a), str(b),
                           "--geodesic", "--chord-error-m", str(radius_error)]
                    run = subprocess.run(cmd, capture_output=True, text=True)
                    self.assertEqual(run.returncode, code, run.stderr)
                    report = json.loads(run.stdout)
                    self.assertEqual(report["decision"], decision)
                    self.assertEqual(report["ok"], {"pass": True, "fail": False, "indeterminate": None}[decision])
                    for private in ("PRIVATE_TRACK_SENTINEL", "original.geojson", "coordinates", str(directory)):
                        self.assertNotIn(private, run.stdout)

    def test_whole_earth_and_invalid_settings(self):
        a, b = [[(0, 0), (.01, 0)]], [[(180, 0), (179.99, 0)]]
        for radius, expected in ((25, False), (math.pi * 6378137, True)):
            self.assertIs(geodesic_coverage(a, b, radius_m=radius, min_fraction=1)["ok"], expected)
        for options in ({"chord_error_m": 0}, {"chord_error_m": math.nan}, {"radius_m": -1}):
            with self.assertRaises(ValueError):
                geodesic_coverage(a, b, **options)
        with self.assertRaisesRegex(ValueError, "250,000"):
            geodesic_coverage([[(0, 0), (179, 0)]], b, chord_error_m=1e-12)
        with self.assertRaisesRegex(ValueError, "nonzero"):
            geodesic_coverage([[(180, 90), (-23, 90)]], b)


class GeographicOptionTests(unittest.TestCase):
    def test_geodesic_options_do_not_change_regional_defaults(self):
        with self.assertRaisesRegex(ValueError, "only to geodesic"):
            compare_files("unused", "unused", chord_error_m=.01)

    def test_explanation_when_the_optional_package_is_absent(self):
        root = Path(__file__).resolve().parents[1]
        route = root / "examples" / "recording-gap.geojson"
        cmd = [sys.executable, "-S", "-m", "opengeotoolkit", "coverage", str(route), str(route), "--geodesic"]
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)
        run = subprocess.run(cmd, capture_output=True, text=True, cwd=root, env=env)
        self.assertEqual(run.returncode, 2)
        self.assertIn("optional geographiclib", run.stderr)


if __name__ == "__main__":
    unittest.main()
