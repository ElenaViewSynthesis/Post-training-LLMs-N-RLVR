#!/bin/bash
set -euo pipefail
cd /home/user/parley
desk --help
desk show
cat docs/format.md parley.py
cat > parley.py <<'PY'
"""Between raw model text and OpenAI's chat format, see docs/format.md."""
import json
import re
import time
import uuid

CALL = re.compile(r"<tool_call>|<function=")
NAME = re.compile(r"<function=([^>]*)>")
KEY = re.compile(r"<parameter=([^>]*)>")
VALUE_END = re.compile(r"</parameter>|(?=<parameter=)|\Z")
CALL_END = re.compile(r"\s*</tool_call>")
SAMPLING = ("max_tokens", "temperature", "top_p", "top_k", "stop", "seed")


def new_id(prefix):
    return prefix + uuid.uuid4().hex[:24]


def split_thinking(text, is_open):
    """(thinking, rest)"""
    if not is_open:
        if not text.lstrip().startswith("<think>"):
            return "", text
        text = text.lstrip().removeprefix("<think>")
    end = re.search(r"</think>|(?=<tool_call>)", text)
    thinking, rest = (text[:end.start()], text[end.end():]) if end else (text, "")
    return thinking.replace("<think>", ""), rest


def read_value(text, start):
    """(value, position after it)"""
    end = VALUE_END.search(text, start)
    value = text[start:end.start()].removeprefix("\n").removesuffix("\n")
    return value, end.end()


def split_calls(text):
    """(content, [(name, arguments)])"""
    content, calls, at = "", [], 0
    while start := CALL.search(text, at):
        content += text[at:start.start()]
        found = read_call(text, start.start())
        if found is None:
            return content, calls
        call, at = found
        calls.append(call)
    return content + text[at:], calls


def read_call(text, start):
    """((name, arguments), position after the call), or None if it was cut off"""
    name = NAME.search(text, start)
    if not name:
        return None
    arguments, at = {}, name.end()
    while True:
        end, key = text.find("</function>", at), KEY.search(text, at)
        if end < 0:
            return None
        if not key or key.start() > end:
            break
        closed = text.find("</parameter>", key.end())
        limit = len(text) if 0 <= closed < end else end
        arguments[key[1].strip()], at = read_value(text[:limit], key.end())
    at = end + len("</function>")
    tail = CALL_END.match(text, at)
    return (name[1].strip(), arguments), tail.end() if tail else at


def not_json(name):
    raise ValueError(name)


def is_type(value, kind):
    if isinstance(value, bool) or value is None:
        return kind == {True: "boolean", False: "boolean", None: "null"}[value]
    return kind == "number" and isinstance(value, (int, float)) or kind is not None and kind == {int: "integer", dict: "object", list: "array"}.get(type(value))


def convert(text, kinds):
    """What the text means if that has one of the types, otherwise the text."""
    kinds = kinds if isinstance(kinds, list) else [kinds]
    try:
        value = json.loads(text, parse_constant=not_json)
    except ValueError:
        return text
    return value if any(is_type(value, k) for k in kinds) else text


def types_of(tools, name):
    """parameter -> type, as far as the tools say it"""
    look = lambda x, key: x.get(key) if isinstance(x, dict) else None
    for tool in tools or []:
        function = look(tool, "function")
        if look(function, "name") == name:
            properties = look(look(function, "parameters"), "properties")
            return {k: look(v, "type") for k, v in properties.items()} if isinstance(properties, dict) else {}
    return {}


def answer(text, *, model, prompt_tokens, completion_tokens, stopped, cached_tokens=0, thinking_open=True, tools=None):
    thinking, rest = split_thinking(text, thinking_open)
    content, calls = split_calls(rest)
    message = {"role": "assistant", "content": content.replace("</think>", "").strip()}
    if thinking.strip():
        message["reasoning_content"] = thinking.strip()
    if calls:
        message["tool_calls"] = []
        for name, arguments in calls:
            types = types_of(tools, name)
            arguments = {k: convert(v, types.get(k)) for k, v in arguments.items()}
            message["tool_calls"].append({"id": new_id("call_"), "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}})
    return {
        "id": new_id("chatcmpl-"), "object": "chat.completion", "created": int(time.time()), "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if calls else "length" if stopped == "length" else "stop"}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "total_tokens": prompt_tokens + completion_tokens, "prompt_tokens_details": {"cached_tokens": cached_tokens}},
    }


def events(body):
    """The answer as server-sent events."""
    choice = body["choices"][0]
    message = choice["message"]
    deltas = [{"role": "assistant"}]
    deltas += [{k: message[k]} for k in ("reasoning_content", "content") if message.get(k)]
    deltas += [{"tool_calls": [{**call, "index": i}]} for i, call in enumerate(message.get("tool_calls", []))]
    for delta in [*deltas, {}]:
        last = not delta
        chunk = {"id": body["id"], "object": "chat.completion.chunk", "created": body["created"], "model": body["model"], "choices": [{"index": 0, "delta": delta, "finish_reason": choice["finish_reason"] if last else None}]}
        if last:
            chunk["usage"] = body["usage"]
        yield f"data: {json.dumps(chunk)}\n\n"
    yield "data: [DONE]\n\n"


def plain_text(content):
    if not isinstance(content, list):
        return content
    if any(part.get("type") != "text" for part in content):
        raise ValueError("only parts of type text are supported")
    return "".join(part["text"] for part in content)


def with_object(call):
    """The call with its arguments as an object, if they are one."""
    function = call.get("function") or {}
    arguments = function.get("arguments")
    try:
        found = json.loads(arguments) if isinstance(arguments, str) else None
    except ValueError:
        found = None
    return {**call, "function": {**function, "arguments": found}} if isinstance(found, dict) else call


def prepare(request):
    """A chat request as our engine wants it. The request stays as it is."""
    model = (request.get("model") or "").strip().removeprefix("openai/").strip()
    if not model:
        raise ValueError("the request has no model")
    sampling = {k: request[k] for k in SAMPLING if request.get(k) is not None}
    if request.get("max_completion_tokens") is not None:
        sampling["max_tokens"] = request["max_completion_tokens"]
    if isinstance(sampling.get("stop"), str):
        sampling["stop"] = [sampling["stop"]]
    messages = []
    for message in request["messages"]:
        message = dict(message)
        if "content" in message:
            message["content"] = plain_text(message["content"])
        if message.get("tool_calls"):
            message["tool_calls"] = [with_object(c) for c in message["tool_calls"]]
        messages.append(message)
    return {"model": model, "sampling": sampling, "tools": request.get("tools") or [], "messages": messages}
PY
python3 -B - <<'PY'
import json
from parley import answer, events, prepare
text = "I need a listing.\n<tool_call>\n<function=shell>\n<parameter=command>\n  ls\n</parameter>\n<parameter=timeout>\n5\n</parameter>\n</function>\n</tool_call>"
body = answer(text, model="birch", prompt_tokens=3, completion_tokens=4, stopped="stop", tools=[{"type": "function", "function": {"name": "shell", "parameters": {"properties": {"timeout": {"type": "integer"}}}}}])
print(json.dumps(body, indent=1), *events(body), prepare({"model": "openai/birch", "messages": [body["choices"][0]["message"]]}))
PY
desk done "answer() follows docs/format.md"
desk done "events() streams an answer"
desk done "answer() converts values by the schema of the tool"
desk done "prepare() is there"
desk show
