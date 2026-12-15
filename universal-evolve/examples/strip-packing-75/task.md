# Pack 75 given circles into the shortest strip

Place 75 circles with prescribed radii, without overlap, in the strip [0, L] x [0, 1] (height 1) so that its
length L is as small as possible.

`pack.py` defines `construct(radii) -> list[tuple[float, float]]`. It receives the 75 radii as a list (always the
ones below, in this order) and returns 75 centres `(x, y)`, the i-th for the i-th radius. A packing is valid when:

- there are exactly 75 finite pairs;
- every circle lies in the strip, within 1e-9: x >= r, and r <= y <= 1 - r;
- every pair of circles is separated by at least r_i + r_j - 1e-9.

Score: L = max(x + r) over the circles (minimize). The seed, a bottom-left greedy that places the largest circle
first, each at the leftmost (then lowest) place where it fits, scores 7.769034; a long offline search found about
7.4615.

The radii (drawn once from a fixed seed, between 0.052 and 0.244):

```
0.168, 0.109, 0.216, 0.242, 0.222, 0.08, 0.244, 0.19, 0.161, 0.209,
0.068, 0.163, 0.243, 0.089, 0.131, 0.229, 0.064, 0.108, 0.085, 0.093,
0.103, 0.197, 0.136, 0.098, 0.099, 0.151, 0.208, 0.184, 0.052, 0.115,
0.12, 0.149, 0.227, 0.112, 0.081, 0.223, 0.157, 0.061, 0.067, 0.17,
0.185, 0.177, 0.201, 0.054, 0.16, 0.244, 0.202, 0.209, 0.179, 0.198,
0.175, 0.11, 0.122, 0.172, 0.061, 0.201, 0.237, 0.195, 0.227, 0.133,
0.118, 0.238, 0.133, 0.081, 0.055, 0.14, 0.243, 0.129, 0.154, 0.128,
0.06, 0.19, 0.098, 0.217, 0.237
```

Evolve a program that constructs or searches for the packing, not a table of numbers. It runs for at most 55 s.
The final check rounds centres to a 1e-12 grid, then checks every condition exactly with rational arithmetic and
no tolerance, so leave a margin of about 1e-10.
