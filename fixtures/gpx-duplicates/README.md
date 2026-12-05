# GPX fixtures for duplicate detection

Use these files to test whether two routes follow the same ground. The ten GPX 1.1 files describe artificial WGS84 coordinates near the equator in the Pacific. Each contains one track with one segment, or one route. They include no recorded journeys or timestamps.

[cases.csv](cases.csv) contains eight assertions. Resolve each filename under [routes](routes). For each direction, measure the fraction of regularly sampled points within `radius_m` metres of the other polyline. Classify the pair as similar if **both** fractions reach `min_fraction`, then compare your answer with `expected_similar`. A value of `0.90` means 90 percent.

| Geometry pair | What to check |
| --- | --- |
| Sparse and resampled elbow | Three track points and seventeen route points trace the same two legs. A re-export can change the GPX element type and the vertex count. |
| Forward and reversed loop | Both files traverse the same closed loop in opposite directions. |
| 100 km and 200 km lines | The shorter route lies entirely on the longer one. Only about half of the longer route follows the shorter one. |
| Elbow and shifted elbow | Identically shaped routes cross once. Their bounding boxes overlap, but only about 3% of either line lies within 25 m of the other. |
| Parallel lines 35 m apart | At 25 m the pair fails. At 50 m it passes, so a bounding-box prefilter must allow for the radius. |
| 1 km line with a 200 m extension | At a 25 m radius, the longer route has about 85% coverage. Changing the minimum from 90% to 80% flips the verdict. |

## Reproduction

From the OpenGeoToolkit checkout, regenerate and compare the ten files byte for byte using the Python standard library.

```sh
python -m benchmarks.gpx.generate --check
```

