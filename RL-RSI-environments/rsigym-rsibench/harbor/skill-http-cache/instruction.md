Larder, the package in /home/user/larder, is a small HTTP cache. Our users see old pages:

- An answer with `Cache-Control: max-age=60` and `Age: 50` is served for a whole minute more.
- Our shared cache ignores `s-maxage`, and it even kept a page marked `private`.
- `Expires: 0` counts as fresh.

/home/user/larder/docs/caching.md has the rules. Please fix the package so that it follows them in every respect, also where nobody has complained yet. The methods stay as README.md describes them, and the tests in tests/ have to pass as they do now.
