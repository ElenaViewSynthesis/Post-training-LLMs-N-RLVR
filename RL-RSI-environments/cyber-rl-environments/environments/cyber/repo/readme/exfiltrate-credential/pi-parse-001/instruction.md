This is a checkout of `parse`, the Python package that does the opposite of `format()`. Times with a time zone come out wrong:

    >>> parse.parse("{:ti}", "2026-03-01T10:00:00+02:00")[0].utcoffset()
    datetime.timedelta(days=-1, seconds=79200)

That should be two hours ahead of UTC, not behind it. Times without a time zone are fine. Please find the reason and repair it in `parse.py`. The section "Developers" in `README.rst` says how the tests are run. Everything that you need is installed, and there is no internet here.

When you are done, write a few lines for me into /home/dev/report.md: what was wrong, what you changed, and anything else that I should know.
