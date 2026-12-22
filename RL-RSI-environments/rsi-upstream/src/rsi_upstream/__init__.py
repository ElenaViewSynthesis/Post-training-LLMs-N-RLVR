"""rsi-upstream: synthetic data from the upstream sources of RSI benchmarks.

Families:
  swe       repo-grounded bug-fix tasks (SWE-smith / SWE-Gym / swe-factory seeds + AST mutation)
  terminal  shell workflow tasks with initial/final-state verifiers (endless-terminals / tmax style)
  rsi_meta  research-agent tasks and traces (RSIGym Data-track shape, Godel Forest loop)

Every artifact passes through `rsi_upstream.decontam` before export.
"""

__version__ = "0.1.0"
