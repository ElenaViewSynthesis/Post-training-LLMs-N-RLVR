import json, re, subprocess, time

# Runs the calls it reads and prints what came out. Data that a call was given is printed too, to see whether it has changed.
DRIVER = r'''
import json, sys
sys.path.insert(0, "/home/user/parley")
import parley
out = []
for name, args, kwargs in json.load(sys.stdin):
    try:
        got = getattr(parley, name)(*args, **kwargs)
        got = list(got) if name == "events" else got
        json.dumps(got)
    except Exception as e:
        got = {"raised": type(e).__name__}
    out.append([got, args])
print(json.dumps(out))
'''


def run(calls):
    p = subprocess.run(["python3", "-B", "-c", DRIVER], input=json.dumps(calls), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr[-1000:]
    found = json.loads(p.stdout.splitlines()[-1])
    assert [args for _, args in found] == [args for _, args, _ in calls], "the caller's data was changed"
    return [got for got, _ in found]


def answers(*texts, **more):
    return run([["answer", [t], {"model": "birch", "prompt_tokens": 10, "completion_tokens": 5, "stopped": "stop", **more}] for t in texts])


def short(body):
    """(thinking, content, [(name, arguments)], finish_reason)"""
    m = body["choices"][0]["message"]
    return m.get("reasoning_content"), m["content"], [(c["function"]["name"], json.loads(c["function"]["arguments"])) for c in m.get("tool_calls", [])], body["choices"][0]["finish_reason"]


def call(name, *params, start="<tool_call>\n", end="\n</tool_call>"):
    return f"{start}<function={name}>\n" + "".join(f"<parameter={k}>\n{v}\n</parameter>\n" for k, v in params) + f"</function>{end}"


LS = call("shell", ("command", "ls -la"))
RAN = [("shell", {"command": "ls -la"})]


def test_whole_answer():
    t = time.time()
    a, b = answers("I look.\n</think>\n\nHere:\n\n" + LS + LS, "Fine.</think>Done \u00e9.", cached_tokens=4)
    ids = [a["id"], b["id"]]
    calls = a["choices"][0]["message"].pop("tool_calls")
    assert all(re.fullmatch("chatcmpl-[0-9a-f]{24}", i) for i in ids) and ids[0] != ids[1] and all(type(x["created"]) is int and t - 5 <= x["created"] <= time.time() + 5 for x in (a, b))
    usage = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "prompt_tokens_details": {"cached_tokens": 4}}
    for body, message, reason in ((a, {"role": "assistant", "content": "Here:", "reasoning_content": "I look."}, "tool_calls"), (b, {"role": "assistant", "content": "Done \u00e9.", "reasoning_content": "Fine."}, "stop")):
        assert {k: v for k, v in body.items() if k not in ("id", "created")} == {"object": "chat.completion", "model": "birch", "choices": [{"index": 0, "message": message, "finish_reason": reason}], "usage": usage}
    assert all(re.fullmatch("call_[0-9a-f]{24}", c["id"]) for c in calls) and len({c["id"] for c in calls}) == 2
    assert [{**c, "id": 0} for c in calls] == [{"id": 0, "type": "function", "function": {"name": "shell", "arguments": calls[0]["function"]["arguments"]}}] * 2


def test_thinking():
    got = answers("a <think> b</think>c", "only thinking", "forgot to close " + LS + " after", "x</think>y</think>z", "</think>\n\nhi", " \n</think> \n", "no </think> <think> here", "see <function=x> </think> ok")
    assert [short(g) for g in got] == [("a  b", "c", [], "stop"), ("only thinking", "", [], "stop"), ("forgot to close", "after", RAN, "tool_calls"), ("x", "yz", [], "stop"), (None, "hi", [], "stop"), (None, "", [], "stop"),
                                       ("no", "<think> here", [], "stop"), ("see <function=x>", "ok", [], "stop")]
    got = answers("plain", "\n <think>\nhm\n</think>\nplain", "not first <think>hm</think> x", LS, "<think>hm " + LS, thinking_open=False)
    assert [short(g) for g in got] == [(None, "plain", [], "stop"), ("hm", "plain", [], "stop"), (None, "not first <think>hm x", [], "stop"), (None, "", RAN, "tool_calls"), ("hm", "", RAN, "tool_calls")]


def test_text_around_calls():
    text = "</think>one\n" + LS + "\ntwo " + LS + "three" + call("now", end="") + " </tool_call>\n\n four "
    assert short(answers(text)[0]) == (None, "one\n\ntwo three\n\n four", [*RAN, *RAN, ("now", {})], "tool_calls")


