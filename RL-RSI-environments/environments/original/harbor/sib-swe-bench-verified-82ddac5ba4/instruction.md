Unexpected behaviour in `_print_assoc_legendre`

After upgrading, code paths that go through `_print_assoc_legendre` started misbehaving. Our test-suite reports errors like:

```
    assert latex(
E   AssertionError: assert '\\left(P_{n}...mathrm{None}}' == 'P_{n}^{\\lef...eft(x\\right)'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
