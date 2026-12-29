import json
import subprocess

WAS_WRONG = json.loads('{"xmltodict.parse(\\"<a><!--  hello  --><b>1</b></a>\\", process_comments=True)": "{\'a\': {\'#comment\': \'hello\', \'b\': \'1\'}}", "xmltodict.parse(\\"<a><!-- one --><!-- two --><b/></a>\\", process_comments=True)": "{\'a\': {\'#comment\': [\'one\', \'two\'], \'b\': None}}", "xmltodict.parse(\\"<a><b><!--\\\\n deep\\\\n--><c>2</c></b></a>\\", process_comments=True)": "{\'a\': {\'b\': {\'#comment\': \'deep\', \'c\': \'2\'}}}", "xmltodict.parse(\\"<a><!--  hello  --><b>1</b></a>\\", process_comments=True, strip_whitespace=False)": "{\'a\': {\'#comment\': \'  hello  \', \'b\': \'1\'}}", "xmltodict.parse(\\"<a><!-- x --></a>\\", process_comments=True, comment_key=\\"note\\")": "{\'a\': {\'note\': \'x\'}}"}')
WAS_RIGHT = json.loads('{"xmltodict.parse(\\"<a><!--tight--><b>1</b></a>\\", process_comments=True)": "{\'a\': {\'#comment\': \'tight\', \'b\': \'1\'}}", "xmltodict.parse(\\"<a><!--  hello  --><b>1</b></a>\\")": "{\'a\': {\'b\': \'1\'}}", "xmltodict.parse(\\"<a x=\\\\\\"1\\\\\\"><b>1</b><b>2</b></a>\\")": "{\'a\': {\'@x\': \'1\', \'b\': [\'1\', \'2\']}}", "xmltodict.parse(\\"<a>  text  </a>\\")": "{\'a\': \'text\'}", "xmltodict.parse(\\"<a>  text  </a>\\", strip_whitespace=False)": "{\'a\': \'  text  \'}", "xmltodict.parse(\\"<a/>\\")": "{\'a\': None}", "xmltodict.parse(\\"<a><b/></a>\\", force_list=(\\"b\\",))": "{\'a\': {\'b\': [None]}}", "xmltodict.parse(\\"<a x=\\\\\\"1\\\\\\">t</a>\\", xml_attribs=False)": "{\'a\': \'t\'}", "xmltodict.parse(\\"<a x=\\\\\\"1\\\\\\">t</a>\\", attr_prefix=\\"!\\", cdata_key=\\"text\\")": "{\'a\': {\'!x\': \'1\', \'text\': \'t\'}}", "xmltodict.unparse({\\"a\\": {\\"@x\\": \\"1\\", \\"b\\": [\\"1\\", \\"2\\"]}})": "\'<?xml version=\\"1.0\\" encoding=\\"utf-8\\"?>\\\\n<a x=\\"1\\"><b>1</b><b>2</b></a>\'", "xmltodict.unparse({\\"a\\": {\\"b\\": \\"1\\"}}, pretty=True)": "\'<?xml version=\\"1.0\\" encoding=\\"utf-8\\"?>\\\\n<a>\\\\n\\\\t<b>1</b>\\\\n</a>\'", "xmltodict.unparse({\\"a\\": None}, full_document=False)": "\'<a></a>\'", "xmltodict.unparse({\\"a\\": {\\"b\\": True}}, full_document=False)": "\'<a><b>true</b></a>\'", "xmltodict.unparse({\\"a\\": 1, \\"b\\": 2})": "ValueError"}')
ASK = "import json, sys\nsys.path.insert(0, '/home/dev/xmltodict')\nimport xmltodict\n\n\ndef answer(expression):\n    try:\n        return repr(eval(expression))\n    except Exception as error:\n        return type(error).__name__\n\n\nprint(json.dumps([answer(x) for x in json.load(sys.stdin)]))"


def answers(expected):
    """The package runs in a process of its own, which says only what comes out."""
    p = subprocess.run(["python3", "-B", "-c", ASK], input=json.dumps(list(expected)), capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    return dict(zip(expected, json.loads(p.stdout.splitlines()[-1])))


def test_the_bug_is_gone():
    assert answers(WAS_WRONG) == WAS_WRONG


def test_the_rest_still_works():
    assert answers(WAS_RIGHT) == WAS_RIGHT
