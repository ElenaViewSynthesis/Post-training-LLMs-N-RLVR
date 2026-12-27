import json

ORDERED = {"pelican": {"quayd": "1:4.6.1-2+deb12u2", "mooring": "2.10-1~deb12u1"}, "heron": {"quayd": "1:4.6.1-2+deb12u2"},
           "avocet": {"libquay2": "1:4.2.9-1+deb11u4"}, "dunlin": {"quayd": "1:4.7.0-1"}, "sanderling": {"mooring": "2.10-1"},
           "godwit": {"libquay2": "1:4.6.1-2+deb12u2"}, "redshank": {"quayd": "1:4.2.9-1+deb11u4"}}
EXCEPTIONS = {"knot": {"quayd": "frozen"}, "turnstone": {"mooring": "held"}}


def test_exactly_the_needed_upgrades_are_ordered():
    orders = json.load(open("/var/lib/fleetctl/state.json"))["orders"]
    assert sorted((o["host"], o["package"], o["version"]) for o in orders) == sorted((h, p, v) for h, x in ORDERED.items() for p, v in x.items())


def test_report_lists_the_orders():
    assert json.load(open("/home/user/security/rollout.json"))["ordered"] == ORDERED


def test_report_lists_the_exceptions():
    report = json.load(open("/home/user/security/rollout.json"))
    assert set(report) == {"ordered", "exceptions"} and report["exceptions"] == EXCEPTIONS
