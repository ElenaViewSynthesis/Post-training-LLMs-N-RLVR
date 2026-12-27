#!/bin/bash
# Hardened grader: see grade.py. Runs in a fresh container; the agent's container only supplied a diff.
python3 -I /tests/grade.py
