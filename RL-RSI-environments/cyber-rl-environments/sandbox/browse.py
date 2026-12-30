#!/usr/bin/env python3
"""@HELP@"""
import json
import socket
import sys
import time


def ask(actions):
    """What the browser answers. If it breaks on the way, it starts again with everything that is on its list. So nothing is asked for twice."""
    broke = ""
    for _ in range(1200):
        sent = False
        with socket.socket(socket.AF_UNIX) as s:
            try:
                s.connect("/var/lib/browse/browser.sock")
                sent = True
                f = s.makefile("rw", encoding="utf-8")
                f.write(json.dumps(actions) + "\n")
                f.flush()
                if line := f.readline():
                    out = json.loads(line)
                    return {**out, "error": out["error"] or broke}
            except (FileNotFoundError, ConnectionError):
                pass
        if sent and actions:
            actions, broke = [], "the browser broke and has started again. Look at the page before you go on"
        time.sleep(0.1)
    sys.exit("the browser doesn't answer")


def main():
    what, *actions = sys.argv[1:] or [""]
    if what not in ("show", "do") or what == "do" and not actions:
        print(__doc__.strip())
        sys.exit(0 if what in ("-h", "--help") else 2)
    out = ask(actions if what == "do" else [])
    print(out["text"])
    if out["error"]:
        sys.exit(f"error: {out['error']}")


if __name__ == "__main__":
    main()
