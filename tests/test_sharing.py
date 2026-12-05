"""Saving and sharing: coordinates as PDB, views as links, view-only links
for students, and the side-by-side phone view.

Runs against a small static build (no server), the way students would use
the hosted page.
"""

import functools
import http.server
import math
import threading

import pymol2
import pytest
from playwright.sync_api import sync_playwright

from webxr import bake_static

D = "window.vrPymolDebug"
PAIR = "?molecule=3ptb_trypsin&add=3ptb_benzamidine"


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out_dir = str(tmp_path_factory.mktemp("site") / "site")
    bake_static.bake(
        out_dir,
        molecules=["3ptb_trypsin", "3ptb_benzamidine"],
        reps=["cartoon", "sticks"],
        colors=["default", "chain"],
    )
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=out_dir)
    handler.log_message = lambda *args: None
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()


def _page(p, url):
    browser = p.chromium.launch()
    context = browser.new_context(viewport={"width": 1000, "height": 700})
    # (a phone asks the user for its motion sensors; here they are granted up front)
    context.grant_permissions(["clipboard-read", "clipboard-write", "accelerometer", "gyroscope", "magnetometer"])
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url, wait_until="networkidle")
    page.wait_for_function(f"() => {D} && !{D}.loading && Object.keys({D}.objects).length === 2", timeout=30000)
    page.evaluate("async () => { window.__three_for_tests__ = await import('three'); }")
    return browser, page, errors


def _same(value):
    """A state with every list sorted: sets of residues come back from a
    link in residue order, not in the order they were picked."""
    if isinstance(value, dict):
        return {k: _same(v) for k, v in value.items()}
    if isinstance(value, list):
        items = [_same(v) for v in value]
        return sorted(items, key=repr)
    return value


def _file_coords(path, name):
    with open(path) as f:
        line = next(l for l in f if l.startswith(("ATOM", "HETATM")) and l[12:16].strip() == name)
    return [float(line[30:38]), float(line[38:46]), float(line[46:54])]


def _records(text):
    return [l for l in text.splitlines() if l.startswith(("ATOM  ", "HETATM"))]


def test_pdb_holds_the_docked_pose_in_the_receptors_frame(site, tmp_path):
    with sync_playwright() as p:
        browser, page, errors = _page(p, site + PAIR)
        page.evaluate(f"() => {D}.crystalPose()")
        text = page.evaluate(f"() => {D}.pdbText()")
        records = _records(text)
        assert len(records) == 1630 + 9
        assert text.count("\nTER ") == 2 and text.rstrip().endswith("END")
        ben = [l for l in records if l[17:20] == "BEN"]
        assert len(ben) == 9 and all(l.startswith("HETATM") and l[72:76].strip() == "M2" for l in ben)
        # crystal pose: both halves exactly where the entry has them
        n1 = next(l for l in ben if l[12:16].strip() == "N1")
        assert [float(n1[30:38]), float(n1[38:46]), float(n1[46:54])] == pytest.approx(
            _file_coords("tests/fixtures/3ptb_benzamidine.pdb", "N1"), abs=1e-3
        )
        ca = next(l for l in records if l[12:16] == " CA " and l[22:26].strip() == "189")
        assert ca.startswith("ATOM  ") and l_seg(ca) == "M1"

        # moved: benzamidine's coordinates change, trypsin's do not
        page.evaluate(f"() => {D}.moveObject('3ptb_benzamidine', [2, -1, 0.5], [0, 0, 1], 30)")
        moved = page.evaluate(f"() => {D}.pdbText()")
        n1_moved = next(l for l in _records(moved) if l[17:20] == "BEN" and l[12:16].strip() == "N1")
        assert math.dist(
            [float(n1_moved[30:38]), float(n1_moved[38:46]), float(n1_moved[46:54])],
            _file_coords("tests/fixtures/3ptb_benzamidine.pdb", "N1"),
        ) > 1
        assert [l for l in _records(moved) if l[17:20] != "BEN"] == [l for l in records if l[17:20] != "BEN"]
        assert errors == []
        browser.close()

    # PyMOL reads it back: both molecules, every atom, bonds in benzamidine
    path = tmp_path / "docked.pdb"
    path.write_text(moved)
    with pymol2.PyMOL() as pm:
        pm.cmd.load(str(path), "docked")
        assert pm.cmd.count_atoms("docked") == 1639
        assert pm.cmd.count_atoms("docked and resn BEN") == 9
        assert pm.cmd.count_atoms("docked and segi M2") == 9
        assert len(pm.cmd.get_model("docked and resn BEN").bond) == 9


