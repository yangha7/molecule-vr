"""Docking: a second molecule as a rigid body of its own, one per hand.

Uses the two halves of PDB entries 3PTB (trypsin and benzamidine) and 101D
(a DNA dodecamer and netropsin), split by tools/split_complex.py so that each
half keeps the entry's coordinates. Their crystal arrangement is therefore
known, and the contacts and RMSD the page reports can be checked against it:
in 3PTB, benzamidine's amidine nitrogens N1 and N2 sit 2.92 and 2.87 A from
Asp189's OD1 and OD2 (values from PyMOL's get_distance on the same files).
"""

import math

import pytest
from playwright.sync_api import sync_playwright

from tests.live_server import live_server  # noqa: F401
from webxr import server

D = "window.vrPymolDebug"


# --- server ---


def test_layer_can_be_limited_to_one_object():
    client = server.app.test_client()
    client.get("/api/scene?molecule=3ptb_trypsin&export=0")
    client.post("/api/objects", json={"molecule": "3ptb_benzamidine"})
    whole = client.get("/api/layer?rep=sticks").data
    ligand = client.get("/api/layer?rep=sticks&object=3ptb_benzamidine").data
    protein = client.get("/api/layer?rep=sticks&object=mol").data
    assert len(ligand) < len(protein) < len(whole)
    assert client.get("/api/layer?rep=sticks&object=nothing").status_code == 404
    # a small molecule has no cartoon of its own
    assert client.get("/api/layer?rep=cartoon&object=3ptb_benzamidine").status_code == 404


def test_added_objects_keep_their_file_coordinates():
    client = server.app.test_client()
    client.get("/api/scene?molecule=3ptb_trypsin&export=0")
    client.post("/api/objects", json={"molecule": "3ptb_benzamidine"})
    atoms = client.get("/api/atoms").get_json()["atoms"]
    n1 = next(a for a in atoms if a["object"] == "3ptb_benzamidine" and a["name"] == "N1")
    with open("tests/fixtures/3ptb_benzamidine.pdb") as f:
        line = next(l for l in f if l.startswith("HETATM") and l[12:16].strip() == "N1")
    assert n1["coord"] == [float(line[30:38]), float(line[38:46]), float(line[46:54])]


# --- page ---


def _open(p, url):
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1000, "height": 700}, ignore_https_errors=True)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    return browser, page, errors


def _wait_idle(page, condition="true"):
    page.wait_for_function(f"() => {D} && !{D}.loading && ({condition})", timeout=30000)


def _load_pair(page, url, first, second):
    # start from a scene with nothing added, whatever an earlier test left
    page.goto(url, wait_until="networkidle")
    page.evaluate("async () => { await fetch('/api/scene?molecule=1crn&export=0'); }")
    page.goto(url, wait_until="networkidle")
    _wait_idle(page, f"{D}.objects.mol === '1crn'")
    page.select_option("#molecule-select", first)
    _wait_idle(page, f"{D}.objects.mol === '{first}'")
    page.select_option("#add-object-select", second)
    page.click("#add-object-button")
    _wait_idle(page, f"Object.keys({D}.objects).length === 2")
    page.evaluate("async () => { window.__three_for_tests__ = await import('three'); }")


def _distance(a, b):
    return math.dist(a, b)


