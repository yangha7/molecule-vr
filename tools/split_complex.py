"""Split a PDB entry into two fixture files for docking practice.

Both halves keep the entry's own coordinates, so the viewer can tell how far
a docked pose is from the crystal pose. Waters are dropped from both: they
fill binding sites and would be reported as clashes.

Usage:
    python tools/split_complex.py ENTRY.pdb PART2_SELECTION OUT1.pdb OUT2.pdb

Part 1 is everything that is not water and not PART2_SELECTION. The fixtures
in tests/fixtures were made with:

    python tools/split_complex.py 3ptb.pdb "resn BEN" \
        tests/fixtures/3ptb_trypsin.pdb tests/fixtures/3ptb_benzamidine.pdb
    python tools/split_complex.py 101d.pdb "resn NT" \
        tests/fixtures/101d_dna.pdb tests/fixtures/101d_netropsin.pdb

where 3ptb.pdb and 101d.pdb are https://files.rcsb.org/download/3PTB.pdb and
https://files.rcsb.org/download/101D.pdb.
"""

import os
import sys

import pymol2


def split(entry_path, part2_selection, out1, out2):
    with pymol2.PyMOL() as p:
        cmd = p.cmd
        cmd.feedback("disable", "all", "everything")
        cmd.load(entry_path, "entry")
        cmd.remove("solvent")
        cmd.remove("not alt ''+A")  # first alternate conformation only
        cmd.alter("all", "alt=''")
        part2 = f"entry and ({part2_selection})"
        if cmd.count_atoms(part2) == 0:
            raise SystemExit(f"nothing matches {part2_selection!r}")
        entry_id = os.path.splitext(os.path.basename(entry_path))[0].upper()
        for selection, path in ((f"entry and not ({part2_selection})", out1), (part2, out2)):
            cmd.save(path, selection)
            with open(path) as f:
                body = f.read()
            with open(path, "w") as f:
                f.write(f"REMARK   1 FROM PDB ENTRY {entry_id}, WATERS REMOVED, SELECTION: {selection.replace('entry and ', '')}\n")
                f.write(body)
            print(f"{path}: {cmd.count_atoms(selection)} atoms")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    split(*sys.argv[1:])
