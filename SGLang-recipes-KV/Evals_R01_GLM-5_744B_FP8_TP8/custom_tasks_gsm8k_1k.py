"""gsm8k with the generation cap raised from 256 to 1,024 tokens.

lighteval takes max_new_tokens from the task's generation_size, and the built-in
gsm8k task pins it at 256, so a longer cap needs its own task definition. This one
mirrors the built-in task (lighteval main, commit b97a653) and changes only the name
and generation_size.

Usage, from this folder:

    lighteval sglang sglang_glm5_744b_fp8_tp8.yaml gsm8k_1k \
        --custom-tasks custom_tasks_gsm8k_1k.py
"""

from inspect_ai.solver import generate, prompt_template

from lighteval.metrics.metrics import Metrics, math_scorer
from lighteval.tasks.lighteval_task import LightevalTaskConfig
from lighteval.tasks.tasks.gsm8k import (
    MATH_PROMPT_TEMPLATE,
    gsm8k_prompt,
    record_to_sample,
    sample_to_fewshot,
)


gsm8k_1k = LightevalTaskConfig(
    name="gsm8k_1k",
    prompt_function=gsm8k_prompt,
    sample_fields=record_to_sample,
    sample_to_fewshot=sample_to_fewshot,
    solver=[prompt_template(MATH_PROMPT_TEMPLATE), generate(cache=True)],
    scorer=math_scorer(),
    hf_repo="openai/gsm8k",
    hf_subset="main",
    hf_avail_splits=["train", "test"],
    evaluation_splits=["test"],
    few_shots_split=None,
    few_shots_select="random_sampling_from_train",
    generation_size=1024,  # built-in gsm8k: 256
    metrics=[
        Metrics.expr_gold_metric,
    ],
    stop_sequence=["Question:"],
    version=0,
)

TASKS_TABLE = [
    gsm8k_1k,
]
