# Pack 26 circles in the unit square

Place 26 disjoint circles inside the unit square [0, 1] x [0, 1] so that the sum of their radii is as large as
possible.

`pack.py` defines `construct() -> list[tuple[float, float, float]]`: 26 triples `(x, y, r)`, the centre and the
radius of each circle. A packing is valid when:

- there are exactly 26 finite triples, each with r > 0;
- every circle lies inside the square, within 1e-9;
- every pair of circles is separated by at least r_i + r_j - 1e-9.

Score: the sum of the radii (maximize). The best known value is about 2.6359.

Evolve a program that constructs or searches for the packing, not a table of numbers. It runs for at most 60 s.
The final check rounds centres to a 1e-12 grid and radii down to it, then checks every condition exactly with
rational arithmetic and no tolerance, so leave a margin of about 1e-10.
