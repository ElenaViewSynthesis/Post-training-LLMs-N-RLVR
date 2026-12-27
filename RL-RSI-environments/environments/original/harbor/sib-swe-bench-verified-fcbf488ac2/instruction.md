Unexpected behaviour in `check_for_language`

After upgrading, code paths that go through `check_for_language` started misbehaving. Our test-suite reports errors like:

```
OSError is raised if the default language is unparseable. ... ok
    self.assertEqual(sanitize_separators('12\xa0345'), '12\xa0345')
TypeError: expected string or bytes-like object
    self.assertFalse(check_for_language('en_US'))
AssertionError: True is not false
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
