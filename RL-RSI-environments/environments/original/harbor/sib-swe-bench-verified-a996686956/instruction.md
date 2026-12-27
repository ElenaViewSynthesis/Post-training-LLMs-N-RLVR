Unexpected behaviour in `clean`

After upgrading, code paths that go through `clean` started misbehaving. Our test-suite reports errors like:

```
    self.assertFalse(form.is_valid())
AssertionError: True is not false
    self.assertFalse(form.is_valid())
AssertionError: True is not false
    self.assertFalse(form.is_valid())
AssertionError: True is not false
    self.assertFalse(form.is_valid())
AssertionError: True is not false
    self.assertEqual(form.user_cache, user)
AssertionError: None != <auth_tests.models.with_integer_username.[40 chars]6dc0>
    self.assertFalse(form.is_valid())
AssertionError: True is not false
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
