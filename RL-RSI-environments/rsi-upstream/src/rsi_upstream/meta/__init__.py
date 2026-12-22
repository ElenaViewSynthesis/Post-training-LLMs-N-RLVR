"""RSI research-agent level: RSIGym-shaped tasks on synthetic families, and traces from forest runs."""

from .rsi_tasks import MetaTaskSpec, build_meta_task, gap_closed, split_family
from .traces import build_research_traces

__all__ = ["MetaTaskSpec", "build_meta_task", "gap_closed", "split_family", "build_research_traces"]
