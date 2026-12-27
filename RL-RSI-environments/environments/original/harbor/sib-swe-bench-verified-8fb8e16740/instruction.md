Unexpected behaviour in `_eval_simplify`

After upgrading, code paths that go through `_eval_simplify` started misbehaving. Our test-suite reports errors like:

```
    assert Ge(x + y, x - y).simplify() == Ge(y, 0)
E   assert True == y >= 0
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
