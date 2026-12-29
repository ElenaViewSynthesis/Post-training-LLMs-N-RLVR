"""A client for OpenAI-compatible chat APIs that never starts a request it can't pay for, and writes everything down while it happens."""
import http.client, json, os, threading, time
from pathlib import Path

from rsi_upstream.agent import ChatClient

REQUEST_SEC = 600
WAITS = tuple(map(float, os.environ.get("RSI_API_WAITS", "5 10 20 40 60").split()))      # seconds between tries of one request


class Stop(Exception):
    """The attempt ends here and is graded as it stands."""


class MeteredClient(ChatClient):
    """A chat client that never starts a request it can't pay for, and writes everything down."""

    def __init__(self, folder, *, price_in, price_out, max_usd, deadline, **kw):
        super().__init__(retries=0, **kw)       # tried again below, where every try is paid for
        self.folder, self.price_in, self.price_out, self.max_usd, self.deadline = Path(folder), price_in / 1e6, price_out / 1e6, max_usd, deadline
        self.stopped = threading.Event()
        self.logged, self.context = 0, 0        # messages written down; tokens of the last request and its answer
        self.use = {"model": self.model, "requests": 0, "input_tokens": 0, "output_tokens": 0, "usd": 0.0, "uncertain_usd": 0.0}
        self.save()

    def save(self, **more):
        self.use.update(more)
        part = self.folder / "usage.json.part"
        part.write_text(json.dumps(self.use, indent=1), encoding="utf-8")
        part.replace(self.folder / "usage.json")

    def log(self, messages):
        with open(self.folder / "transcript.jsonl", "a", encoding="utf-8") as f:
            for m in messages[self.logged:]:
                f.write(json.dumps({"time": round(time.time(), 1), **m}, ensure_ascii=False) + "\n")
        self.logged = max(self.logged, len(messages))

    def chat(self, messages, **sampling):
        new = messages[self.logged:]
        self.log(messages)
        # A token is never shorter than a byte, so this is an upper limit (100 more for the chat format).
        worst = (self.context + sum(len(m["content"].encode()) + 100 for m in new)) * self.price_in + sampling["max_tokens"] * self.price_out
        for wait in (*WAITS, None):
            left = self.deadline - time.time()
            if self.stopped.is_set() or left < 5:
                raise Stop("time_limit")
            if self.use["usd"] + worst > self.max_usd:
                raise Stop("cost_limit")
            self.timeout = min(REQUEST_SEC, left)
            try:
                res = super().chat(messages, **sampling)
                break
            except (RuntimeError, OSError, http.client.HTTPException) as e:
                if getattr(e.__cause__, "code", None):          # refused for good: wrong key, unknown model, ...
                    if e.__cause__.code == 400 and "context" in str(e).lower():
                        raise Stop("context_full") from e
                    raise
                if "HTTP Error 402" in str(e):                  # out of credit: waiting would only cost container time
                    raise
                if "HTTP Error" not in str(e) and "urlopen error" not in str(e):      # sent, but no answer: it may be billed
                    self.save(usd=self.use["usd"] + worst, uncertain_usd=self.use["uncertain_usd"] + worst)
                if wait is None:
                    raise
                self.stopped.wait(wait)
        u, message = res.usage, res.raw["choices"][0]["message"]
        tokens_in, tokens_out = u.get("prompt_tokens"), u.get("completion_tokens")
        if tokens_in is None or tokens_out is None:
            usd, tokens_in, tokens_out = worst, tokens_in or 0, tokens_out or 0
        else:
            usd = u.get("cost") or tokens_in * self.price_in + tokens_out * self.price_out      # OpenRouter reports what it charged
        self.context = tokens_in + tokens_out
        self.save(requests=self.use["requests"] + 1, input_tokens=self.use["input_tokens"] + tokens_in,
                  output_tokens=self.use["output_tokens"] + tokens_out, usd=self.use["usd"] + usd)
        reply = {"role": "assistant", "content": res.text, "reasoning": message.get("reasoning") or message.get("reasoning_content"),
                 "finish_reason": res.finish_reason, "usage": u}
        self.log([*messages, reply])
        return res
