Unexpected behaviour in `_print_Diagram`

After upgrading, code paths that go through `_print_Diagram` started misbehaving. Our test-suite reports errors like:

```
    assert latex(d) == r"\emptyset"
E   AssertionError: assert '\\left \\{ \\right \\}' == '\\emptyset'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
