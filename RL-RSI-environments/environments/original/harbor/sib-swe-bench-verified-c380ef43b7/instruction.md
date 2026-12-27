Unexpected behaviour in `rhs`

After upgrading, code paths that go through `rhs` started misbehaving. Our test-suite reports errors like:

```
    assert Eq(x, 1).as_poly() == Poly(x - 1, x, domain='ZZ')
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
