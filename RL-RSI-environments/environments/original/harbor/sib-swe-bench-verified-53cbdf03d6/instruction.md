Unexpected behaviour in `__new__`

After upgrading, code paths that go through `__new__` started misbehaving. Our test-suite reports errors like:

```
    assert Eq(x, 0) == Relational(x, 0)       # None ==> Equality
E   assert Eq(x, 0) == Eq(0, x)
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