def test_second_molecule_is_placed_apart_and_crystal_pose_restores_the_complex(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        _load_pair(page, live_server, "3ptb_trypsin", "3ptb_benzamidine")

        # the newcomer becomes molecule 2 and the hands take one each
        assert page.evaluate(f"() => {D}.handMode") == "each"
        assert page.evaluate(f"() => {D}.dockPair") == ["mol", "3ptb_benzamidine"]
        assert not page.is_hidden("#dock-section")
        # benzamidine has no cartoon, so it is shown as sticks; trypsin keeps its cartoon
        assert page.evaluate(f"() => {D}.layerState('sticks')") == "ready"
        triangles = page.evaluate(f"() => {D}.layerTriangles('cartoon')")
        assert triangles["visible"] > 0

        # placed beside trypsin, not in its pocket
        start = page.evaluate(f"() => {D}.dock")
        assert start["rmsd"] > 10
        assert start["polar"] == [] and start["clashes"] == []

        page.click("#dock-crystal")
        dock = page.evaluate(f"() => {D}.dock")
        assert dock["rmsd"] == pytest.approx(0, abs=1e-3)
        assert dock["clashes"] == []
        assert len(dock["polar"]) == 6
        salt_bridge = {(a, b): d for a, b, d in dock["polar"]}
        assert salt_bridge[("OD1 (ASP189/A)", "N1 (BEN1/A)")] == pytest.approx(2.92, abs=0.01)
        assert salt_bridge[("OD2 (ASP189/A)", "N2 (BEN1/A)")] == pytest.approx(2.87, abs=0.01)
        assert dock["text"] == "6 polar contacts · no clashes · RMSD 0.00 Å"
        assert dock["drawn"]["polarDashes"] >= 6
        assert "6 polar contacts" in page.inner_text("#dock-hud")

        # "start pose" puts it back beside trypsin
        page.click("#dock-start")
        assert page.evaluate(f"() => {D}.dock")["rmsd"] == pytest.approx(start["rmsd"], abs=1e-3)
        assert errors == []
        browser.close()


def test_each_hand_moves_its_own_molecule_and_undo_puts_it_back(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        _load_pair(page, live_server, "3ptb_trypsin", "3ptb_benzamidine")
        page.evaluate(f"() => {{ {D}.setControllerHand(0, 'right'); {D}.setControllerHand(1, 'left'); }}")

        def place(index, position, turn_z_degrees=0):
            page.evaluate(
                f"""() => {{
                    const three = window.__three_for_tests__;
                    const c = {D}.controllers[{index}];
                    c.position.set(...{list(position)});
                    c.quaternion.setFromAxisAngle(new three.Vector3(0, 0, 1), {math.radians(turn_z_degrees)});
                    c.updateMatrix();
                    c.updateMatrixWorld(true);
                }}"""
            )

        protein_start = page.evaluate(f"() => {D}.pose('mol')")
        ligand_start = page.evaluate(f"() => {D}.pose('3ptb_benzamidine')")
        center_start = page.evaluate(f"() => {D}.objectCenter('3ptb_benzamidine')")
        scale = page.evaluate(f"() => {D}.model.scale.x")  # metres per Angstrom

        # left grip (molecule 2): benzamidine, wherever the ray points
        place(1, (0.3, 1.0, -0.3))
        page.evaluate(f"() => {D}.onGrabStart(1)")
        assert page.evaluate(f"() => {D}.objectGrabs") == [[1, "3ptb_benzamidine"]]
        assert page.evaluate(f"() => {D}.grabbers") == []

        # the hand moves 5 cm: the molecule's centre moves 5 cm, in Angstroms of the model
        place(1, (0.35, 1.0, -0.3))
        page.evaluate(f"() => {D}.frame()")
        moved = page.evaluate(f"() => {D}.objectCenter('3ptb_benzamidine')")
        assert moved[0] - center_start[0] == pytest.approx(0.05 / scale, rel=1e-3)
        assert moved[1] == pytest.approx(center_start[1], abs=1e-3)

        # the hand turns: the molecule turns about its own centre, which stays put
        place(1, (0.35, 1.0, -0.3), turn_z_degrees=90)
        page.evaluate(f"() => {D}.frame()")
        turned = page.evaluate(f"() => {D}.objectCenter('3ptb_benzamidine')")
        assert _distance(turned, moved) < 1e-3
        pose = page.evaluate(f"() => {D}.pose('3ptb_benzamidine')")
        assert pose[0] == pytest.approx(0, abs=1e-6)  # x axis now points along y
        assert pose[1] == pytest.approx(1, abs=1e-6)

        # right grip (molecule 1) at the same time: trypsin, independently
        place(0, (-0.3, 1.0, -0.3))
        page.evaluate(f"() => {D}.onGrabStart(0)")
        place(0, (-0.3, 1.1, -0.3))
        page.evaluate(f"() => {D}.frame()")
        assert sorted(page.evaluate(f"() => {D}.objectGrabs")) == [[0, "mol"], [1, "3ptb_benzamidine"]]
        protein_moved = page.evaluate(f"() => {D}.pose('mol')")
        assert protein_moved[13] - protein_start[13] == pytest.approx(0.1 / scale, rel=1e-3)
        page.evaluate(f"() => {D}.onGrabEnd(1)")
        page.evaluate(f"() => {D}.onGrabEnd(0)")
        assert page.evaluate(f"() => {D}.objectGrabs") == []

        # A release is an undo step. Both hands moved before either let go, so
        # the first release already recorded both moves and the second adds nothing.
        assert page.evaluate(f"() => {D}.history")["canUndo"]
        page.evaluate(f"() => {D}.undo()")
        assert page.evaluate(f"() => {D}.pose('mol')") == pytest.approx(protein_start, abs=1e-4)
        assert page.evaluate(f"() => {D}.pose('3ptb_benzamidine')") == pytest.approx(ligand_start, abs=1e-4)
        page.evaluate(f"() => {D}.redo()")
        assert page.evaluate(f"() => {D}.pose('mol')") == pytest.approx(protein_moved, abs=1e-4)
        assert page.evaluate(f"() => {D}.pose('3ptb_benzamidine')") != pytest.approx(ligand_start, abs=1e-4)

        # swapping puts trypsin in the left hand
        page.evaluate(f"() => {D}.swapDockPair()")
        page.evaluate(f"() => {D}.onGrabStart(1)")
        assert page.evaluate(f"() => {D}.objectGrabs") == [[1, "mol"]]
        page.evaluate(f"() => {D}.onGrabEnd(1)")

        # together: the grips are back to grabbing the scene
        page.evaluate(f"() => {D}.setHandMode('together')")
        page.evaluate(f"() => {D}.onGrabStart(1)")
        assert page.evaluate(f"() => {D}.objectGrabs") == []
        assert errors == []
        browser.close()


def test_measurements_follow_a_moved_molecule_and_clashes_are_found(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        _load_pair(page, live_server, "3ptb_trypsin", "3ptb_benzamidine")
        page.click("#dock-crystal")
        atoms = page.evaluate("async () => (await (await fetch('/api/atoms')).json()).atoms")
        od1 = next(a for a in atoms if a["object"] == "mol" and a["resi"] == "189" and a["name"] == "OD1")
        cg = next(a for a in atoms if a["object"] == "mol" and a["resi"] == "189" and a["name"] == "CG")
        n1 = next(a for a in atoms if a["object"] == "3ptb_benzamidine" and a["name"] == "N1")

        # a distance from trypsin to benzamidine, picked where they are drawn
        page.evaluate(f"() => {D}.setTool('distance')")
        for atom in (od1, n1):
            position = page.evaluate(f"() => {D}.atomPosition('{atom['object']}', {atom['index']})")
            page.evaluate(f"() => {D}.pickLocalPoint(...{position})")
        assert page.evaluate(f"() => {D}.measurements")[0]["value"] == pytest.approx(2.92, abs=0.01)

        # move benzamidine 1 A along x: the measurement follows and takes its new value
        page.evaluate(f"() => {D}.moveObject('3ptb_benzamidine', [1, 0, 0])")
        page.evaluate(f"() => {D}.frame()")
        a = page.evaluate(f"() => {D}.atomPosition('mol', {od1['index']})")
        b = page.evaluate(f"() => {D}.atomPosition('3ptb_benzamidine', {n1['index']})")
        measured = page.evaluate(f"() => {D}.measurements")[0]
        assert measured["value"] == pytest.approx(_distance(a, b), abs=1e-6)
        assert measured["value"] != pytest.approx(2.92, abs=0.05)
        assert measured["text"] == f"{_distance(a, b):.2f} Å"

        # push benzamidine's centre onto Asp189's CG: atoms overlap
        center = page.evaluate(f"() => {D}.objectCenter('3ptb_benzamidine')")
        target = page.evaluate(f"() => {D}.atomPosition('mol', {cg['index']})")
        page.evaluate(f"() => {D}.moveObject('3ptb_benzamidine', {[t - c for t, c in zip(target, center)]})")
        dock = page.evaluate(f"() => {D}.dock")
        assert len(dock["clashes"]) > 0
        assert all(overlap >= 0.6 for _, _, overlap in dock["clashes"])
        assert dock["drawn"]["clashRods"] == len(dock["clashes"])
        assert "clash" in dock["text"]

        # contacts off: nothing checked or drawn
        page.evaluate(f"() => {D}.setDockContacts(false)")
        assert page.evaluate(f"() => {D}.dock") is None
        assert errors == []
        browser.close()


def test_netropsin_in_the_minor_groove(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        _load_pair(page, live_server, "101d_dna", "101d_netropsin")
        page.evaluate(f"() => {D}.crystalPose()")
        dock = page.evaluate(f"() => {D}.dock")
        assert dock["rmsd"] == pytest.approx(0, abs=1e-3)
        assert dock["clashes"] == []
        # the twelve N/O pairs within 3.5 A that PyMOL finds in 101D, e.g. N8 to O2 of T8
        assert len(dock["polar"]) == 12
        assert ["O2 (DT8/A)", "N8 (NT25/B)", 2.61] in dock["polar"]
        assert errors == []
        browser.close()


# --- the static (GitHub Pages) build ---


@pytest.fixture(scope="module")
def docking_site(tmp_path_factory):
    import functools
    import http.server
    import threading

    from webxr import bake_static

    out_dir = str(tmp_path_factory.mktemp("site") / "site")
    bake_static.bake(
        out_dir,
        molecules=["3ptb_trypsin", "3ptb_benzamidine"],
        reps=["cartoon", "sticks"],
        colors=["default"],
    )
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=out_dir)
    handler.log_message = lambda *args: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()


def test_docking_in_the_static_build(docking_site):
    with sync_playwright() as p:
        browser, page, errors = _open(p, docking_site)
        page.goto(docking_site, wait_until="networkidle")
        _wait_idle(page, f"{D}.objects.mol === '3ptb_trypsin'")
        # only baked molecules can be added
        options = page.eval_on_selector_all("#add-object-select option", "els => els.map((e) => e.value)")
        assert options == ["3ptb_trypsin", "3ptb_benzamidine"]
        page.select_option("#add-object-select", "3ptb_benzamidine")
        page.click("#add-object-button")
        _wait_idle(page, f"Object.keys({D}.objects).length === 2")
        assert page.evaluate(f"() => {D}.objects") == {"mol": "3ptb_trypsin", "3ptb_benzamidine": "3ptb_benzamidine"}
        assert page.inner_text("#object-list").startswith("3ptb_benzamidine")
        assert page.evaluate(f"() => {D}.layerState('sticks')") == "ready"
        page.click("#dock-crystal")
        dock = page.evaluate(f"() => {D}.dock")
        assert len(dock["polar"]) == 6 and dock["clashes"] == [] and dock["rmsd"] == pytest.approx(0, abs=1e-3)
        # H-bonds within each object come from the baked files, relabelled per object
        page.evaluate(f"() => {D}.showHbonds()")
        page.wait_for_function(f"() => {D}.hbonds.pairs !== null")
        assert page.evaluate(f"() => {D}.hbonds")["shown"] > 0
        # removing it leaves trypsin alone, with the hands back together
        page.click("#object-list button")
        _wait_idle(page, f"Object.keys({D}.objects).length === 1")
        assert page.evaluate(f"() => {D}.handMode") == "together"
        assert page.is_hidden("#dock-section")
        assert errors == []
        browser.close()


# --- measurements and clash colours while a molecule is held ---


def _angle(a, b, c):
    u = [x - y for x, y in zip(a, b)]
    v = [x - y for x, y in zip(c, b)]
    cos = sum(p * q for p, q in zip(u, v)) / (math.hypot(*u) * math.hypot(*v))
    return math.degrees(math.acos(max(-1.0, min(1.0, cos))))


def _dihedral(a, b, c, d):
    def sub(p, q):
        return [x - y for x, y in zip(p, q)]

    def cross(p, q):
        return [p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]]

    def dot(p, q):
        return sum(x * y for x, y in zip(p, q))

    b1, b2, b3 = sub(b, a), sub(c, b), sub(d, c)
    n1, n2 = cross(b1, b2), cross(b2, b3)
    return math.degrees(math.atan2(math.hypot(*b2) * dot(b1, n2), dot(n1, n2)))


def _atom(atoms, obj, name, resi=None):
    return next(
        a for a in atoms if a["object"] == obj and a["name"] == name and (resi is None or a["resi"] == resi)
    )


def test_measurements_update_while_a_molecule_is_held(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        _load_pair(page, live_server, "3ptb_trypsin", "3ptb_benzamidine")
        page.click("#dock-crystal")
        atoms = page.evaluate("async () => (await (await fetch('/api/atoms')).json()).atoms")
        cg = _atom(atoms, "mol", "CG", "189")
        od1 = _atom(atoms, "mol", "OD1", "189")
        n1 = _atom(atoms, "3ptb_benzamidine", "N1")
        c = _atom(atoms, "3ptb_benzamidine", "C")

        def pick(*picked):
            for atom in picked:
                position = page.evaluate(f"() => {D}.atomPosition('{atom['object']}', {atom['index']})")
                page.evaluate(f"() => {D}.pickLocalPoint(...{position})")

        # one of each kind, every one spanning trypsin and benzamidine
        for tool, picked in (("distance", (od1, n1)), ("angle", (od1, n1, c)), ("dihedral", (cg, od1, n1, c))):
            page.evaluate(f"() => {D}.setTool('{tool}')")
            pick(*picked)
        kinds = [(od1, n1), (od1, n1, c), (cg, od1, n1, c)]

        def expected():
            pos = {
                (a["object"], a["index"]): page.evaluate(f"() => {D}.atomPosition('{a['object']}', {a['index']})")
                for a in (cg, od1, n1, c)
            }
            at = lambda a: pos[(a["object"], a["index"])]  # noqa: E731
            return [
                math.dist(at(od1), at(n1)),
                _angle(at(od1), at(n1), at(c)),
                _dihedral(at(cg), at(od1), at(n1), at(c)),
            ]

        # hold benzamidine in the left hand and move it in small steps
        page.evaluate(f"() => {D}.setControllerHand(1, 'left')")
        page.evaluate(
            f"() => {{ const c = {D}.controllers[1]; c.position.set(0.3, 1, -0.3); c.updateMatrix(); c.updateMatrixWorld(true); }}"
        )
        page.evaluate(f"() => {D}.onGrabStart(1)")
        seen = []
        for step in range(1, 6):
            page.evaluate(
                f"""() => {{
                    const three = window.__three_for_tests__;
                    const c = {D}.controllers[1];
                    c.position.set(0.3 + {0.004 * step}, 1 + {0.002 * step}, -0.3);
                    c.quaternion.setFromAxisAngle(new three.Vector3(1, 0, 0), {math.radians(6 * step)});
                    c.updateMatrix();
                    c.updateMatrixWorld(true);
                }}"""
            )
            page.evaluate(f"() => {D}.frame()")
            measured = page.evaluate(f"() => {D}.measurements")
            for m, value in zip(measured, expected()):
                assert m["value"] == pytest.approx(value, abs=1e-4)
                # the label in the scene shows the new value, not the old one
                assert m["label"] == m["text"]
            assert measured[0]["text"] == f"{expected()[0]:.2f} Å"
            assert measured[1]["text"] == f"{expected()[1]:.1f}°"
            seen.append([m["value"] for m in measured])
        page.evaluate(f"() => {D}.onGrabEnd(1)")
        # every step changed every value
        for before, after in zip(seen, seen[1:]):
            assert all(abs(x - y) > 1e-3 for x, y in zip(before, after))
        assert errors == []
        browser.close()


def test_clashing_atoms_turn_red_and_recover(live_server):
    red = "#ff2a2a"
    ben = "3ptb_benzamidine|A|1"
    asp = "mol|A|189"
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        _load_pair(page, live_server, "3ptb_trypsin", "3ptb_benzamidine")
        atoms = page.evaluate("async () => (await (await fetch('/api/atoms')).json()).atoms")
        cg = _atom(atoms, "mol", "CG", "189")
        # Asp189 as sticks too, so its atoms are drawn
        position = page.evaluate(f"() => {D}.atomPosition('mol', {cg['index']})")
        page.evaluate(f"() => {D}.selectLocalPoint(...{position})")
        page.evaluate(f"() => {D}.showRep('sticks')")
        page.evaluate(f"() => {D}.clearSelection()")
        _wait_idle(page)
        page.click("#dock-crystal")
        assert page.evaluate(f"() => {D}.clashAtoms") == []
        colors = lambda key: page.evaluate(f"() => {D}.residueColors('sticks', '{key}')")  # noqa: E731
        ben_colors, asp_colors = colors(ben), colors(asp)
        assert red not in ben_colors and red not in asp_colors

        # benzamidine pushed onto Asp189: the atoms that clash turn red, on both sides
        center = page.evaluate(f"() => {D}.objectCenter('3ptb_benzamidine')")
        page.evaluate(f"() => {D}.moveObject('3ptb_benzamidine', {[t - c for t, c in zip(position, center)]})")
        page.evaluate(f"() => {D}.frame()")
        clashing = page.evaluate(f"() => {D}.clashAtoms")
        assert any("BEN1" in a for a in clashing) and any("ASP189" in a for a in clashing)
        assert red in colors(ben) and red in colors(asp)
        # only those atoms: the rest of Asp189 keeps its colours
        assert set(colors(asp)) - {red}

        # red stays over a paint, and the paint is what comes back
        page.evaluate(f"() => {D}.paint('#3366ff')")
        assert red in colors(ben)
        page.evaluate(f"() => {D}.paint(null)")

        # moved clear again: the colours are exactly what they were
        page.evaluate(f"() => {D}.crystalPose()")
        page.evaluate(f"() => {D}.frame()")
        assert page.evaluate(f"() => {D}.clashAtoms") == []
        assert sorted(colors(ben)) == sorted(ben_colors)
        assert sorted(colors(asp)) == sorted(asp_colors)

        # contacts off: no red either
        page.evaluate(f"() => {D}.moveObject('3ptb_benzamidine', {[t - c for t, c in zip(position, center)]})")
        page.evaluate(f"() => {D}.setDockContacts(false)")
        page.evaluate(f"() => {D}.frame()")
        assert red not in colors(ben)
        assert errors == []
        browser.close()


# --- a link that opens a docking example ---


def test_a_link_opens_a_docking_example_in_the_static_build(docking_site):
    with sync_playwright() as p:
        browser, page, errors = _open(p, docking_site)
        page.goto(f"{docking_site}/?molecule=3ptb_trypsin&add=3ptb_benzamidine,not_a_molecule", wait_until="networkidle")
        _wait_idle(page, f"Object.keys({D}.objects).length === 2")
        assert page.evaluate(f"() => {D}.objects") == {"mol": "3ptb_trypsin", "3ptb_benzamidine": "3ptb_benzamidine"}
        assert page.evaluate(f"() => {D}.handMode") == "each"
        assert page.evaluate(f"() => {D}.dockPair") == ["mol", "3ptb_benzamidine"]
        assert page.evaluate(f"() => {D}.dock")["rmsd"] > 10  # beside trypsin, to be docked
        assert errors == []
        browser.close()


def test_a_link_opens_a_docking_example_on_the_live_server(live_server):
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        page.goto(live_server, wait_until="networkidle")
        page.evaluate("async () => { await fetch('/api/scene?molecule=1crn&export=0'); }")
        page.goto(f"{live_server}/?molecule=101d_dna&add=101d_netropsin", wait_until="networkidle")
        _wait_idle(page, f"Object.keys({D}.objects).length === 2")
        assert page.evaluate(f"() => {D}.objects") == {"mol": "101d_dna", "101d_netropsin": "101d_netropsin"}
        assert page.evaluate(f"() => {D}.dockPair") == ["mol", "101d_netropsin"]
        page.evaluate(f"() => {D}.crystalPose()")
        assert len(page.evaluate(f"() => {D}.dock")["polar"]) == 12
        assert errors == []
        browser.close()


def test_a_held_molecule_follows_the_hand_in_the_same_frame(live_server):
    """WebXR updates only `controller.matrix` before the animation loop runs;
    the molecule must still move by the whole of this frame's hand motion,
    not trail it by a frame."""
    with sync_playwright() as p:
        browser, page, errors = _open(p, live_server)
        _load_pair(page, live_server, "3ptb_trypsin", "3ptb_benzamidine")
        page.evaluate(f"() => {D}.setControllerHand(1, 'left')")

        def xr_pose(x):
            # as three.js's WebXRController.update does: matrix only
            page.evaluate(
                f"""() => {{
                    const c = {D}.controllers[1];
                    c.matrix.makeTranslation({x}, 1, -0.3);
                    c.matrix.decompose(c.position, c.quaternion, c.scale);
                    c.matrixWorldNeedsUpdate = true;
                }}"""
            )

        xr_pose(0.3)
        page.evaluate(f"() => {D}.onGrabStart(1)")
        scale = page.evaluate(f"() => {D}.model.scale.x")
        before = page.evaluate(f"() => {D}.objectCenter('3ptb_benzamidine')")
        for step in range(1, 4):
            xr_pose(0.3 + 0.02 * step)
            page.evaluate(f"() => {D}.frame()")
            now = page.evaluate(f"() => {D}.objectCenter('3ptb_benzamidine')")
            assert now[0] - before[0] == pytest.approx(0.02 * step / scale, rel=1e-3)
        page.evaluate(f"() => {D}.onGrabEnd(1)")
        assert errors == []
        browser.close()
