"""Electron density, simulated from the model, drawn as a mesh of lines.

PyMOL computes the map (`map_new`) and contours it (`isomesh`); the server
hands the mesh over as line segments, and the page draws the part of it
that belongs to the residues whose density is shown.
"""

import functools
import http.server
import json
import math
import os
import threading

import numpy as np
import pytest
from playwright.sync_api import sync_playwright

from tests.live_server import live_server  # noqa: F401
from tests.test_style_and_groups import _open, _select_residue
from vr_pymol.glb_pack import lines_glb, read_lines_glb
from webxr import bake_static, server

D = "window.vrPymolDebug"


@pytest.fixture
def client():
    return server.create_app().test_client()


def _mesh(client, query):
    response = client.get(f"/api/density?{query}")
    assert response.status_code == 200 and response.mimetype == "model/gltf-binary"
    return read_lines_glb(response.data)


def _nearest(points, atoms):
    return np.sqrt(((points[:, None, :] - atoms[None]) ** 2).sum(-1)).min(axis=1)


def _wait_density(page, level):
    page.wait_for_function(
        f"() => !{D}.density.loading && {D}.density.meshLevels.mol === {level}", timeout=20000
    )
    return page.evaluate(f"() => {D}.density")


def test_line_segments_survive_the_glb():
    points = np.array([[0, 0, 0], [1.5, 0, 0], [1.5, 2.25, -3]], np.float32)
    segments = np.array([[0, 1], [1, 2]], np.uint32)
    read_points, read_segments = read_lines_glb(lines_glb(points, segments))
    assert np.abs(read_points - points).max() < 1e-3  # Angstroms, after 16-bit quantization
    assert (read_segments == segments).all()


def test_pymol_contours_a_simulated_map_around_the_atoms(client):
    client.get("/api/scene?molecule=1crn&export=0")
    atoms = np.array([a["coord"] for a in client.get("/api/atoms").get_json()["atoms"]])

    points, segments = _mesh(client, "object=mol&level=1.0")
    assert len(segments) > 10000  # crambin at 1 sigma on a 0.7 A grid: about 15,000
    assert segments.max() < len(points)
    # the mesh wraps the atoms: nowhere further from one than the carve distance...
    assert _nearest(points, atoms).max() < server.DENSITY_CARVE
    # ...and every atom has mesh within about its own radius
    assert _nearest(atoms, points).max() < 2.0
    # a piece of mesh is never longer than the diagonal of a grid cell's face
    lengths = np.linalg.norm(points[segments[:, 0]] - points[segments[:, 1]], axis=1)
    assert lengths.max() <= server.DENSITY_GRID * math.sqrt(2) + 1e-3

    # a higher contour level hugs the atoms more closely and leaves less mesh
    high_points, high_segments = _mesh(client, "object=mol&level=3.0")
    assert len(high_segments) < len(segments)
    assert _nearest(high_points, atoms).mean() < _nearest(points, atoms).mean()

    # nothing is left behind in the session: same atoms, hydrogens and layers as before
    assert len(client.get("/api/atoms").get_json()["atoms"]) == 327
    assert len(client.get("/api/hydrogens").get_json()["hydrogens"]) == 68
    assert client.get("/api/layer?rep=cartoon").status_code == 200

    assert client.get("/api/density?object=nothing").status_code == 404
    assert client.get("/api/density?object=mol&level=0").status_code == 400


