import csv
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from opengeotoolkit.coverage import compare_files, planar_coverage
from opengeotoolkit.geographic import project_pair, read_parts


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures" / "gpx-duplicates"
STRAIGHT = FIXTURES / "routes" / "straight-1km.gpx"
SPLIT = ROOT / "examples" / "recording-gap.geojson"
WAYPOINT_GPX = ROOT / "examples" / "recording-with-waypoint.gpx"


class ContinuousCoverageTests(unittest.TestCase):
    def test_all_published_gpx_verdicts(self):
        with (FIXTURES / "cases.csv").open(newline="", encoding="utf-8") as handle:
            for case in csv.DictReader(handle):
                with self.subTest(case=case["case"]):
                    report = compare_files(FIXTURES / "routes" / case["first"], FIXTURES / "routes" / case["second"],
                                           radius_m=float(case["radius_m"]), min_fraction=float(case["min_fraction"]))
                    self.assertEqual(report["ok"], case["expected_similar"] == "true")

    def test_recording_gap_and_report_privacy(self):
        report = compare_files(STRAIGHT, SPLIT)
        self.assertFalse(report["ok"])
        self.assertAlmostEqual(report["first"]["fraction"], 0.65, places=5)
        self.assertEqual(report["second"]["fraction"], 1)
        gap, = report["first"]["gaps"]
        self.assertEqual(gap["part"], 1)
        self.assertAlmostEqual(gap["start_m"], 325, delta=0.002)
        self.assertAlmostEqual(gap["end_m"], 675, delta=0.002)
        self.assertEqual(set(report), {"schema", "radius_m", "min_fraction", "ok", "first", "second"})
        self.assertEqual(set(report["first"]), {"length_m", "covered_m", "fraction", "gaps"})
        self.assertEqual(set(gap), {"part", "start_m", "end_m"})

    def test_mixed_geojson_waypoints_do_not_change_parts_projection_or_gaps(self):
        linework = json.loads(SPLIT.read_bytes())
        waypoints = [{"type": "MultiPoint", "coordinates": [[50, 60], [-150, 0]]},
                     {"type": "Point", "coordinates": [10, -85]}]
        mixed = {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {}, "geometry": {
                "type": "GeometryCollection", "geometries": [waypoints[0], linework, waypoints[1]]}}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.geojson"
            path.write_text(json.dumps(mixed), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line geometries"):
                read_parts(path)
            self.assertEqual(read_parts(path, ignore_points=True), read_parts(WAYPOINT_GPX))
            self.assertEqual(compare_files(STRAIGHT, path, ignore_points=True), compare_files(STRAIGHT, SPLIT))
            command = [sys.executable, "-m", "opengeotoolkit", "coverage", str(path),
                       str(WAYPOINT_GPX), "--ignore-points", "--min-fraction", "1"]
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(json.loads(result.stdout)["ok"])

    def test_ignoring_points_requires_linework_and_preserves_other_validation(self):
        point = {"type": "Point", "coordinates": [0, 0]}
        polygon = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
        linework = json.loads(SPLIT.read_bytes())
        wrong_crs = dict(point, crs={"type": "name", "properties": {"name": "EPSG:3857"}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mixed.geojson"
            for geometries, message in (([point], "no linework"), ([linework, polygon], "line geometries"),
                                        ([linework, wrong_crs], "CRS84")):
                with self.subTest(message=message):
                    path.write_text(json.dumps({"type": "GeometryCollection", "geometries": geometries}),
                                    encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, message):
                        compare_files(path, WAYPOINT_GPX, ignore_points=True)

    def test_crossing_can_be_missed_between_sparse_vertices(self):
        a, b = [[(0, 0), (10, 0)]], [[(5, -3), (5, 3)]]
        for first in (a, [[(x, 0) for x in range(11)]]):
            report = planar_coverage(first, b, radius_m=1)
            self.assertAlmostEqual(report["first"]["covered_m"], 2)
            self.assertAlmostEqual(report["second"]["covered_m"], 2)
            self.assertEqual([g["end_m"] - g["start_m"] for g in report["first"]["gaps"]], [4, 4])

    def test_round_caps_crossing_and_tangency(self):
        a = [[(0, 0), (10, 0)]]
        b = [[(5, 3), (5, 4)]]
        report = planar_coverage(a, b, radius_m=5)
        self.assertAlmostEqual(report["first"]["covered_m"], 8)
        self.assertEqual(planar_coverage(a, b, radius_m=3)["first"]["covered_m"], 0)
        boundary = planar_coverage(a, [[(0, 2), (10, 2)]], radius_m=2, min_fraction=1)
        self.assertTrue(boundary["ok"])

    def test_overlap_retracing_reversal_and_part_number(self):
        a = [[(9, 8)], [(0, 0), (5, 0), (10, 0)]]
        b = [[(0, 0), (2, 0), (2, 0), (0, 0)], [(10, 0), (8, 0)]]
        result = planar_coverage(a, b, radius_m=1)
        self.assertEqual(result["first"]["gaps"], [{"part": 2, "start_m": 3, "end_m": 7}])
        self.assertEqual(result["second"]["covered_m"], 6)
        reverse = planar_coverage([list(reversed(part)) for part in b], a, radius_m=1)
        self.assertEqual(reverse["second"], result["first"])
        self.assertEqual(reverse["first"]["fraction"], 1)

    def test_gpx_breaks_are_preserved_including_across_dateline(self):
        xml = ('<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1" creator="test"><trk>'
               '<trkseg><trkpt lon="179.98" lat="70"/><trkpt lon="179.99" lat="70"/></trkseg>'
               '<trkseg><trkpt lon="-179.99" lat="70"/><trkpt lon="-179.98" lat="70"/></trkseg></trk></gpx>')
        ref = {"type": "MultiLineString", "coordinates": [[[179.98, 70], [179.99, 70]],
                                                           [[-179.99, 70], [-179.98, 70]]]}
        with tempfile.TemporaryDirectory() as tmp:
            gpx, geo = Path(tmp) / "a.gpx", Path(tmp) / "b.geojson"
            gpx.write_text(xml, encoding="utf-8")
            geo.write_text(json.dumps({"type": "FeatureCollection", "features": [
                {"type": "Feature", "properties": {"private": "ignored"}, "geometry": ref}]}), encoding="utf-8")
            self.assertEqual(read_parts(gpx), read_parts(geo))
            result = compare_files(gpx, geo, min_fraction=1)
            self.assertTrue(result["ok"])
            self.assertAlmostEqual(result["first"]["length_m"], 764, delta=2)

    def test_regional_extent_and_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, "regional|Regional"):
            project_pair([[(0, 45), (0.1, 45)]], [[(60, 45), (60.1, 45)]])
        valid = [[(0, 0), (1, 0)]]
        for invalid in ([[(1, 1), (1, 1)]], [[(True, 0), (1, 0)]], [[(math.nan, 0), (1, 0)]]):
            with self.assertRaises(ValueError):
                planar_coverage(invalid, valid)
        for settings in ({"radius_m": 0}, {"radius_m": math.inf}, {"min_fraction": math.nan}):
            with self.assertRaises(ValueError):
                planar_coverage(valid, valid, **settings)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.geojson"
            for obj in ({"type": "Point", "coordinates": [1, 0]},
                        {"type": "LineString", "coordinates": [[300, 5], [2, 3]]},
                        {"type": "LineString", "coordinates": [[0, 0], [1, 1]], "crs": {"type": "link"}}):
                path.write_text(json.dumps(obj), encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_parts(path)

    def test_cli_as_a_regression_gate(self):
        command = [sys.executable, "-m", "opengeotoolkit", "coverage", str(STRAIGHT), str(SPLIT)]
        for extra, expected in (([], 1), (["--min-fraction", "0.60"], 0), (["--radius-m", "-1"], 2)):
            completed = subprocess.run(command + extra, capture_output=True, text=True, cwd=ROOT)
            self.assertEqual(completed.returncode, expected, completed.stderr)
            if expected != 2:
                self.assertEqual(json.loads(completed.stdout)["ok"], expected == 0)


if __name__ == "__main__":
    unittest.main()
