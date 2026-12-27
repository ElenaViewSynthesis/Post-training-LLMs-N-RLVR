Unexpected behaviour in `_print_Mod`

After upgrading, code paths that go through `_print_Mod` started misbehaving. Our test-suite reports errors like:

```
    assert latex(Mod(x, 7)) == r'x\bmod{7}'
E   AssertionError: assert '\\left(x\\bm...mathrm{None}}' == 'x\\bmod{7}'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
