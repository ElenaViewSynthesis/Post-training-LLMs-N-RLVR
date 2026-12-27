Unexpected behaviour in `update`

After upgrading, code paths that go through `update` started misbehaving. Our test-suite reports errors like:

```
OSError is raised if the default language is unparseable. ... ok
    self.assertEqual(ngettext("%d singular", "%d plural", 0) % 0, "0 pluriel1")
AssertionError: '0 singulier' != '0 pluriel1'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
