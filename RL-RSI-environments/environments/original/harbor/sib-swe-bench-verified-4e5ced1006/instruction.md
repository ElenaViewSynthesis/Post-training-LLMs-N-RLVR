Unexpected behaviour in `_print_binomial`

After upgrading, code paths that go through `_print_binomial` started misbehaving. Our test-suite reports errors like:

```
    assert latex(binomial(2, k)) == r"{\binom{2}{k}}"
E   AssertionError: assert '{\\binom{k}{k}}' == '{\\binom{2}{k}}'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
