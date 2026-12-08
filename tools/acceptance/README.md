# tools/acceptance — the shared part of acceptance

- `acc-lib.sh` — a bash library for the lead's and the tester's acceptance: a private copy of the project tree (`copy_from_base`, `copy_tree`), plants in that copy (`plant_swap`/`plant_restore`/`plant_run`/`plant_run_pw`), the lead's DIFF file (`lead_diff`) and its sha file (`diff_sha`) for the brief and the tester's checks of it (`src_matches_brief`), the tester's registered edits of existing files (`tester_edit`), the checks that close a run (`copy_inputs_intact`, `src_untouched`), `run`, Playwright on the issued port (`pwsetup`, `pw`) and the repository snapshot (`snapshot_repo`/`repo_untouched`). Sourced from bash only.
- `brief-common.md` — the executor's common rules; it goes into the brief, the project-specific values come from the brief's Environment section.
- `project.example.sh` — a sample project config (sys-design-app values).
- `engine.conf.sh` — the config for the engine repository itself: `ACC_PROJECT_CONF=<repo>/tools/acceptance/engine.conf.sh`. Tests in a copy run as `.venv/bin/python -m pytest ...` from the copy's root (the current directory comes first on `sys.path`, so `import singularity` resolves to the copy, not to the editable install of the repository).

## Connect a project

1. Copy `project.example.sh` next to the project and edit it: `ACC_LINK_DEPS`, `ACC_COPY_EXCLUDES`, `acc_pwsetup`. `ACC_S` (the working folder) and `ACC_REPO` (the repository root) come from the environment: the brief issues them. **The port is not in the config**: `ACC_PORT` is an environment variable from the brief with no default, and the library refuses (exit 2) where a port is needed (`port_free`, `pw`, `pwsetup`, `plant_run_pw`).
2. Write the whole acceptance as ONE bash script and run it as `bash script.sh`:

```bash
export ACC_S=/abs/working/folder ACC_REPO=/abs/repo ACC_PROJECT_CONF=/abs/config.sh
source /path/to/tools/acceptance/acc-lib.sh
```

The library stops (`exit`) at load if there is no config, if `ACC_S` or `ACC_REPO` is empty or not absolute, or if `ACC_S` is `/`, is `$HOME`, is an ancestor of `$HOME` or lies inside `ACC_REPO` — before anything is created.

## State lives on disk, not in the shell

Every tool call is a new shell: variables, `cd` and functions of the previous call are gone, and a subshell `( ... )` loses them too. So no function reads a global variable set by another call. A copy is described by its path alone, and its records sit next to it inside `ACC_S`:

