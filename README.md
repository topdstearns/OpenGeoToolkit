# OpenGeoToolkit

OpenGeoToolkit measures how much of two GPX or GeoJSON routes follows the same ground. It reports the distances along each route where they diverge. It also compares planar shapes and lets another person replay that comparison from the original files. All processing runs locally. Regional comparisons use the Python standard library. Long-route comparisons use optional GeographicLib.

**[Try the route reader in your browser](https://topdstearns.github.io/OpenGeoToolkit/)** with two GPX or GeoJSON files. Both stay on your device. The examples run gpxpy's simplifier on a reported out-and-back failure and let you compare two proposed fixes on the same four vertices. [Reproduce the turnaround](https://topdstearns.github.io/OpenGeoToolkit/#turnaround) · [Test the missed bend](https://topdstearns.github.io/OpenGeoToolkit/#bend)

On public Natural Earth data, shape alone ranked the same-name river first in 15 of 16 cases. The Wabash narrowly outranked the Allegheny for one query, even though their paired endpoints averaged 675 km apart. The study includes the simpler endpoint baseline, every score, and a replayable example. [Read the river benchmark](benchmarks/rivers/README.md)

Developing a GPX duplicate detector? Ten synthetic files cover re-exports, reversed loops, partial overlap, and routes that cross only once. Each pair comes with a distance threshold and an expected answer. A generator also produces 1,000 routes for testing a spatial prefilter. [Use the GPX test cases](fixtures/gpx-duplicates/README.md)

## Quick start

With Python 3.11 or later, run this command from the checkout. You can also install the wheel from the [latest GitHub release](https://github.com/topdstearns/OpenGeoToolkit/releases/latest) and run the same command from any directory.

```sh
python -m opengeotoolkit dashboard
```

The dashboard opens on this computer and starts with two synthetic routes. In **Original**, they occupy different places. Switch to **Aligned** to see how closely their shapes agree after removing the starting offset and scaling each by its length. Try **Return journey** and switch reversal off to see the effect of travel direction. Drag in your own UTF-8 JSON files to run the same comparison. Press Ctrl+C in the terminal to stop the dashboard.

![The local dashboard showing two offset synthetic routes, their shape cost, and the file controls](docs/dashboard.png)

### Find a gap between two recordings

From the checkout, compare a continuous 1 km GPX track with a GeoJSON export of the same journey that stops recording for 400 m.

```sh
python -m opengeotoolkit coverage fixtures/gpx-duplicates/routes/straight-1km.gpx examples/recording-gap.geojson
```

The entire split recording falls within 25 m of the continuous track. In the reverse direction only 65% is covered. The report places the uncovered stretch between metres 325 and 675 of part 1. Joining the two pieces of the split recording would hide the gap.

Use `--radius-m` to set the distance and `--min-fraction` to set the minimum coverage required in **each** direction. Defaults are 25 m and 0.90. The command prints JSON and returns exit code `0` when both directions pass, `1` when either misses the threshold, or `2` for invalid input. Reports contain lengths, fractions and offsets within numbered parts. They omit coordinates, timestamps, file paths and track names.

Python applications can call `opengeotoolkit.coverage.compare_files(a, b)`. For data already projected into a shared metre coordinate system, `planar_coverage(parts_a, parts_b)` accepts a sequence of polylines for each input. Both functions return the same report.

### Compare long routes on WGS84

The optional geodesic mode follows ellipsoidal paths between vertices anywhere on Earth. It gives lower and upper coverage fractions, so a comparison close to the threshold can report uncertainty. This example measures a 2,004 km synthetic track and an export with a gap at the dateline.

```sh
python -m pip install ".[geodesic]"
python -m opengeotoolkit coverage examples/dateline-track.gpx examples/dateline-gap.geojson --geodesic --min-fraction 0.99
```

At a 25 m radius the export covers about 97.78% of the original. See the decision rules, error budget and a comparison of two published maps of the Danube. [WGS84 coverage](docs/geodesic-coverage.md)

### Compare a track with an export that includes waypoints

A GPX waypoint can mark a distant landmark. Converters can include it as a GeoJSON `Point` alongside the recorded track. Add `--ignore-points` to measure the lines in that export. The option also skips `MultiPoint` geometries. A file containing only waypoints has no travelled distance to compare.

```sh
python -m opengeotoolkit coverage original.gpx exported.geojson --ignore-points
```

The equivalent Python call is `compare_files(a, b, ignore_points=True)`. Using GDAL and toGeoJSON, each export of the synthetic two-part track matched its source in both directions. Compared with the continuous track, both exports preserved the gap from metre 325 to 675. [Reproduce the converter checks](fixtures/gpx-duplicates/README.md#checking-real-converters)

### Replay a result

In the **Offset and scaled** example, choose **Save input A**, **Save input B**, and **Save comparison receipt**. In the directory with those three downloads, run this command using an installed copy of OpenGeoToolkit. When running from a checkout, pass the paths to the downloaded files instead.

```sh
python -m opengeotoolkit replay comparison-receipt.json baseline.json offset.json
```

The receipt records the two SHA-256 hashes, toolkit version, sample count, reversal setting, and scores. Replay checks the exact file bytes before recomputing the comparison. Even a change in whitespace or line endings changes the hash. Scores use a relative tolerance of `1e-12` and an absolute tolerance of `1e-15` to allow for floating-point differences. Exit codes are `0` for a match, `1` for a mismatch, and `2` for invalid input. A receipt contains no filenames or coordinates. Anyone who already has candidate input files can compare their hashes. It carries no digital signature.

### Command line

From the checkout, run the tests, compare the supplied files, or hash them. Add `--receipt` to `compare` to print the same receipt format used by the dashboard.

```sh
python -m unittest discover -s tests -v
python -m opengeotoolkit compare examples/route_a.json examples/route_b.json --allow-reverse
python -m opengeotoolkit manifest . examples/route_a.json examples/route_b.json
```

Save the manifest JSON to a UTF-8 file. In Windows PowerShell, pipe the `manifest` command to `Set-Content -Encoding utf8 manifest.json`. Then verify the files.

```sh
python -m opengeotoolkit verify . manifest.json
```

## Methods and limits

`coverage` reads GPX 1.0/1.1 tracks and routes, and GeoJSON LineString or MultiLineString geometries, including collections of line features. Each track segment, route or GeoJSON line keeps its own part number. Elevation is ignored. Geographic inputs use WGS84 longitude and latitude. In the default regional mode, vertices must lie within two angular degrees of the common local origin. The projection converts ellipsoid-surface positions to local east/north coordinates and joins consecutive projected vertices with straight segments. Distances along sparse or long routes depend on that model. [GPX format](https://www.topografix.com/GPX/1/1/) · [GeoJSON](https://www.rfc-editor.org/rfc/rfc7946) · [Topocentric conversion](https://proj.org/en/stable/operations/conversions/topocentric.html)

Regional coverage is measured continuously along the projected lines. A sweep finds nearby segment pairs. For each pair, the algorithm clips one segment against the other's rectangle and circular end caps, then combines overlapping intervals. This weights distance travelled, preserves repeated traversals, and gives gap boundaries between recorded vertices. Tests compare the clipping and gap positions with GEOS and the geographic projection with PROJ. [Independent verification](benchmarks/gpx/check_coverage.py)

In a reported gpxpy simplification failure, a 4.34 km track shrank to 111 m. Only 3.02% of the original track lay within 10 m of the simplified output, although the simplified output had 100% coverage in the opposite direction. A separate control shows why the length fields also matter when a route retraces the same ground. [Reproduction and controls](fixtures/gpx-duplicates/README.md#checking-a-reported-track-simplification-failure)

For `compare` and the dashboard, supply an array such as `[[0,0],[3,0],[3,2]]` for each route. Coordinates must be finite planar `[x,y]` points in the same projected coordinate system and units. Project raw latitude/longitude before importing. The toolkit resamples by arc length, subtracts the starting point, divides by route length, and computes dynamic time warping using Euclidean cost divided by the combined sample count. Lower costs indicate closer shape alignment. Rotation affects the score. Reversal is optional, and forward wins a tie. Widely separated routes can have a cost near zero. The score cannot establish physical proximity, route identity, or statistical significance.

The manifest module hashes explicitly selected files, refuses unsafe paths and symbolic links, and reports changed or missing files. SHA-256 establishes content consistency, not source authenticity or licensing. Use trusted local directories; this is not a sandbox for hostile concurrent filesystem changes.

## Roadmap

- Extend the river benchmark to independently collected routes and segmented reaches.
- Gather feedback from actual users before claiming adoption or compatibility.

## Contribution and license

If you use OpenGeoToolkit in a real workflow, [share a use case](https://github.com/topdstearns/OpenGeoToolkit/issues/new?template=use-case.yml). A public script or a small synthetic example can help reproduce what you observed. The [contribution guide](CONTRIBUTING.md) covers bug reports and changes. The code and synthetic examples use the MIT license. The benchmark includes public-domain river linework from Natural Earth. [MIT license](LICENSE) · [Natural Earth data terms](https://www.naturalearthdata.com/about/terms-of-use/)
