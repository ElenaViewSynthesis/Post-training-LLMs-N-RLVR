Unexpected behaviour in `pytest_runtest_setup`

After upgrading, code paths that go through `pytest_runtest_setup` started misbehaving. Our test-suite reports errors like:

```
E       and: '============================= test session starts =============================='
E       and: '============================== 2 passed in 0.00s ==============================='
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
