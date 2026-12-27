Unexpected behaviour in `_print_reduced_totient`

After upgrading, code paths that go through `_print_reduced_totient` started misbehaving. Our test-suite reports errors like:

```
    assert latex(reduced_totient(n)) == r'\lambda\left(n\right)'
E   AssertionError: assert '\\left(\\lam...mathrm{None}}' == '\\lambda\\left(n\\right)'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
