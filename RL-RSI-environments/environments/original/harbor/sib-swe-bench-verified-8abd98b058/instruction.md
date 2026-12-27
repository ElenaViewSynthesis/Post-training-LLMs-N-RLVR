Unexpected behaviour in `_print_CompositeMorphism`

After upgrading, code paths that go through `_print_CompositeMorphism` started misbehaving. Our test-suite reports errors like:

```
    assert latex(f2*f1) == "f_{2}\\circ f_{1}:A_{1}\\rightarrow A_{3}"
E   AssertionError: assert 'f_{1}\\circ ...htarrow A_{3}' == 'f_{2}\\circ ...htarrow A_{3}'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
