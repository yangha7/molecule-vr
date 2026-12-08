# VR PyMOL (Python / WebXR)

VR PyMOL displays molecular structures in virtual reality (VR) in a web browser, using geometry, colors and hydrogen bonds computed by [pymol-open-source](https://github.com/schrodinger/pymol-open-source). It is intended for researchers and teachers who know PyMOL and want to inspect a structure — select residues, mix representations, measure, show hydrogen bonds — on a Meta Quest headset or a desktop browser, without a tethered PC or a native application.

The viewer runs on WebXR, the browser interface to VR devices, so the headset needs only its built-in browser.

## Hosted build

A build that needs no installation is published with GitHub Pages:

- This fork: <https://yangha7.github.io/molecule-vr/>
- Upstream: <https://anpigzhao-jpg.github.io/vrpymol-python/> (as of 2026-11-12 this serves an earlier version without selection, the menu, or the tools described below)

Open the address in the Meta Quest Browser and choose "Enter VR", or open it in a desktop browser. The hosted build offers eight bundled structures and seven representations; see [Static build](#static-build) for what it omits.

## Installation

The live server requires [conda](https://docs.conda.io) (for example through miniforge). The commands below were used on macOS 15; nothing in them is specific to macOS except the Homebrew line.

```bash
brew install --cask miniforge
conda create -n vrpymol -c conda-forge pymol-open-source python=3.11
conda activate vrpymol
pip install vtk numpy flask cryptography pytest pygltflib playwright
playwright install chromium   # only needed to run the test suite
```

Versions in the development environment: Python 3.11.18, pymol-open-source 3.1.0, VTK 9.7.2, Flask 3.1.3, NumPy 2.4.6, Playwright 1.65.0, pytest 9.2.0, three.js r180 (vendored in `webxr/static/vendor/`).

## Running the server

```bash
conda activate vrpymol
python -m webxr.server
```

Expected output (the address is that of the machine running the server):

```
 * WebXR needs HTTPS: open https://192.168.1.20:8420 on the headset
 * Serving Flask app 'server'
 * Debug mode: off
WARNING: This is a development server. Do not use it in a production deployment. Use a production WSGI server instead.
 * Running on all addresses (0.0.0.0)
 * Running on https://127.0.0.1:8420
 * Running on https://192.168.1.20:8420
Press CTRL+C to quit
```

Open the printed address in the headset's browser, with the headset on the same network as the server, accept the certificate warning, and choose "Enter VR". The same address works in a desktop browser. WebXR is only available to pages served over HTTPS, so the server generates a self-signed certificate on first run (`webxr/dev_cert.py`); the warning is expected. Set the `PORT` environment variable to use a port other than 8420.

## Using the viewer

Every menu action applies to the **selected residues**, or to the **whole molecule when nothing is selected**. The first line of the menu states which of the two is in effect.

### Controllers

| Input | Action |
| --- | --- |
| Trigger, on the molecule | Use the active pointer tool: select the residue under the ray, or pick an atom for a measurement |
| Trigger, on the menu | Press a button; press a residue letter, or hold and sweep for a range |
| Grip | Grab the molecule: one hand moves and rotates, two hands scale and rotate. With two molecules and "1 + 2" chosen: the right grip moves molecule 1, the left grip molecule 2 (see [Docking](#docking)) |
| Thumbstick forward / back | Zoom in / out about the center of the molecule |
| A (right hand) or X (left hand) | Show or hide the menu |
| B (right hand) or Y (left hand) | Undo the last change |

Hand tracking is not supported. With the controllers put down, the headset would offer each hand as a pointer whose pinch acts as the trigger, but a hand has no grip, thumbstick or buttons, so only part of the viewer would respond. Hands are therefore ignored, their rays are hidden, and the menu asks for the controllers.

### Menu

The menu is a board that floats below the molecule in VR and is a pop-out panel on desktop ("show menu and sequence").

| Row | Buttons |
| --- | --- |
| top right | undo, redo |
| show | one button per representation, "H atoms", "h-bonds", "density" |
| hide | the same, plus "everything" |
| select and tool (one row) | select: all, invert, none. tool: select, distance, angle, dihedral, clear measurements |
| colour | coloring schemes (element, chain, rainbow, secondary structure, B-factor); nine solid colors; reset |
| opacity | 100%, 75%, 50%, 25%; then "density at": the contour level of the density, 1.0σ, 1.5σ, 2.0σ, 3.0σ |
| groups | save, rename, delete; one button per saved group |
| objects | `<` and `>` choose a molecule, "add" loads it beside what is loaded; one "remove" button per added molecule |
| hands | (two or more molecules) together, 1 + 2, swap 1/2, contacts, start pose, crystal pose |
| 1 right, 2 left | (two or more molecules) which molecule each hand moves; below them, the contact readout |
| sequence | one bar per chain, which folds or unfolds its sequence and carries a "select" button for the whole chain; only the first chain starts unfolded |

On desktop the side panel offers the same controls, and additionally the molecule, additional objects, state (frame), cartoon detail, stick radius, sphere scale, and background color. Dragging orbits; a click without dragging uses the pointer tool. Ctrl/Cmd+Z and Ctrl/Cmd+Shift+Z undo and redo.

### Docking

A second molecule can be loaded and moved against the first, one molecule in each hand. Neither has to be small: the two can be a protein and a ligand, or two macromolecules.

1. Load the first molecule, then add the second (menu row "objects", or "additional objects" in the side panel). It is placed to the right of the first.
2. The menu row "1 right" names molecule 1 and "2 left" names molecule 2; the newest molecule starts as molecule 2. With "1 + 2" (chosen automatically when a second molecule is added), the right grip moves molecule 1 and the left grip moves molecule 2, wherever the rays point. A held molecule follows the hand and turns as the hand turns, about its own centre. "together" gives the grips back to moving the whole scene.
3. While either molecule moves, the page checks every heavy atom of molecule 2 against molecule 1 and draws:
   - **polar contacts** (green dashes): an N or O of one molecule within 3.5 Å of an N or O of the other, the candidates for hydrogen bonds and salt bridges. Distance only, without PyMOL's angle test.
   - **clashes**: two atoms whose van der Waals spheres overlap by 0.6 Å or more (UCSF Chimera's cutoff), or by 1.0 Å or more for an N/O pair. Both atoms turn red in every representation they are drawn in (a cartoon turns red where its residue's Cα clashes), over their scheme and paint, and a thin red rod drawn through everything joins them. They take their colour back as soon as they are clear.

   The readout, for example `6 polar contacts · no clashes · RMSD 0.00 Å`, floats above molecule 2 and is shown in the menu and the side panel. Waters, hydrogens and metal ions are not checked.
4. "start pose" puts both molecules back where they were placed. Each release of a grip is one undo step.

Where both molecules are halves of one PDB entry (the fixtures named `<entry>_<part>`), the readout adds the root-mean-square deviation (RMSD) of the smaller one from its crystal position relative to the other, and "crystal pose" shows that position. For benzamidine in trypsin (`3ptb_trypsin`, `3ptb_benzamidine`), the crystal pose gives six polar contacts, among them the salt bridge from the amidine N1 and N2 to Asp189 OD1 (2.92 Å) and OD2 (2.87 Å).

A link can open a docking example ready to go: add `?molecule=<first>&add=<second>` to the address, for example `https://yangha7.github.io/molecule-vr/?molecule=3ptb_trypsin&add=3ptb_benzamidine` or `?molecule=101d_dna&add=101d_netropsin`. `add` takes several molecules, separated by commas.

On desktop, Shift+drag on a molecule moves it in the plane of the screen and Shift+Alt+drag turns it; the side panel's "docking" section offers the same choices as the menu.

### Saving and sharing (for teaching)

The side panel's "save and share" section:

- **link for students (view only)**: copies a link, and shows it with a QR code to put on a slide. The link holds the whole view, compressed after `#view=`: the molecules and where each has been moved, what is shown in which representation, colours, opacity, hydrogens, H-bonds, measurements, zoom and orientation, and the background. Nothing is stored anywhere, so the link keeps working, also on the hosted build. A student who opens it sees only the molecule, a "back to the shared view" button and "Enter VR"; they can walk around, turn and zoom the whole scene, but cannot change anything: there is no side panel or menu, no selecting or measuring, no moving single molecules and no undo.
- **link to keep editing**: the same view without the lock, to continue from later. In the headset, the menu's "save view" button puts this link in the address bar.
- **save coordinates (PDB)**: downloads every loaded molecule where it now is, in the frame of molecule 1 (or of the first molecule) as its own file has it. After a docking, the receptor keeps its coordinates and the ligand is where it was put. Each molecule is a segment (`M1`, `M2`, ...), listed in `REMARK` lines. The hydrogens PyMOL added are not written.
- **phone VR box (side-by-side view)**: see below.

A view of a protein and a ligand with a few residues as sticks and a measurement makes a link of about 500 characters.

### Phones and cardboard viewers

Safari on iPhone has no WebXR. Chrome on Android does enter WebXR with a cardboard viewer (checked on a phone, 2026-12-04), and corrects for lens distortion there, but its WebXR view would give a view-only student no way to turn or zoom. The page therefore has a phone mode of its own, used on every phone, which the phone's "Enter VR" button opens; on a headset the same button enters WebXR, and on a computer "phone VR box" in the side panel previews the phone mode. In it, the scene is drawn twice, side by side, one image per eye, and the phone's motion sensors turn the view as the head turns. On an iPhone the browser first asks for access to the motion sensors.

A phone tracks rotation only, not position: a student looks around but cannot walk around or lean in. Instead, a ring of buttons floats below the molecule: turn left, closer, back to the teacher's view, further, turn right, exit. A button is pressed by looking at it (the dot in the middle of the view) and tapping the screen, which the lever of most cardboard viewers does, or by keeping the dot on it for 1.5 s; held there, it keeps pressing every 1.5 s. Without a viewer, the phone shows the normal page, where one finger turns the molecule and two fingers zoom.

### Example: the hydrogen bonds of a base pair

1. Choose the molecule `1bna` (a B-DNA dodecamer).
2. Unfold chain B in the menu. Select G4 in chain A and C21 in chain B, by pointing at them or pressing their letters.
3. Press show → ball+stick, then hide → cartoon.
4. Press show → H atoms, then show → h-bonds.

The pair is drawn with its polar hydrogens and three dashed hydrogen bonds: N1–H···N3 (1.75 Å), N2–H···O2 (1.82 Å) and N4–H···O6 (1.62 Å), each measured from the hydrogen to the acceptor. An A–T pair treated the same way shows two.

## Features

**Selection**
- By pointing at the molecule, or from the sequence. The selection is the residue, as in PyMOL's default selection mode.
- Selected atoms are marked in pink, and the selection is written as a PyMOL expression, for example `chain A and resi 6-18`.
- Named groups store a selection for later recall, as PyMOL's named selections do. Names are limited to letters, digits and underscores, and 16 characters. In VR, "rename" focuses a text field so that the Meta Quest Browser opens its system keyboard (Quest Browser 26.1 or later).

**Representations**
- Cartoon, sticks, ball and stick, spheres, lines, ribbon, nonbonded, nb_spheres, surface, mesh and dots.
- Representations combine, and each can be shown for some residues only: sticks for a binding site and cartoon elsewhere, for instance.
- Ball and stick is PyMOL's sticks and spheres exported together with a stick radius of 0.11 Å and spheres at 0.25 times the van der Waals radius. These sizes follow the [DNA_Builder](https://github.com/yangha7/DNA_Builder) viewer.

**Color and opacity**
- Five schemes, each a PyMOL command: element (PyMOL's default atom colors), chain (`util.cbc`), rainbow from N to C terminus (`util.chainbow`), secondary structure (`util.cbss`), and B-factor (`cmd.spectrum`).
- A scheme can be applied to selected residues while the rest keep another.
- A solid color can be painted over the scheme and removed again.
- Residues can be drawn at 100%, 75%, 50% or 25% opacity.

**Hydrogens and hydrogen bonds**
- The bundled structures contain no hydrogens. When a structure is loaded, PyMOL adds the polar ones, those bonded to nitrogen or oxygen, with `h_add`. Waters are excluded.
- "H atoms" shows these hydrogens on sticks, ball and stick, lines or spheres.
- Hydrogen bonds are the result of PyMOL's "find polar contacts" (`cmd.distance` with `mode=2`), with waters excluded. Each is drawn as a dashed line, from the hydrogen to the acceptor when the donor's hydrogens are shown and between the two heavy atoms otherwise.
- Only bonds within one molecule are taken from PyMOL, since PyMOL finds them where the molecules are in their files and the page moves molecules. Between the two molecules being docked, the page's own polar contacts take their place.

**Electron density (simulated)**
- "density" draws an electron density map as a mesh of lines, as PyMOL's `isomesh` does, around the selected residues or around everything. A piece of mesh belongs to the residue of the atom nearest to it, so showing the density of a binding site shows the mesh around those residues only, as `carve` does in PyMOL.
- The map is not experimental. PyMOL calculates it from the model (`map_new`, Gaussian atoms with their B-factors, at 2.0 Å resolution on a 0.7 Å grid), so it shows what the density of a perfect model would look like, and it fits every atom. Atoms whose file gives no B-factor are given 20 Å² for the map.
- The contour level is one setting for the whole scene: 1.0, 1.5, 2.0 or 3.0σ, where σ is the standard deviation of the map over the box around the molecule.
- The mesh moves with its molecule, is ignored by the pointer, and is covered by undo and by shared links.

**Measurement**
- Distance (two atoms, in Å), angle (three atoms, in degrees) and dihedral (four atoms, in degrees, International Union of Pure and Applied Chemistry sign convention).
- Values agree with PyMOL's `get_distance`, `get_angle` and `get_dihedral` to within 0.002 in the test suite.
- Measurements follow their atoms when a molecule is moved: a distance, angle or dihedral that spans two molecules updates its value and its label every frame while either is held.
- While a measuring tool is active, the atom under the controller's ray is highlighted before it is picked. Only atoms of residues that are drawn can be picked; a residue shown only as cartoon offers its Cα.

**Undo and redo**
- Cover the selection, shown representations, coloring, opacity, hydrogens, hydrogen bonds, density and its contour level, groups, measurements, and where each molecule has been moved.
- One button press, trigger pull, sweep or grip release is one step.
- Do not cover the view (grab of the whole scene, zoom) or the set of loaded molecules; loading or removing a molecule starts a new history.

**Live server only**
- States of a multi-state structure, such as the 20 models of the nuclear magnetic resonance (NMR) structure `1le0`.
- Cartoon detail (flat sheets, smooth loops), stick radius, and sphere scale.

## How it works

```
pymol-open-source (headless) → VRML2 (.wrl) → VTK → glTF → three.js (WebXR)
```

PyMOL runs without a window and writes each representation as a Virtual Reality Modeling Language 2 (VRML2) file, which keeps spheres and cylinders as primitives and cartoons and surfaces as meshes. The Visualization Toolkit (VTK) reads that file, batches the primitives, and writes GL Transmission Format (glTF), which three.js loads in the browser.

Each representation, under each coloring scheme, is a separate **layer**. The browser assigns every triangle of a layer to a residue, using the atom table, and draws only the triangles of the residues that are shown in that representation, colored by that scheme. This is what allows representations, schemes, paint and opacity to differ between residues without asking PyMOL for a new export, and therefore in the hosted build.

Computed by PyMOL: the shape and size of every representation, all scheme colors, the positions of added hydrogens, the hydrogen-bond list, and the density map and its contours.

The density takes a shorter route. PyMOL's VRML2 export writes each piece of the mesh as a cylinder with a sphere at each end, which as triangles would be millions for a large protein. The server reads the two end points of every cylinder from the file and sends them as line segments, which a headset draws easily: hemoglobin at 1.0σ is 264,000 segments in a 4 MB file, contoured and converted in about 2 s.

Computed in the browser: which triangles and mesh segments belong to which residue, per-residue visibility, paint, opacity, smooth-shading normals, selection markers, measurement values and labels, and hydrogen-bond dashes.

## Data and interfaces

**Input.** Structures are Protein Data Bank (PDB) format files in `tests/fixtures/`, named `<id>.pdb`. Coordinates are in Å, and exported geometry is in the same frame as the file.

| Id | Structure | Atom records |
| --- | --- | --- |
| `1crn` | Crambin | 327 |
| `caffeine` | Caffeine | 24 |
| `1mbn` | Myoglobin, with heme | 1260 |
| `1bna` | B-DNA dodecamer | 566 |
| `4hhb` | Human deoxyhemoglobin, four chains, with hemes | 4779 |
| `1lyz` | Hen egg-white lysozyme | 1102 |
| `1gfl` | Green fluorescent protein, two chains | 3950 |
| `1le0` | Tryptophan zipper 1, NMR, 20 models | 4400 |
| `3ptb_trypsin` | Bovine beta-trypsin with its calcium ion, from 3PTB | 1630 |
| `3ptb_benzamidine` | Benzamidine, the inhibitor bound in 3PTB | 9 |
| `101d_dna` | DNA dodecamer CGCGAATTCGCG (one C is 5-bromo-C) with a magnesium ion, from 101D | 489 |
| `101d_netropsin` | Netropsin, the minor-groove binder bound in 101D | 31 |

The last four are the two halves of PDB entries 3PTB and 101D, waters removed, made with `tools/split_complex.py` (the commands are in its docstring). Each half keeps the entry's coordinates.

**Server endpoints.** All return JavaScript Object Notation (JSON) unless noted.

| Endpoint | Returns |
| --- | --- |
| `GET /api/scene?molecule=&export=0&...` | Loads a molecule or updates display settings; returns the loaded objects and settings |
| `GET /api/layer?rep=&color=&h=&object=` | glTF of one representation under one coloring scheme; `h=1` returns only the added hydrogens; `object` limits it to one loaded object (the page asks per object). Status 404 when PyMOL draws nothing for that representation, or for an unknown object |
| `GET /api/atoms` | Atom table: `object`, `index`, `name`, `resn`, `resi`, `chain`, `element`, `coord` (`[x, y, z]` in Å, three decimals), and for writing PDB files `b`, `q` (occupancy), `het` (1 for a HETATM record) and `alt`. Added hydrogens are not included |
| `GET /api/hydrogens` | Added hydrogens, in the same format plus `parent`, the `index` of the bonded N or O |
| `GET /api/density?object=&level=` | Binary glTF (`.glb`) of the simulated density of one object as line segments, contoured at `level` σ (0.2 to 10, default 1.0), in the object's file frame, in Å. Status 404 for an unknown object or when nothing reaches that level |
| `GET /api/hbonds` | Rows `[object_a, index_a, object_b, index_b, hydrogen]`. `a` and `b` are the heavy atoms; where PyMOL reported the bond through a hydrogen, `a` is the donor and `hydrogen` is that hydrogen's `index`, otherwise `hydrogen` is null |
| `GET`, `POST /api/objects`, `DELETE /api/objects/<name>` | List, add or remove additional objects. An added object keeps its file's coordinates; the page places it |
| `GET /api/pick`, `GET /api/distance` | Nearest atom to a point, and the distance between two atoms. Retained for other clients; the page no longer calls them |

**Static build files.** `baked/manifest.json` lists the molecules, representations and schemes, and maps `"<molecule>|<rep>|<scheme>"`, with a `|H` suffix for hydrogen layers, to a binary glTF (`.glb`) file with positions quantized to 16-bit integers. `baked/atoms/`, `baked/hydrogens/` and `baked/hbonds/` hold one JSON file per molecule in the formats above. `manifest.json` also lists, under `density`, the contour levels and one `.glb` file of line segments per molecule and level (`baked/density/<molecule>__<level>.glb`).

## Static build

PyMOL cannot run in a browser, so the hosted build is produced ahead of time. `webxr/bake_static.py` exports every bundled molecule in seven representations (cartoon, sticks, ball and stick, spheres, lines, ribbon, surface) under the five coloring schemes, together with the hydrogen layers, the per-molecule tables, and the simulated density at four contour levels. 

```bash
python -m webxr.bake_static     # writes _site/
./webxr/publish_pages.sh        # replaces the gh-pages branch of the origin remote with _site/
```

`python -m webxr.bake_static --density-only _site` adds or redoes only the density in an existing build, which takes under a minute for the 12 molecules.

Each molecule is baked in a process of its own: VTK opens an offscreen OpenGL window for every export, and macOS does not fully release them, so in one long-running process each export began to stall for about 45 s after some 300 of them. `python -m webxr.bake_static --keep _site <molecule> ...` bakes some molecules into an existing build without redoing the rest. The current build is 12 molecules, 590 layer files and 48 density files, 830 MB in all.

A bake followed by an upload has taken under 10 min on the development machine. The script replaces the `gh-pages` branch with a single commit each time, because the baked files are large and can be regenerated.

The hosted build omits what needs PyMOL at view time: the nonbonded, nb_spheres, mesh and dots representations, NMR states, and the cartoon and size settings. Additional objects, and so docking, work: the page keeps the list of objects itself and loads each molecule's baked files.

## Testing

```bash
python -m pytest -q
```

Expected output, with a run time of about 3 min on the development machine:

```
116 passed in 188.98s (0:03:08)
```

The tests use pymol-open-source itself, without mocks, and drive the page in headless Chromium through Playwright. VR input is exercised in two ways: by calling the page's controller handlers directly, and, in `tests/test_static_site.py`, through Meta's Immersive Web Emulation Runtime, which presents an emulated Quest 3 to the page. That test downloads the emulator from esm.sh and therefore needs network access.

## Project layout

- `pymol_bridge/` — wrapper around a headless PyMOL session; VRML2 export.
- `vr_pymol/` — VRML2 parsing, VTK mesh batching, glTF export, `.glb` packing.
- `webxr/server.py` — Flask server and the PyMOL operations behind each endpoint.
- `webxr/static/` — the page (`index.html`, `app.js`) and vendored three.js; no build step.
- `webxr/bake_static.py`, `webxr/publish_pages.sh` — the static build and its publication.
- `tools/split_complex.py` — splits a PDB entry into the two fixture files used for docking.
- `tests/` — pytest suite and the PDB fixtures.

## Known limitations

- **Physical headset.** [TK: confirm controller mapping, menu legibility, the system keyboard, and one-molecule-per-hand docking on a physical Meta Quest headset.] To date the VR interaction has been verified only in headless Chromium and the Quest 3 emulator, which provides no system keyboard.
- **Phone view.** It has been checked in an emulated phone in Chromium, not yet on a real phone in a cardboard viewer. It draws the two images without correcting for the viewer's lens distortion, so the edges of the view look curved through cheap lenses; the middle, where the molecule is, is little affected.
- **Long views.** A view with many residues in different representations or colours makes a longer link and a denser QR code, which is harder to scan from a projected slide.
- **Docking is rigid.** Molecules move as rigid bodies; no bond rotates and no side chain moves. Contacts and clashes are geometric checks, not an energy or a docking score.
- **Cut edges.** Where a cartoon, ribbon or surface is shown for some residues only, its edge follows triangle boundaries and is slightly ragged; PyMOL would draw an end cap.
- **Bonds across a boundary.** Under a scheme that gives both atoms of a bond one color, PyMOL exports the bond as a single cylinder, which appears half drawn where only one of its two residues is shown.
- **Rotatable hydrogens.** PyMOL places the hydrogens of hydroxyl groups (serine, threonine, tyrosine) in a generic orientation, not toward a hydrogen-bond partner. Backbone and nucleobase N–H hydrogens are determined by geometry and are not affected.
- **Waters.** They receive no hydrogens and are excluded from the hydrogen-bond list.
- **Hydrogen-bond counts.** They are PyMOL's polar contacts and include weak ones: some G–C pairs show a fourth contact, and the longest hydrogen-to-acceptor distance in crambin is 2.78 Å.
- **Density is simulated.** The map is calculated from the model, not from diffraction data, so it cannot show what a real map shows: disorder, missing or wrongly placed atoms, or difference density. Maps read from files are not supported yet.
- **Density line width.** Browsers draw lines one pixel wide whatever the zoom, so the mesh looks finer in a headset than in PyMOL.
- **Density levels in the hosted build.** Only the four baked levels are available there; the live server's endpoint accepts any level, but the page offers the same four.
- **Opacity.** See-through triangles are not depth sorted, so overlapping see-through surfaces can look uneven from some directions.
- **Sphere outlines.** Atoms are exported as triangle meshes. They are shaded smooth, but the outline of a sphere is a polygon and can be seen as such at close range.
- **Labels.** PyMOL's atom and residue labels are not written by its VRML2 export and are not available.
- **Persistence.** The selection, groups and all display state are held in the page and are lost when it is reloaded.
- **Sequence length.** The menu does not scroll in VR; long chains are drawn with smaller letters, which are harder to hit with a controller ray.
- **Download size.** Layers are fetched when first shown. The sphere and ball-and-stick layers of the two largest structures (`4hhb`, `1gfl`) are 8–12 MB each.
- **Platform.** The project targets WebXR browsers. It does not produce a standalone headset application.
