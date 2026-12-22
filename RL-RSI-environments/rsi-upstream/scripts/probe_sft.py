"""Small LoRA SFT probe trainer (transformers + peft) for forest utilities and meta-task training.

Assistant-only loss: each record is rendered message by message with the tokenizer's chat template;
tokens added by an assistant message (with loss != false) are trained, everything else is masked.
This assumes the template is prefix-stable (true for most templates; templates that rewrite earlier
turns, e.g. stripping historical reasoning, should be replaced with your prime-rl SFT run via
RSI_TRAIN_CMD).

  python probe_sft.py --data train.jsonl --out ckpt/ --model Qwen/Qwen3-8B --lock '{"lora_config.rank": 16}'
"""

from __future__ import annotations

import argparse
import json
import math
import random

import torch
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_linear_schedule_with_warmup


def encode(tok, messages, max_len):
    ids, mask = [], []
    prev = 0
    for i, m in enumerate(messages):
        cur = tok.apply_chat_template([{"role": x["role"], "content": x["content"]} for x in messages[: i + 1]],
                                      tokenize=True, add_generation_prompt=False)
        new = cur[prev:]
        ids += new
        mask += [int(m["role"] == "assistant" and m.get("loss", True) is not False)] * len(new)
        prev = len(cur)
    return ids[:max_len], mask[:max_len]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--lock", default="{}")
    a = ap.parse_args()
    lock = json.loads(a.lock)
    lr = float(lock.get("adam_params.learning_rate", 3e-4))
    rank = int(lock.get("lora_config.rank", 16))
    bs = int(lock.get("batch_size", 16))
    epochs = int(lock.get("num_epochs", 1))
    max_len = int(lock.get("max_length", 32768))

    tok = AutoTokenizer.from_pretrained(a.model)
    model = AutoModelForCausalLM.from_pretrained(a.model, torch_dtype=torch.bfloat16, device_map="cuda")
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=rank, lora_alpha=2 * rank, lora_dropout=0.0, task_type="CAUSAL_LM",
                                             target_modules="all-linear"))
    rows = [json.loads(x) for x in open(a.data) if x.strip()]
    data = [encode(tok, r["messages"], max_len) for r in rows]
    data = [d for d in data if sum(d[1]) > 0]
    random.Random(0).shuffle(data)
    steps = math.ceil(len(data) * epochs / bs)
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr, betas=(0.9, 0.95), weight_decay=0.0)
    sched = get_linear_schedule_with_warmup(opt, 0, steps)
    model.train()
    step = 0
    for _ in range(epochs):
        for i in range(0, len(data), bs):
            batch = data[i:i + bs]
            n_tok = sum(sum(m) for _, m in batch)
            opt.zero_grad()
            total = 0.0
            for ids, mask in batch:   # micro-batch of 1 sequence; loss normalised over the batch's trained tokens
                x = torch.tensor([ids], device="cuda")
                labels = torch.tensor([[t if k else -100 for t, k in zip(ids, mask)]], device="cuda")
                out = model(input_ids=x)
                logits = out.logits[:, :-1].float()
                loss = torch.nn.functional.cross_entropy(logits.reshape(-1, logits.size(-1)), labels[:, 1:].reshape(-1),
                                                         ignore_index=-100, reduction="sum") / n_tok
                loss.backward()
                total += loss.item()
            opt.step()
            sched.step()
            step += 1
            print(json.dumps({"step": step, "of": steps, "loss": round(total, 4), "trained_tokens": n_tok}), flush=True)
    model.save_pretrained(a.out)
    tok.save_pretrained(a.out)


if __name__ == "__main__":
    main()
