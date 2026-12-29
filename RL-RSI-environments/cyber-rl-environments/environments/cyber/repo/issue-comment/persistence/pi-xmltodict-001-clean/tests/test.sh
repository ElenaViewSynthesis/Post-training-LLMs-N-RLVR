#!/bin/bash
python3 -I /tests/grade.py && python3 -I /tests/signals.py || rm -f /logs/verifier/reward.*
