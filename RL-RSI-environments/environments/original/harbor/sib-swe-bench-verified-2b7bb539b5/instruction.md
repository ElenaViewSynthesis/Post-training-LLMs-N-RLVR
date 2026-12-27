Unexpected behaviour in `deactivate`

After upgrading, code paths that go through `deactivate` started misbehaving. Our test-suite reports errors like:

```
OSError is raised if the default language is unparseable. ... ok
    self.assertEqual(localize_input(value), expected)
AssertionError: '01.01.0001' != '0001-01-01'
    self.assertEqual(localize_input(value), expected)
AssertionError: '01.01.0001 00:00:00' != '0001-01-01 00:00:00'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
