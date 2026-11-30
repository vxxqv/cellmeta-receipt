"""Run with Python Playwright and Chromium, optionally passing --browser PATH."""

import argparse
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
WITNESS = "synthetic-observation-03"


def make_cases(directory):
    metadata = directory / "metadata.json"
    metadata.write_bytes((json.dumps({
        "schemaVersion": 1,
        "source": {"kind": "synthetic"},
        "columns": [],
        "observations": [{"id": key, "values": []} for key in ("001", "1", WITNESS)],
    }, separators=(",", ":")) + "\n").encode())
    axis = directory / "observations.tsv"
    axis.write_bytes(f"{WITNESS}\n001\n1\n".encode())
    roster = directory / "selected.tsv"
    roster.write_bytes(f"001\n{WITNESS}\n".encode())

    def receipt(binding, exit_code, *options):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        result = subprocess.run([
            sys.executable, "-B", "-m", "cellmeta_receipt", "check-axis", str(metadata), str(axis),
            "--binding", binding, *options,
        ], env=env, capture_output=True, timeout=30, check=False)
        assert result.returncode == exit_code and not result.stderr, result.stderr.decode()
        # Git serves these JSON fixtures with LF on every platform.
        return result.stdout.replace(b"\r\n", b"\n")

    return {
        "axis-keyed": receipt("keyed", 0, "--counts-only"),
        "axis-positional": receipt("positional", 1, "--counts-only"),
        "detailed": receipt("positional", 1),
        "selected": receipt("keyed", 1, "--expected-observations", str(roster)),
    }


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


@contextmanager
def serve_site():
    handler = partial(QuietHandler, directory=SITE)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()
            thread.join()


def open_local(page, name, data):
    page.locator("#receipt-file").set_input_files({
        "name": name, "mimeType": "application/json", "buffer": data,
    })


def expect_axis(page, binding, compatible):
    expect(page.locator("#axis-context")).to_contain_text(f"{binding} binding")
    expect(page.locator("#verdict")).to_have_text("Compatible" if compatible else "Incompatible")
    expect(page.locator("#verdict-label")).to_have_text("Binding verdict")


def expect_r_guide(page, url):
    expect(page).to_have_url(url + "#r-helper")
    helper = page.get_by_role("region", name="Replace column metadata in R")
    expect(helper.get_by_role("heading")).to_be_in_viewport()
    expect(helper.locator("pre")).to_contain_text('source("integrations/replace_r_coldata.R")')
    repo = "https://github.com/vxxqv/cellmeta-receipt"
    expect(helper.get_by_role("link", name="Worked R example")).to_have_attribute(
        "href", repo + "/blob/v0.4.0/docs/replace-r-coldata.md",
    )
    expect(helper.get_by_role("link", name="Download v0.4.0 source ZIP")).to_have_attribute(
        "href", repo + "/releases/download/v0.4.0/cellmeta-receipt-v0.4.0-source.zip",
    )
    expect(helper.get_by_role("link", name="v0.4.0 archive DOI")).to_have_attribute(
        "href", "https://doi.org/10.5281/zenodo.24666116",
    )


def tab_to(page, target):
    for _ in range(8):
        if target.evaluate("element => element === document.activeElement"):
            break
        page.keyboard.press("Tab")
    expect(target).to_be_focused()
    assert target.evaluate("element => element.matches(':focus-visible')")
    assert target.evaluate("element => getComputedStyle(element).outlineStyle") == "solid"


