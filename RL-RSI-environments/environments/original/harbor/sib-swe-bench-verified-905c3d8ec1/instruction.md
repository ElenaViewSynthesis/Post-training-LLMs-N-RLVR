Unexpected behaviour in `clean_password2`

After upgrading, code paths that go through `clean_password2` started misbehaving. Our test-suite reports errors like:

```
    self.assertEqual(form['password2'].errors, [])
AssertionError: ['The two password fields didn’t match.'] != []
    self.assertTrue(form.is_valid())
AssertionError: False is not true
    self.assertTrue(form.is_valid())
AssertionError: False is not true
    self.assertTrue(form.is_valid())
AssertionError: False is not true
    self.assertTrue(form.is_valid())
AssertionError: False is not true
    self.assertTrue(form.is_valid())
AssertionError: False is not true
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
