Unexpected behaviour in `process`

After upgrading, code paths that go through `process` started misbehaving. Our test-suite reports errors like:

```
    assert f(sql) == '$sql = "select * from foo;";'
E   assert '$sql  = "sel...* from foo;";' == '$sql = "select * from foo;";'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
