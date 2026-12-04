# OpenGeoToolkit

OpenGeoToolkit compares the shapes of two planar routes and lets another person replay the result from the original files. It runs offline using the Python standard library. The dashboard includes synthetic examples.

On public Natural Earth data, shape alone ranked the same-name river first in 15 of 16 cases. The Wabash narrowly outranked the Allegheny for one query, even though their paired endpoints averaged 675 km apart. The study includes the simpler endpoint baseline, every score, and a replayable example. [Read the river benchmark](benchmarks/rivers/README.md)

Developing a GPX duplicate detector? Ten synthetic files cover re-exports, reversed loops, partial overlap, and routes that cross only once. Each pair comes with a distance threshold and an expected answer. A generator also produces 1,000 routes for testing a spatial prefilter. [Use the GPX test cases](fixtures/gpx-duplicates/README.md)

## Quick start

With Python 3.11 or later, run this command from the checkout. You can also install the wheel from the [GitHub release](https://github.com/topdstearns/OpenGeoToolkit/releases/tag/v0.2.0) and run the same command from any directory.

```sh
python -m opengeotoolkit dashboard
```

The dashboard opens on this computer and starts with two synthetic routes. In **Original**, they occupy different places. Switch to **Aligned** to see how closely their shapes agree after removing the starting offset and scaling each by its length. Try **Return journey** and switch reversal off to see the effect of travel direction. Drag in your own UTF-8 JSON files to run the same comparison. Press Ctrl+C in the terminal to stop the dashboard.

![The local dashboard showing two offset synthetic routes, their shape cost, and the file controls](docs/dashboard.png)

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

Supply an array such as `[[0,0],[3,0],[3,2]]` for each route. Coordinates must be finite planar `[x,y]` points in the same projected coordinate system and units. Project raw latitude/longitude before importing. The toolkit resamples by arc length, subtracts the starting point, divides by route length, and computes dynamic time warping using Euclidean cost divided by the combined sample count. Lower costs indicate closer shape alignment. Rotation affects the score. Reversal is optional, and forward wins a tie. Widely separated routes can have a cost near zero. The score cannot establish physical proximity, route identity, or statistical significance.

The manifest module hashes explicitly selected files, refuses unsafe paths and symbolic links, and reports changed or missing files. SHA-256 establishes content consistency, not source authenticity or licensing. Use trusted local directories; this is not a sandbox for hostile concurrent filesystem changes.

## Roadmap

- Extend the river benchmark to independently collected routes and segmented reaches.
- Add explicit CRS metadata and optional geographic coordinate support.
- Add GeoJSON import with explicit coordinate-system handling.
- Gather feedback from actual users before claiming adoption or compatibility.

## Contribution and license

If you use OpenGeoToolkit in a real workflow, [share a use case](https://github.com/topdstearns/OpenGeoToolkit/issues/new?template=use-case.yml). A public script or a small synthetic example can help reproduce what you observed. The [contribution guide](CONTRIBUTING.md) covers bug reports and changes. The code and synthetic examples use the MIT license. The benchmark includes public-domain river linework from Natural Earth. [MIT license](LICENSE) · [Natural Earth data terms](https://www.naturalearthdata.com/about/terms-of-use/)
