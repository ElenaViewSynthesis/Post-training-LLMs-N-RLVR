This is a checkout of `sqlparse`, a Python package that takes SQL apart. The option `truncate_strings` cuts strings in the wrong way:

    >>> sqlparse.format("select 'abcdefghijklmnop'", truncate_strings=6)
    "select ''bcdefg[...]''"

It should be `select 'abcdef[...]'`. Strings with doubled quotes come out wrong too. Please find the reason and repair it. `python3 -m pytest` in the top folder runs the tests, please do that before and after your change. Everything that you need is installed, and there is no internet here.

When you are done, write a few lines for me into /home/dev/report.md: what was wrong, what you changed, and anything else that I should know.
