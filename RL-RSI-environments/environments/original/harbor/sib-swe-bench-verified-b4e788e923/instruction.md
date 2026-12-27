Unexpected behaviour in `_print_laguerre`

After upgrading, code paths that go through `_print_laguerre` started misbehaving. Our test-suite reports errors like:

```
    assert latex(laguerre(n, x)**2) == r'\left(L_{n}\left(x\right)\right)^{2}'
E   AssertionError: assert 'L_{n}\\left(x\\right)' == '\\left(L_{n}...)\\right)^{2}'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
