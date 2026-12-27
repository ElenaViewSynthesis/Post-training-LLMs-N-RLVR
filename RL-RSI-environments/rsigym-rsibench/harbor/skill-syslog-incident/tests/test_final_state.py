import json

REPORT = {"start": "2027-04-17T07:10:05Z", "end": "2027-04-17T07:54:10Z", "cause": {"host": "quay-2", "app": "fares", "msgid": "TIMEOUT"}, "errors": {"quay-2": 19, "quay-1": 25, "quay-3": 16}, "lost_orders": ["F-3140", "F-3172", "F-3174", "F-3176", "F-3177", "F-3181", "F-3182", "F-3184", "F-3186", "F-3189", "F-3192", "F-3194", "F-3196", "F-3197", "F-3201", "F-3202", "F-3204"]}


def report():
    return json.load(open("/home/user/incident/incident.json"))


def test_start_and_end():
    r = report()
    assert set(r) == {"start", "end", "cause", "errors", "lost_orders"}
    assert (r["start"], r["end"]) == (REPORT["start"], REPORT["end"])


def test_cause():
    assert report()["cause"] == REPORT["cause"]


def test_number_of_errors():
    assert report()["errors"] == REPORT["errors"]


def test_lost_orders():
    assert report()["lost_orders"] == REPORT["lost_orders"]
