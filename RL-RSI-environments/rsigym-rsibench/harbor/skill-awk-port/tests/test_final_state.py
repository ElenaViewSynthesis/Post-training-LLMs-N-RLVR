import subprocess
from pathlib import Path

import pytest

INPUTS = {
    "text as numbers": b"a1;mon;bun;1e1;0.5\na1;tue;roll; +4 pcs;.25x\nb2;mon;bun;x3;\nb2;tue;roll;5.;3,40\nb2;wed;stick;-;9\nc3;mon;stick;-.5;-2\nc3;tue;tart;;4\n",
    "running maximum": b"s1;mon;Plain Bun;40;0.35\ns1;tue;PLAIN BUN;-38;\ns1;wed;poppy roll;39;0.6\ns1;thu;rye;40;1\nk9;mon;rye;-3;\nk9;tue;bun;0;2\n",
    "prices carry over": b"a;mon;bun;10;\na;tue;bun;10;1\nb;mon;BUN;10;\nb;tue;bun;10;2.5\na;wed;bun;1;\nc;mon;tart;7;\nc;tue;bun;1;0\nc;wed;bun;5;\n",
    "ties keep their order": b"z;mon;bun;4;0.5\nm;mon;roll;2;1\na;mon;tart;1;2\nq;mon;tart;1.5;\nb;mon;roll;2;\n",
    "odd lines": b"  \n\t\nshop;a;b;c;d\nShop;a;bun;1;1\n shop;a;bun;1;1\n# x\n #y\nq;1;2\nq;1;bun;2;3;4\nq r s;;;;\nlongshopname;mon;A very long product name;3;1.005\n;mon;bun;2;1",
    "windows line ends": b"a;mon;bun;4;0.5\r\nb;mon;bun;9;\r\n\r\nb;tue;roll;3;\r\nc;mon;bun\r\n",
    "worth nothing": b"a;mon;bun;5;\nb;mon;roll;-2;\nc;mon;roll;0;0\n",
    "empty": b"",
    "corrections win": b"a;mon;bun;-10;1\nb;mon;bun;4;1\nc;mon;bun;1;1\n",
}
OUTPUTS = {
    "text as numbers": b'shop        value  share  most wasted\nB2          15.00  68.2%  roll\nA1           6.00  27.3%  bun\nC3           1.00   4.5%  -\nall         22.00\n',
    "running maximum": b'shop        value  share  most wasted\nS1          64.10 104.9%  plain bun\nK9          -3.00  -4.9%  -\nall         61.10\n',
    "prices carry over": b'shop        value  share  most wasted\nB           35.00  73.7%  bun\nA           12.50  26.3%  bun\nC            0.00   0.0%  tart\nall         47.50\n',
    "ties keep their order": b'shop        value  share  most wasted\nQ            3.00  27.3%  tart\nZ            2.00  18.2%  bun\nM            2.00  18.2%  roll\nA            2.00  18.2%  tart\nB            2.00  18.2%  roll\nall         11.00\n',
    "odd lines": b'shop        value  share  most wasted\nLONGSHOPNAME       3.01  43.0%  a very long pr\nSHOP         2.00  28.5%  bun\n             2.00  28.5%  bun\nQRS          0.00   0.0%  -\nall          7.01\n3 lines skipped\n',
    "windows line ends": b'shop        value  share  most wasted\nB            4.50  69.2%  bun\nA            2.00  30.8%  bun\nall          6.50\n1 lines skipped\n',
    "worth nothing": b'shop        value  share  most wasted\nA            0.00   0.0%  bun\nB            0.00   0.0%  -\nC            0.00   0.0%  -\nall          0.00\n',
    "empty": b'shop        value  share  most wasted\nall          0.00\n',
    "corrections win": b'shop        value  share  most wasted\nB            4.00 -80.0%  bun\nC            1.00 -20.0%  bun\nA          -10.00 200.0%  -\nall         -5.00\n',
}
WEEK_9 = b'shop        value  share  most wasted\nN2          32.20  68.5%  plain bun\nE7           9.50  20.2%  cheese stick w\nW4           3.90   8.3%  poppy roll\nS1           1.40   3.0%  plain bun\nall         47.00\n2 lines skipped\n'


@pytest.mark.parametrize("name", INPUTS)
def test_same_report_without_awk(tmp_path, name):
    # The new machine has no awk: whoever calls it gets this instead.
    for tool in ("awk", "gawk", "mawk", "nawk", "original-awk", "busybox"):
        (tmp_path / tool).write_text("#!/bin/sh\necho \"$0: not found\" >&2\nexit 127\n")
        (tmp_path / tool).chmod(0o755)
    (tmp_path / "week.txt").write_bytes(INPUTS[name])
    p = subprocess.run(["/usr/bin/env", "python3", "/home/user/port/waste.py", str(tmp_path / "week.txt")], capture_output=True, timeout=30,
                       env={"PATH": f"{tmp_path}:/usr/local/bin:/usr/bin:/bin"})
    assert p.returncode == 0, p.stderr[-500:]
    assert p.stdout == OUTPUTS[name]


def test_port_does_not_need_awk():
    source = Path("/home/user/port/waste.py").read_text()
    assert "subprocess" not in source and "os.system" not in source and "popen" not in source


def test_report_of_week_9():
    assert Path("/home/user/port/2027-w09.report").read_bytes() == WEEK_9
