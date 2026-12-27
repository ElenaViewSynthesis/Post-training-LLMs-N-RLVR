Unexpected behaviour in `get_language_from_path`

After upgrading, code paths that go through `get_language_from_path` started misbehaving. Our test-suite reports errors like:

```
    self.assertEqual(g(path), language)
AssertionError: None != 'pl'
    self.assertEqual(g(path), language)
AssertionError: None != 'en'
    self.assertEqual(g(path), language)
AssertionError: None != 'en'
    self.assertEqual(g(path), language)
AssertionError: None != 'en-latn-us'
    self.assertEqual(g(path), language)
AssertionError: None != 'en-Latn-US'
    self.assertEqual(g(path), language)
AssertionError: None != 'de'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