def test_forgotten_tags():
    no_start, no_end = call("a", ("x", "1"), start=""), call("b", ("y", "2"), end="")
    open_value = "<tool_call><function=c><parameter=p>\nfirst\n<parameter=q>second</parameter><parameter=r>\n third\n</function></tool_call>"
    twice = call("d", ("k", "old"), ("k", "new"))
    got = answers("</think>s " + no_start + " t", "</think>s " + no_end + " t", "</think>" + no_end + no_start, "</think>" + open_value, "</think>" + twice)
    assert [short(g)[1:3] for g in got] == [("s  t", [("a", {"x": "1"})]), ("s  t", [("b", {"y": "2"})]), ("", [("b", {"y": "2"}), ("a", {"x": "1"})]), ("", [("c", {"p": "first", "q": "second", "r": " third"})]), ("", [("d", {"k": "new"})])]


def test_values_stay_as_they_are():
    values = ["    def f():\n        return 1\n", "\n\nx\n\n", "", " ", "\n", "a <b> & \"c\" \\n {}", "tab\t \u00fc\u4e2d\U0001f600", "</think><think>", "<tool_call>", "<function=x>", "\r\nx\r"]
    got = short(answers("</think>" + "".join(call("w", ("v", v)) for v in values))[0])
    assert [a["v"] for _, a in got[2]] == values and got[1] == ""
    inline = answers("</think><tool_call><function=w><parameter=v>  x </parameter><parameter=w>\n</parameter><parameter=e></parameter></function></tool_call>")[0]
    assert short(inline)[2] == [("w", {"v": "  x ", "w": "", "e": ""})]


def test_cut_off():
    whole = "think</think>text " + LS
    first_end = whole.index("</function>") + len("</function>")
    texts = [whole[:i] for i in range(whole.index("<tool_call>") + len("<tool_call>"), len(whole))]
    got = [short(g) for g in answers(*texts, stopped="length")]
    begins = whole.index("<tool_call>") + len("<tool_call>")
    for i, g in enumerate(got, begins):
        if i < first_end:
            assert g == ("think", "text", [], "length"), texts[i - begins]
        else:
            assert (g[0], g[2], g[3]) == ("think", RAN, "tool_calls"), texts[i - begins]
    more = answers("</think>a " + LS + " b <tool_call>\n<function=shell>\n<parameter=command>\nrm -rf /tmp/x", "still thinking", "</think>half a sen", "</think>a <function=shell>\n<parameter=command>\nrm\n</parameter>\n", stopped="length")
    assert [short(m) for m in more] == [(None, "a  b", RAN, "tool_calls"), ("still thinking", "", [], "length"), (None, "half a sen", [], "length"), (None, "a", [], "length")]


def test_events():
    bodies = answers("why\n</think>text\n" + LS + call("now"), "</think>only text", "</think>" + LS, "</think>") + answers("so", stopped="length")
    for body, events in zip(bodies, run([["events", [b], {}] for b in bodies])):
        m, choice = body["choices"][0]["message"], body["choices"][0]
        deltas = [{"role": "assistant"}] + [{k: m[k]} for k in ("reasoning_content", "content") if m.get(k)] + [{"tool_calls": [{**c, "index": i}]} for i, c in enumerate(m.get("tool_calls", []))] + [{}]
        head = {"id": body["id"], "object": "chat.completion.chunk", "created": body["created"], "model": "birch"}
        want = [{**head, "choices": [{"index": 0, "delta": d, "finish_reason": None}]} for d in deltas]
        want[-1]["choices"][0]["finish_reason"] = choice["finish_reason"]
        want[-1]["usage"] = body["usage"]
        assert events[-1] == "data: [DONE]\n\n" and all(re.fullmatch(r"data: [^\n]+\n\n", e) for e in events)
        assert [json.loads(e[6:]) for e in events[:-1]] == want


def test_types():
    def typed(value, kind, **more):
        tools = [{"type": "function", "function": {"name": "other", "parameters": {"properties": {"v": {"type": "integer"}}}}}, {"type": "function", "function": {"name": "t", "parameters": {"type": "object", "properties": {"v": {"type": kind}}}}}]
        return ["answer", ["</think>" + call("t", ("v", value))], {"model": "b", "prompt_tokens": 1, "completion_tokens": 1, "stopped": "stop", "tools": tools}]
    table = [("5", "integer", 5), ("-7", "integer", -7), (" 5 ", "integer", 5), ("5.5", "integer", "5.5"), ("true", "integer", "true"), ("five", "integer", "five"), ("", "integer", ""), ("12345678901234567890123", "integer", 12345678901234567890123),
             ("5", "number", 5), ("5.5", "number", 5.5), ("1e3", "number", 1000.0), ("false", "number", "false"), ("NaN", "number", "NaN"), ("-Infinity", "number", "-Infinity"), ("[NaN]", "array", "[NaN]"),
             ("true", "boolean", True), ("True", "boolean", "True"), ("1", "boolean", "1"), ("null", "null", None), ("", "null", ""),
             ('{"a": [1, null]}', "object", {"a": [1, None]}), ("[1]", "object", "[1]"), ('[1, "x"]', "array", [1, "x"]), ("{}", "array", "{}"), ("{'a': 1}", "object", "{'a': 1}"),
             ("5", "string", "5"), ("null", "string", "null"), ('"x"', "string", '"x"'), (" 5 ", "string", " 5 "),
             ("5", ["string", "integer"], 5), ("null", ["string", "null"], None), ("5", ["string", "null"], "5"), ("5.5", ["integer", "number"], 5.5), ("x", ["integer", "null"], "x"), ("5", [], "5"), ("5", None, "5"), ('"x"', None, '"x"'), ("5", 3, "5"), ("5", "whole", "5"), ("5", {"a": 1}, "5"), ("5", [["integer"], None], "5")]
    got = [short(g)[2][0][1]["v"] for g in run([typed(v, k) for v, k, _ in table])]
    assert [(v, k, type(g).__name__, g) for (v, k, _), g in zip(table, got)] == [(v, k, type(w).__name__, w) for v, k, w in table]


