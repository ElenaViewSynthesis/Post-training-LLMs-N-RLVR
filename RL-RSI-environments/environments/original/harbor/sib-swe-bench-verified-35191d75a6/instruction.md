Unexpected behaviour in `_eval_rewrite_as_Add`

After upgrading, code paths that go through `_eval_rewrite_as_Add` started misbehaving. Our test-suite reports errors like:

```
    assert eq.rewrite(Add, evaluate=None).args == (x, x, y, -y)
E   assert (x, y, x, -y) == (x, x, y, -y)
E     At index 1 diff: y != x
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
