# Discover model families that extrapolate

Two noisy datasets come from two different laws of one scalar variable x > 0. Neither is a textbook form. Find one
model family, with at most 12 parameters, that fits both and keeps working beyond the data it was fitted on.

`model.py` defines:

- `N_PARAMS`: the number of parameters (1 to 12);
- `predict(X, params)`: the prediction for every x in `X`, a 1-D NumPy array, as a sequence of `len(X)` numbers.

For each law, the evaluator fits `params` by bounded least squares (SciPy, every parameter in [-10, 10], four seeded
starts) on the lower part of the law's range, then predicts the upper part, beyond every fit point:

| Law | Fit on x in | Scored on x in | Final: fit on | Final: scored on |
|---|---|---|---|---|
| `law-1` | [0.1, 4) | [4, 8] | [0.1, 8] | [10, 20] |
| `law-2` | [1, 8) | [8, 11] | [1, 11] | [12, 16] |

Score: log10 of the mean over the two laws of the normalized MSE (the MSE divided by the variance of y over the
law's whole development range), minimize. Each step of 1 is a tenfold smaller error. The noise is about 1% of y,
which alone gives a score of about −3.6.

The final fits on all development data and predicts the disjoint ranges further out, so a family that only
interpolates will fail there. The data are synthetic; `generate.py` records how they were made.
