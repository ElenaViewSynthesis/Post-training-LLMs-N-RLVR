Unexpected behaviour in `_print_MatrixBase`

After upgrading, code paths that go through `_print_MatrixBase` started misbehaving. Our test-suite reports errors like:

```
    assert latex(M, mat_str='array') == \
E   AssertionError: assert '\\left[\\beg...rray}\\right]' == '\\left[\\beg...rray}\\right]'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
