Unexpected behaviour in `_print_hermite`

After upgrading, code paths that go through `_print_hermite` started misbehaving. Our test-suite reports errors like:

```
    assert latex(hermite(n, x)**2) == r'\left(H_{n}\left(x\right)\right)^{2}'
E   AssertionError: assert 'H_{n}\\left(x\\right)' == '\\left(H_{n}...)\\right)^{2}'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
