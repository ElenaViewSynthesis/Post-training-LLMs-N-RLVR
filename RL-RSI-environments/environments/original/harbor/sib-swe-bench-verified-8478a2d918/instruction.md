Unexpected behaviour in `_print_Divergence`

After upgrading, code paths that go through `_print_Divergence` started misbehaving. Our test-suite reports errors like:

```
    assert latex(Divergence(3*A.x*A.j+A.i)) == r"\nabla\cdot \left(\mathbf{\hat{i}_{A}} + (3 \mathbf{{x}_{A}})\mathbf{\hat{j}_{A}}\right)"
    raise TypeError(str(arg) +
E   TypeError: -1000 cannot be interpreted correctly
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
