Unexpected behaviour in `get_language_from_request`

After upgrading, code paths that go through `get_language_from_request` started misbehaving. Our test-suite reports errors like:

```
    self.assertEqual('pt-br', lang)
AssertionError: 'pt-br' != 'en-us'
    self.assertEqual('pt-br', g(r))
AssertionError: 'pt-br' != 'en'
    self.assertEqual('pt-br', g(r))
AssertionError: 'pt-br' != 'en'
    self.assertEqual(get_language_from_request(r), 'zh-hans')
AssertionError: 'en' != 'zh-hans'
    self.assertEqual(get_language_from_request(r), expected)
AssertionError: 'en' != 'zh-hans'
    self.assertEqual(get_language_from_request(r), expected)
AssertionError: 'en' != 'zh-hans'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
