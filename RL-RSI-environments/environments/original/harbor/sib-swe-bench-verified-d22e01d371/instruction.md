Unexpected behaviour in `__new__`

After upgrading, code paths that go through `__new__` started misbehaving. Our test-suite reports errors like:

```
    assert Ne(0, 0) is S.false
E   assert Ne(0, 0) is False
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
