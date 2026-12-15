# Pack 50 given circles into the shortest strip

Place 50 circles with prescribed radii, without overlap, in the strip [0, L] x [0, 1] (height 1) so that its
length L is as small as possible.

`pack.py` defines `construct(radii) -> list[tuple[float, float]]`. It receives the 50 radii as a list (always the
ones below, in this order) and returns 50 centres `(x, y)`, the i-th for the i-th radius. A packing is valid when:

- there are exactly 50 finite pairs;
- every circle lies in the strip, within 1e-9: x >= r, and r <= y <= 1 - r;
- every pair of circles is separated by at least r_i + r_j - 1e-9.

Score: L = max(x + r) over the circles (minimize). The seed, a bottom-left greedy that places the largest circle
first, each at the leftmost (then lowest) place where it fits, scores 5.254488; a long offline search found about
5.0758.

The radii (drawn once from a fixed seed, between 0.054 and 0.247):

```
0.1, 0.124, 0.187, 0.184, 0.213, 0.081, 0.185, 0.127, 0.13, 0.054,
0.178, 0.215, 0.157, 0.214, 0.083, 0.124, 0.175, 0.247, 0.087, 0.083,
0.07, 0.194, 0.237, 0.139, 0.164, 0.176, 0.117, 0.175, 0.055, 0.153,
0.059, 0.144, 0.105, 0.222, 0.069, 0.148, 0.205, 0.218, 0.241, 0.246,
0.081, 0.234, 0.069, 0.219, 0.133, 0.233, 0.174, 0.17, 0.055, 0.219
```

Evolve a program that constructs or searches for the packing, not a table of numbers. It runs for at most 55 s.
The final check rounds centres to a 1e-12 grid, then checks every condition exactly with rational arithmetic and
no tolerance, so leave a margin of about 1e-10.
