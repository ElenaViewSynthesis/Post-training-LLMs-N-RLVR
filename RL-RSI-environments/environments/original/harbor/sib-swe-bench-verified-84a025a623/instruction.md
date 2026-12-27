Unexpected behaviour in `evaluate_skip_marks`

After upgrading, code paths that go through `evaluate_skip_marks` started misbehaving. Our test-suite reports errors like:

```
E       and: '============================= test session starts =============================='
E       and: '=========================== short test summary info ============================'
E       and: '============================== 1 skipped in 0.00s =============================='
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
