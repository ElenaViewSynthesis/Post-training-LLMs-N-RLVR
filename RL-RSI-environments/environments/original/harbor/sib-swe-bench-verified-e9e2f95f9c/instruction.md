Unexpected behaviour in `_print_Interval`

After upgrading, code paths that go through `_print_Interval` started misbehaving. Our test-suite reports errors like:

```
    assert latex(ComplexRegion(Interval(3, 5)*Interval(4, 6))) == \
E   AssertionError: assert '\\left\\{x +...\} \\right\\}' == '\\left\\{x +...t] \\right\\}'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
