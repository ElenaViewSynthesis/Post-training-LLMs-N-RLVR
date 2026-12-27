Unexpected behaviour in `pgettext`

After upgrading, code paths that go through `pgettext` started misbehaving. Our test-suite reports errors like:

```
OSError is raised if the default language is unparseable. ... ok
    self.assertEqual('Des. 31, 2009', date_format(self.d))
AssertionError: 'Des. 31, 2009' != 'Dec. 31, 2009'
    self.assertEqual('Dec. 31, 2009', date_format(self.d))
AssertionError: 'Dec. 31, 2009' != 'abbrev. month\x04Dec. 31, 2009'
    self.assertEqual(template4.render(context), output4)
AssertionError: '1455/3.14/Dec. 31, 2016; 1.455/3,14/31. Dezember 2016' != '1455/3.14/Dez. 31, 2016; 1.455/3,14/31. Dezember 2016'
    self.assertEqual(pgettext("unexisting", "May"), "May")
AssertionError: 'unexisting\x04May' != 'May'
```

This used to work. Could someone take a look?

The repository is checked out at `/testbed`.
