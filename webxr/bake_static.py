"""Pre-bake a static (serverless) build of the WebXR viewer for GitHub Pages.

GitHub Pages can only serve files, and pymol-open-source can't run in a
browser -- so instead of exporting on demand like webxr/server.py does, this
runs the *same* real-PyMOL export pipeline (`rebuild_scene`) ahead of time
for a fixed grid of molecule x representation x color scheme, and writes
each result as its own compact .glb (see vr_pymol/glb_pack.py) next to a
copy of the frontend. The copied index.html gets a meta tag pointing at
`baked/manifest.json`, which switches the frontend to loading these files
instead of calling `/api/*`.

Per-molecule atom tables (`baked/atoms/<molecule>.json`) are written too, so
click-to-measure still works without a server: nearest-atom lookup and the
distance itself are plain Euclidean math on the same real PyMOL atom
coordinates `/api/pick` and `/api/distance` use.

The simulated electron density of each molecule is baked as one mesh of
line segments per contour level (`baked/density/<molecule>__<level>.glb`).

Usage:
    python -m webxr.bake_static [out_dir]              # everything; default out_dir: _site/
    python -m webxr.bake_static --keep _site 101d_dna  # add or redo some molecules, keep the rest
    python -m webxr.bake_static --density-only _site   # add or redo only the density, keep the rest
"""

import json
import multiprocessing
import os
import shutil
import sys
import time

from vr_pymol.glb_pack import has_geometry, lines_glb, pack_glb
from webxr import server

HERE = os.path.dirname(__file__)
DEFAULT_OUT = os.path.join(os.path.dirname(HERE), "_site")

MOLECULES = [
    "1crn", "caffeine", "1mbn", "1bna", "4hhb", "1lyz", "1gfl", "1le0",
    # two halves of one entry each, for docking practice (tools/split_complex.py)
    "3ptb_trypsin", "3ptb_benzamidine", "101d_dna", "101d_netropsin",
]

# One file per representation: the frontend loads each as its own layer and
# mixes them per residue in the browser, so no combinations are baked.
REPS = ["cartoon", "sticks", "ball_and_stick", "spheres", "lines", "ribbon", "surface"]

COLORS = list(server._COLOR_SCHEMES)

DENSITY_LEVELS = list(server.DENSITY_LEVELS)


def _slug(rep):
    return rep.replace("+", "-")


def _bake_density(molecule, baked_dir, levels):
    """The simulated density of one molecule, one file per contour level.
    Needs no VTK, so it is quick: about 2 s per level for hemoglobin."""
    server.rebuild_scene(molecule, server.DEFAULT_REP, export=False)
    session = server._get_session()
    for level in levels:
        points, segments = server.density_mesh(session, "mol", level)
        name = f"{molecule}__{level:.1f}.glb"
        if len(segments) == 0:
            print(f"density/{name} -- empty, skipped", flush=True)
            continue
        with open(os.path.join(baked_dir, "density", name), "wb") as f:
            f.write(lines_glb(points, segments))
        print(f"density/{name} ({len(segments)} segments)", flush=True)


def _bake_molecule(molecule, baked_dir, reps, colors, density_levels):
    """Every layer and table of one molecule, written into `baked_dir`.

    Runs in a process of its own (see `bake`): VTK opens an offscreen
    OpenGL window for every export and macOS does not fully release them,
    so after about 300 exports in one process each new window waits about
    45 s in the GPU driver before it opens.
    """
    _bake_density(molecule, baked_dir, density_levels)
    for rep in reps:
        for color in colors:
            start = time.time()
            server.rebuild_scene(molecule, rep, color=color)
            name = f"{molecule}__{_slug(rep)}__{color}.glb"
            if not has_geometry(server.GLTF_PATH):
                # Left out of the manifest; the frontend reports it.
                print(f"{name} -- empty, skipped", flush=True)
                continue
            pack_glb(server.GLTF_PATH, os.path.join(baked_dir, name))
            print(f"{name} ({time.time() - start:.1f}s)", flush=True)

    # The polar hydrogens PyMOL added, as overlay layers for the
    # representations that draw atoms.
    for rep in reps:
        if rep not in server.HYDROGEN_REPS:
            continue
        for color in colors:
            server.rebuild_scene(molecule, rep, color=color, hydrogens_only=True)
            if not has_geometry(server.GLTF_PATH):
                continue  # no N-H or O-H in this molecule
            pack_glb(server.GLTF_PATH, os.path.join(baked_dir, f"{molecule}__{_slug(rep)}__{color}__H.glb"))
    print(f"{molecule}: hydrogen layers done", flush=True)

    session = server._get_session()
    for folder, rows in (
        ("atoms", server.atom_table(session)),
        ("hydrogens", server.hydrogen_table(session)),
        ("hbonds", server.hbond_pairs(session)),
    ):
        with open(os.path.join(baked_dir, folder, f"{molecule}.json"), "w") as f:
            json.dump(rows, f, separators=(",", ":"))


