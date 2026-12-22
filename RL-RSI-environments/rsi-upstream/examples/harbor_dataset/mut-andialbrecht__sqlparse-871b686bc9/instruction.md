Unexpected behaviour in `__getattr__`

After upgrading, code paths that go through `__getattr__` started misbehaving. Our test-suite reports errors like:

```
E   TypeError: '_TokenType' object is not callable
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
