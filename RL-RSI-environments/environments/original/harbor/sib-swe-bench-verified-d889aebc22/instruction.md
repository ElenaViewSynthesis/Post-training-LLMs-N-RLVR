Unexpected behaviour in `pytest_runtest_makereport`

After upgrading, code paths that go through `pytest_runtest_makereport` started misbehaving. Our test-suite reports errors like:

```
    result.stdout.fnmatch_lines(expected)
E       and: '============================= test session starts =============================='
E       and: '=========================== short test summary info ============================'
E       and: '============================== 1 skipped in 0.00s =============================='
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
