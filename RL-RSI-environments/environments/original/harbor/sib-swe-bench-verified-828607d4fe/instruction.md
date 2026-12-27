Unexpected behaviour in `evaluate_xfail_marks`

After upgrading, code paths that go through `evaluate_xfail_marks` started misbehaving. Our test-suite reports errors like:

```
E       and: "E               KeyError: 'condition'"
E       and: '/testbed/src/_pytest/skipping.py:209: KeyError'
E       and: '=============================== 1 error in 0.04s ==============================='
        reraise: "Optional[Union[Type[BaseException], Tuple[Type[BaseException], ...]]]" = None,
E               KeyError: 'condition'
/testbed/src/_pytest/skipping.py:209: KeyError
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
