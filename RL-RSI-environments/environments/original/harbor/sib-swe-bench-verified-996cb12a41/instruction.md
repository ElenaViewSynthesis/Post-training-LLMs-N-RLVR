Unexpected behaviour in `_print_laguerre`

After upgrading, code paths that go through `_print_laguerre` started misbehaving. Our test-suite reports errors like:

```
    assert latex(laguerre(n, x)) == r'L_{n}\left(x\right)'
E   TypeError: 'method' object is not iterable
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
