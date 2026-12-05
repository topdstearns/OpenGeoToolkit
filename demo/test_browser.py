"""Exercise the released wheels in a real browser, including comparisons offline."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def serve(directory):
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(directory))) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def report(page, decision):
    page.locator(f'#status[data-decision="{decision}"], #status[data-decision="error"]').wait_for(timeout=60000)
    assert page.locator("#status").get_attribute("data-decision") == decision, page.locator("#status").inner_text()
    with page.expect_download() as download:
        page.locator("#download").click()
    assert download.value.suggested_filename == "route-coverage.json"
    return json.loads(Path(download.value.path()).read_text(encoding="utf-8"))


def file_input(page, selector, name, data):
    page.locator(selector).set_input_files({"name": name, "mimeType": "application/octet-stream", "buffer": data})


def check(url, executable=None, browser_name="chromium", screenshot=None):
    with sync_playwright() as playwright:
        browser = getattr(playwright, browser_name).launch(executable_path=executable)
        context = browser.new_context(viewport={"width": 1140, "height": 820})
        page = context.new_page()
        errors, requests = [], []
        def network_request(request):
            if urlsplit(request.url).scheme in {"http", "https", "ws", "wss"}:
                requests.append((request.method, request.url))
        context.on("request", network_request)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: print("Browser:", msg.text) if msg.type == "error" else None)
        page.goto(url)
        gap = report(page, "fail")
        start = gap["first"]["gaps"][0]
        assert abs(start["start_m"] - 325) < .01 and abs(start["end_m"] - 675) < .01
        assert gap["second"]["fraction"] == 1
        if screenshot:
            page.screenshot(path=str(screenshot), full_page=True)

        host = urlsplit(url).netloc
        outside = [(method, path) for method, path in requests if method != "GET" or urlsplit(path).netloc != host]
        assert requests and not outside, outside
        requests.clear()
        context.set_offline(True)
        scenario = page.locator("#scenario")
        scenario.select_option("turnaround")
        turn = report(page, "fail")
        assert abs(turn["first"]["length_m"] - 4341.46) < .01
        assert abs(turn["second"]["length_m"] - 111.32) < .01
        assert abs(turn["first"]["fraction"] - .030248) < .000001
        scenario.select_option("bend")
        proposed = report(page, "fail")
        assert abs(proposed["first"]["fraction"] - .81916249) < .000001
        assert "1, 4" in page.locator("#vertices").inner_text()
        page.locator("#revision").select_option("correction")
        corrected = report(page, "pass")
        assert corrected["first"]["fraction"] == corrected["second"]["fraction"] == 1
        assert "1, 2, 4" in page.locator("#vertices").inner_text()
        scenario.select_option("dateline")
        globe = report(page, "fail")
        assert globe["schema"] == "opengeotoolkit/geodesic-coverage-v1"
        assert .9777 < globe["first"]["lower"]["fraction"] <= globe["first"]["upper"]["fraction"] < .9779
        assert globe["second"]["lower"]["fraction"] == 1

        scenario.select_option("custom")
        assert page.locator("#compare").is_disabled()
        def line(lat):
            return json.dumps({"type": "Feature", "properties": {"name": "LOCAL_ONLY_SENTINEL"},
                               "geometry": {"type": "LineString", "coordinates": [[-.002, lat], [.002, lat]]}}).encode()
        file_input(page, "#first-file", "LOCAL_ONLY-original.geojson", line(0))
        file_input(page, "#second-file", "LOCAL_ONLY-export.geojson", line(0))
        page.locator("#compare").click()
        same = report(page, "pass")
        assert same["first"]["fraction"] == same["second"]["fraction"] == 1
        assert all(s not in json.dumps(same) for s in ("LOCAL_ONLY", "coordinates", "geojson"))
        file_input(page, "#second-file", "LOCAL_ONLY-export.geojson", line(24.998 / 110574.27582))
        page.locator("#model").select_option("geodesic")
        page.locator("#compare").click()
        assert report(page, "indeterminate")["ok"] is None
        file_input(page, "#second-file", "LOCAL_ONLY-bad.gpx", b"<gpx")
        page.locator("#compare").click()
        page.get_by_text("Invalid GPX XML", exact=True).wait_for()
        assert page.locator("#download").is_hidden()
        mixed = {"type": "GeometryCollection", "geometries": [
            json.loads(line(0))["geometry"], {"type": "Point", "coordinates": [0, 0]}]}
        file_input(page, "#second-file", "LOCAL_ONLY-waypoint.geojson", json.dumps(mixed).encode())
        page.locator("#model").select_option("regional")
        page.locator("#compare").click()
        page.locator('#status[data-decision="error"]').wait_for()
        page.locator("#ignore").check()
        page.locator("#compare").click()
        assert report(page, "pass")["first"]["fraction"] == 1
        assert urlsplit(page.url).fragment == "custom"
        assert not errors, errors
        assert not requests, requests

        context.set_offline(False)
        page.set_viewport_size({"width": 375, "height": 740})
        page.goto(url + "#turnaround")
        page.reload()
        assert report(page, "fail")["radius_m"] == 10
        assert page.get_by_role("link", name=re.compile("upstream report")).count() == 1
        assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")
        browser.close()
    print("Passed gap boundaries, upstream gpxpy reproduction, WGS84 bounds, offline file comparisons, "
          "indeterminate result, invalid-file recovery, local report privacy, and mobile deep link.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--directory", type=Path)
    target.add_argument("--url")
    parser.add_argument("--executable")
    parser.add_argument("--browser", choices=("chromium", "firefox", "webkit"), default="chromium")
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    if args.url:
        check(args.url, args.executable, args.browser, args.screenshot)
    else:
        with serve(args.directory) as address:
            check(address, args.executable, args.browser, args.screenshot)
