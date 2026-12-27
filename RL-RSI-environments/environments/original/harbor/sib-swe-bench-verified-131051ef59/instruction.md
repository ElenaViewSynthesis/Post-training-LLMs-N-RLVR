Unexpected behaviour in `_add_local_translations`

After upgrading, code paths that go through `_add_local_translations` started misbehaving. Our test-suite reports errors like:

```
OSError: No translation files found for default language xxx.
    self.assertGettext('Time', 'LOCALE_PATHS')
  File "/testbed/tests/i18n/tests.py", line 1670, in assertGettext
    self.assertIn(
AssertionError: 'LOCALE_PATHS' not found in 'Zeit' : The string 'LOCALE_PATHS' isn't in the translation of 'Time'; the actual result is 'Zeit'.
    self.assertGettext('Time', 'LOCALE_PATHS')
  File "/testbed/tests/i18n/tests.py", line 1670, in assertGettext
    self.assertIn(
AssertionError: 'LOCALE_PATHS' not found in 'Zeit' : The string 'LOCALE_PATHS' isn't in the translation of 'Time'; the actual result is 'Zeit'.
    self.assertEqual(gettext('local country person'), nickname)
AssertionError: 'local country person' != 'aussie'
    self.assertEqual(gettext('local country person'), nickname)
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
