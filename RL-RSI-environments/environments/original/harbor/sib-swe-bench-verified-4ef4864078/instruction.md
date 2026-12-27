Unexpected behaviour in `evaluate_skip_marks`

After upgrading, code paths that go through `evaluate_skip_marks` started misbehaving. Our test-suite reports errors like:

```
E       and: 'E               IndexError: tuple index out of range'
E       and: '/testbed/src/_pytest/skipping.py:182: IndexError'
E       and: '=============================== 1 error in 0.04s ==============================='
        reraise: "Optional[Union[Type[BaseException], Tuple[Type[BaseException], ...]]]" = None,
E               IndexError: tuple index out of range
/testbed/src/_pytest/skipping.py:182: IndexError
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
