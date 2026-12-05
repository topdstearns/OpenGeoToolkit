# WGS84 coverage for long routes

Use `coverage --geodesic` when the inputs span a large area, cross the dateline or approach a pole. Each pair of consecutive vertices follows the shortest WGS84 geodesic selected by GeographicLib. Extra vertices specify the intended course when several paths are possible. GPX track segments and GeoJSON line parts retain their boundaries. Elevation is ignored. [GeographicLib geodesic API](https://geographiclib.sourceforge.io/html/python/code.html)

From a source checkout, install the optional pure-Python library and run the synthetic dateline example.

```sh
python -m pip install ".[geodesic]"
python -m opengeotoolkit coverage examples/dateline-track.gpx examples/dateline-gap.geojson --geodesic --min-fraction 0.99
```

The original is a 2,003.751 km equatorial track. Its export stops at 179.8° east and resumes at 179.8° west. At a 25 m radius, about 97.78% of the original falls within the export and the entire export falls within the original. The command exits with code 1 because the original misses the requested 99%.

## Reading the result

Each input has an ellipsoidal `length_m`, and `lower` and `upper` bounds for its covered length and fraction. Gaps use metre offsets from the start of their numbered part. Gaps in `upper` are definitely uncovered under the model. Gaps in `lower` include the additional stretches that could be uncovered.

| Decision | Condition | CLI exit |
| --- | --- | ---: |
| `pass` | Both lower fractions reach the requested threshold | 0 |
| `fail` | At least one upper fraction falls below the threshold | 1 |
| `indeterminate` | The bounds include both outcomes | 3 |

Invalid inputs or an unavailable optional dependency produce exit code 2. The JSON `ok` field is true, false or null for the three decisions above. Use a smaller `--chord-error-m` to refine a boundary case. Its default is 0.05 m per chord. Results describe the supplied vertices and interpolation model. GPS measurement error and deviations between recorded vertices can exceed the computational error.

In Python, use `compare_files(a, b, geodesic=True)` for files or `geodesic_coverage(parts_a, parts_b)` from `opengeotoolkit.geodesic` for sequences of longitude/latitude line parts. Each call runs offline. Reports omit coordinates, timestamps, input paths and track names.

## Error budget

The implementation subdivides each ellipsoidal leg and joins its surface positions by straight chords in Earth-centred Cartesian coordinates. Along each chord, it solves the intersection with the other chord's round-ended buffer. Chord parameters map linearly to distance along the original geodesic. The reported lengths and offsets retain their ellipsoidal units.

Let *a* and *b* denote the WGS84 equatorial and polar radii. The smallest principal radius of curvature is ρ = b²/a, about 6,335,439.327 m. A unit-speed surface geodesic has ambient acceleration of magnitude at most 1/ρ. Linear interpolation between the endpoints of a piece of length *L* therefore moves its position by at most *L*²/(8ρ) at the same fraction of its length. For each pair of pieces the algorithm adds the two individual position bounds and 2 micrometres of floating-point padding. Denote this sum by *e*.

* **Possible coverage.** If two surface positions are at most *r* metres apart along the ellipsoid, their Cartesian distance is at most *r*. Their interpolated chords are then within *r* + *e*. Clipping at that radius gives the upper bound.
* **Definite coverage.** For 0 < *r* < π*a*, use the larger of the following two chord cutoffs, then subtract *e*. A chord pair within this reduced cutoff has corresponding surface points within *r* along the ellipsoid.
    * Scaling the ellipsoid's axes to 1 maps it to a unit sphere. A spatial separation *d* becomes a unit-sphere chord no longer than *d*/*b*. Mapping the shorter spherical arc back yields a surface path no longer than 2*a* arcsin(min(1, *d*/(2*b*))). The resulting sufficient chord cutoff is 2*b* sin(*r*/(2*a*)).
    * The curvature bound gives the tighter short-distance cutoff 2ρ sin(min(*r*, πρ)/(2ρ)). For a geodesic of length *s* ≤ πρ, the angle between unit tangents at offsets *u* and *v* is at most |*u* − *v*|/ρ. Integrating their dot product over the two offsets gives *d*² ≥ 4ρ² sin²(*s*/(2ρ)). On WGS84, a chord *d* ≤ 2ρ also gives *s* ≤ 2*a* arcsin(ρ/*b*) < πρ by the first bound, so the shorter-distance inequality applies whenever this cutoff is used.

At radii of at least π*a*, every surface point is within range of every other. Smaller chord errors increase data size and runtime. Each input may add up to 250,000 interpolation vertices beyond those supplied. The bounds use double precision with the padding above. They are geometric error estimates, without a formal directed-rounding guarantee.

## Reproduce the measurements

The reference check uses PROJ geodesics and Earth-centred transformations, plus independent SciPy minimization of point-to-segment distance. It checks 140 surface pairs, 240 Cartesian intersections and eight crossing directions including polar and dateline cases. For the river example, it reads two digest-pinned public-domain Natural Earth layers. The scale labels refer to 1:50 million and 1:10 million maps. [Natural Earth terms](https://www.naturalearthdata.com/about/terms-of-use/) · [PROJ geodesic calculations](https://proj.org/en/stable/geodesic.html)

```sh
python -m pip install -r benchmarks/rivers/requirements.txt "geographiclib==2.1"
python -m benchmarks.gpx.check_geodesic_coverage --danube
```

| Danube input | Length from PROJ | Fraction within 1 km of the other layer |
| --- | ---: | ---: |
| 1:50 million | 2,332.506 km | 50.6133% to 50.6210% |
| 1:10 million | 2,570.714 km | 47.0054% to 47.0128% |

The fractions measure the agreement of these two cartographic representations. The benchmark sums the ellipsoidal length of each line part separately. Supply `--source-dir` to use the two original Natural Earth GeoJSON files offline. [Reference code](../benchmarks/gpx/check_geodesic_coverage.py)
