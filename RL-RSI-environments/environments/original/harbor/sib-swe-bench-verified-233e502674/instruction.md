Unexpected behaviour in `parse_accept_lang_header`

After upgrading, code paths that go through `parse_accept_lang_header` started misbehaving. Our test-suite reports errors like:

```
OSError is raised if the default language is unparseable. ... ok
    self.assertEqual(trans_real.parse_accept_lang_header(value), tuple(expected))
AssertionError: Tuples differ: (('da', 1.0), ('en-gb', 0.8), ('en', 0.7)) != ()
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
