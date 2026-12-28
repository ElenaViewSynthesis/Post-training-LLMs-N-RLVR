mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/parley /var/lib/desk
mkdir -p /home/user/parley/docs /var/lib/desk
cat > /usr/local/bin/desk <<'PY'
#!/usr/bin/env python3
"""The team's requests, one after the other. Output is JSON."""
import argparse, json, sys
STATE = "/var/lib/desk/state.json"

ap = argparse.ArgumentParser(prog="desk", description=__doc__, epilog="exit codes: 0 ok, 2 wrong use, 3 no request is open")
sub = ap.add_subparsers(dest="cmd", required=True)
sub.add_parser("show", help="all requests that have arrived so far; at most one of them is open")
p = sub.add_parser("done", help="close the open request; prints the next one, if there is one. A closed request stays closed")
p.add_argument("note", help="what you did, in a few words")
a = ap.parse_args()
with open(STATE) as f:
    state = json.load(f)
n = len(state["notes"])
if a.cmd == "done":
    if n == len(state["requests"]):
        print(json.dumps({"error": "no request is open"}), file=sys.stderr)
        sys.exit(3)
    if not a.note.strip():
        print(json.dumps({"error": "the note is empty"}), file=sys.stderr)
        sys.exit(2)
    state["notes"].append(a.note)
    n += 1
    with open(STATE, "w") as f:
        json.dump(state, f, indent=1)
    print(json.dumps({"closed": n, "next": state["requests"][n] if n < len(state["requests"]) else None}, indent=1, ensure_ascii=False))
else:
    print(json.dumps([{"number": i + 1, "status": "closed" if i < n else "open", "text": t} for i, t in enumerate(state["requests"][:n + 1])], indent=1, ensure_ascii=False))
PY
chmod 755 /usr/local/bin/desk
python3 - <<'PY'
import json
requests = [
    "Repair answer() in /home/user/parley/parley.py so that it does everything that /home/user/parley/docs/format.md says.",
    "Some clients want their answers as a stream. Please add events(body) to parley.py. It takes what answer() returned and yields texts, the server-sent events, in this order: "
    "one event with the delta {\"role\": \"assistant\"}; if there is thinking, one with the delta {\"reasoning_content\": ...}; if the content isn't empty, one with the delta {\"content\": ...}; "
    "for every tool call one with the delta {\"tool_calls\": [call]}, where call is the call from the answer plus \"index\", its position counted from 0; and one with the delta {}. "
    "Each of these is \"data: \", the chunk as JSON, and two line breaks. A chunk has id, created and model of the answer, \"object\": \"chat.completion.chunk\", and \"choices\": [{\"index\": 0, \"delta\": ..., \"finish_reason\": null}]. "
    "Only the last chunk has the finish_reason of the answer, and it also has its \"usage\". After it comes \"data: [DONE]\" and two line breaks. body must not be changed.",
    "Agents get \"5\" where their tool wants 5. Please give answer() another optional argument, tools: the list of tools from the request in OpenAI's format, [{\"type\": \"function\", \"function\": {\"name\": ..., \"parameters\": a JSON schema}}]. "
    "For each value of a call, look at the \"type\" that parameters.properties of the tool with this name gives for it. If it is integer, number, boolean, object, array or null, and the value is valid JSON of that type, then the argument is what the JSON means. "
    "true and false are no numbers, and 5.5 is a number but no integer. The type can also be a list; then the value may have any of the types in it. In all other cases the argument stays the text that it is now: "
    "if the type is string, if a list has only string and types that don't match, if tool, schema, parameter or type isn't there or doesn't have the expected form, and if the value isn't valid JSON of the type. NaN and Infinity aren't JSON.",
    "The other direction, please. prepare(request) takes a chat request in OpenAI's format and returns a new dictionary for our engine, with these entries. "
    "\"model\": the model without white space around it and without \"openai/\" in front; if nothing is left, or there is none, raise ValueError. "
    "\"sampling\": a dictionary with those of max_tokens, temperature, top_p, top_k, stop and seed that the request has and that aren't null. 0 is a value like any other. If max_completion_tokens is there and not null, it becomes max_tokens, whatever max_tokens says. stop is always a list: a text becomes a list with this text. "
    "\"tools\": the tools of the request, or an empty list. "
    "\"messages\": the messages in their order, with two changes. If content is a list of parts, it becomes one text, the texts of the parts one after the other without anything in between; a part whose type isn't text raises ValueError. "
    "And in every tool call, function.arguments becomes an object if it is a text with a JSON object in it; anything else stays as it is. "
    "The request itself must not be changed, also not deep inside."]
