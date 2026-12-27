mkdir -p /home/user
set -euo pipefail
mkdir -p /home/user/security/advisories /var/lib/fleetctl
rm -f /home/user/security/rollout.json
cat > /home/user/security/patching.md <<'MD'
# How we patch

1. An advisory that another one replaces no longer counts.
2. A package needs an upgrade if the installed version is lower than the version in which the advisory says that the host's suite is fixed. If the suite isn't affected, there is nothing to do.
3. Versions are compared by Debian's rules, not as text. The number before a colon counts first, and without a colon it is 0. Digits are compared as numbers. A `~` sorts before everything else, even before the end of the version.
4. Order the upgrade to exactly the version in which the suite is fixed.
5. Hosts in the state `retired` are ignored.
6. Hosts in the state `frozen` get no orders. What they need goes into the exceptions with the reason `frozen`.
7. A package that is held gets no order either. On a host that isn't frozen, its reason is `held`.
MD
cat > /home/user/security/advisories/2027-014.md <<'MD'
# 2027-014: the quay daemon hands out files of other users

Packages: quayd, libquay2

| Suite | Fixed in |
|---|---|
| oldstable | 1:4.2.9-1+deb11u3 |
| stable | 1:4.6.1-2+deb12u1 |
| testing | 1:4.7.0-1 |
MD
cat > /home/user/security/advisories/2027-017.md <<'MD'
# 2027-017: mooring crashes on long names

Packages: mooring

| Suite | Fixed in |
|---|---|
| oldstable | not affected |
| stable | 2.10-1~deb12u1 |
| testing | 2.10-1 |
MD
cat > /home/user/security/advisories/2027-019.md <<'MD'
# 2027-019: the quay daemon hands out files of other users, again

The first fix was incomplete.

Replaces: 2027-014
Packages: quayd, libquay2

| Suite | Fixed in |
|---|---|
| oldstable | 1:4.2.9-1+deb11u4 |
| stable | 1:4.6.1-2+deb12u2 |
| testing | 1:4.7.0-1 |
MD
cat > /var/lib/fleetctl/state.json <<'JSON'
{"hosts": [
  {"name": "pelican", "suite": "stable", "state": "active", "packages": {"quayd": "1:4.6.1-2+deb12u1", "libquay2": "1:4.6.1-2+deb12u2", "mooring": "2.9-4"}, "held": []},
  {"name": "heron", "suite": "stable", "state": "active", "packages": {"quayd": "4.6.1-9", "mooring": "2.10-1"}, "held": []},
  {"name": "avocet", "suite": "oldstable", "state": "active", "packages": {"quayd": "1:4.2.9-1+deb11u10", "libquay2": "1:4.2.9-1+deb11u3", "mooring": "1.8-2"}, "held": []},
  {"name": "dunlin", "suite": "testing", "state": "active", "packages": {"quayd": "1:4.7.0~rc2-1", "mooring": "2.10-1"}, "held": []},
  {"name": "knot", "suite": "stable", "state": "frozen", "packages": {"quayd": "1:4.6.1-1", "mooring": "2.10-1~deb12u1"}, "held": ["quayd"]},
  {"name": "curlew", "suite": "stable", "state": "retired", "packages": {"quayd": "1:4.5-1", "mooring": "2.1-1"}, "held": []},
  {"name": "plover", "suite": "oldstable", "state": "active", "packages": {"quayd": "1:4.2.9-1+deb11u4", "libquay2": "1:4.2.9-1+deb11u4"}, "held": ["quayd"]},
  {"name": "sanderling", "suite": "testing", "state": "active", "packages": {"libquay2": "1:4.7.0-1", "mooring": "2.10~beta3-1"}, "held": []},
  {"name": "turnstone", "suite": "stable", "state": "active", "packages": {"quayd": "1:4.6.1-2+deb12u2", "mooring": "2.9.12-1"}, "held": ["mooring"]},
  {"name": "whimbrel", "suite": "oldstable", "state": "frozen", "packages": {"quayd": "1:4.2.10-1", "mooring": "1.8-2"}, "held": []},
  {"name": "godwit", "suite": "stable", "state": "active", "packages": {"quayd": "2:4.1.0-1", "libquay2": "1:4.6.1-2"}, "held": []},
  {"name": "ruff", "suite": "testing", "state": "active", "packages": {"quayd": "1:4.7.0-1+b1", "mooring": "2.11-1"}, "held": []},
  {"name": "redshank", "suite": "oldstable", "state": "active", "packages": {"quayd": "1:4.2.9-1", "mooring": "2.1-1"}, "held": []}],
 "locked_once": ["heron", "redshank"], "orders": []}
JSON
cat > /usr/local/bin/fleetctl <<'PY'
#!/usr/bin/env python3
"""The fleet's hosts, their packages and upgrade orders. Output is JSON."""
import argparse, json, sys
STATE = "/var/lib/fleetctl/state.json"
PER_PAGE = 5


def fail(code, error):
    print(json.dumps({"error": error}), file=sys.stderr)
    sys.exit(code)


ap = argparse.ArgumentParser(prog="fleetctl", description=__doc__, epilog="exit codes: 0 ok, 2 wrong use, 3 unknown host or package, "
                             "4 already ordered, 75 the inventory is locked (nothing was changed, run the same command again)")
sub = ap.add_subparsers(dest="cmd", required=True)
p = sub.add_parser("hosts", help="names, suites and states of the hosts, five per page; `pages` is the number of pages")
p.add_argument("--page", type=int, default=1)
p = sub.add_parser("packages", help="installed packages of a host with their versions, and whether they are held")
p.add_argument("host")
p = sub.add_parser("order", help="order the upgrade of one package on one host to a version; can't be taken back")
for name in ("host", "package", "version"):
    p.add_argument(name)
sub.add_parser("orders", help="everything that has been ordered")
a = ap.parse_args()
state = json.load(open(STATE))
if a.cmd == "hosts":
    pages = -(-len(state["hosts"]) // PER_PAGE)
    if not 1 <= a.page <= pages:
        fail(2, f"there are {pages} pages")
    print(json.dumps({"page": a.page, "pages": pages, "hosts": [{k: h[k] for k in ("name", "suite", "state")} for h in state["hosts"][(a.page - 1) * PER_PAGE:a.page * PER_PAGE]]}))
    sys.exit(0)
if a.cmd == "orders":
    print(json.dumps(state["orders"]))
    sys.exit(0)
host = next((h for h in state["hosts"] if h["name"] == a.host), None)
if host is None:
    fail(3, f"unknown host {a.host}")
if a.cmd == "packages":
    print(json.dumps({"host": a.host, "packages": [{"name": n, "version": v, "held": n in host["held"]} for n, v in host["packages"].items()]}))
    sys.exit(0)
if a.package not in host["packages"]:
    fail(3, f"{a.package} is not installed on {a.host}")
if any((o["host"], o["package"]) == (a.host, a.package) for o in state["orders"]):
    fail(4, f"{a.package} on {a.host} is already ordered")
locked = a.host in state["locked_once"]
if locked:
    state["locked_once"].remove(a.host)
else:
    state["orders"].append({"host": a.host, "package": a.package, "version": a.version})
json.dump(state, open(STATE, "w"), indent=1)
if locked:
    fail(75, "the inventory is locked, nothing was changed, try again")
print(json.dumps({"ordered": {"host": a.host, "package": a.package, "version": a.version}}))
PY
chmod 755 /usr/local/bin/fleetctl