def test_density_follows_the_selection_the_level_and_undo(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        atoms = page.evaluate("async () => (await (await fetch('/api/atoms')).json()).atoms")

        # for everything: the whole mesh
        page.check("#show-density")
        whole = _wait_density(page, 1)
        assert whole["shownFor"] == 46 and whole["segments"] > 10000
        assert whole["visible"] == whole["segments"]

        # the mesh is a child of the molecule, in its frame, and covers its atoms
        box = page.evaluate(f"() => {D}.densityBox('mol')")
        for axis in range(3):
            coords = [a["coord"][axis] for a in atoms]
            assert box["min"][axis] < min(coords) and max(coords) < box["max"][axis]
            assert min(coords) - box["min"][axis] < 2.5 and box["max"][axis] - max(coords) < 2.5

        # with ARG 10 selected, hide and show act on the density around that residue only
        _select_residue(page, atoms, "10")
        page.evaluate(f"() => {D}.hideDensity()")
        rest = page.evaluate(f"() => {D}.density")
        assert rest["shownFor"] == 45 and 0 < whole["segments"] - rest["visible"] < whole["segments"] / 10
        page.evaluate(f"() => {{ {D}.clearSelection(); {D}.hideDensity(); }}")
        assert page.evaluate(f"() => {D}.density.visible") == 0 and not page.is_checked("#show-density")
        _select_residue(page, atoms, "10")
        page.evaluate(f"() => {D}.showDensity()")
        one = page.evaluate(f"() => {D}.density")
        assert one["shownFor"] == 1 and one["visible"] == whole["segments"] - rest["visible"]
        # what is drawn surrounds that residue
        box = page.evaluate(f"() => {D}.densityBox('mol')")
        residue = [a["coord"] for a in atoms if a["resi"] == "10"]
        for axis in range(3):
            coords = [c[axis] for c in residue]
            assert min(coords) - 2.5 < box["min"][axis] and box["max"][axis] < max(coords) + 2.5

        # a higher contour level: a new mesh from PyMOL, with less in it, still only ARG 10
        page.select_option("#density-level", "3")
        high = _wait_density(page, 3)
        assert high["segments"] < whole["segments"] and 0 < high["visible"] < one["visible"]

        # undo steps back through the level and what the density is shown for
        page.click("#undo")
        assert _wait_density(page, 1)["visible"] == one["visible"]
        assert page.input_value("#density-level") == "1"
        page.click("#undo")
        assert page.evaluate(f"() => {D}.density.visible") == 0
        page.click("#redo")
        assert page.evaluate(f"() => {D}.density.visible") == one["visible"]

        # "hide everything" takes the density with it
        page.evaluate(f"() => {D}.clearSelection()")
        page.click("#toggle-sequence")
        canvas = page.locator("#sequence-canvas")

        def press(kind, key=None):
            # the pop-out scrolls: bring the button into view, then click where it now is
            page.wait_for_timeout(150)
            spot = page.evaluate(f"() => {D}.menuButton('{kind}', {json.dumps(key)} ?? undefined)")
            page.evaluate(
                f"""() => {{
                    const popout = document.getElementById("sequence-popout");
                    const canvas = document.getElementById("sequence-canvas");
                    popout.scrollTop = {spot["v"]} * canvas.clientHeight - popout.clientHeight / 2;
                }}"""
            )
            box = canvas.bounding_box()
            page.mouse.click(box["x"] + spot["u"] * box["width"], box["y"] + spot["v"] * box["height"])

        press("hideAll")
        page.wait_for_function(f"() => {D}.density.visible === 0", timeout=10000)
        press("showDensity")
        page.wait_for_function(f"() => {D}.density.visible === {whole['segments']}", timeout=10000)
        # the menu's level buttons do what the side panel's list does
        press("densityLevel", 2)
        assert 0 < _wait_density(page, 2)["visible"] < whole["segments"]

        # the mesh does not get in the way of pointing at the molecule
        assert page.evaluate(
            f"""() => {{
                let lines = 0;
                {D}.model.traverse((o) => {{ if (o.isLineSegments) lines += 1; }});
                const ray = new window.__three_for_tests__.Raycaster();
                ray.setFromCamera({{ x: 0, y: 0 }}, {D}.camera);
                return [lines, ray.intersectObject({D}.model, true).filter((hit) => hit.object.isLineSegments).length];
            }}"""
        ) == [1, 0]
        assert errors == []
        browser.close()


def test_density_is_kept_in_a_shared_link(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        atoms = page.evaluate("async () => (await (await fetch('/api/atoms')).json()).atoms")
        _select_residue(page, atoms, "10")
        page.evaluate(f"() => {D}.showDensity()")
        page.select_option("#density-level", "1.5")
        shown = _wait_density(page, 1.5)
        page.click("#share-edit")
        page.wait_for_function("() => window.location.hash.includes('view=')")
        link = page.evaluate("() => window.location.href")

        other = browser.new_page(viewport={"width": 1200, "height": 900}, ignore_https_errors=True)
        other.goto(link, wait_until="networkidle")
        assert _wait_density(other, 1.5)["visible"] == shown["visible"]
        assert other.input_value("#density-level") == "1.5"
        assert errors == []
        browser.close()


@pytest.fixture(scope="module")
def static_site(tmp_path_factory):
    out_dir = str(tmp_path_factory.mktemp("site") / "site")
    bake_static.bake(out_dir, molecules=["caffeine"], reps=["sticks"], colors=["default"], density_levels=[1.0, 2.0])
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=out_dir)
    handler.log_message = lambda *args: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}", out_dir
    finally:
        httpd.shutdown()


def test_the_static_build_bakes_one_mesh_per_level(static_site):
    url, out_dir = static_site
    with open(os.path.join(out_dir, "baked", "manifest.json")) as f:
        density = json.load(f)["density"]
    assert density["levels"] == [1.0, 2.0]
    assert sorted(density["files"]) == ["caffeine|1.0", "caffeine|2.0"]
    counts = {}
    for key, path in density["files"].items():
        with open(os.path.join(out_dir, path), "rb") as f:
            counts[key] = len(read_lines_glb(f.read())[1])
    assert 0 < counts["caffeine|2.0"] < counts["caffeine|1.0"]

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1200, "height": 900})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(url, wait_until="networkidle")
        # only the baked levels are offered
        assert page.eval_on_selector_all("#density-level option", "els => els.map(e => e.value)") == ["1", "2"]
        page.check("#show-density")
        assert _wait_density(page, 1)["visible"] == counts["caffeine|1.0"]
        page.select_option("#density-level", "2")
        assert _wait_density(page, 2)["visible"] == counts["caffeine|2.0"]

        # density is only bundled into a density-only bake when asked for again
        bake_static.bake(out_dir, molecules=["caffeine"], density_levels=[3.0], density_only=True)
        with open(os.path.join(out_dir, "baked", "manifest.json")) as f:
            manifest = json.load(f)
        assert manifest["density"]["levels"] == [1.0, 2.0, 3.0]
        assert "caffeine|sticks|default" in manifest["files"]  # the layers are still listed
        assert errors == []
        browser.close()