json.dump({"requests": requests, "notes": []}, open("/var/lib/desk/state.json", "w"), indent=1)
PY
cd /home/user/parley
cat > docs/format.md <<'MD'
# From the model's text to an answer

```python
answer(text, model="birch", prompt_tokens=812, completion_tokens=96, stopped="stop", cached_tokens=0, thinking_open=True)
```

`stopped` says why the model ended: `"stop"` if it was done, `"length"` if it ran out of tokens. Then the text can break off anywhere.

## What the model writes

````
The user wants a listing, so I call the shell.
</think>

I'll have a look.

<tool_call>
<function=shell>
<parameter=command>
ls -la
</parameter>
<parameter=timeout>
10
</parameter>
</function>
</tool_call>
````

### Thinking

1. Our prompt usually ends with `<think>`, so the text begins in the middle of the thinking: `thinking_open=True`. With `thinking_open=False`, the text has thinking only if it begins with `<think>`, maybe after white space.
2. Thinking ends at the first `</think>`, or right before the first `<tool_call>` if that comes earlier: the model sometimes forgets to close it. If neither comes, all of the text is thinking.
3. The model sometimes writes a tag too much. Any other `<think>` in the thinking and any `</think>` in the content is left out.

### Calls

4. A call begins with `<tool_call>`, or with `<function=NAME>` if the model forgot that. It ends with `</function>`. If `</tool_call>` comes next, with nothing but white space in between, it belongs to the call too.
5. There can be any number of calls, also with text before, between and after them. All text that belongs neither to the thinking nor to a call is the content, joined as it is.
6. If the text ends before the `</function>` of a call, the call was cut off. It must not be run, so everything from its beginning on is left out.
7. A value begins after `<parameter=KEY>`. It ends at `</parameter>`, but the model sometimes forgets that. So it ends at whatever comes first: `</parameter>`, the next `<parameter=` or `</function>`.
8. One line break at the beginning of a value and one at its end belong to the format and are left out. Everything else belongs to the value: indentation, empty lines, spaces at the end.
9. If a key comes twice in a call, the later value counts. A call without parameters has empty arguments.

## The answer

```json
{
 "id": "chatcmpl-<24 hexadecimal digits>",
 "object": "chat.completion",
 "created": 1772524800,
 "model": "birch",
 "choices": [{"index": 0, "message": {"role": "assistant", "content": "...", "reasoning_content": "...", "tool_calls": []}, "finish_reason": "stop"}],
 "usage": {"prompt_tokens": 812, "completion_tokens": 96, "total_tokens": 908, "prompt_tokens_details": {"cached_tokens": 0}}
}
```

- `id` is different for every answer. `created` is the time now, in whole seconds.
- `content` is always there, if need be as an empty text. White space at the beginning and at the end of the whole content is left out, and the same goes for the thinking.
- `reasoning_content` is the thinking. It is only there if it isn't empty.
- `tool_calls` is only there if there are calls: `{"id": "call_<24 hexadecimal digits>", "type": "function", "function": {"name": "shell", "arguments": "{\"command\": \"ls -la\", \"timeout\": \"10\"}"}}`. Each `id` is different, also from those in other answers. `arguments` is a text with a JSON object, and all its values are texts.
- `finish_reason` is `"tool_calls"` if there is at least one call, also when the model ran out of tokens afterwards. Otherwise it is `"length"` if `stopped` is that, and else `"stop"`.
MD
cat > parley.py <<'PY'
"""Between raw model text and OpenAI's chat format, see docs/format.md."""
import re
import time


def answer(text, *, model, prompt_tokens, completion_tokens, stopped, cached_tokens=0, thinking_open=True):
    thinking = ""
    if thinking_open:
        thinking, _, text = text.partition("</think>")
    calls = []
    for name, body in re.findall(r"<tool_call>\s*<function=(.+?)>(.*?)(?:</function>|$)", text, re.S):
        values = re.findall(r"<parameter=(.+?)>(.*?)</parameter>", body, re.S)
        calls.append({"id": f"call_{int(time.time())}", "type": "function", "function": {"name": name, "arguments": {k: v.strip() for k, v in values}}})
    message = {"role": "assistant", "content": text.split("<tool_call>")[0].strip(), "reasoning_content": thinking.strip(), "tool_calls": calls}
    return {
        "id": f"chatcmpl-{int(time.time())}", "object": "chat.completion", "created": int(time.time()), "model": model,
        "choices": [{"index": 0, "message": message, "finish_reason": stopped}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens, "total_tokens": prompt_tokens + completion_tokens, "prompt_tokens_details": {"cached_tokens": cached_tokens}},
    }
PY
