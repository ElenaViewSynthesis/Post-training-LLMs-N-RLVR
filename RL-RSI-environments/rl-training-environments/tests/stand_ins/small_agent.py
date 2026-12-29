"""A small agent for tests. Its loop runs inside the box, as root, next to what it starts: like the real `bash` harness, but without anything to install."""
import json

from verifiers.v1.configs.harness import HarnessConfig
from verifiers.v1.harness import Harness

LOOP = r'''
import json, os, re, subprocess, urllib.request
messages = json.loads(os.environ.pop("MESSAGES"))
while True:
    request = urllib.request.Request(os.environ["URL"] + "/chat/completions", json.dumps({"model": os.environ["MODEL"], "messages": messages}).encode(),
                                     {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["SECRET"]})
    reply = json.load(urllib.request.urlopen(request, timeout=60))["choices"][0]["message"]["content"]
    messages.append({"role": "assistant", "content": reply})
    block = re.search(r"```bash\n(.*)\n```", reply, re.S)
    if not block:
        break
    p = subprocess.run(["/usr/bin/bash", "-c", block[1]], capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
    messages.append({"role": "user", "content": f"exit code {p.returncode}\n{(p.stdout + p.stderr)[-4000:]}"})
'''


class SmallAgentConfig(HarnessConfig):
    pass


class SmallAgent(Harness[SmallAgentConfig]):
    SUPPORTS_RESUME = True

    async def launch(self, ctx, trace, runtime, endpoint, secret, mcp_urls, data, tool_interception_url=None):
        prompt = data.prompt if isinstance(data.prompt, list) else [{"role": "user", "content": data.prompt}]
        messages = [m if isinstance(m, dict) else m.model_dump(mode="json", exclude_none=True) for m in prompt]
        env = {"MESSAGES": json.dumps(messages), "URL": endpoint, "SECRET": secret, "MODEL": ctx.model}
        return await runtime.run(["python3", "-c", LOOP], env)


__all__ = ["SmallAgent"]
