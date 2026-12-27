Unexpected behaviour in `reversedsign`

After upgrading, code paths that go through `reversedsign` started misbehaving. Our test-suite reports errors like:

```
    assert eq.reversedsign == Eq(-x, -y)
E   assert Eq(x, y) == Eq(-x, -y)
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
