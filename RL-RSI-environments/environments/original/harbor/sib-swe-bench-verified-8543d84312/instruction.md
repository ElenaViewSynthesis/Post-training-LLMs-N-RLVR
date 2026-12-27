Unexpected behaviour in `_print_chebyshevu`

After upgrading, code paths that go through `_print_chebyshevu` started misbehaving. Our test-suite reports errors like:

```
    assert latex(chebyshevu(n, x)) == r'U_{n}\left(x\right)'
E   AssertionError: assert '\\left(U_{n}...mathrm{None}}' == 'U_{n}\\left(x\\right)'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
