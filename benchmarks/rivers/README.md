# Can a river be identified by its shape alone?

OpenGeoToolkit ranked the same-name river first for **15 of 16** coarse map lines. A baseline that compared only the endpoints ranked it first for **all 16**. The one shape error was the Allegheny. Its coarse line looked slightly more like the detailed Wabash after their starting points were aligned and each line was scaled by its own length. Their paired endpoints averaged **675 km apart**.

![Mapped river lines at left show the Allegheny and Wabash far apart. At right, normalization makes all three lines trace a similar bend.](allegheny-wabash.png)

Each query is a 1:50 million line from Natural Earth. Every 1:10 million line in the set competes as a candidate. Scoring uses coordinates alone. Exact English river names provide the reference labels for evaluation. We published the selection rule, projection, sample count, tie handling, and reporting criteria before scoring. [Fixed protocol](https://github.com/topdstearns/OpenGeoToolkit/blob/569c7958dda7f264851fd6e12d6e6f0e1d908af8/benchmarks/rivers/protocol.md) · [Natural Earth data and terms](https://www.naturalearthdata.com/about/terms-of-use/)

| Ranking method | Same-name first | Same-name in top three | First-place ties |
| --- | ---: | ---: | ---: |
| Normalized shape, 32 samples, reversal allowed | 15/16 | 16/16 | 0 |
| Mean endpoint separation, better of two directions | 16/16 | 16/16 | 0 |

## What happened to the Allegheny?

| Detailed candidate | Shape cost, lower is closer | Shape rank | Mean paired endpoint separation |
| --- | ---: | ---: | ---: |
| Wabash | 0.01837049 | 1 | 675.03 km |
| Allegheny | 0.01851166 | 2 | 2.58 m |

Translation and length normalization intentionally remove information about where a river is and how far it runs. In this example, a difference of roughly 0.00014 in shape cost separates two distinct rivers. For identification work, keep a location check alongside the shape score. The [full CSV](results.csv) gives both directions, both rankings and all 256 pairs.

![Ranks for all 256 pairs. Outlined cells follow the same-name diagonal. The Allegheny is the only second-place diagonal cell.](shape-ranks.png)

## Reproduce a comparison

From the root of the study checkout or its source archive, run the following with Python 3.11 or later. The saved projected lines and these commands work offline using the standard library. The export command takes a coarse name, a fine name and a new directory for the two inputs and their receipt.

```sh
python -m benchmarks.rivers.run --check
python -m benchmarks.rivers.run --export Allegheny Wabash river-example
python -m opengeotoolkit replay river-example/comparison-receipt.json river-example/coarse.json river-example/fine.json
```

To inspect that pair visually, run `python -m opengeotoolkit dashboard`, load `coarse.json` and `fine.json`, use 32 samples, and enable **Try Route B in reverse**. For an already-exported comparison of both candidates, download the [replay kit](https://github.com/topdstearns/OpenGeoToolkit/releases/download/river-benchmark-v1/allegheny-replay.zip).

## Check the reference calculation

The optional verification environment uses Python 3.12. The preparation command fetches two files from a pinned Natural Earth revision, verifies their SHA-256 digests, selects the rivers, projects their coordinates, rounds to metres, and verifies the resulting [32-line corpus](river-lines.jsonl) byte for byte. For an offline rebuild, pass `--source-dir` with a directory containing both original GeoJSON files. [Pinned source layers](https://github.com/nvkelso/natural-earth-vector/tree/f1890d9f152c896d250a77557a5751a93d494776/geojson) · [Projection parameters](prepare.py)

```sh
python -m pip install -r benchmarks/rivers/requirements.txt
python -m benchmarks.rivers.prepare --check
python -m benchmarks.rivers.reference
python -m benchmarks.rivers.figures
```

The reference implementation uses Shapely/GEOS to place samples along each line and SciPy to find the shortest path across a grid of pairwise Euclidean distances. It also recalculates endpoint distances and rankings. All 512 directional shape costs agreed with the published 12-decimal values within `5.1e-13` in the release check. Readers can run this calculation without importing the toolkit’s scoring code. [Reference implementation](reference.py) · [Shapely interpolation](https://shapely.readthedocs.io/en/stable/reference/shapely.line_interpolate_point.html) · [SciPy shortest paths](https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.csgraph.dijkstra.html)

## What the sample covers

Both layers come from the same map publisher. The benchmark includes only unique, exactly matching English names with one continuous line at both scales in the specified region. Twelve same-name pairs had mean endpoint separation below 1 km, which helps explain the endpoint baseline’s performance. Segmented rivers, spelling variations, independent GPS traces and other regions would pose different tests. These results describe this corpus.

The exact-name rule exposed a concrete exclusion. In the checked GeoJSON, the coarse layer calls the river *Pend Oreille* and the detailed layer calls it *Pend Orielle*. An earlier Natural Earth issue identified the spelling. Our follow-up documents the remaining disagreement between the detailed source DBF and its GeoJSON export. This river was excluded from all 16 queries. [Natural Earth issue and evidence](https://github.com/nvkelso/natural-earth-vector/issues/155#issuecomment-7424221237) · [USGS station on the river](https://waterdata.usgs.gov/monitoring-location/USGS-12396500)

Made with Natural Earth public-domain map data. The study code is available under the repository’s MIT license.
