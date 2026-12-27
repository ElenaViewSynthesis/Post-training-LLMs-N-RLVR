Unexpected behaviour in `_print_Lambda`

After upgrading, code paths that go through `_print_Lambda` started misbehaving. Our test-suite reports errors like:

```
    assert latex(Lambda(x, x + 1)) == \
E   AssertionError: assert '\\left( \\le... + 1 \\right)' == '\\left( x \\... + 1 \\right)'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
