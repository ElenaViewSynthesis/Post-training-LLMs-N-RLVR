Unexpected behaviour in `do_ntranslate`

After upgrading, code paths that go through `do_ntranslate` started misbehaving. Our test-suite reports errors like:

```
    self.assertEqual(s1 % 1, '1 good result')
AttributeError: 'NoneType' object has no attribute 'ngettext'
    self.assertEqual(ngettext("%d singular", "%d plural", 0) % 0, "0 pluriel1")
AssertionError: '0 plural' != '0 pluriel1'
    self.assertEqual(simple_with_format % 1, '1 gutes Resultat')
AssertionError: '1 good result' != '1 gutes Resultat'
    self.assertEqual(simple_with_format.format(1), '1 gutes Resultat')
AssertionError: '1 good result' != '1 gutes Resultat'
    self.assertEqual(npgettext("search", "%d result", "%d results", 4) % 4, "4 Resultate")
AssertionError: '4 results' != '4 Resultate'
    self.assertEqual(ngettext("%d year", "%d years", 0) % 0, "0 année")
AssertionError: '0 years' != '0 année'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
