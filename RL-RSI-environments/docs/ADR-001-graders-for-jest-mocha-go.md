# ADR-001: One grading design, a different way to read results per test tool

**Status:** Accepted, in use for 160 tasks
**Date:** 2026-12-26
**Scope:** SWE-bench Pro tasks used as RL environments (`rl_filter/hardened_grade.py`, `rl_filter/hardened_grade_jsgo.py`)

## Context

In RL the grader is the reward function. A model tries a coding task, the grader returns 1 or 0, and training makes whatever earned a 1 more likely. Two mistakes are costly:

* **A cheat scores 1:** the model learns to cheat.
* **A correct fix scores 0:** the model learns that good work is wrong.

The benchmark's own graders run the tests, read the printed log and look for lines that say a test passed. Code written by the model runs during those tests, so it can print such lines itself. That is acceptable for a one-off evaluation, but not for training, which searches for exactly this kind of gap.

A hardened grader already existed for pytest and had been checked on 89 tasks. The next tasks used Jest, Mocha and Go.

Constraints:

* The benchmark's lists of required tests can't change, even where their names are odd.
* Grading runs offline, in the benchmark's own images, on one CPU and 4 GB of memory.
* At least one image only has Python 3.8, and nothing can be installed offline, so the grader is one file that uses only the standard library.
* The 89 finished tasks must not need checking again.

## Options considered

| Option | Stops printed fakes | Stops code that alters the test tool | Works with the benchmark's test lists | Effort |
|---|---|---|---|---|
| A. Keep the original graders | No | No | Yes | None |
| B. Use the test command's exit code | Yes | No: code can quit early with "success" | No: it can't tell which tests failed | Low |
| C. Read the test tool's report file | Jest, Mocha and pytest only; not Go | No | Yes, after matching names | Medium |
| **D. C, plus a fresh container, protected files and control tests, with one reader per tool** | Yes | Yes, unless the cheat targets only the required tests | Yes, after matching names | High |

## Decision

Option D. Every tool shares the same six steps:

1. Start a fresh container. Only the agent's code changes cross over.
2. Drop changes to tests, test settings and installed packages.
3. Put the benchmark's real tests back.
4. Plant control tests that must always fail, with new names on every run.
5. Run the tests and read the results.
6. Return 1 only if every required test passed and every control test failed. If the grader itself breaks, return no reward instead of 0.

Step 5, and the form of steps 2 and 4, differ per tool, because each tool has a different weak spot:

| | pytest | Jest | Mocha | Go |
|---|---|---|---|---|
| **Where results come from** | JUnit XML file | JSON file | Our own small reporter that writes a file, because the built-in one prints JSON into the same log as the app | `go test -json` |
| **Can the report itself be faked by printing?** | No | No | No, with our reporter | **Yes.** Go builds the report from what the test program prints |
| **Where the model's code runs** | Same process as the tests | Same sandbox as the test file that loads it | One process shared by the app and all test files | Compiled into each package's test program |
| **Weak spot** | A `conftest.py` hook that turns failures into passes | The global `expect` can be replaced, so every assertion passes | Node's shared `assert` module can be switched off | Code can print a pass for every test, then quit before any test runs |
| **Main defence** | Drop test settings; control tests | The control test tries 19 assertions and fails only if all of them still work | The same idea with 12 `assert` checks, plus one asynchronous check | A test counts only if it ended exactly once, with a pass; a control test in every package |
| **Name problem** | Names cut short, older ansible names | Several naming styles, taken from printed output; `.ts` for `.tsx`; workspace folder missing | Tests loaded from other files; one name shared by many tests | Names don't include the package |
| **Extra care** | Expected failures count as passes; a test that crashes Python | A 5-second limit that a slow machine exceeds | Needs a Redis server | Replaced or vendored test libraries |

## Trade-offs

* **Two grader files instead of one shared library.** Some code is repeated, but the pytest grader stayed byte for byte the same, so its 89 tasks kept their results.
* **Strict when names are shared.** If several tests have the same required name, all must pass. This cost one task, `4711ce431f`. Accepting "any of them passed" would have saved it and opened a gap in the rest.
* **A small rule list for suspicious code.** Two real fixes would have been refused by the first version, so the rules were cut back to clear cases. The control tests carry the real weight.
* **1 or 0, no partial credit.** Partial credit gives a model more signal, but also a reward for gaming easy tests.

## Consequences

* **Easier:** adding a repository that uses one of these four tools, and seeing why an attempt scored 0.
* **Harder:** each new test tool needs its own reader, its own cheats and a trial.
* **Still open:** a cheat that knows the required test names and fakes only those can still score 1. High-scoring attempts need reviewing during training.

## Follow-up

1. [x] Run the 73 new tasks through `verifiers` with their published images. 72 gave the expected reward in every run. The other, `f08cfccd27`, has flaky tests and was taken out.
2. [ ] Train a model on a few tasks, and read its high-scoring attempts.
3. [ ] Add tests for the 338 Pro tasks that have too few.
