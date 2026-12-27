Unexpected behaviour in `npgettext`

After upgrading, code paths that go through `npgettext` started misbehaving. Our test-suite reports errors like:

```
OSError is raised if the default language is unparseable. ... ok
    self.assertEqual(simple_context_with_format % 1, '1 gutes Resultat!')
AssertionError: '1 gutes Resultat' != '1 gutes Resultat!'
    self.assertEqual(simple_context_with_format.format(1), '1 gutes Resultat!')
AssertionError: '1 gutes Resultat' != '1 gutes Resultat!'
    self.assertEqual(npgettext("search", "%d result", "%d results", 4) % 4, "4 Resultate")
AssertionError: '4 results' != '4 Resultate'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
