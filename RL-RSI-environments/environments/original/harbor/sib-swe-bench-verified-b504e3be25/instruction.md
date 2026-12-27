Unexpected behaviour in `send_mail`

After upgrading, code paths that go through `send_mail` started misbehaving. Our test-suite reports errors like:

```
    raise TypeError(f'{funcname}() argument must be str, bytes, or '
TypeError: join() argument must be str, bytes, or os.PathLike object, not 'NoneType'
    raise TypeError(f'{funcname}() argument must be str, bytes, or '
TypeError: join() argument must be str, bytes, or os.PathLike object, not 'NoneType'
    self.assertEqual(len(mail.outbox[0].alternatives), 1)
AssertionError: 0 != 1
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
