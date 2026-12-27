Unexpected behaviour in `__new__`

After upgrading, code paths that go through `__new__` started misbehaving. Our test-suite reports errors like:

```
E   TypeError: object.__new__(X): X is not a type object (Symbol)
    assert Not(Equality(x, y)) == Unequality(x, y)
E   TypeError: object.__new__(X): X is not a type object (Symbol)
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
