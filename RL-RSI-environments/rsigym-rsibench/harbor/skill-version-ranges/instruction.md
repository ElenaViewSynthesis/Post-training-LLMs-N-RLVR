Berth, the package in /home/user/berth, picks the version of a component to install. People complain:

- With `1.0.0-rc.9` and `1.0.0-rc.10` available, `^1.0.0-rc.1` picks rc.9.
- `^0.4.2` accepts 0.5.0, which isn't compatible.
- `^1.2.0` picked `2.0.0-beta.1`.

/home/user/berth/docs/versions.md says how versions and ranges work. Please fix the package so that it follows the document in every respect, not only in these cases. The functions that README.md describes keep their names and arguments, and the tests in tests/ have to pass as they do now.
