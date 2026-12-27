Unexpected behaviour in `clean_new_password2`

After upgrading, code paths that go through `clean_new_password2` started misbehaving. Our test-suite reports errors like:

```
    self.assertFalse(form.is_valid())
AssertionError: True is not false
    self.assertTrue(form.is_valid())
AssertionError: False is not true
    self.assertTrue(form.is_valid())
AssertionError: False is not true
    self.assertFalse(form.is_valid())
AssertionError: True is not false
    self.assertTrue(form.is_valid())
AssertionError: False is not true
    self.assertTrue(form.is_valid())
AssertionError: False is not true
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
