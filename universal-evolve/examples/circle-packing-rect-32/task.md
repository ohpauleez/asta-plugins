# Pack 32 circles in a 2 x 1 rectangle

Place 32 disjoint circles inside the rectangle [0, 2] x [0, 1] (width 2, height 1) so that the sum of their radii is
as large as possible.

`pack.py` defines `construct() -> list[tuple[float, float, float]]`: 32 triples `(x, y, r)`, the centre and the
radius of each circle. A packing is valid when:

- there are exactly 32 finite triples, each with r > 0;
- every circle lies inside the rectangle, within 1e-9: r <= x <= 2 - r and r <= y <= 1 - r;
- every pair of circles is separated by at least r_i + r_j - 1e-9.

Score: the sum of the radii (maximize). The seed's grid of 4 rows of 8 equal circles scores 4.0; a long offline
search found about 4.1472.

Evolve a program that constructs or searches for the packing, not a table of numbers. It runs for at most 55 s.
The final check rounds centres to a 1e-12 grid and radii down to it, then checks every condition exactly with
rational arithmetic and no tolerance, so leave a margin of about 1e-10.
