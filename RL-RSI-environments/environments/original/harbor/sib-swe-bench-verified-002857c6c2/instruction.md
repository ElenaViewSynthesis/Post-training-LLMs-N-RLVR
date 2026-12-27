Unexpected behaviour in `save`

After upgrading, code paths that go through `save` started misbehaving. Our test-suite reports errors like:

```
    self.assertEqual(password_changed.call_count, 1)
AssertionError: 0 != 1
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