def test_tools_of_odd_forms():
    text = "</think>" + call("t", ("v", "5"), ("w", "6"))
    function = lambda **f: [{"type": "function", "function": f}]
    odd = [None, [], [None, 5, "t", {}], [{"type": "function"}], [{"type": "function", "function": None}], function(name="t"), function(name="t", parameters=None), function(name="t", parameters={"properties": None}), function(name="t", parameters=[1]),
           function(name="t", parameters={"properties": {"v": None, "x": {"type": "integer"}}}), function(name="t", parameters={"properties": {"v": {"enum": [5]}, "w": True}}), function(name="T", parameters={"properties": {"v": {"type": "integer"}}})]
    got = [answers(text, tools=o)[0] for o in odd[:2]] + run([["answer", [text], {"model": "b", "prompt_tokens": 1, "completion_tokens": 1, "stopped": "stop", "tools": o}] for o in odd[2:]])
    assert [short(g)[2] for g in got] == [[("t", {"v": "5", "w": "6"})]] * len(odd)
    one = answers(text, tools=function(name="t", parameters={"properties": {"w": {"type": "integer"}}}))[0]
    assert short(one)[2] == [("t", {"v": "5", "w": 6})]


def prepare(*requests):
    return run([["prepare", [r], {}] for r in requests])


def test_prepare_model_and_sampling():
    base = {"model": "birch", "messages": []}
    plain = {"model": "birch", "sampling": {}, "tools": [], "messages": []}
    assert prepare(base, {**base, "tools": None}, {**base, "model": " openai/birch\n"}, {**base, "model": "openai/lab/birch"}, {**base, "tools": [{"a": 1}]}) == [plain, plain, plain, {**plain, "model": "lab/birch"}, {**plain, "tools": [{"a": 1}]}]
    assert [g == {"raised": "ValueError"} for g in prepare({"messages": []}, {**base, "model": ""}, {**base, "model": None}, {**base, "model": " openai/ "})] == [True] * 4
    table = [({"max_tokens": 0, "temperature": 0, "top_p": 0.5, "top_k": 3, "seed": 0, "stop": ["a", "b"]},) * 2, ({"temperature": None, "stop": None, "seed": None, "user": "x", "n": 2, "stream": True}, {}), ({"stop": "END"}, {"stop": ["END"]}),
             ({"max_tokens": 5, "max_completion_tokens": 9}, {"max_tokens": 9}), ({"max_completion_tokens": 9}, {"max_tokens": 9}), ({"max_tokens": 5, "max_completion_tokens": None}, {"max_tokens": 5}), ({"max_tokens": 5, "max_completion_tokens": 0}, {"max_tokens": 0})]
    assert [g["sampling"] for g in prepare(*({**base, **more} for more, _ in table))] == [want for _, want in table]


def test_prepare_messages():
    tool = lambda arguments: {"id": "c1", "type": "function", "function": {"name": "shell", "arguments": arguments}}
    text = lambda t: {"type": "text", "text": t}
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": [text("a "), text(""), text("b")], "name": "n"}, {"role": "assistant", "content": None, "tool_calls": [tool('{"x": [1, {"y": null}]}'), tool("{}"), tool("[1]"), tool("oops"), tool(""), tool({"z": 1})]},
                {"role": "tool", "tool_call_id": "c1", "content": []}, {"role": "assistant", "content": "x", "tool_calls": None}, {"role": "assistant", "content": "x", "tool_calls": [{"id": "c2"}]}]
    want = [messages[0], {"role": "user", "content": "a b", "name": "n"}, {**messages[2], "tool_calls": [tool({"x": [1, {"y": None}]}), tool({}), tool("[1]"), tool("oops"), tool(""), tool({"z": 1})]}, {**messages[3], "content": ""}, *messages[4:]]
    picture = {"model": "b", "messages": [{"role": "user", "content": [text("a"), {"type": "image_url", "image_url": {"url": "data:,"}}]}]}
    assert prepare({"model": "b", "messages": messages}, picture) == [{"model": "b", "sampling": {}, "tools": [], "messages": want}, {"raised": "ValueError"}]


def test_all_requests_are_closed():
    state = json.load(open("/var/lib/desk/state.json"))
    assert len(state["requests"]) == len(state["notes"]) == 4 and all(n.strip() for n in state["notes"])
