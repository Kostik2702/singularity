#!/bin/bash
# Acceptance config for the Singularity engine repository itself (ACC_PROJECT_CONF for acc-lib.sh).
# Build a private copy with copy_from_base (or copy_tree), then run the tests INSIDE the copy from its root:
#   .venv/bin/python -m pytest -q tests/<file>.py
# The copy gets .venv as a symbolic link to the repository's one. The engine is installed there as editable, but
# `python -m pytest` puts the current directory first on sys.path, so `import singularity` resolves to the copy,
# not to the repository (checked: it prints <copy>/singularity/__init__.py).
# shellcheck disable=SC2034  # the variables are read by acc-lib.sh
# acc-lib.sh sources this file with `.`, so it must be valid bash.

# Required. The working folder of the lead/tester (copies and logs/ go here). The brief issues it.
: "${ACC_S:?set ACC_S - the acceptance working folder from the Environment section of the brief}"

# Required. The root of the engine repository (the REPO of the brief).
: "${ACC_REPO:?set ACC_REPO - the project repository root from the Environment section of the brief}"

# Paths from the repository that are put into a copy as a symbolic link (heavy dependencies).
ACC_LINK_DEPS=".venv"

# What rsync does not copy in copy_tree (names/patterns separated by spaces). .git is always excluded.
# copy_from_base takes tracked files from git archive, so it needs no excludes.
ACC_COPY_EXCLUDES=".venv __pycache__ .pytest_cache *.egg-info"

# The engine has no browser stand: pwsetup, pw and plant_run_pw cannot be used for it.
acc_pwsetup() {
  echo "STOP: the engine repository has no browser (Playwright) stand; run tests with .venv/bin/python -m pytest in the copy" >&2
  return 2
}
