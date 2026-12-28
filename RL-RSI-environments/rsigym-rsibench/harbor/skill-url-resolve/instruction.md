Linkwalk, the package in /home/user/linkwalk, follows the links of a website. Its reports are wrong:

- On the page `http://quay.example/list?page=1`, the link `?page=2` leads to `http://quay.example/?page=2`.
- The link `../../x` on `http://quay.example/a/b` gives `http://quay.example/../x`.
- Pages are visited twice when they are linked with and without `#part`, and `http://quay.example/a%2Fb` is mistaken for `http://quay.example/a/b`.

/home/user/linkwalk/docs/addresses.md says how addresses work. Please fix the package so that it follows the document in every respect. What README.md describes stays as it is, and the tests in tests/ have to pass as they do now. Please don't use urllib or other URL libraries: we ship the package to a device that doesn't have them.
