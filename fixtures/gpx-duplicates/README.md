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