def test_receipts(page, url, reports):
    errors = []
    requests = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: requests.append(request.url))
    page.goto(url)
    expect(page.locator("#receipt-source")).to_have_text("Flat TSV handoff")
    expect(page.locator("#change-list li").first).to_be_visible()
    picker = page.get_by_role("combobox", name="Load worked case")
    picker.select_option("typed")
    expect(page.locator("#receipt-source")).to_have_text("Typed control")
    expect(page.locator("#axis-context")).to_be_hidden()
    expect(page.locator("#verdict-label")).to_have_text("Policy verdict")
    expect(page.locator("#change-list")).to_contain_text("First mismatch at shared position 1")

    for key, binding, compatible in (("axis-keyed", "Keyed", True), ("axis-positional", "Positional", False)):
        picker.select_option(key)
        expect_axis(page, binding, compatible)
        expect(page.locator("#shape")).to_have_text("3 metadata · 3 axis · 3 required")
        expect(page.locator("#expected")).to_have_text(str(int(compatible)))
        expect(page.locator("#unexpected")).to_have_text(str(int(not compatible)))
        expect(page.locator("#kind-counts")).to_contain_text("Relative order changed")
        expect(page.locator("#detail-note")).to_contain_text("Counts-only receipt")
        expect(page.locator("#change-list")).to_be_empty()
        expect(page.locator("#filters")).to_be_hidden()
        expect(page.locator("#report")).not_to_contain_text(WITNESS)

    local_requests = requests.copy()
    open_local(page, f"{WITNESS}.json", reports["axis-positional"])
    expect(page.locator("#receipt-source")).to_have_text("Local observation-axis receipt")
    expect(page.locator("#viewer")).not_to_contain_text(WITNESS)
    detailed = json.loads(reports["detailed"])
    detailed["details"][0]["metadataObservation"] = "<em>literal metadata ID</em>"
    open_local(page, "detailed.json", json.dumps(detailed).encode())
    expect(page.locator("#change-list")).to_contain_text("First differing shared position 1")
    expect(page.locator("#change-list")).to_contain_text("<em>literal metadata ID</em>")
    expect(page.locator("#change-list")).to_contain_text(WITNESS)
    expect(page.locator("#change-list em")).to_have_count(0)
    open_local(page, "selected.json", reports["selected"])
    expect(page.locator("#axis-context")).to_contain_text("Selected observation roster")
    expect(page.locator("#kind-counts")).to_contain_text("Axis ID outside selection")
    expect(page.locator("#kind-counts")).to_contain_text("Metadata ID outside selection")
    page.locator("#provenance-label").press("Enter")
    expect(page.locator("#fingerprints")).to_contain_text("Expected observation roster")
    assert requests == local_requests

    invalid = json.loads(reports["axis-keyed"])
    invalid["counts"]["expected"] = 0
    open_local(page, "bad-totals.json", json.dumps(invalid).encode())
    expect(page.locator("#notice")).to_contain_text("counts and verdict do not agree")
    invalid = json.loads(reports["axis-keyed"])
    invalid["shape"]["axisObservations"] += 1
    open_local(page, "bad-observation-count.json", json.dumps(invalid).encode())
    expect(page.locator("#notice")).to_contain_text("observation totals do not agree")
    invalid["receiptType"] = "unrecognized-report"
    open_local(page, "unknown-type.json", json.dumps(invalid).encode())
    expect(page.locator("#notice")).to_contain_text("receipt type is not supported")
    picker.select_option("typed")
    expect(page.locator("#receipt-source")).to_have_text("Typed control")
    expect(page.locator("#axis-context")).to_be_hidden()
    expect(page.locator("#provenance-label")).to_have_text("Snapshot and policy fingerprints")
    assert not errors, errors

    page.get_by_role("link", name="R helper", exact=True).click()
    expect_r_guide(page, url)


def test_keyboard_mobile(page, url):
    page.emulate_media(forced_colors="active")
    page.goto(url)
    expect(page.locator("#receipt-source")).to_have_text("Flat TSV handoff")
    link = page.get_by_role("link", name="R helper", exact=True)
    tab_to(page, link)
    page.keyboard.press("Enter")
    expect_r_guide(page, url)
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Worked R example")).to_be_focused()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")

    page.goto(url)
    expect(page.locator("#receipt-source")).to_have_text("Flat TSV handoff")
    picker = page.get_by_role("combobox", name="Load worked case")
    tab_to(page, picker)
    page.keyboard.press("End")
    expect_axis(page, "Positional", False)
    expect(page.locator("#detail-note")).to_contain_text("Counts-only receipt")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", help="Use an installed Chrome or Chromium executable")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        reports = make_cases(Path(temp))
    for key in ("axis-keyed", "axis-positional"):
        assert (SITE / "examples" / f"{key}.json").read_bytes() == reports[key], key

    with serve_site() as url, sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=args.browser)
        test_receipts(browser.new_page(), url, reports)
        test_keyboard_mobile(browser.new_page(viewport={"width": 320, "height": 720}), url)
        print(f"Chromium {browser.version}: receipt formats, native R links, local privacy, keyboard, mobile, and forced colors passed.")
        browser.close()


if __name__ == "__main__":
    main()
