Unexpected behaviour in `__init__`

After upgrading, code paths that go through `__init__` started misbehaving. Our test-suite reports errors like:

```
AttributeError: 'UserCreationForm' object has no attribute 'fields'
AttributeError: 'UserCreationForm' object has no attribute 'fields'
AttributeError: 'UserCreationForm' object has no attribute 'fields'
AttributeError: 'UserCreationForm' object has no attribute 'fields'
AttributeError: 'UserCreationForm' object has no attribute 'fields'
AttributeError: 'UserCreationForm' object has no attribute 'fields'
AttributeError: 'CustomUserCreationForm' object has no attribute 'fields'
AttributeError: 'UserCreationForm' object has no attribute 'fields'
AttributeError: 'UserCreationForm' object has no attribute 'fields'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
