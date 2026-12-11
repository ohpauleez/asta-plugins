# Discover a model family for two physical laws

Two noisy datasets come from two different physical laws of one scalar variable x. Find one model family, with at
most 12 parameters, that fits both.

`model.py` defines:

- `N_PARAMS`: the number of parameters (1 to 12);
- `predict(X, params)`: the prediction for every x in `X`, a 1-D NumPy array, as a sequence of `len(X)` numbers.

For each law, the evaluator fits `params` by bounded least squares (SciPy, every parameter in [-10, 10], four seeded
starts) on the fit split, then predicts the validation split. Score: the mean over the two laws of the normalized
MSE (MSE divided by the variance of y), minimize.

The final fits on all development data and predicts a disjoint range of x, beyond the development range, so a family
that only interpolates will fail there. The data are synthetic; `generate.py` records how they were made.