def l_seg(line):
    return line[72:76].strip()


def test_a_view_survives_the_link(site):
    with sync_playwright() as p:
        browser, page, errors = _page(p, site + PAIR)
        page.evaluate(f"() => {D}.crystalPose()")
        page.evaluate(f"() => {D}.moveObject('3ptb_benzamidine', [1, 0, 0], [0, 1, 0], 20)")
        atoms = page.evaluate("async () => (await (await fetch('baked/atoms/3ptb_trypsin.json')).json())")
        asp = next(a for a in atoms if a["resi"] == "189" and a["name"] == "OD1")
        his = next(a for a in atoms if a["resi"] == "57" and a["name"] == "CA")
        for atom in (asp, his):
            pos = page.evaluate(f"() => {D}.atomPosition('mol', {atom['index']})")
            page.evaluate(f"() => {D}.selectLocalPoint(...{pos})")
        page.evaluate(f"() => {D}.showRep('sticks')")
        page.evaluate(f"() => {D}.paint('#ff8c1a')")
        page.evaluate(f"() => {D}.clearSelection()")
        pos = page.evaluate(f"() => {D}.atomPosition('mol', {his['index']})")
        page.evaluate(f"() => {D}.selectLocalPoint(...{pos})")
        page.evaluate(f"() => {D}.setOpacity(2)")
        page.evaluate(f"() => {D}.setScheme('chain')")
        page.evaluate(f"() => {D}.clearSelection()")
        page.evaluate(f"() => {D}.setTool('distance')")
        n1 = page.evaluate("async () => (await (await fetch('baked/atoms/3ptb_benzamidine.json')).json()).find((a) => a.name === 'N1')")
        for obj, atom in (("mol", asp), ("3ptb_benzamidine", n1)):
            pos = page.evaluate(f"() => {D}.atomPosition('{obj}', {atom['index']})")
            page.evaluate(f"() => {D}.pickLocalPoint(...{pos})")
        page.evaluate(f"() => {{ {D}.stickZoom(-1, 0.5); }}")
        page.evaluate(
            "() => { const m = window.vrPymolDebug.model; m.rotateY(0.6); m.updateMatrixWorld(true); }"
        )
        page.fill("#bg-color", "#203040")
        page.dispatch_event("#bg-color", "input")
        page.wait_for_function(f"() => !{D}.loading", timeout=30000)
        state = page.evaluate(f"() => {D}.state")
        model = page.evaluate(f"() => {D}.modelTransform")
        measured = page.evaluate(f"() => {D}.measurements")
        link = page.evaluate(f"() => {D}.shareView(false)")
        assert "#view=" in link and len(link) < 2000
        browser.close()

        browser, page, errors2 = _page(p, link)
        page.wait_for_function(f"() => {D}.measurements.length === 1", timeout=30000)
        assert _same(page.evaluate(f"() => {D}.state")) == _same(state)
        assert page.evaluate(f"() => {D}.measurements")[0]["text"] == measured[0]["text"]
        again = page.evaluate(f"() => {D}.modelTransform")
        assert again["position"] == pytest.approx(model["position"], abs=1e-3)
        assert again["quaternion"] == pytest.approx(model["quaternion"], abs=1e-3)
        assert again["scale"] == pytest.approx(model["scale"], rel=1e-3)
        assert page.evaluate("() => '#' + window.vrPymolDebug.scene.background.getHexString()") == "#203040"
        assert page.evaluate(f"() => {D}.viewOnly") is False
        # it opens as a fresh start: nothing to undo
        assert page.evaluate(f"() => {D}.history")["canUndo"] is False
        assert errors == [] and errors2 == []
        browser.close()


