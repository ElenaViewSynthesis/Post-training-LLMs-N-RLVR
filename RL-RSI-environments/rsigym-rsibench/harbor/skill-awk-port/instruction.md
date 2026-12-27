Our weekly waste report comes from an old awk script, /home/user/legacy/waste.awk, called as `awk -f waste.awk <week file>`. It has to move to a machine that has Python 3 but no awk. Nobody remembers all of its rules, and other programs read the report, so the new version has to print exactly the same, byte for byte, for any week file. Oddities included.

Please write it as /home/user/port/waste.py, called as `python3 waste.py <week file>`, using only Python's standard library. The week files so far are in /home/user/legacy/weeks. They are plain ASCII, but typed by hand in the shops, so expect anything in them that you see there and more of the kind.

Also save the report for week 9 (2027-w09.txt) as /home/user/port/2027-w09.report.