| Record | What it holds |
|---|---|
| `<copy>.inputs.sha` | sha-256 of every file of the copy as built (`./path`, sha256sum format) |
| `<copy>.src.sha` | sha-256, by absolute path, of the shared-tree files the copy was taken from: the DIFF files for `copy_from_base`, every copied file for `copy_tree` |
| `<copy>.orig/<path>` | the original of a file, saved by `plant_swap` before its first change (`plant_restore` puts it back and removes it), or by `tester_edit` before the tester's first edit of an existing file |
| `<copy>.tester_edits` | the paths registered with `tester_edit`, one per line |
| `<copy>.plant/<path>` | the `plant_swap` snapshot of a file registered with `tester_edit` (its state with the tester's edit); `plant_restore` returns it to that state |

A function that is given a copy without these records refuses (exit 9). No hash or awk call reads stdin, and an empty argument is a refusal (exit 2), never a silent pass.

## Functions

Build a copy (it goes strictly inside `ACC_S`, outside `ACC_REPO`, without `.git`):

| Function | What it does |
|---|---|
| `copy_from_base <BASE_SHA> <copy> <DIFF file>` | the tester's copy: `git archive BASE_SHA`, then the DIFF taken from `ACC_REPO` with `lead_diff` (`git diff --name-status BASE_SHA` plus the untracked files as `A`): A/M and C take the file, D deletes it, R deletes the old path and takes the new one. An unknown status, a malformed line, an absolute path, `.`/`..` anywhere in a path, a quoted path (a name with a tab, a quote or a backslash; non-ASCII names are not quoted by `lead_diff`), or a path that is not a plain file or passes a symlink (in the repository or in the copy) — refusal (exit 7) BEFORE any change. Each DIFF file replaces the base file regardless of size and mtime (the base file is removed first). The `.src.sha` line is the sha of the shared-tree file, and the copied file must have the same sha, otherwise exit 8. Then guard, `<copy>.inputs.sha`, `<copy>.src.sha` |
| `copy_tree <source> <copy>` | a copy of a tree as it is (no base): rsync without `.git` and `ACC_COPY_EXCLUDES`, the same records |
| `copy_guard <source> <copy>` | the checks above, callable on their own (exit 9). The copy may not be `ACC_S/logs` or `ACC_S/reports`, or lie inside them, in any letter case and also while the folder does not exist yet (the refusal comes before anything is written): it would replace the folder of the logs or of the reports. Nor may a component of the copy path end in `.orig`, `.plant`, `.inputs.sha`, `.src.sha` or `.tester_edits`: those are the records of another copy |

A copy "before the fix" (a new test must be red on the oracle assertion there) is `copy_from_base <BASE_SHA> <copy0> <an empty DIFF file>`: the pure base, and the new tests are added to it as new files.

The DIFF and the sha file of the brief — the lead writes them, the tester checks them. The coder may not `git add` (`brief-common.md` item 10), so his new files, his tests too, are untracked, and a rename made without git is a D and a new file: `git diff --name-status` alone never lists them, and every check would still pass on a copy without them. That is why the DIFF is taken by `lead_diff`, never by a hand-written `git diff`. The format is defined in code, in one place: `copy_from_base` writes `<copy>.src.sha` and `diff_sha` writes the file for the brief with the same function. A line is `<sha-256>  <ACC_REPO resolved>/<path>`; the files are the ones the copy takes from the repository (A/M, the new side of R/C — not D and not the old side of R). The repository path is the resolved one (symlinks and `/tmp` against `/private/tmp` do not matter); the order of lines does not matter. Never write this file by hand or with `shasum`: five of the six natural ways differ from the library's.

| Function | What it does |
|---|---|
| `lead_diff <repo> <BASE_SHA> <out>` | **lead**, at the coder's verdict: writes the DIFF file: `git -c core.quotePath=false diff --name-status <BASE_SHA>` plus every untracked, not ignored file (`git ls-files --others --exclude-standard`) as `A<TAB><path>` (a rename without git is D + A). Validates it as `copy_from_base` does (exit 7, nothing written: a path git quotes, a symlink, a directory entry). `<repo>` must be `ACC_REPO`; `<out>` is a NEW file inside `ACC_S` (it exists: exit 9, take the DIFF again under another name); the index and the tree of the repository are not touched |
| `diff_sha <repo> <DIFF file> <out>` | **lead**, from the DIFF file `lead_diff` wrote: checks the DIFF as `copy_from_base` does (exit 7, nothing written) and writes the DIFF_SHA file `<out>`. `<repo>` must be `ACC_REPO`; `<out>` is a NEW file inside `ACC_S`: an existing file, directory or symlink is exit 9, nothing is overwritten (write it again under another name). The same DIFF file goes into the brief with the path of `<out>` (or its text, which the tester saves to a file) |
| `src_matches_brief <copy> <brief sha file>` | **tester**, right after `copy_from_base`: the copy's `.src.sha` equals the DIFF_SHA file of the brief (sorted, line by line). 0 if equal; otherwise the differing lines, the marker `INVALID` and return 99: stop and report |

Plant (always in the copy; the path is relative to the copy):

| Function | What it does |
|---|---|
| `plant_swap <copy> <path> <replacement file>` | replace a file in the copy with a mutant; first saves the original to `<copy>.orig/<path>` after checking it against `inputs.sha`. Returns 1 if not applied (no file, replacement equals the file, the file already differs from `inputs.sha`) |
| `plant_restore <copy> <path>` | put the file back from the snapshot (never from the work tree) and check its sha against `inputs.sha`; returns 1 on a mismatch or when there is no snapshot |
| `plant_run <copy> <label> <path> <perl expr> <command...>` | the whole plant: perl makes the mutant, `plant_swap`, the command runs from the copy, `plant_restore`, verdict. Log `logs/<label>.log`. Returns 0 (verdict printed, red or green), 1 not applied, 99 INVALID |
| `plant_run_pw <copy> <label> <path> <perl expr> <playwright args...>` | `plant_run` with the copy's Playwright config on the brief's port (RED is expected) |

A plant path that is absolute, has `.` or `..`, passes a symlink (for example `node_modules` linked to the shared tree) or is spelled differently from the name stored in the copy (`SRC/a.txt` for `src/a.txt`: on a case-insensitive file system such as APFS it opens the same file but skips the sha checks) is a refusal with exit 9: the command is not run and nothing is written. The old `perl -pi` on the live file is gone: perl works on a temporary mutant and only `plant_swap` touches the copy.

Edit an existing file of the copy (the tester, for example a spec to which a case is added): register the path BEFORE the edit.

| Function | What it does |
|---|---|
| `tester_edit <copy> <path>` | for a file that is in `inputs.sha`: saves the original to `<copy>.orig/<path>` and adds the path to `<copy>.tester_edits`. Returns 1 (nothing registered) when the path is a new file (needs no registration), the file is missing, or it already differs from `inputs.sha` (edited before registering: the run stays INVALID). Registering twice is harmless. `plant_swap`/`plant_run` work on a registered file and return it to the tester's state |

New files of the tester (not in `inputs.sha`) need no registration.

Close a run:

| Function | What it does |
|---|---|
| `copy_inputs_intact <copy>` | the copy still matches `<copy>.inputs.sha` after all plants and restores. The paths registered with `tester_edit` are listed (`TESTER EDITS ...`) and are not compared; an edit of any other file of the copy is still `COPY INPUTS CHANGED - RUN INVALID` |
| `src_untouched <copy>` | the shared-tree files the copy was taken from (the DIFF files) still have the sha recorded when the copy was built. Git state is not looked at, so a commit of another ticket that leaves those files alone does not invalidate the run. Deletions and files outside the DIFF are not compared; use `snapshot_repo`/`repo_untouched` for the rest of the tree |

Other: `run <label> <command...>` (exit code of the command itself, log in `logs/<label>.log`), `tests_line <label>`, `guard` (the current directory is a copy inside `ACC_S`), `pwsetup` (from the ROOT of the copy: `cd "$COPY"` first; in a subfolder it refuses with exit 9 and writes nothing, so that `plant_run_pw`, which runs from the root, never meets a missing config), `pw <label> <playwright args...>` (from the root of the copy, after `pwsetup`; `pw` and `plant_run_pw` refuse with exit 9 when the copy root has no `playwright.acc.config.ts`: a run without it would fail for a reason that is not the code under test and read as RED), `port_free`, `snapshot_repo`, `repo_untouched`.

The lead makes the DIFF and the file for the brief (DIFF_SHA) at the coder's verdict; both names are new (a second take at a later verdict gets `diff2.txt`, `diff2.sha`):

```bash
lead_diff "$ACC_REPO" "$BASE" "$ACC_S/t1/diff.txt"        # tracked changes + untracked files, validated
diff_sha "$ACC_REPO" "$ACC_S/t1/diff.txt" "$ACC_S/t1/diff.sha"   # the brief names both files
```

The tester, in the same acceptance script:

```bash
BASE=<BASE_SHA>; COPY="$ACC_S/t1/copy"
copy_from_base "$BASE" "$COPY" "$ACC_S/t1/diff.txt"
src_matches_brief "$COPY" "$ACC_S/t1/diff.sha"        # 99 and INVALID: stop and report
tester_edit "$COPY" tests/e2e/a.spec.ts               # BEFORE adding a case to an existing file
plant_run "$COPY" p1 src/a.ts 's/>= 3/>= 4/' npx vitest run src/a.test.ts   # RED expected
plant_swap "$COPY" src/b.ts "$ACC_S/t1/b.mutant.ts"   # ... your own run ...
plant_restore "$COPY" src/b.ts
copy_inputs_intact "$COPY"; src_untouched "$COPY"   # the first lists the registered edits
```

## Removed names

`mkcopy`, `plant` and `pplant` are gone: `mkcopy` built a copy from the work tree (no D/R, no `inputs.sha`, `rm -rf` of an unchecked name), and `plant`/`pplant` ran `perl -pi` on whatever path they were given and restored from a temporary file named by the process id. Use `copy_from_base` (or `copy_tree`) and `plant_run`/`plant_run_pw`. An old call fails with `command not found`, not silently.

## Exit codes

1 no project config or ACC_S/ACC_REPO unset · 2 bad or empty argument, or `ACC_PORT` unset · 7 bad DIFF or base (also `lead_diff` on a path git quotes or a symlink) · 8 a copy or hash step failed · 9 guard refusal (path outside the copy or `ACC_S`, a copy named `ACC_S/logs` or `ACC_S/reports` (checked before anything is written), an `<out>` of `lead_diff`/`diff_sha` that already exists, a plant path in another letter case, `rm -rf` of a protected path, a copy without records, an unsafe `ACC_S`) · 10 port busy · 99 INVALID run (returned, not `exit`; also `src_matches_brief` on a mismatch).

The guards `exit`, they do not `return`: call them in the main flow of the script, not inside `$(...)`, where an `exit` stops only the substitution. A non-zero exit of the script is a STOP to report, not a red test.

## Output markers

| Marker | Meaning |
|---|---|
| `STOP: <reason>` | a refusal; the script has exited with the code above |
| `INVALID` | the run counts neither red nor green: EXIT 126/127/99, `already in use` in the log, or a failed restore. `run`, `pw` and `plant_run` return 99 |
| `RED (caught)` | the plant was caught: the command failed on the mutant |
| `GREEN - PLANT NOT CAUGHT` | the command passed on the mutant |
| `PLANT NOT APPLIED` | no change was made (no file, replacement equals the file, perl changed nothing, the file differs from `inputs.sha`); the plant does not count |
| `plant applied: <path>` / `restored: <path>` | a swap and its restore; `RESTORED <path> BUT ITS SHA DIFFERS FROM inputs.sha` and `NOTHING TO RESTORE` are failures (return 1) |
| `COPY INPUTS UNCHANGED` / `COPY INPUTS CHANGED - RUN INVALID` | result of `copy_inputs_intact`; before it `TESTER EDITS (registered ...): <paths>` if there are any |
| `SOURCE MATCHES THE BRIEF (N files)` / `SOURCE DOES NOT MATCH THE BRIEF ... - INVALID` | result of `src_matches_brief` (return 99 on a mismatch) |
| `lead_diff: <out> \| lines: N \| untracked added: U` | the DIFF file was written |
| `diff_sha: <out> \| files: N` | the brief's sha file was written |
| `tester edit registered: <path>` / `TESTER EDIT NOT REGISTERED: <reason>` | result of `tester_edit` (return 1 on the second) |
| `SOURCE FILES UNCHANGED` / `SOURCE FILES CHANGED ... - RUN INVALID` | result of `src_untouched` |
| `REPOSITORY UNTOUCHED` / `WARNING: REPOSITORY CHANGED DURING THE ACCEPTANCE` | result of `repo_untouched` |
| `copy: <path> \| files in inputs.sha: N \| <file>` | a copy was built |
| `<label> EXIT=<n>` | `run`/`pw`: the exit code of the command itself |
