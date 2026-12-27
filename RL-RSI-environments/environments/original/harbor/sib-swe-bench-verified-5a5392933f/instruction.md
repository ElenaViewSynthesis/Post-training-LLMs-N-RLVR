Unexpected behaviour in `clean_password2`

After upgrading, code paths that go through `clean_password2` started misbehaving. Our test-suite reports errors like:

```
    self.assertEqual(form.errors['password2'], [form.error_messages['password_mismatch']])
KeyError: 'password2'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
