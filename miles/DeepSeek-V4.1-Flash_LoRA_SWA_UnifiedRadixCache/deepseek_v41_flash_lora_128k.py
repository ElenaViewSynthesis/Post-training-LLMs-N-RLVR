# Requires modal-spindle v0.2.0 (see pyproject.toml), which provides spindle.configs.
from spindle.configs.deepseek_v41_flash_lora_32k import Config as Parent


class Config(Parent):
    """DeepSeek-V4.1-Flash LoRA with 128K context on B300."""

    name = "deepseek-v41-flash-lora-128k"
    trainer_image = "miles-v0.1.2-99e1ebe"
    inference_image = "sglang-v0.5.23-8426953"
    max_context_length = 131072
    trainer_gpu = "B300"
    inference_gpu = "B300"
    inference_gpus_per_node = 4
    inference_memory_mib = 1_048_576
    inference_target_concurrency = 64
    # DeepSeek-V4.1 uses SWA UnifiedRadixCache, which spindle_routing_observer skips.
    inference_lora_routing = "affinity"
    overrides = {
        "miles_cfg.context_parallel_size": 2,
        "miles_cfg.max_tokens_per_gpu": 65536,
        "miles_cfg.cli_options.allgather_cp": True,
        "miles_cfg.dynamic_batch_size": True,
        "miles_cfg.cli_options.qkv_format": "thd",
        "inference_env.SGLANG_ENABLE_DSV41_ENGRAM_HOST_TABLE": "0",
        "inference_env.SGLANG_OPT_DSV41_ENGRAM_PEER_SHARDS": "1",
        "inference_env.SGLANG_DSV4_FP4_DEQUANT": "0",
        "inference_env.SGLANG_OPT_DSV41_MEGA_MHC_PREFILL": "1",
        "sglang_cfg.tp_size": 4,
        "sglang_cfg.ep_size": 4,
        "sglang_cfg.mem_fraction_static": 0.85,
        "sglang_cfg.dsv4_attn_backend": "trtllm",
        "sglang_cfg.cuda_graph_backend_prefill": "breakable",
        "sglang_cfg.lora_backend": "triton_v2",
        "sglang_cfg.chunked_prefill_size": 16384,
        "sglang_cfg.max_running_requests": 128,
        "sglang_cfg.max_queued_requests": 16,
        "sglang_cfg.cuda_graph_max_bs_decode": 128,
        "sglang_cfg.cuda_graph_bs_decode": [1, 2, 4, 8, 16, 32, 64, 128],
        "sglang_cfg.enable_hierarchical_cache": True,
        "sglang_cfg.hicache_ratio": 0.75,
        # Clears DSPARK inherited from deepseek-v41-flash-lora-32k.
        "sglang_cfg.speculative_algorithm": None,
        "sglang_cfg.speculative_dspark_block_size": None,
    }


config = Config()
