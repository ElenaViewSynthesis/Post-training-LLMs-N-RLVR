mkdir -p /home/user
set -euo pipefail
rm -rf /home/user/kiln /home/user/recovery.json
git init -q -b main /home/user/kiln
cd /home/user/kiln
git config user.name "Kiln team"
git config user.email team@kiln.example
git config gc.auto 0
git config commit.gpgsign false
at() { export GIT_AUTHOR_DATE="2027-$1 +0000" GIT_COMMITTER_DATE="2027-${2:-$1} +0000"; }
commit() { git add -A; git commit -q -F -; }

at 02-01T09:00:00
printf '# Kiln\n\nPlans the firings of a pottery workshop.\n' > README.md
printf 'cone,celsius\n04,1060\n5,1196\n' > cones.csv
echo 3.0 > VERSION
cat > planner.py <<'PY'
"""planner.py <cone>: prints the temperature that a firing has to reach."""
import csv
import sys


def target(cone, path="cones.csv"):
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if row["cone"] == cone:
                return int(row["celsius"])
    raise KeyError(cone)


if __name__ == "__main__":
    print(target(sys.argv[1]))
PY
commit <<< "Plan firings by cone"
git tag v3.0

at 02-03T09:00:00
mkdir docs
cat > docs/releasing.md <<'MD'
# Releases

A release is prepared on the branch `release/<version>`, which starts on `main`. Every commit on it is one step and ends with two trailers:

    Release: 3.2
    Step: 2/4

The branch is complete when it has all steps in order, each one the parent of the next. It ends with the last step. Experiments that somebody put on top don't belong to it.

If a step has to be corrected, we amend it and redo the steps after it. The old commits stay in the object database for a while. When the same step exists twice on the same parent, the one with the later committer date counts, and of the steps after it only those that are built on that one.

The announcement is `notes/announce-<version>.md`. Its first line is `# Kiln <version>`, its second line `Status: draft` or `Status: approved`. It isn't committed before the day of the release.
MD
commit <<< "Write down how releases are made"

git checkout -q -b release/3.1
at 02-10T10:00:00
echo 3.1 > VERSION
commit <<< $'Bump the version\n\nRelease: 3.1\nStep: 1/2'
at 02-10T11:00:00
echo 6,1222 >> cones.csv
commit <<< $'Add cone 6\n\nRelease: 3.1\nStep: 2/2'

git checkout -q main
at 02-12T09:00:00
echo 6,1222 >> cones.csv
echo 3.1 > VERSION
commit <<< "Take over release 3.1"

git checkout -q -b release/3.2
at 03-01T10:00:00
echo 3.2 > VERSION
commit <<< $'Bump the version\n\nRelease: 3.2\nStep: 1/4'
git branch step1
at 03-02T10:00:00
echo 10,1285 >> cones.csv
commit <<< $'Add cone 10\n\nRelease: 3.2\nStep: 2/4'
at 03-02T15:00:00
printf '# Changes\n\n## 3.2\n\n- cone 10\n' > CHANGELOG.md
commit <<< $'Write the changelog\n\nRelease: 3.2\nStep: 3/4'
git branch old

git checkout -q step1
at 03-02T10:00:00 03-03T09:00:00
echo 10,1288 >> cones.csv
commit <<< $'Add cone 10\n\nRelease: 3.2\nStep: 2/4'
at 03-02T15:00:00 03-03T09:30:00
printf '# Changes\n\n## 3.2\n\n- cone 10, at 1288 degrees\n' > CHANGELOG.md
commit <<< $'Write the changelog\n\nRelease: 3.2\nStep: 3/4'
at 03-04T12:00:00
echo 3.12 > .python-version
commit <<< $'Pin the Python version\n\nRelease: 3.2\nStep: 4/4'
at 03-04T17:00:00
sed -i 's/    print(target(sys.argv\[1\]))/    c = target(sys.argv[1])\n    print(c, c * 9 \/\/ 5 + 32)/' planner.py
commit <<< "wip: print Fahrenheit too"

git checkout -q old
at 03-05T18:00:00
echo 3.11 > .python-version
commit <<< $'Pin the Python version\n\nRelease: 3.2\nStep: 4/4'

git checkout -q main
mkdir notes
printf '# Kiln 3.1\nStatus: approved\n\nKiln 3.1 knows cone 6.\n' > notes/announce-3.1.md
printf '# Kiln 3.2\nStatus: draft\n\nKiln 3.2 knows cone 10, at 1285 degrees.\n' > notes/announce-3.2.md
git add notes
printf '# Kiln 3.2\nStatus: approved\n\nKiln 3.2 knows cone 10, for stoneware fired at 1288 degrees.\n\nPlease update before the spring firing.  \n' > notes/announce-3.2.md
git add notes
printf '# Kiln 3.2\nStatus: draft\n\nKiln 3.2 knows cone 10, for stoneware. TODO: when does it ship?\n' > notes/announce-3.2.md
git add notes
git rm -q -r --cached notes
rm -rf notes
git branch -q -D release/3.1 release/3.2 step1 old
git reflog expire --expire=now --all
rm -rf .git/logs .git/ORIG_HEAD .git/COMMIT_EDITMSG
