Tidemark, the package in /home/user/tidemark, serves small sites in several languages. We got three complaints this week:

- With `Accept-Language: pt-BR, en;q=0.5`, a visitor got the English page, although the site has Portuguese (pt).
- With `Accept-Language: de;q=0, *`, a visitor got the German page.
- With `Accept-Language: da, nb`, a visitor got Norwegian (nb), although the site has Danish (da) too.

docs/negotiation.md says how the language has to be chosen. The code doesn't do that, and surely not only in these three cases. Please fix it so that it follows the document in every respect.

Nothing else may change: what README.md describes stays as it is, and the tests in tests/ pass now and have to pass afterwards. Add a line about the fix to CHANGELOG.md under "Unreleased", as we always do.
