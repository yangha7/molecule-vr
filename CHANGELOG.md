# Changelog

Version numbers follow [Semantic Versioning](https://semver.org). While the major version is 0, any release may change behaviour.

## [Unreleased]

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
