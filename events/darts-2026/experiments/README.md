# Experiments

Every uncertain idea (a model change, a new data source, a different pick strategy) starts
here as an experiment, and moves into the pipeline only if it helps on a test decided
beforehand. Failed experiments are kept: a documented negative result prevents the same idea
from being tried again unnoticed.

Each experiment is one folder, `NNN-short-name/`, with the write-up in `README.md` and the
code that reproduces it in `run.py`. The hypothesis and the way it will be measured are
written down **before** anything is run; the outcome is *promoted*, *parked*, *dropped*, or
*recorded* for a review. The overview of all experiments, with their results, is the
experiments page of the website (`website/darts-2026/method/experiments.qmd`).

Experiments 001–006 ran before a data audit removed duplicate matches. Re-running their
scripts now gives slightly different numbers; the settings they adopted were re-checked on
the clean data before model v1 was frozen.
