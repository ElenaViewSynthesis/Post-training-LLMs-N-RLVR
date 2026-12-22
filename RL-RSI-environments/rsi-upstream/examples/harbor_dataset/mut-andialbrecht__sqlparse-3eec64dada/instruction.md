Unexpected behaviour in `process`

After upgrading, code paths that go through `process` started misbehaving. Our test-suite reports errors like:

```
    assert res == 'select * from "foo"."bar"'
E   assert 'select * from "FOO"."BAR"' == 'select * from "foo"."bar"'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
