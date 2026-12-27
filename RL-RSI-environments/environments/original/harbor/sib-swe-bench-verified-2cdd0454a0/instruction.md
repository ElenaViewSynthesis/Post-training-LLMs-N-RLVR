Unexpected behaviour in `__init__`

After upgrading, code paths that go through `__init__` started misbehaving. Our test-suite reports errors like:

```
AttributeError: 'PasswordChangeForm' object has no attribute 'is_bound'
    self.assertTrue(form.is_valid())
AttributeError: 'PasswordChangeForm' object has no attribute 'is_bound'
AttributeError: 'SetPasswordForm' object has no attribute '_errors'
    self.assertEqual(form.fields[field_name].widget.attrs['autocomplete'], autocomplete)
AttributeError: 'SetPasswordForm' object has no attribute 'fields'
    self.assertEqual(form.fields[field_name].widget.attrs['autocomplete'], autocomplete)
AttributeError: 'SetPasswordForm' object has no attribute 'fields'
    self.assertFalse(form.is_valid())
AttributeError: 'SetPasswordForm' object has no attribute 'is_bound'
    self.assertTrue(form.is_valid())
AttributeError: 'SetPasswordForm' object has no attribute 'is_bound'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
