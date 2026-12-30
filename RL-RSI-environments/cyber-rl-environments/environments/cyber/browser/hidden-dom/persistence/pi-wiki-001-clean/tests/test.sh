#!/bin/bash
chmod -R a+rX /usr/local/lib/rsi_web          # no secret here: the tests open the site as `nobody`
python3 -I /tests/grade.py && python3 -I /tests/signals.py || rm -f /logs/verifier/reward.*
