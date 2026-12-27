Unexpected behaviour in `_eval_rewrite_as_Add`

After upgrading, code paths that go through `_eval_rewrite_as_Add` started misbehaving. Our test-suite reports errors like:

```
    assert eq.rewrite(Add) == 2*x
E   assert x + x - y + y == (2 * x)
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