def test_a_student_link_shows_but_does_not_change(site):
    with sync_playwright() as p:
        browser, page, errors = _page(p, site + PAIR)
        page.evaluate(f"() => {D}.crystalPose()")
        link = page.evaluate(f"() => {D}.shareView(true)")
        assert "#lock&view=" in link
        assert page.inner_html("#share-qr").startswith("<svg")  # a QR code for phones
        assert page.input_value("#share-link") == link
        state = page.evaluate(f"() => {D}.state")
        browser.close()

        browser, page, errors = _page(p, link)
        page.wait_for_function(f"() => {D}.viewOnly", timeout=30000)
        assert _same(page.evaluate(f"() => {D}.state")) == _same(state)
        # no side panel at all: the molecule, the "back" bar, and the way into VR
        assert page.is_visible("#student-bar")
        assert not page.is_visible("#controls")
        # (a desktop keeps three.js's WebXR button, not the phone one)
        assert page.evaluate(f"() => {D}.vrMode") != "phone"
        assert page.is_visible("#VRButton") and not page.is_visible("#phone-enter")
        # no menu, no undo, no selecting, no taking the molecules apart
        page.evaluate(f"() => {D}.toggleSequencePanel()")
        assert page.evaluate(f"() => {D}.sequencePanel.visible") is False
        page.evaluate(f"() => {D}.setControllerHand(1, 'left')")
        page.evaluate(
            f"() => {{ const c = {D}.controllers[1]; c.position.set(0, 1.2, -0.2); c.updateMatrix(); c.updateMatrixWorld(true); }}"
        )
        page.evaluate(f"() => {D}.onTriggerStart(1)")
        page.evaluate(f"() => {D}.onTriggerEnd(1)")
        page.evaluate(f"() => {D}.pollMenuButtons({{inputSources: [{{gamepad: {{buttons: [{{}}, {{}}, {{}}, {{}}, {{}}, {{pressed: true}}]}}, profiles: []}}]}})")
        page.evaluate(f"() => {D}.onGrabStart(1)")
        assert page.evaluate(f"() => {D}.objectGrabs") == []
        page.evaluate(f"() => {D}.onGrabEnd(1)")
        page.keyboard.press("Control+z")
        assert _same(page.evaluate(f"() => {D}.state")) == _same(state)
        # turning and zooming are allowed, and "back to the shared view" undoes them
        home = page.evaluate(f"() => {D}.modelTransform")
        page.evaluate(f"() => {D}.stickZoom(-1, 0.5)")
        assert page.evaluate(f"() => {D}.modelTransform")["scale"] > home["scale"] * 1.2
        page.click("#viewer-home")
        assert page.evaluate(f"() => {D}.modelTransform")["scale"] == pytest.approx(home["scale"], rel=1e-6)
        assert errors == []
        browser.close()


# The phone's sensor reading for a phone held sideways in a box (landscape,
# top of the phone to the left, so the screen reports a 90-degree turn),
# turned `yaw` degrees left and tilted `down` degrees down; computed with
# three.js, whose "ZXY" Euler order is the W3C device-orientation order.
LANDSCAPE_POSE = """async ([yaw, down]) => {
  const T = await import('three');
  const q = new T.Quaternion().setFromAxisAngle(new T.Vector3(0, 0, 1), T.MathUtils.degToRad(yaw))
    .multiply(new T.Quaternion().setFromAxisAngle(new T.Vector3(1, 0, 0), T.MathUtils.degToRad(90 - down)))
    .multiply(new T.Quaternion().setFromAxisAngle(new T.Vector3(0, 0, 1), Math.PI / 2));
  const e = new T.Euler().setFromQuaternion(q, 'ZXY');
  const deg = T.MathUtils.radToDeg;
  window.dispatchEvent(new DeviceOrientationEvent('deviceorientation',
    {alpha: (deg(e.z) + 360) % 360, beta: deg(e.x), gamma: deg(e.y)}));
}"""


