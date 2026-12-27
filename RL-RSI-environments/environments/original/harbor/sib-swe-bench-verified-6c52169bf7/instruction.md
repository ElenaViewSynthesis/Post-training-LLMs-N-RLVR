Unexpected behaviour in `_post_clean`

After upgrading, code paths that go through `_post_clean` started misbehaving. Our test-suite reports errors like:

```
    self.assertFalse(form.is_valid())
AssertionError: True is not false
    self.assertEqual(len(form['password2'].errors), 2)
AssertionError: 0 != 2
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
