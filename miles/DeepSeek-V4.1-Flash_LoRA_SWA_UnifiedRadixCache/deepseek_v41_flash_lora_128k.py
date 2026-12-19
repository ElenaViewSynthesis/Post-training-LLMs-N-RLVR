from spindle.configs.deepseek_v41_flash_lora_32k import Config as Parent


class Config(Parent):
    """DeepSeek-V4.1-Flash LoRA with 128K context on B300."""

    name = "deepseek-v41-flash-lora-128k"
    trainer_image = "miles-v0.1.2-99e1ebe"
    inference_image = "sglang-v0.5.23-0c95f1a"
    max_context_length = 131072
    trainer_gpu = "B300"
    inference_gpu = "B300"
    inference_gpus_per_node = 4
    inference_memory_mib = 1_048_576
    inference_target_concurrency = 64
    # DeepSeek-V4.1 uses SWA UnifiedRadixCache, which spindle_routing_observer skips.
    inference_lora_routing = "affinity"


config = Config()