The reference check uses PROJ to place each pair in a shared local metric projection. It samples by arc length, includes both endpoints, and measures point-to-polyline distances with GEOS. Sample intervals of 10, 25 and 50 m give the eight verdicts in the CSV. Exact percentages vary with sampling. The ten files also passed XML Schema validation against the [GPX 1.1 schema](https://www.topografix.com/GPX/1/1/gpx.xsd).

With Python 3.12 and the [reference dependencies](../../benchmarks/rivers/requirements.txt) installed, the following commands also generate and check a larger workload. Supply a new directory for the files.

```sh
python -m benchmarks.gpx.generate --load-dir gpx-workload
python -m benchmarks.gpx.reference --load-dir gpx-workload
```

The grid contains 990 separated routes. Ten cells have a second export in reverse. Across the 1,000 distinct files there are 499,500 unordered pairs. A 25 m bounding-box query admits exactly the ten expected pairs. To measure your detector's runtime, run it on that directory and compare the groups it returns with the ten `cell-NNN` / `cell-NNN-reverse` pairs.

The corpus is available under the project's [MIT license](../../LICENSE). The four default cases follow the examples requested in [gpx-manager issue 17](https://github.com/ikrysteq/gpx-manager/issues/17).

## Checking real converters

The [synthetic GPX recording](../../examples/recording-with-waypoint.gpx) contains a track in two parts and one distant waypoint. The converter check reads the track and waypoint layers with GDAL through Fiona and separately converts the original file with toGeoJSON. Each result must preserve both line parts, match the original in both directions, and keep the uncovered stretch of the continuous reference track at metres 325 to 675.

With Node.js and a Python 3.12 virtual environment, run the commands below from the repository root. Give npm a dedicated directory for its two test dependencies. The Python package itself uses only the standard library.

```sh
python -m pip install --only-binary=:all: Fiona==1.10.1
npm install --prefix ./build/route-exporters --ignore-scripts --no-audit --no-fund @tmcw/togeojson@7.1.4 @xmldom/xmldom@0.9.12
python -m benchmarks.gpx.check_exports ./build/route-exporters
```

## Checking a reported track simplification failure

A gpxpy user reported that simplifying a 4.34 km out-and-back track with a 10 m tolerance leaves a 111 m line. We ran the released gpxpy 1.6.2 simplifier on the three public example points, wrote the result as GPX, and measured both files with OpenGeoToolkit. The short output is entirely on the original track. Checking the opposite direction reveals the lost excursion. [Original issue and reproduction](https://github.com/tkrajina/gpxpy/issues/327)

| Input and operation | Original length | Output length | Original within 10 m of output | Output within 10 m of original |
| --- | ---: | ---: | ---: | ---: |
| Reported turnaround, simplified at 10 m | 4,341.46 m | 111.32 m | 3.02% | 100% |
| Straight track, simplified at 10 m | 2,226.39 m | 2,226.39 m | 100% | 100% |
| Three passes over a line, manually reduced to one | 6,679.17 m | 2,226.39 m | 100% | 100% |

The third row shows a limit of ground coverage. When the same ground is traversed fewer times, both fractions can still reach 100%. The two length fields expose the difference.

```sh
python -m pip install --only-binary=:all: gpxpy==1.6.2
python -m benchmarks.gpx.check_simplification --check
```

Omit `--check` to run the comparison with another installed gpxpy version.

### A four-point check for competing excursions

On a 500 m synthetic track, one point is 12.3 m to the side of the baseline and another overshoots its end by 7.8 m. At a 10 m tolerance, the side excursion should survive. We rotated this track eight ways at seven latitudes from 75° south to 75° north and three longitudes, including both sides of the dateline. GEOS simplifies the original metre coordinates. PROJ transforms the same vertices to WGS84 for gpxpy. The check compares retained vertices and measures the Hausdorff distance in the original metre coordinates.

| gpxpy version tested | Reported turnaround retained by the published gpxsimplify command | Cases with different vertices from GEOS, out of 168 | Largest distance on those synthetic tracks |
| --- | --- | ---: | ---: |
| PyPI 1.6.2 | No | 0 | 7.8 m |
| [Upstream proposal at 211440a](https://github.com/tkrajina/gpxpy/pull/328/commits/211440a53097712ee6ccfaa4d4f052baaaf60421) | Yes | 32 | 12.3 m |
| [Tested correction at f0e2a8d](https://github.com/topdstearns/gpxpy/commit/f0e2a8d569d5938ce9b377f8d7dd9529a35a7ac6) | Yes | 0 | 7.8 m |

Run the check from this repository with gpxpy, pyproj and Shapely installed. To evaluate a specific gpxpy revision, put its checkout on `PYTHONPATH`. The command prints all mismatching cases. Add `--check` to require matching vertices and a maximum distance of 10 m.

```sh
python -m benchmarks.gpx.check_simplification_frames
```

The turnaround column uses the released `gpxsimplify -d 10` command on the three public example points. The 168 cases exercise one short track shape under different orientations and map positions. [Published command](https://pypi.org/project/gpx-cmd-tools/0.0.1/) · [Four-point upstream review](https://github.com/tkrajina/gpxpy/pull/328#issuecomment-7426938460)

### What Gpxity saves to disk

Gpxity is a separately published GPX editor. Its `gpxdo fix --simplify 10` command invokes gpxpy with a 10 m tolerance and rewrites the local GPX file when the point count changes. We ran the unmodified Gpxity 1.7.2 command on disposable synthetic tracks, reopened each file by its original path, and measured it with OpenGeoToolkit. The editor's release dates from January 2020. [Published wheel](https://pypi.org/project/Gpxity/1.7.2/) · [Editor save operation](https://github.com/wrohdewald/Gpxity/blob/0387d1bd19d4b1db7a09eaf17e0d6dde716f669a/bin/gpxdo#L1045) · [Call to gpxpy](https://github.com/wrohdewald/Gpxity/blob/0387d1bd19d4b1db7a09eaf17e0d6dde716f669a/gpxity/gpx.py#L1079)

| Installed gpxpy | Saved length of the 4,341.46 m turnaround | Vertices saved on the four-point bend | Original bend track covered at 10 m |
| --- | ---: | --- | ---: |
| PyPI 1.6.2 | 111.32 m | 1, 2, 4 | 100% |
| Upstream proposal `211440a` | 4,341.46 m | 1, 4 | 81.92% |
| Tested correction `f0e2a8d` | 4,341.46 m | 1, 2, 4 | 100% |

On the turnaround, only 3.02% of the original path lay within 10 m of the file saved with gpxpy 1.6.2. The proposed and corrected revisions both kept all three vertices, so the editor left that file byte-for-byte intact. On the straight control, all three revisions removed the middle vertex and kept 100% coverage in both directions.

To repeat the released case in a virtual environment, run these commands from the OpenGeoToolkit checkout. The benchmark creates fresh inputs for every comparison.

```sh
python -m pip install "Gpxity==1.7.2" "gpxpy==1.6.2" "windows-curses; sys_platform == 'win32'"
python -m benchmarks.gpx.check_gpxdo --expect release
```

The reference CI installs each candidate from a hash-pinned source archive. The benchmark also checks the loaded simplifier's source digest before comparing results. [Benchmark](../../benchmarks/gpx/check_gpxdo.py) · [Pinned commands](../../.github/workflows/tests.yml)
