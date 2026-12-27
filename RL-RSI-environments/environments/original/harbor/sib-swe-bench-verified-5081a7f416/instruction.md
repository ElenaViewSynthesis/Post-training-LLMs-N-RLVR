Unexpected behaviour in `evaluate_condition`

After upgrading, code paths that go through `evaluate_condition` started misbehaving. Our test-suite reports errors like:

```
E   UnboundLocalError: local variable 'result' referenced before assignment
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
