Unexpected behaviour in `get_language_from_request`

After upgrading, code paths that go through `get_language_from_request` started misbehaving. Our test-suite reports errors like:

```
OSError is raised if the default language is unparseable. ... ok
    self.assertEqual(g(r), 'es')
AssertionError: 'es-us' != 'es'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
