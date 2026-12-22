"""Benchmark-derived augmentation: training data built from the eval tasks themselves.

This is the opposite of the package's default (upstream-only) mode, so it carries its own rules:

* **Split first.** Each benchmark is split into `derive` and `holdout` before anything is generated.
  By default the holdout is exactly the official eval subsets used by RSIBench-Data and RSIGym
  (SWE-bench Verified / Pro / Multilingual seed-23 samples of 100). Terminal-Bench 2 is evaluated
  in full by both, so a stratified third is held out instead. Nothing is derived from holdout items.
* **Gate against the holdout.** Every derived task and trajectory is checked against an index of the
  holdout items' answer-bearing text (problem statements, hints, added lines of gold and test
  patches, Terminal-Bench instructions/solutions/tests).
* **Scores.** A model trained on derived data has seen the derive-split items or variants of them:
  only holdout numbers are clean, they are in-distribution held-out scores (same repos), and runs
  trained on this data are not valid RSIBench-Data / RSIGym submissions under those benchmarks' rules.
* **Canaries stay.** Source canary GUIDs are copied into every derived artifact, plus a release GUID
  of our own, so the data stays filterable by others and contamination stays detectable.
* **Encrypted payloads are never read.** Tasks shipping `*.enc` files are excluded.
"""
