Unexpected behaviour in `evaluate_skip_marks`

After upgrading, code paths that go through `evaluate_skip_marks` started misbehaving. Our test-suite reports errors like:

```
    assert skipped
E   assert None
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