def _manifest(baked_dir, reps, colors):
    """The manifest for whatever has been baked into `baked_dir`: every
    molecule with an atom table, and every layer file there."""
    molecules = sorted(
        (name[: -len(".json")] for name in os.listdir(os.path.join(baked_dir, "atoms"))),
        key=lambda m: (MOLECULES.index(m) if m in MOLECULES else len(MOLECULES), m),
    )
    rep_of_slug = {_slug(rep): rep for rep in reps}
    files = {}
    for name in sorted(os.listdir(baked_dir)):
        if not name.endswith(".glb"):
            continue
        parts = name[: -len(".glb")].split("__")
        molecule, slug, color = parts[:3]
        if molecule not in molecules or slug not in rep_of_slug or color not in colors:
            continue
        hydrogens = len(parts) == 4 and parts[3] == "H"
        files[f"{molecule}|{rep_of_slug[slug]}|{color}{'|H' if hydrogens else ''}"] = f"baked/{name}"
    density = {}
    density_dir = os.path.join(baked_dir, "density")
    for name in sorted(os.listdir(density_dir)) if os.path.isdir(density_dir) else []:
        molecule, _, level = name[: -len(".glb")].rpartition("__")
        if name.endswith(".glb") and molecule in molecules:
            density[f"{molecule}|{level}"] = f"baked/density/{name}"
    return {
        "molecules": molecules,
        "reps": reps,
        "colors": colors,
        "files": files,
        # "<molecule>|<level in sigma, one decimal>" -> mesh of line segments
        "density": {"levels": sorted({float(key.rpartition("|")[2]) for key in density}), "files": density},
        "atoms": {m: f"baked/atoms/{m}.json" for m in molecules},
        "hbonds": {m: f"baked/hbonds/{m}.json" for m in molecules},
        "hydrogens": {m: f"baked/hydrogens/{m}.json" for m in molecules},
    }


def bake(out_dir, molecules=MOLECULES, reps=REPS, colors=COLORS, keep=False,
         density_levels=DENSITY_LEVELS, density_only=False):
    """Bake `molecules` into `out_dir`. With `keep`, molecules already baked
    there stay (the page itself is copied afresh), so a bake can be
    completed or extended without redoing everything. With `density_only`
    (which implies `keep`), only the density of `molecules` is baked, into a
    build that already has their layers and tables."""
    keep = keep or density_only
    if os.path.exists(out_dir) and not keep:
        shutil.rmtree(out_dir)
    shutil.copytree(server.STATIC_DIR, out_dir, dirs_exist_ok=True)
    index_path = os.path.join(out_dir, "index.html")
    with open(index_path) as f:
        html = f.read()
    marker = '<meta name="vrpymol-static-manifest" content="./baked/manifest.json" />'
    html = html.replace("</head>", f"  {marker}\n</head>", 1)
    with open(index_path, "w") as f:
        f.write(html)
    baked_dir = os.path.join(out_dir, "baked")
    for folder in ("atoms", "hbonds", "hydrogens", "density"):
        os.makedirs(os.path.join(baked_dir, folder), exist_ok=True)
    # Pages runs Jekyll by default, which skips some paths; nothing here needs it.
    open(os.path.join(out_dir, ".nojekyll"), "w").close()

    # One fresh process per molecule ("spawn": a new interpreter, so a new
    # set of OpenGL contexts), each running the export on its main thread as
    # VTK on macOS requires.
    context = multiprocessing.get_context("spawn")
    for i, molecule in enumerate(molecules, 1):
        print(f"[{i}/{len(molecules)}] {molecule}", flush=True)
        with context.Pool(processes=1) as pool:
            if density_only:
                pool.apply(_bake_density, (molecule, baked_dir, density_levels))
            else:
                pool.apply(_bake_molecule, (molecule, baked_dir, reps, colors, density_levels))

    manifest = _manifest(baked_dir, reps, colors)
    with open(os.path.join(baked_dir, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    return manifest


if __name__ == "__main__":
    args = sys.argv[1:]
    keep = "--keep" in args
    density_only = "--density-only" in args
    args = [a for a in args if a not in ("--keep", "--density-only")]
    out = args[0] if args else DEFAULT_OUT
    bake(out, molecules=args[1:] or MOLECULES, keep=keep, density_only=density_only)
