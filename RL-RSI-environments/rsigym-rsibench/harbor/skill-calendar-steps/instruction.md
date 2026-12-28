Tideplan, the package in /home/user/tideplan, plans things that repeat. Its dates are wrong:

- One month (`P1M`) after January 31, 2027 should be February 28, but it says March 2.
- The monthly series from January 31 goes on with February 28, March 28, April 28. It should come back to the 31st where there is one.
- `PT90M` is refused, although 90 minutes are a normal step.

/home/user/tideplan/docs/steps.md says how steps work. Please fix the package so that it follows the document in every respect. What README.md describes stays as it is, and the tests in tests/ have to pass as they do now. Use only Python's standard library.
