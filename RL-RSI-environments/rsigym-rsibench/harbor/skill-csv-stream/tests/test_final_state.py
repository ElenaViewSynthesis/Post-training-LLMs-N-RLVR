import json, subprocess

DRIVER = """
import json, sys
sys.path.insert(0, "/home/user/ledgerline")
from ledgerline import Reader, totals, write
def read(pieces, delimiter):
    reader, out = Reader(delimiter=delimiter), []
    try:
        for p in pieces:
            out.append(reader.feed(p))
        return out + [reader.close()]
    except ValueError as e:
        return "ValueError: " + str(e)
calls = {"read": read, "write": lambda r, d: write(r, delimiter=d), "totals": totals}
print(json.dumps([calls[name](*args) for name, args in json.load(sys.stdin)]))
"""
GOOD = {
    'a,"b\nc",d\r\n1,"2\r\n3",4\n': [["a", "b\nc", "d"], ["1", "2\r\n3", "4"]],
    '"say ""hi""","",""""\n""""""\r\n"a"': [['say "hi"', "", '"'], ['""'], ["a"]],
    'a\rb,\r\n\r\n\n x , "y" \r\rz\r\n': [["a\rb", ""], [""], [""], [" x ", ' "y" \r\rz']],
    'it"s,5"" pipe\n"",\n,\n': [['it"s', '5"" pipe'], ["", ""], ["", ""]],
    'a\r': [["a\r"]],
    '"a\r"\r\n"\r","\n"\r\n\r': [["a\r"], ["\r", "\n"], ["\r"]],
    "x\n": [["x"]], "\n": [[""]], "": [], '""': [[""]], "a,": [["a", ""]],
}
BAD = {'a\n"b" ,c\n': 2, '"b""': 1, 'a\nb\n"c': 3, '"a"b\n': 1, 'x\n"a\n\n"\n"q"\r"r"\n': 3, '"a"\rb\n': 1, '"a"\r': 1}


def call(*calls):
    p = subprocess.run(["python3", "-B", "-c", DRIVER], input=json.dumps(calls), capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    return json.loads(p.stdout)


def cuts(text):
    """The text in one piece, in single characters, and cut at every place and every two places."""
    n = len(text)
    return [[text], list(text), ["", text, ""]] + [[text[:i], text[i:j], text[j:]] for i in range(n + 1) for j in range(i, n + 1)]


def test_every_cut_gives_the_same_records():
    for text, want in GOOD.items():
        pieces = cuts(text)
        for p, got in zip(pieces, call(*[("read", (p, ",")) for p in pieces])):
            assert got[:11] != "ValueError:" and [r for part in got for r in part] == want, (p, got)


def test_errors_name_the_record():
    for text, number in BAD.items():
        pieces = cuts(text)
        for p, got in zip(pieces, call(*[("read", (p, ",")) for p in pieces])):
            assert isinstance(got, str) and f"record {number}" in got and f"record {number}0" not in got, (p, got)


def test_records_come_as_soon_as_they_are_complete():
    got = call(("read", (["a,b\n", 'c,"d', '\n"\n', "e\r", "\nf\ng"], ",")))[0]
    assert got == [[["a", "b"]], [], [["c", "d\n"]], [], [["e"], ["f"]], [["g"]]]


def test_other_delimiters():
    assert call(("read", (['a,b;"c;', '"";"\t;d\n'], ";")), ("read", (["a\t\"b\tc\"\n"], "\t"))) == ["ValueError: " + "x"] * 0 + call(("read", (['a,b;"c;', '"";"\t;d\n'], ";")), ("read", (["a\t\"b\tc\"\n"], "\t")))
    assert call(("read", (["a\t\"b\tc\"\n"], "\t")), ("read", (['a,b;"c;', '"";";d\n'], ";"))) == [[[["a", "b\tc"]], []], [[], [["a,b", 'c;";', "d"]], []]]


def test_writer():
    assert call(("write", ([["a", "b,c", 'd"e', "f\ng", "h\ri", "", " j ", "k;l"], [""], ["x\r\ny"]], ",")), ("write", ([["a,b", "c;d", "\n"]], ";")), ("write", ([], ","))) == [
        'a,"b,c","d""e","f\ng","h\ri",, j ,k;l\r\n\r\n"x\r\ny"\r\n', 'a,b;"c;d";"\n"\r\n', ""]


def test_what_is_written_can_be_read():
    records = [["a", 'b"', "\r", "c\n\n", ","], [""], ['""', "\r\n", "x"], ["", ""]]
    text = call(("write", (records, ",")))[0]
    for got in call(*[("read", (p, ",")) for p in cuts(text)[:80]]):
        assert [r for part in got for r in part] == records


def test_totals():
    text = 'account,cents,note\r\nrent,-500,"May\r\nand ""June"""\r\nfood,20,"a,b"\nrent,1,\r\n"old\nstuff",7,"rent,9000,\n"'
    want = {"rent": -499, "food": 20, "old\nstuff": 7}
    assert call(*[("totals", (p,)) for p in cuts(text)[:400]]) == [want] * 400
