Unexpected behaviour in `plural`

After upgrading, code paths that go through `plural` started misbehaving. Our test-suite reports errors like:

```
    self.assertEqual(ngettext("%d singular", "%d plural", 0) % 0, "0 pluriel1")
TypeError: unsupported operand type(s) for %: 'NoneType' and 'int'
    self.assertEqual(simple_with_format.format(1), '1 gutes Resultat')
AttributeError: 'NoneType' object has no attribute 'format'
    self.assertEqual(npgettext("search", "%d result", "%d results", 4) % 4, "4 Resultate")
TypeError: argument of type 'NoneType' is not iterable
    self.assertEqual(ngettext("%d year", "%d years", 0) % 0, "0 année")
TypeError: unsupported operand type(s) for %: 'NoneType' and 'int'
    self.assertEqual(ngettext('year', 'years', 2), 'years')
AssertionError: None != 'years'
    self.assertEqual(simple_with_format % 1, '1 gutes Resultat')
AssertionError: None != '1 gutes Resultat'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
