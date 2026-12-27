Unexpected behaviour in `_print_Cycle`

After upgrading, code paths that go through `_print_Cycle` started misbehaving. Our test-suite reports errors like:

```
    assert latex(Permutation(2, 4)*Permutation(5)) == r"\left( 2\; 4\right)\left( 5\right)"
E   AssertionError: assert '\\left( 2\\; 4\\right)' == '\\left( 2\\;...ft( 5\\right)'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
