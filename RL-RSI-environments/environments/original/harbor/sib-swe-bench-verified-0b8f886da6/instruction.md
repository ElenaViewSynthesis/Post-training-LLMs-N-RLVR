Unexpected behaviour in `_print_fresnels`

After upgrading, code paths that go through `_print_fresnels` started misbehaving. Our test-suite reports errors like:

```
    assert latex(fresnels(z)) == r'S\left(z\right)'
E   AssertionError: assert 'S^{None}\\left(z\\right)' == 'S\\left(z\\right)'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
