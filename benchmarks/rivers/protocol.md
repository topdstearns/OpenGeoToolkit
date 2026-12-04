# Matching rivers across map scales

Can the shape of a river on a 1:50 million map identify its corresponding line on a 1:10 million map? The comparison below uses two Natural Earth layers from the same release. They share a cartographic lineage. The evaluation measures agreement with their English labels within one fixed candidate set.

## Inputs and selection

Use the `ne_50m_rivers_lake_centerlines.geojson` and `ne_10m_rivers_lake_centerlines.geojson` files from Natural Earth vector v5.1.2, commit `f1890d9f152c896d250a77557a5751a93d494776`. Natural Earth places the map data in the public domain. [Pinned source](https://github.com/nvkelso/natural-earth-vector/tree/f1890d9f152c896d250a77557a5751a93d494776/geojson) · [Data terms](https://www.naturalearthdata.com/about/terms-of-use/)

1. At each scale, take features whose `featurecla` is exactly `River`, whose stripped `name_en` is nonempty, and whose vertices all lie between 125°W and 66°W and between 24°N and 50°N, inclusive. The box includes parts of Canada and the United States.
2. Group by that exact English name before examining multipart status. At each scale, require exactly one feature of that name and exactly one line part with at least two distinct points. Intersect the two name sets. Keep all qualifying rivers. The metadata yields 16 names before scoring.
3. Project longitude and latitude on WGS84 into one Lambert conformal conic frame with standard parallels 33°N and 45°N, origin 37.5°N, and central meridian 96°W. Use metres, zero false easting and northing, longitude first, and round projected coordinates to the nearest metre.

## Scoring and reporting

Use each coarse line as a query against every fine line. Fix OpenGeoToolkit v0.2.0 at 32 arc-length samples per line and permit reversal. Rank by the lower of the forward and reverse normalized DTW costs. A separate location-aware baseline ranks by the smaller mean endpoint separation over the two possible endpoint pairings, in kilometres. Each method scores only coordinates. Reveal names afterward to evaluate the ranking.

Use 12 decimal places for ranking both scores. Rank equals one plus the count of strictly lower scores. Count a top-one success only when the same-name candidate wins outright. For top-three coverage require that the entire tie group containing the answer fits in the first three positions. Report ties, every mismatch, and the full table of candidates. Exact names are a proxy for correspondence. Different map scales can trace different portions of the same river.

Cross-check every forward and reverse DTW cost using Shapely/GEOS to independently sample and normalize each line, and SciPy shortest paths on the alignment grid to sum Euclidean costs. An absolute difference above `1e-10` fails the check. Given a failed match, illustrate the one with the lowest-performing same-name rank. Resolve equal ranks alphabetically by query name.
