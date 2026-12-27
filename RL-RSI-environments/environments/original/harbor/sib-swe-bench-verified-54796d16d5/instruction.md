Unexpected behaviour in `__new__`

After upgrading, code paths that go through `__new__` started misbehaving. Our test-suite reports errors like:

```
    assert Lt(0, 1) is S.true
E   assert 0 < 1 is True
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
