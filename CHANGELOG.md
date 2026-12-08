# Changelog

Version numbers follow [Semantic Versioning](https://semver.org). While the major version is 0, any release may change behaviour.

## [Unreleased]

### Added
- Docking: a second molecule moves as a rigid body of its own. With "1 + 2", the right grip moves molecule 1 (the first molecule loaded, so the hand that held it before docking keeps it) and the left grip molecule 2, each turning about its own centre. Polar contacts (N/O within 3.5 Å) and clashes (van der Waals overlap of 0.6 Å or more) between them are found and drawn live; for two halves of one PDB entry, the RMSD from the crystal pose is shown and "crystal pose" restores it.
- Atoms in a clash between molecules 1 and 2 turn red in every representation while they clash.
- Menu rows to add and remove molecules inside the headset, choose molecules 1 and 2, and switch the grips between the whole scene and one molecule per hand. A docking section in the side panel, with Shift+drag and Shift+Alt+drag to move and turn a molecule on desktop.
- Fixtures `3ptb_trypsin`, `3ptb_benzamidine`, `101d_dna` and `101d_netropsin`, made by `tools/split_complex.py`.
- The hosted build can load additional molecules.
- `/api/layer` takes `object=` to export one object.
- A link can open a scene: `?molecule=3ptb_trypsin&add=3ptb_benzamidine`.

- Save coordinates as a PDB file, with every molecule where it was moved, in the frame of molecule 1.
- Share a view as a link (and QR code) that holds the molecules, their poses, representations, colours, opacity, H-bonds, measurements, zoom and orientation. Student links are view only: walk around, turn and zoom, but change nothing.
- A phone view for cardboard viewers: side-by-side stereo turned by the motion sensors, with gaze buttons to turn, zoom and return to the shared view.
- "Enter VR" chooses by device: WebXR on a headset, the phone view on any phone. A student link on a phone shows only the molecule, "back to the shared view" and "Enter VR".
- The atom table carries B-factor, occupancy, HETATM flag and alternate location.
- Electron density, simulated from the model by PyMOL (`map_new`, then `isomesh`), drawn as a mesh of lines around the selection or around everything, at 1.0, 1.5, 2.0 or 3.0σ. `/api/density` serves it; the static build bakes one file per molecule and level, and `bake_static --density-only` adds it to an existing build.

### Fixed
- A molecule held in one hand trailed the hand by one frame (11 to 14 ms on a Quest): the controller's pose was read before three.js had updated it for the frame. Two-hand scaling had the same delay.

### Changed
- While a molecule is held, the menu board's contact readout waits for the release (the label above molecule 2 stays live), so the large board texture is not redrawn during the motion.
- The static bake runs each molecule in a fresh process (a VTK/OpenGL context leak made exports stall after about 300 in one process); `--keep` adds molecules to an existing build.
- Each object is drawn from its own layers, so selection markers and hydrogen bonds ride with their molecule, and distances, angles and dihedrals between two molecules follow both and update their labels while a molecule is moved.
- The server keeps added objects in their file's coordinates; the page places them side by side.
- Hydrogen bonds from PyMOL are shown within each molecule only.
- Undo covers molecule moves.

## [0.1.0] - 2026-12-02

First numbered version. It records the viewer as of 2026-11-17.

- PyMOL-open-source, run headless, exports each representation as VRML2, which is converted to glTF and drawn with three.js over WebXR.
- Representations: cartoon, sticks, ball and stick, spheres, lines, ribbon, nonbonded, nb_spheres, surface, mesh and dots, shown per residue and combined freely.
- Coloring schemes (element, chain, rainbow, secondary structure, B-factor), solid paint, and four opacity levels, per residue.
- Residue selection by pointing or from the sequence; named groups.
- Distance, angle and dihedral measurement.
- Polar hydrogens added by PyMOL; hydrogen bonds from PyMOL's polar contacts.
- Undo and redo.
- VR controls: grab and two-hand scale with the grips, thumbstick zoom, a menu board. Hand tracking is ignored.
- Live server: additional objects and NMR states. Static build for GitHub Pages.
