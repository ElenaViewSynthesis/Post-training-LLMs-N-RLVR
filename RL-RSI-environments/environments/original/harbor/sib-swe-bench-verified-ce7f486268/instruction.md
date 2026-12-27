Unexpected behaviour in `__new__`

After upgrading, code paths that go through `__new__` started misbehaving. Our test-suite reports errors like:

```
    assert Eq(x, 0) == Relational(x, 0)       # None ==> Equality
    raise ValueError("Invalid relational operator symbol: %r" % rop)
E   ValueError: Invalid relational operator symbol: None
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
