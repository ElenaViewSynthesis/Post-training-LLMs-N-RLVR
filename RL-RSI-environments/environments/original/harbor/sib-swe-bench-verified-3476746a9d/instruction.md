Unexpected behaviour in `pytest_configure`

After upgrading, code paths that go through `pytest_configure` started misbehaving. Our test-suite reports errors like:

```
E       and: '============================= test session starts =============================='
E       and: '=================================== FAILURES ==================================='
E       and: '=========================== short test summary info ============================'
E       and: '============================== 1 failed in 0.00s ==============================='
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
