Unexpected behaviour in `_print_MatrixBase`

After upgrading, code paths that go through `_print_MatrixBase` started misbehaving. Our test-suite reports errors like:

```
    assert latex(h) == r"{\left[\begin{matrix}0 & 0\\0 & 0\end{matrix}\right]} : {{\mathbb{Q}\left[x\right]}^{2}} \to {{\mathbb{Q}\left[x\right]}^{2}}"
E   TypeError: unsupported operand type(s) for -: 'str' and 'str'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
