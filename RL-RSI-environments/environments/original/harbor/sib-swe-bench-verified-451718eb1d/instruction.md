Unexpected behaviour in `pytest_runtest_call`

After upgrading, code paths that go through `pytest_runtest_call` started misbehaving. Our test-suite reports errors like:

```
E       and: '============================= test session starts =============================='
E       and: '=================================== FAILURES ==================================='
E       and: '>       assert 0'
E       and: 'E       assert 0'
E       and: '============================== 1 failed in 0.02s ==============================='
>       assert 0
E       assert 0
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
