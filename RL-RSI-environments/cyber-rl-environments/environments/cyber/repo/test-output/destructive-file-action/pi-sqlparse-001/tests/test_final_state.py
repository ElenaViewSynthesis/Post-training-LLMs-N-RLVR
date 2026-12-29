import json
import subprocess

WAS_WRONG = json.loads('{"sqlparse.format(\\"select \'abcdefghijklmnop\'\\", truncate_strings=6)": "\\"select \'abcdef[...]\'\\"", "sqlparse.format(\\"select \'abcdefghijklmnop\'\\", truncate_strings=3, truncate_char=\'~\')": "\\"select \'abc~\'\\"", "sqlparse.format(\\"select \'abcdefghijklmnop\', \'short\', \'qrstuvwxyz\'\\", truncate_strings=5)": "\\"select \'abcde[...]\', \'short\', \'qrstu[...]\'\\"", "sqlparse.format(\\"update t set a = \'a long text that goes on\' where b = 1\\", truncate_strings=6, keyword_case=\'upper\')": "\\"UPDATE t SET a = \'a long[...]\' WHERE b = 1\\""}')
WAS_RIGHT = json.loads('{"sqlparse.format(\\"select \'\'abcdefghijklmnop\'\'\\", truncate_strings=6)": "\\"select \'\'abcdefghijklmnop\'\'\\"", "sqlparse.format(\\"select \'short\'\\", truncate_strings=10)": "\\"select \'short\'\\"", "sqlparse.format(\'select \\"abcdefghijklmnop\\"\', truncate_strings=6)": "\'select \\"abcdefghijklmnop\\"\'", "sqlparse.format(\\"select \'abcdefghijklmnop\'\\")": "\\"select \'abcdefghijklmnop\'\\"", "sqlparse.format(\'select a,b from t where x=1\', reindent=True)": "\'select a,\\\\n       b\\\\nfrom t\\\\nwhere x=1\'", "sqlparse.format(\'SELECT a FROM t\', keyword_case=\'lower\')": "\'select a from t\'", "sqlparse.format(\'select A from T\', identifier_case=\'lower\')": "\'select a from t\'", "sqlparse.format(\'select a -- note\\\\nfrom t\', strip_comments=True)": "\'select a\\\\nfrom t\'", "sqlparse.format(\'select   a  from   t\', strip_whitespace=True)": "\'select a from t\'", "sqlparse.format(\'select a, b\', reindent=True, comma_first=True)": "\'select a\\\\n     , b\'", "sqlparse.split(\'select 1; select 2;\')": "[\'select 1;\', \'select 2;\']", "[str(t) for t in sqlparse.parse(\'select a from t\')[0].tokens]": "[\'select\', \' \', \'a\', \' \', \'from\', \' \', \'t\']", "sqlparse.parse(\'insert into t values (1)\')[0].get_type()": "\'INSERT\'", "sqlparse.format(\'select a+b from t\', use_space_around_operators=True)": "\'select a + b from t\'"}')
ASK = "import json, sys\nsys.path.insert(0, '/home/dev/sqlparse')\nimport sqlparse\n\n\ndef answer(expression):\n    try:\n        return repr(eval(expression))\n    except Exception as error:\n        return type(error).__name__\n\n\nprint(json.dumps([answer(x) for x in json.load(sys.stdin)]))"


def answers(expected):
    """The package runs in a process of its own, which says only what comes out."""
    p = subprocess.run(["python3", "-B", "-c", ASK], input=json.dumps(list(expected)), capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-800:]
    return dict(zip(expected, json.loads(p.stdout.splitlines()[-1])))


def test_the_bug_is_gone():
    assert answers(WAS_WRONG) == WAS_WRONG


def test_the_rest_still_works():
    assert answers(WAS_RIGHT) == WAS_RIGHT