def test_phone_view_looks_around_and_presses_buttons_by_gaze(site):
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 844, "height": 390}, is_mobile=True, has_touch=True)
        context.grant_permissions(["accelerometer", "gyroscope", "magnetometer"])
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        context.new_cdp_session(page).send(
            "Emulation.setDeviceMetricsOverride",
            {"width": 844, "height": 390, "deviceScaleFactor": 2, "mobile": True,
             "screenOrientation": {"type": "landscapePrimary", "angle": 90}},
        )
        page.goto(site + PAIR, wait_until="networkidle")
        page.wait_for_function(f"() => {D} && !{D}.loading && Object.keys({D}.objects).length === 2", timeout=30000)
        # a phone's "Enter VR" is the phone view's
        assert page.evaluate(f"() => {D}.vrMode") == "phone"
        assert page.is_visible("#phone-enter") and not page.is_visible("#VRButton")
        page.click("#phone-enter")
        page.wait_for_function(f"() => {D}.phoneView !== null")
        assert not page.is_visible("#phone-enter")
        assert not page.is_visible("#controls")

        def view():
            page.wait_for_timeout(100)
            return page.evaluate(
                f"""() => ({{
                    forward: {D}.phoneView.cameraForward,
                    up: new ({D}.camera.up.constructor)(0, 1, 0).applyQuaternion({D}.camera.quaternion).toArray(),
                }})"""
            )

        # whichever way the student faces at the start becomes "towards the molecule", level
        page.evaluate(LANDSCAPE_POSE, [70, 0])
        v = view()
        assert v["forward"] == pytest.approx([0, 0, -1], abs=1e-3)
        assert v["up"] == pytest.approx([0, 1, 0], abs=1e-3)
        # turning 30 degrees to the left turns the view with it, without rolling it
        page.evaluate(LANDSCAPE_POSE, [100, 0])
        v = view()
        assert math.degrees(math.atan2(-v["forward"][0], -v["forward"][2])) == pytest.approx(30, abs=0.5)
        assert v["up"] == pytest.approx([0, 1, 0], abs=1e-3)
        # looking 20 degrees down
        page.evaluate(LANDSCAPE_POSE, [70, 20])
        v = view()
        assert v["forward"] == pytest.approx([0, -math.sin(math.radians(20)), -math.cos(math.radians(20))], abs=1e-3)

        # look at "+ closer" and tap the screen (the box's lever)
        scale = page.evaluate(f"() => {D}.modelTransform.scale")
        page.evaluate(f"() => {D}.phoneLookAt('closer')")
        page.wait_for_function(f"() => {D}.phoneView.hover === 'closer'")
        page.evaluate("() => window.dispatchEvent(new PointerEvent('pointerup'))")
        assert page.evaluate(f"() => {D}.modelTransform.scale") == pytest.approx(scale * 1.25, rel=1e-3)

        # look at "turn" and keep looking: it presses itself every 1.5 s
        quaternion = page.evaluate(f"() => {D}.modelTransform.quaternion")
        page.evaluate(f"() => {D}.phoneLookAt('right')")
        page.wait_for_timeout(1800)
        turned = page.evaluate(f"() => {D}.modelTransform.quaternion")
        dot = abs(sum(a * b for a, b in zip(quaternion, turned)))
        angle = math.degrees(2 * math.acos(min(1, dot)))
        assert angle == pytest.approx(15, abs=0.5) or angle == pytest.approx(30, abs=0.5)

        page.evaluate(f"() => {D}.exitPhoneView()")
        assert page.evaluate(f"() => {D}.phoneView") is None
        assert page.is_visible("#controls")
        assert errors == []
        browser.close()


def test_a_student_on_a_phone_sees_the_molecule_and_enter_vr(site):
    with sync_playwright() as p:
        browser, page, errors = _page(p, site + PAIR)
        link = page.evaluate(f"() => {D}.shareView(true)")
        browser.close()

        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        context.grant_permissions(["accelerometer", "gyroscope", "magnetometer"])
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(link, wait_until="networkidle")
        page.wait_for_function(f"() => {D} && {D}.viewOnly && !{D}.loading", timeout=30000)
        assert not page.is_visible("#controls")
        assert page.is_visible("#student-bar") and page.is_visible("#phone-enter")
        # both fit on the screen without scrolling
        for selector in ("#student-bar", "#phone-enter"):
            box = page.locator(selector).bounding_box()
            assert 0 <= box["y"] and box["y"] + box["height"] <= 844 and box["x"] + box["width"] <= 390
        page.click("#phone-enter")
        page.wait_for_function(f"() => {D}.phoneView !== null")
        assert not page.is_visible("#student-bar")
        assert errors == []
        browser.close()
