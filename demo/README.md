# Browser route reader

Open the reader, select an example or choose **My files**. It compares GPX and GeoJSON on your device with the published OpenGeoToolkit 0.4.0 wheel. [Open the reader](https://topdstearns.github.io/OpenGeoToolkit/)

- [Recording gap](https://topdstearns.github.io/OpenGeoToolkit/#gap) locates a missing stretch between metres 325 and 675 of a synthetic kilometre.
- [Lost turnaround](https://topdstearns.github.io/OpenGeoToolkit/#turnaround) actually runs gpxpy 1.6.2's simplifier on the equatorial example reported upstream. The 4.34 km original becomes 111 m long. [Original report](https://github.com/tkrajina/gpxpy/issues/327)
- [Missed bend](https://topdstearns.github.io/OpenGeoToolkit/#bend) runs the unmodified simplification functions from two pinned revisions on the same four vertices. At 10 m, the upstream proposal retains vertices 1 and 4 and covers 81.92% of the original. Select the tested correction to retain the bend at vertex 2 and reach 100% coverage in both directions on this fixture. [Upstream review](https://github.com/tkrajina/gpxpy/pull/328#issuecomment-7426938460)
- [Dateline gap](https://topdstearns.github.io/OpenGeoToolkit/#dateline) uses GeographicLib 2.1 and shows conservative WGS84 coverage bounds for a 2,004 km crossing.

The first visit downloads the Python runtime, wheels and synthetic examples from the same host. After the reader loads, comparisons work with the network disconnected. Selected files are read in a browser worker and its in-memory copies are removed after each comparison. A JSON export contains the release's distance report. Resetting the reader or reloading the tab starts the runtime again. The browser accepts up to 8 MiB per input. The command line can process larger inputs.

## Build and test

From the repository root, choose an empty output directory and build with Python 3.11 or later.

```sh
python -I demo/build.py dist
python -m http.server 8000 --bind 127.0.0.1 --directory dist
```

Open `http://127.0.0.1:8000/`. The build verifies SHA-256 digests for the published wheels, runtime and notices. Only the generated directory is deployed. The stock Python wheel and its runtime requirements are independent of the browser demo.

To run the browser checks locally, install Playwright in a virtual environment.

```sh
python -m pip install playwright==1.65.3
python -m playwright install chromium firefox
python -I demo/test_browser.py --directory dist --browser chromium
python -I demo/test_browser.py --directory dist --browser firefox
```
