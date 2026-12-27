Unexpected behaviour in `canonical`

After upgrading, code paths that go through `canonical` started misbehaving. Our test-suite reports errors like:

```
E   TypeError: isinstance() arg 2 must be a type or tuple of types
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
