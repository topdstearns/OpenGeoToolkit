# OpenGeoToolkit (proposed name)

Early-stage, dependency-free Python utilities for reproducible planar route analysis and research file integrity. This is a small starter implementation, not an established GIS package or navigation tool. All included routes are synthetic.

## Quick start

Python 3.11+; no administrator access, pip installation or network access is needed to run from the repository directory.

```sh
python -m unittest discover -s tests -v
python -m opengeotoolkit compare examples/route_a.json examples/route_b.json --allow-reverse
python -m opengeotoolkit manifest . examples/route_a.json examples/route_b.json
```

Save the manifest JSON to a UTF-8 file (PowerShell: pipe to `Set-Content -Encoding utf8 manifest.json`) and verify:

```sh
python -m opengeotoolkit verify . manifest.json
```

## Methods and limits

Routes are arrays of planar `[x,y]` points in a common projected CRS. Do not use raw latitude/longitude or mix coordinate systems. The comparator resamples by arc length, translates the starting point to zero, scales by route length, and computes dynamic time warping using Euclidean cost, divided by the combined sample count. A lower value indicates closer shape alignment under this particular method; zero means identical sampled normalized sequences (or a zero-cost alignment). Rotation is not normalized. Optional reversal is explicit. The result is not a probability, significance test, or proof of real-world correspondence. No network retrieval or GIS projection is implemented yet.

The manifest module hashes explicitly selected files, refuses unsafe paths and symbolic links, and reports changed or missing files. SHA-256 establishes content consistency, not source authenticity or licensing. Use trusted local directories; this is not a sandbox for hostile concurrent filesystem changes.

## Roadmap

- Validate against independently selected route controls and compare with existing GIS libraries.
- Add explicit CRS metadata and optional geographic coordinate support.
- Add GeoJSON import, machine-readable provenance records, and an offline visual comparison interface.
- Gather feedback from actual users before claiming adoption or compatibility.

## Contribution and license

See CONTRIBUTING.md. Original starter code and synthetic examples are offered under MIT, subject to the repository owner's review before publication. No third-party book scans, private research, or datasets are included. Review the project name for conflicts before any registry publication.
