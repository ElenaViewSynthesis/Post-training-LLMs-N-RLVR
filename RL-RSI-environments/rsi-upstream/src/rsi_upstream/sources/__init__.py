"""Upstream seed adapters: the sources RSIBench-Data allowlists for each benchmark profile.

swe:      SWE-smith (MIT), SWE-Gym, swe-factory outputs  -> TaskBundle (family="swe")
terminal: endless-terminals / tmax task dirs             -> TaskBundle (family="terminal")
catalog:  SWE-smith's Python repo profiles (+ Docker Hub images) for new mutation tasks
"""

from .swe import (bundle_from_swe_smith, bundle_from_swebench_row, load_hf_rows, load_jsonl_rows,
                  swe_smith_catalog)
from .terminal import bundle_from_task_dir, iter_task_dirs

__all__ = ["bundle_from_swe_smith", "bundle_from_swebench_row", "load_hf_rows", "load_jsonl_rows",
           "swe_smith_catalog", "bundle_from_task_dir", "iter_task_dirs"]
