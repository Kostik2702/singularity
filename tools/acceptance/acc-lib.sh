#!/bin/bash
# Shared acceptance library (lead and tester). Source it ONLY from a bash script run as `bash script.sh`:
#   export ACC_PROJECT_CONF=/path/to/project/config.sh   # sample: project.example.sh
#   source acc-lib.sh
# Everything project-specific (paths, stand, dependencies) lives in the config; the port (ACC_PORT) comes from the brief.
#
# Rules this library keeps:
#  - No function depends on a variable, directory or file set by a PREVIOUS tool call: every tool call is a new
#    shell. A copy is described by its path alone; its records sit next to it on disk (see README):
#    <copy>.inputs.sha, <copy>.src.sha, <copy>.orig/, <copy>.plant/, <copy>.tester_edits.
#  - Guards and refusals `exit` (the whole script stops); they never `return` and carry on.
#  - Nothing is deleted or written outside ACC_S, and nothing inside ACC_REPO.
#  - No hash or awk call ever reads stdin.
# Exit codes: 1 no config, 2 bad or empty argument, 7 bad DIFF, 8 copy or hash step failed, 9 guard refusal, 10 port busy.

if [ -z "${BASH_VERSION:-}" ]; then
  echo "STOP: acc-lib.sh works only under bash (run the script as: bash script.sh)"
  (return 0 2> /dev/null) && return 1 # sourced from another shell: leave the source command
  exit 1
fi

# _stop <code> <message> — print and leave the whole script.
_stop() {
  echo "STOP: $2"
  exit "$1"
}

# _args <function> <count> <args...> — exactly <count> arguments (<count>+ means at least), none of them empty.
_args() {
  local fn="$1" want="$2" k a i=0
  shift 2
  k="${want%+}"
  case "$want" in
    *+) [ $# -ge "$k" ] || _stop 2 "$fn takes at least $k arguments, got $#" ;;
    *) [ $# -eq "$k" ] || _stop 2 "$fn takes $k arguments, got $#" ;;
  esac
  for a in "$@"; do
    i=$((i + 1))
    [ "$i" -le "$k" ] || break
    [ -n "$a" ] || _stop 2 "$fn: argument $i is empty"
  done
}

# _label_ok <label> — a file-name-safe label for logs/<label>.log.
_label_ok() {
  case "$1" in '' | . | .. | *[!A-Za-z0-9._-]*) _stop 2 "label '$1' must match [A-Za-z0-9._-]+" ;; esac
}

# _acc_abs <path> — absolute path without symlinks; the tail of the path may not exist yet. Refuses '..' components.
_acc_abs() {
  local p="$1" tail="" d
  [ -n "$p" ] || return 1
  case "/$p/" in */../*) return 1 ;; esac
  case "$p" in /*) ;; *) p="$PWD/$p" ;; esac
  while [ ! -d "$p" ]; do
    tail="/$(basename "$p")$tail"
    p="$(dirname "$p")"
  done
  d="$(cd "$p" && pwd -P)" || return 1
  if [ -z "${d%/}$tail" ]; then printf '/\n'; else printf '%s%s\n' "${d%/}" "$tail"; fi
}

# _acc_sha <args...> — sha-256 tool; its stdin is always /dev/null, so it can never hang on a terminal or a pipe.
_acc_sha() {
  if command -v sha256sum > /dev/null 2>&1; then sha256sum "$@" < /dev/null; else shasum -a 256 "$@" < /dev/null; fi
}

# _acc_sha_cmd — the sha-256 tool as a command line for xargs (a shell function cannot be called from there).
_acc_sha_cmd() {
  if command -v sha256sum > /dev/null 2>&1; then echo sha256sum; else echo "shasum -a 256"; fi
}

# _safe_rel <root> <relative path> — 0 only if the path is plain relative (no '.', '..', empty or trailing parts), no
# component of it under <root> is a symlink (so it cannot lead outside <root>), and it resolves to <root>/<path>.
_safe_rel() {
  local root abs
  case "$2" in '' | / | /* | . | .. | ./* | ../* | */. | */.. | */./* | */../* | */ | *//*) return 1 ;; esac
  [ ! -L "$1/$2" ] || return 1
  root="$(_acc_abs "$1")" || return 1
  abs="$(_acc_abs "$1/$2")" || return 1
  [ "$abs" = "$root/$2" ]
}

# _exact_spelling <abs root> <relative path> — 0 unless some EXISTING component of the path is spelled differently from
# the name stored on disk (letter case, Unicode form): on a case-insensitive file system (APFS) 'SRC/a.txt' opens
# 'src/a.txt', and a lookup by that spelling in inputs.sha would silently find nothing. A component that does not exist
# ends the check (a new file has no other spelling).
_exact_spelling() {
  local cur="$1" rest="$2" c e found
  while [ -n "$rest" ]; do
    c="${rest%%/*}"
    case "$rest" in */*) rest="${rest#*/}" ;; *) rest="" ;; esac
    [ -e "$cur/$c" ] || return 0
    found=1
    for e in "$cur"/* "$cur"/.[!.]* "$cur"/..?*; do
      { [ -e "$e" ] || [ -L "$e" ]; } || continue
      if [ "${e##*/}" = "$c" ]; then found=0; break; fi
    done
    [ $found -eq 0 ] || return 1
    cur="$cur/$c"
  done
}

# _acc_rm_rf <path> — the only place that deletes recursively. Refuses an empty path, '/', $HOME, ACC_S itself,
# a symlink, anything outside ACC_S and anything inside ACC_REPO. Exit 9.
_acc_rm_rf() {
  local p="${1:-}" abs s home repo
  [ -n "$p" ] || _stop 9 "refusing to delete an empty path"
  [ ! -L "$p" ] || _stop 9 "refusing to delete a symlink: $p"
  abs="$(_acc_abs "$p")" || _stop 9 "refusing to delete an unresolvable path: $p"
  s="$(_acc_abs "$ACC_S")" || _stop 9 "ACC_S is not resolvable"
  home="$(_acc_abs "${HOME:-}")" || _stop 9 "HOME is not resolvable"
  repo="$(_acc_abs "$ACC_REPO")" || _stop 9 "ACC_REPO is not resolvable"
  [ "$abs" != "/" ] || _stop 9 "refusing to delete /"
  [ "$abs" != "$home" ] || _stop 9 "refusing to delete HOME: $abs"
  [ "$abs" != "$s" ] || _stop 9 "refusing to delete ACC_S: $abs"
  case "$abs" in "$s"/*) ;; *) _stop 9 "refusing to delete outside ACC_S: $abs" ;; esac
  case "$abs" in "$repo" | "$repo"/*) _stop 9 "refusing to delete inside ACC_REPO: $abs" ;; esac
  rm -rf -- "$abs"
}

# --- load the project config and check the working folder BEFORE anything is created ---
if [ -z "${ACC_PROJECT_CONF:-}" ] || [ ! -f "$ACC_PROJECT_CONF" ]; then
  echo "STOP: NO PROJECT CONFIG: set ACC_PROJECT_CONF (sample: project.example.sh)"
  exit 1
fi
# shellcheck disable=SC1090
. "$ACC_PROJECT_CONF"
_acc_load_checks() {
  local s r h
  [ -n "${ACC_S:-}" ] || _stop 1 "the config did not set ACC_S"
  [ -n "${ACC_REPO:-}" ] || _stop 1 "the config did not set ACC_REPO"
  [ -n "${HOME:-}" ] || _stop 9 "HOME is empty, cannot check ACC_S against it"
  case "$ACC_S" in /*) ;; *) _stop 9 "ACC_S must be an absolute path: $ACC_S" ;; esac
  case "$ACC_REPO" in /*) ;; *) _stop 9 "ACC_REPO must be an absolute path: $ACC_REPO" ;; esac
  s="$(_acc_abs "$ACC_S")" || _stop 9 "ACC_S is not resolvable: $ACC_S"
  r="$(_acc_abs "$ACC_REPO")" || _stop 9 "ACC_REPO is not resolvable: $ACC_REPO"
  h="$(_acc_abs "$HOME")" || _stop 9 "HOME is not resolvable: $HOME"
  [ "$s" != "/" ] || _stop 9 "ACC_S is /"
  [ "$s" != "$h" ] || _stop 9 "ACC_S is HOME ($s)"
  case "$h" in "$s"/*) _stop 9 "ACC_S ($s) is an ancestor of HOME" ;; esac
  case "$s" in "$r" | "$r"/*) _stop 9 "ACC_S ($s) is inside ACC_REPO" ;; esac
}
_acc_load_checks
S="$ACC_S"
R="$ACC_REPO"
mkdir -p "$S/logs"

# guard — the current directory is a copy inside the acceptance folder, and that folder is not a git repository.
guard() {
  local here
  here="$(pwd -P)"
  [ "$here" != "$(cd "$R" && pwd -P)" ] || _stop 9 "WE ARE IN THE REPOSITORY"
  case "$here" in "$(cd "$S" && pwd -P)"/*) ;; *) _stop 9 "WE ARE NOT IN THE ACCEPTANCE FOLDER ($here)" ;; esac
  if git rev-parse --is-inside-work-tree > /dev/null 2>&1; then _stop 9 "THE ACCEPTANCE FOLDER IS A GIT REPOSITORY"; fi
}

# _acc_invalid <exit code> <log> — 0 and the reason in ACC_WHY if the run is INVALID: EXIT 126/127/99
# (the command did not start) or "already in use" in the log. An INVALID run is neither red nor green.
_acc_invalid() {
  case "$1" in 126 | 127 | 99) ACC_WHY="EXIT=$1: the command did not start or the run was marked invalid"; return 0 ;; esac
  if grep -q "already in use\|is already used" "$2" 2> /dev/null; then ACC_WHY="'already in use' in the log: a port or resource is taken"; return 0; fi
  return 1
}

# run <label> <command...> — exit code of the command itself, log in logs/. An INVALID run prints INVALID and returns 99.
run() {
  _args run 2+ "$@"
  local n="$1"
  _label_ok "$n"
  shift
  "$@" > "$S/logs/$n.log" 2>&1 < /dev/null
  local e=$?
  if _acc_invalid $e "$S/logs/$n.log"; then echo "$n EXIT=$e INVALID - $ACC_WHY"; return 99; fi
  echo "$n EXIT=$e"
  return $e
}

# Summary of a run in vitest format.
tests_line() {
  _args tests_line 1 "$@"
  _label_ok "$1"
  grep -E '^\s+(Tests|Test Files) ' "$S/logs/$1.log" | tr -s ' ' | tr '\n' '|'
  echo
}

# snapshot_repo / repo_untouched — after the acceptance the repository work tree is unchanged against the snapshot before it.
snapshot_repo() {
  git -C "$R" status --short > "$S/logs/repo-before.txt"
  git -C "$R" diff | _acc_sha | cut -d' ' -f1 > "$S/logs/repo-before.sha"
}
repo_untouched() {
  local sha
  [ -s "$S/logs/repo-before.sha" ] && [ -f "$S/logs/repo-before.txt" ] || _stop 2 "no snapshot_repo was taken (logs/repo-before.* missing)"
  git -C "$R" status --short > "$S/logs/repo-after.txt"
  sha="$(git -C "$R" diff | _acc_sha | cut -d' ' -f1)"
  if cmp -s "$S/logs/repo-before.txt" "$S/logs/repo-after.txt" && [ "$sha" = "$(cat "$S/logs/repo-before.sha")" ]; then
    echo "REPOSITORY UNTOUCHED"
  else
    echo "WARNING: REPOSITORY CHANGED DURING THE ACCEPTANCE (neighbours, possibly)"
  fi
}

# --- Playwright in a copy on the port issued by the brief (ACC_PORT, an environment variable with no default) ---
_need_port() {
  [ -n "${ACC_PORT:-}" ] || _stop 2 "ACC_PORT is not set (the port comes from the brief, there is no default)"
  case "$ACC_PORT" in *[!0-9]*) _stop 2 "ACC_PORT is not a number: $ACC_PORT" ;; esac
}
port_free() {
  _need_port
  if lsof -nP -iTCP:"$ACC_PORT" -sTCP:LISTEN > /dev/null 2>&1; then _stop 10 "PORT $ACC_PORT IS BUSY"; fi
}
# pwsetup — call from the ROOT of the copy, AFTER the static checks; the project's acc_pwsetup writes playwright.acc.config.ts
# there, and plant_run_pw runs from that root. In a subfolder (no <cwd>.inputs.sha next to it) it refuses before any write.
pwsetup() {
  guard
  _need_port
  [ -s "$(pwd -P).inputs.sha" ] || _stop 9 "pwsetup must run with the current directory = the ROOT of the copy (no $(pwd -P).inputs.sha next to it): $(pwd -P)"
  declare -F acc_pwsetup > /dev/null || _stop 2 "the project config defines no acc_pwsetup"
  acc_pwsetup
}
# _pw_config_here — the current directory holds playwright.acc.config.ts (written by pwsetup): a run without it fails
# for a reason that has nothing to do with the code under test, and a plant would read that failure as RED.
_pw_config_here() {
  [ -f playwright.acc.config.ts ] || _stop 9 "NO playwright.acc.config.ts IN $(pwd -P): run pwsetup from the ROOT of the copy first"
}
# pw <label> <playwright args...> — from the root of the copy, after pwsetup.
pw() {
  _args pw 1+ "$@"
  local n="$1"
  _label_ok "$n"
  shift
  guard
  _pw_config_here
  port_free
  npx playwright test -c playwright.acc.config.ts "$@" --reporter=line > "$S/logs/$n.log" 2>&1 < /dev/null
  local e=$?
  if _acc_invalid $e "$S/logs/$n.log"; then echo "$n: EXIT=$e INVALID - $ACC_WHY"; return 99; fi
  echo "$n EXIT=$e | $(grep -E '^\s+[0-9]+ (passed|failed|skipped|flaky)' "$S/logs/$n.log" | tr -s ' ' | tr '\n' ';')"
  return $e
}

# ===== Private copy of the project tree for plants (outside the repository, not git) =====
#
# A copy is described by its path alone. Next to <copy> the builders write (all inside ACC_S):
#   <copy>.inputs.sha  sha-256 of every file of the copy as built
#   <copy>.src.sha     sha-256 (absolute paths) of the SHARED-tree files the copy was taken from: the DIFF files for
#                      copy_from_base, every copied file for copy_tree
#   <copy>.orig/<path> snapshot of a file taken by plant_swap before the first change, restored by plant_restore; or the
#                      original of a file the tester registered with tester_edit
#   <copy>.tester_edits  paths (one per line) the tester registered with tester_edit before editing them
#   <copy>.plant/<path>  the plant_swap snapshot of a REGISTERED file (its state with the tester's edit)

# copy_guard <source> <copy> — the copy is outside the source and the source is outside the copy, the copy is strictly
# inside ACC_S and outside ACC_REPO, has no .git, does not lie inside another git repository and is not ACC_S/logs or
# ACC_S/reports or inside them, and no component of its path ends in a record suffix of a copy (.orig, .plant, .inputs.sha,
# .src.sha, .tester_edits). The logs/reports check is by name (any letter case, so it works before the folder exists:
# the refusal comes BEFORE the copy is written) and by identity (a symlink to the folder does not pass either).
# A violation is exit 9.
copy_guard() {
  _args copy_guard 2 "$@"
  local src dst s r up k
  case "/$2/" in */../*) _stop 9 "THE COPY PATH HAS '..'" ;; esac
  src="$(_acc_abs "$1")" || _stop 9 "SOURCE PATH NOT RESOLVED: $1"
  dst="$(_acc_abs "$2")" || _stop 9 "COPY PATH NOT RESOLVED: $2"
  s="$(_acc_abs "$ACC_S")" || _stop 9 "ACC_S NOT RESOLVED"
  r="$(_acc_abs "$ACC_REPO")" || _stop 9 "ACC_REPO NOT RESOLVED"
  [ "$dst" != "$src" ] || _stop 9 "THE COPY IS THE SOURCE"
  case "$dst" in "$src"/*) _stop 9 "THE COPY IS INSIDE THE SOURCE TREE ($dst)" ;; esac
  case "$src" in "$dst"/*) _stop 9 "THE SOURCE IS INSIDE THE COPY" ;; esac
  case "$dst" in "$s"/*) ;; *) _stop 9 "THE COPY IS OUTSIDE THE ACCEPTANCE FOLDER ($dst)" ;; esac
  case "$dst" in "$r" | "$r"/*) _stop 9 "THE COPY IS INSIDE ACC_REPO ($dst)" ;; esac
  up="$dst"
  while [ "$up" != "$s" ] && [ "$up" != "/" ]; do
    k="$(basename "$up" | tr '[:upper:]' '[:lower:]')"
    case "$k" in *.orig | *.plant | *.inputs.sha | *.src.sha | *.tester_edits) _stop 9 "THE COPY NAME IS A RECORD NAME OF ANOTHER COPY (*.orig, *.plant, *.inputs.sha, *.src.sha, *.tester_edits): $up" ;; esac
    if [ "$(dirname "$up")" = "$s" ]; then
      case "$k" in logs | reports) _stop 9 "THE COPY IS ACC_S/$k OR INSIDE IT ($dst): the copy would replace the library's own folder" ;; esac
    fi
    for k in logs reports; do
      [ ! "$up" -ef "$s/$k" ] || _stop 9 "THE COPY IS ACC_S/$k OR INSIDE IT ($dst): the copy would replace the library's own folder"
    done
    up="$(dirname "$up")"
  done
  if [ -d "$dst" ] && [ -n "$(find "$dst" -name .git -print -quit)" ]; then _stop 9 "THE COPY HAS .git"; fi
  up="$dst"
  while [ ! -d "$up" ]; do up="$(dirname "$up")"; done
  if git -C "$up" rev-parse --is-inside-work-tree > /dev/null 2>&1; then _stop 9 "THE COPY IS A GIT REPOSITORY OR LIES INSIDE ONE ($up)"; fi
}

# _copy_reset <abs copy> — remove the copy and its records (through the guarded deleter).
_copy_reset() {
  _acc_rm_rf "$1"
  _acc_rm_rf "$1.inputs.sha"
  _acc_rm_rf "$1.src.sha"
  _acc_rm_rf "$1.orig"
  _acc_rm_rf "$1.plant"
  _acc_rm_rf "$1.tester_edits"
}

# _copy_finish <source> <abs copy> — dependency symlinks, second guard, sha-256 of the inputs into <copy>.inputs.sha.
_copy_finish() {
  local src="$1" dst="$2" inputs="$2.inputs.sha" d
  for d in ${ACC_LINK_DEPS:-}; do
    _safe_rel "$dst" "$d" || _stop 9 "ACC_LINK_DEPS entry is not a plain relative path: $d"
    [ -e "$src/$d" ] || continue
    ln -s "$src/$d" "$dst/$d" && [ -L "$dst/$d" ] || _stop 8 "DEPENDENCY LINK FAILED: $d"
  done
  copy_guard "$src" "$dst"
  # shellcheck disable=SC2046  # the tool name must split into words
  ( set -o pipefail; cd "$dst" && find . -type f -print0 | LC_ALL=C sort -z | xargs -0 -r $(_acc_sha_cmd) ) > "$inputs" < /dev/null || _stop 8 "INPUT HASHES NOT TAKEN"
  [ -s "$inputs" ] || _stop 8 "THE COPY IS EMPTY"
  echo "copy: $dst | files in inputs.sha: $(wc -l < "$inputs" | tr -d ' ') | $inputs"
}

# copy_tree <source> <copy> — rsync of the tree (without .git and ACC_COPY_EXCLUDES), guard before and after,
# records <copy>.inputs.sha and <copy>.src.sha. Dependency symlinks (ACC_LINK_DEPS) are not in the sha files.
copy_tree() {
  _args copy_tree 2 "$@"
  local src dst x
  local ex=(--exclude=.git)
  copy_guard "$1" "$2"
  src="$(_acc_abs "$1")" || exit 9
  dst="$(_acc_abs "$2")" || exit 9
  for x in ${ACC_COPY_EXCLUDES:-}; do ex+=("--exclude=$x"); done
  _copy_reset "$dst"
  # shellcheck disable=SC2015  # || must fire on any failure of the chain
  mkdir -p "$dst" && rsync -a "${ex[@]}" "$src"/ "$dst"/ < /dev/null || _stop 8 "RSYNC INTO THE COPY FAILED"
  _copy_finish "$src" "$dst"
  ROOT="$src" awk '{ print substr($0, 1, 64) "  " ENVIRON["ROOT"] "/" substr($0, 69) }' "$dst.inputs.sha" > "$dst.src.sha" < /dev/null || _stop 8 "src.sha NOT WRITTEN"
}

# _take_from_repo <abs copy> <path> — a file from ACC_REPO to the same place in the copy; neither side may pass a symlink.
# The base file is removed first: rsync skips a file of the same size and the same mtime second (git archive stamps every
# file with the commit time), so a same-size edit made right after the base commit would stay the base version.
_take_from_repo() {
  _safe_rel "$R" "$2" && [ -f "$R/$2" ] || _stop 7 "NOT A PLAIN FILE IN THE REPOSITORY: $2"
  _safe_rel "$1" "$2" || _stop 7 "THE PATH LEAVES THE COPY OR PASSES A SYMLINK: $2"
  # shellcheck disable=SC2015  # || must fire on any failure of the chain
  mkdir -p "$1/$(dirname "$2")" && rm -f -- "$1/$2" && rsync -a "$R/$2" "$1/$(dirname "$2")/" < /dev/null || _stop 8 "NOT COPIED: $2"
}

# _diff_validate <repo root> <DIFF file> — refuse (exit 7) before anything is changed: an unknown status, a malformed
# line, a quoted path, a path that is not plain relative or passes a symlink, an A/M/C file that is not a plain file.
_diff_validate() {
  local root="$1" diff="$2" st p1 p2 extra bad=0 n=0 f
  while IFS=$'\t' read -r st p1 p2 extra || [ -n "$st" ]; do
    n=$((n + 1))
    [ -n "$st$p1$p2" ] || continue
    case "$st" in
      A | M | D) [ -n "$p1" ] && [ -z "$p2$extra" ] || bad=1 ;;
      R[0-9]* | C[0-9]*) [[ "$st" =~ ^[RC][0-9]*$ ]] && [ -n "$p1" ] && [ -n "$p2" ] && [ -z "$extra" ] || bad=1 ;;
      *) bad=1 ;;
    esac
    for f in "$p1" "$p2"; do
      [ -z "$f" ] && continue
      case "$f" in '"'*) bad=1 ;; esac
      _safe_rel "$root" "$f" || bad=1
    done
    case "$st" in D | R*) f="" ;; *) f="${p2:-$p1}" ;; esac
    [ -z "$f" ] || [ -f "$root/$f" ] || { echo "line $n: no such file in the repository: $f"; bad=1; }
    [ $bad -eq 0 ] || _stop 7 "REFUSED: bad DIFF line $n: '$st	$p1	$p2'"
  done < "$diff"
}

# _diff_new_file <status> <path 1> <path 2> — the file of a valid DIFF line that exists on the NEW side and is taken from
# the repository (A/M: the path, R/C: the new path; D: none).
_diff_new_file() {
  case "$1" in
    A | M) printf '%s' "$2" ;;
    R* | C*) printf '%s' "$3" ;;
  esac
}

# _src_sha_line <file to hash> <abs root> <relative path> — one line of a .src.sha / DIFF_SHA file: sha-256, two spaces,
# <abs root>/<path>. The ONLY place that writes this format: copy_from_base (into <copy>.src.sha) and diff_sha (for the
# brief) both call it, so what the lead writes and what the tester compares cannot drift apart.
_src_sha_line() {
  local h
  h="$(_acc_sha "$1" | cut -c1-64)"
  [ "${#h}" -eq 64 ] || return 1
  printf '%s  %s/%s\n' "$h" "${2%/}" "$3"
}

# copy_from_base <BASE_SHA> <copy> <DIFF file> — a copy at the base: git archive BASE_SHA, then the DIFF
# `git diff --name-status BASE_SHA` (from ACC_REPO): A/M — take the file from the repository, D — delete it in the
# copy, R<nnn> old new — delete old and take new, C<nnn> old new — take new. Any other status, a malformed line, a
# path that is absolute, has '.' or '..', is not a plain file or passes a symlink — refusal BEFORE any change (exit 7).
# Then guard, <copy>.inputs.sha and <copy>.src.sha (sha of the DIFF files in the shared tree, for src_untouched and
# src_matches_brief; the paths are ACC_REPO resolved). Quoted paths (core.quotePath) are refused. The DIFF of a brief
# is taken with lead_diff, which also lists the files git does not track (the coder may not `git add`).
copy_from_base() {
  _args copy_from_base 3 "$@"
  local base="$1" diff="$3" dst root st p1 p2 extra f l h
  copy_guard "$R" "$2"
  dst="$(_acc_abs "$2")" || exit 9
  root="$(_acc_abs "$R")" || exit 9
  [ -f "$diff" ] || _stop 7 "NO DIFF FILE: $diff"
  git -C "$R" rev-parse --verify --quiet "$base^{commit}" > /dev/null || _stop 7 "BASE_SHA IS NOT A COMMIT: $base"
  _diff_validate "$R" "$diff"
  _copy_reset "$dst"
  mkdir -p "$dst"
  ( set -o pipefail; git -C "$R" archive "$base" | tar -x -C "$dst" ) < /dev/null || _stop 8 "git archive $base FAILED"
  : > "$dst.src.sha"
  while IFS=$'\t' read -r st p1 p2 extra || [ -n "$st" ]; do
    [ -n "$st$p1$p2" ] || continue
    case "$st" in
      D | R*)
        _safe_rel "$dst" "$p1" && [ -f "$dst/$p1" ] || _stop 7 "$st: not a plain file in the base $base: $p1"
        rm -f -- "$dst/$p1" ;;
    esac
    f="$(_diff_new_file "$st" "$p1" "$p2")"
    [ -z "$f" ] && continue
    _take_from_repo "$dst" "$f"
    # the line is hashed from the shared-tree file (as diff_sha does); the copied file must have the same sha, or the copy
    # is not what the line says
    l="$(_src_sha_line "$root/$f" "$root" "$f")" || _stop 8 "src.sha line NOT WRITTEN: $f"
    h="$(_acc_sha "$dst/$f" | cut -c1-64)"
    [ "$h" = "${l:0:64}" ] || _stop 8 "THE COPIED FILE DIFFERS FROM THE SHARED TREE (not copied, or changed while copying): $f"
    printf '%s\n' "$l" >> "$dst.src.sha"
  done < "$diff"
  _copy_finish "$R" "$dst"
}

# lead_diff <repo> <BASE_SHA> <out> — for the LEAD, at the coder's verdict: writes the DIFF file of the brief. Its lines are
# `git -c core.quotePath=false diff --name-status <BASE_SHA>` (tracked files, as the work tree stands) plus every file git
# does not track and does not ignore (`ls-files --others --exclude-standard`) as `A<TAB><path>`: the coder may not
# `git add`, so his new files (his tests too) are untracked, and a rename made without git is D (old) + A (new). The
# result is validated as copy_from_base does (exit 7, nothing written: a quoted path, a symlink, a directory entry).
# <repo> must be ACC_REPO; <out> is a NEW file strictly inside ACC_S (an existing one: exit 9, take the DIFF again under
# another name); its folder is created. Never writes into the repository or its index.
lead_diff() {
  _args lead_diff 3 "$@"
  local root out base="$2" s r tmp f e n u=0 others
  root="$(_acc_abs "$1")" || _stop 9 "REPO PATH NOT RESOLVED: $1"
  r="$(_acc_abs "$R")" || _stop 9 "ACC_REPO NOT RESOLVED"
  s="$(_acc_abs "$S")" || _stop 9 "ACC_S NOT RESOLVED"
  [ "$root" = "$r" ] || _stop 9 "lead_diff: <repo> ($root) is not ACC_REPO ($r)"
  out="$(_acc_abs "$3")" || _stop 9 "OUT PATH NOT RESOLVED: $3"
  case "$out" in "$s"/*) ;; *) _stop 9 "OUT IS OUTSIDE ACC_S: $out" ;; esac
  case "$out" in "$r" | "$r"/*) _stop 9 "OUT IS INSIDE ACC_REPO: $out" ;; esac
  { [ ! -e "$out" ] && [ ! -L "$out" ]; } || _stop 9 "OUT ALREADY EXISTS (a DIFF is never overwritten; take it again under another name): $out"
  git -C "$root" rev-parse --verify --quiet "$base^{commit}" > /dev/null || _stop 7 "BASE_SHA IS NOT A COMMIT: $base"
  tmp="$(mktemp "$s/logs/lead-diff.XXXXXX")" || _stop 8 "no temporary file"
  git -C "$root" -c core.quotePath=false diff --name-status "$base" > "$tmp" < /dev/null || { _acc_rm_rf "$tmp"; _stop 8 "git diff --name-status $base FAILED"; }
  others="$(git -C "$root" -c core.quotePath=false ls-files --others --exclude-standard < /dev/null)" || { _acc_rm_rf "$tmp"; _stop 8 "git ls-files --others FAILED"; }
  while IFS= read -r f; do
    [ -n "$f" ] || continue
    printf 'A\t%s\n' "$f" >> "$tmp"
    u=$((u + 1))
  done <<< "$others"
  ( _diff_validate "$root" "$tmp" )
  e=$?
  if [ $e -ne 0 ]; then
    _acc_rm_rf "$tmp"
    exit $e
  fi
  # shellcheck disable=SC2015  # || must fire on any failure of the chain
  mkdir -p "$(dirname "$out")" && mv -f -- "$tmp" "$out" || { _acc_rm_rf "$tmp"; _stop 8 "DIFF NOT WRITTEN: $out"; }
  n="$(grep -c . "$out")"
  echo "lead_diff: $out | lines: $n | untracked added: $u"
}

# diff_sha <repo> <DIFF file> <out> — for the LEAD: the sha file of the brief (DIFF_SHA). Writes, with the same code and in
# the same format as <copy>.src.sha, one line "<sha-256>  <ACC_REPO resolved>/<path>" for every file of the DIFF that is
# taken from the repository (A/M, the new side of R/C; D and the old side of R are not listed). Call it at the coder's
# verdict, with the same DIFF file that goes into the brief; src_matches_brief compares it with the tester's copy.
# <repo> must be ACC_REPO (the copy records its paths); <out> is a NEW file strictly inside ACC_S (an existing path,
# a directory or a symlink: exit 9, nothing is overwritten). The DIFF is validated as in copy_from_base (exit 7);
# nothing is written when it is refused.
diff_sha() {
  _args diff_sha 3 "$@"
  local root out diff="$2" s r st p1 p2 extra f buf="" n=0 l
  root="$(_acc_abs "$1")" || _stop 9 "REPO PATH NOT RESOLVED: $1"
  r="$(_acc_abs "$R")" || _stop 9 "ACC_REPO NOT RESOLVED"
  s="$(_acc_abs "$S")" || _stop 9 "ACC_S NOT RESOLVED"
  [ "$root" = "$r" ] || _stop 9 "diff_sha: <repo> ($root) is not ACC_REPO ($r)"
  out="$(_acc_abs "$3")" || _stop 9 "OUT PATH NOT RESOLVED: $3"
  case "$out" in "$s"/*) ;; *) _stop 9 "OUT IS OUTSIDE ACC_S: $out" ;; esac
  case "$out" in "$r" | "$r"/*) _stop 9 "OUT IS INSIDE ACC_REPO: $out" ;; esac
  { [ ! -e "$out" ] && [ ! -L "$out" ]; } || _stop 9 "OUT ALREADY EXISTS (a DIFF_SHA file is never overwritten; write it again under another name): $out"
  [ -f "$diff" ] || _stop 7 "NO DIFF FILE: $diff"
  _diff_validate "$root" "$diff"
  while IFS=$'\t' read -r st p1 p2 extra || [ -n "$st" ]; do
    [ -n "$st$p1$p2" ] || continue
    f="$(_diff_new_file "$st" "$p1" "$p2")"
    [ -z "$f" ] && continue
    [ -f "$root/$f" ] || _stop 7 "NOT A PLAIN FILE IN THE REPOSITORY: $f"
    l="$(_src_sha_line "$root/$f" "$root" "$f")" || _stop 8 "sha-256 NOT TAKEN: $f"
    buf="$buf$l"$'\n'
    n=$((n + 1))
  done < "$diff"
  printf '%s' "$buf" > "$out" || _stop 8 "DIFF_SHA NOT WRITTEN: $out"
  echo "diff_sha: $out | files: $n"
}

# _sha_check <directory> <sha file> — 0 if every listed file matches; the mismatches are printed.
_sha_check() {
  local out e
  [ -s "$2" ] || _stop 9 "sha file missing or empty (the copy was not built by copy_tree/copy_from_base): $2"
  out="$(cd "$1" && _acc_sha -c "$2" 2>&1)"
  e=$?
  [ $e -eq 0 ] || printf '%s\n' "$out" | grep -v ': OK$' | head -10
  return $e
}

# copy_inputs_intact <copy> — the copy's files still match <copy>.inputs.sha (after all plants and restores). The paths
# the tester registered with tester_edit BEFORE editing them are listed and left out of the comparison; an edit of any
# other file of the copy is a mismatch. New files (not in inputs.sha) are not compared, as before.
copy_inputs_intact() {
  _args copy_inputs_intact 1 "$@"
  local abs list="" e=0
  copy_guard "$R" "$1"
  abs="$(_acc_abs "$1")" || exit 9
  if [ -s "$abs.tester_edits" ]; then
    echo "TESTER EDITS (registered with tester_edit, not compared with inputs.sha): $(tr '\n' ' ' < "$abs.tester_edits")"
    [ -s "$abs.inputs.sha" ] || _stop 9 "sha file missing or empty (the copy was not built by copy_tree/copy_from_base): $abs.inputs.sha"
    list="$(mktemp "$S/logs/inputs-compared.XXXXXX")" || _stop 8 "no temporary file"
    TE="$abs.tester_edits" awk 'BEGIN { while ((getline l < ENVIRON["TE"]) > 0) skip["./" l] = 1 } !(substr($0, 67) in skip)' "$abs.inputs.sha" > "$list" < /dev/null
    if [ -s "$list" ]; then _sha_check "$abs" "$list" || e=1; fi
    _acc_rm_rf "$list"
  else
    _sha_check "$abs" "$abs.inputs.sha" || e=1
  fi
  if [ $e -eq 0 ]; then echo "COPY INPUTS UNCHANGED"; else echo "COPY INPUTS CHANGED - RUN INVALID"; return 1; fi
}

# src_untouched <copy> — the shared-tree files the copy was taken from (the DIFF files) still match the sha recorded when
# the copy was built. Git state is not looked at: a commit that leaves the content alone does not invalidate the run.
# Deleted files and files outside the DIFF are not checked.
src_untouched() {
  _args src_untouched 1 "$@"
  local abs
  copy_guard "$R" "$1"
  abs="$(_acc_abs "$1")" || exit 9
  [ -f "$abs.src.sha" ] || _stop 9 "no $abs.src.sha (the copy was not built by copy_tree/copy_from_base)"
  if [ ! -s "$abs.src.sha" ]; then echo "SOURCE FILES UNCHANGED (the DIFF has no added or changed files to compare)"; return 0; fi
  if _sha_check / "$abs.src.sha"; then echo "SOURCE FILES UNCHANGED"; else echo "SOURCE FILES CHANGED (coder, neighbour or a plant that leaked) - RUN INVALID"; return 1; fi
}

# src_matches_brief <copy> <brief sha file> — for the TESTER, at the start: the shared-tree files the copy was built from
# are the files the lead named in the brief. <brief sha file> is the DIFF_SHA file the lead wrote with diff_sha; both
# files are compared line by line, sorted (the order does not matter). 0 when they are equal; otherwise the differences
# are printed, with the marker INVALID, and the return is 99 (an INVALID run: neither red nor green, stop and report).
src_matches_brief() {
  _args src_matches_brief 2 "$@"
  local abs brief="$2" mine theirs n
  copy_guard "$R" "$1"
  abs="$(_acc_abs "$1")" || exit 9
  [ -f "$abs.src.sha" ] || _stop 9 "no $abs.src.sha (the copy was not built by copy_tree/copy_from_base)"
  [ -f "$brief" ] || _stop 2 "NO BRIEF SHA FILE: $brief"
  mine="$(LC_ALL=C sort < "$abs.src.sha")"
  theirs="$(LC_ALL=C sort < "$brief")"
  if [ "$mine" = "$theirs" ]; then
    n="$(grep -c . "$abs.src.sha")"
    echo "SOURCE MATCHES THE BRIEF ($n files)"
    return 0
  fi
  echo "SOURCE DOES NOT MATCH THE BRIEF (< copy, > brief) - INVALID: the copy was not built from the files the lead named; stop and report"
  diff <(printf '%s\n' "$mine") <(printf '%s\n' "$theirs") | head -10
  return 99
}

# _plant_path <abs copy> <path> — the plant target is a plain relative path inside the copy, with no symlink on the way
# (so not through node_modules into the shared tree) and spelled exactly as it is stored (on APFS 'SRC/a.txt' would open
# 'src/a.txt' and skip every check that looks the path up in inputs.sha). Anything else: exit 9, before any file is touched.
_plant_path() {
  _safe_rel "$1" "$2" || _stop 9 "PLANT PATH IS NOT A PLAIN RELATIVE PATH INSIDE THE COPY (absolute, '..' or via a symlink): $2"
  _exact_spelling "$1" "$2" || _stop 9 "PLANT PATH IS SPELLED DIFFERENTLY FROM THE STORED NAME (letter case or Unicode form): $2"
}

# _is_registered <abs copy> <path> — 0 if the path was registered with tester_edit.
_is_registered() {
  grep -Fxq -- "$2" "$1.tester_edits" 2> /dev/null
}

# _plant_snap <abs copy> <path> — where plant_swap keeps the snapshot of a file. A registered file has its original in
# <copy>.orig/ (tester_edit), so its plant snapshot, the state WITH the tester's edit, goes to <copy>.plant/.
_plant_snap() {
  if _is_registered "$1" "$2"; then printf '%s\n' "$1.plant/$2"; else printf '%s\n' "$1.orig/$2"; fi
}

# tester_edit <copy> <path in the copy> — the tester calls it BEFORE editing a file that is already in the copy (one listed
# in inputs.sha, for example an existing spec). It saves the original to <copy>.orig/<path> and writes the path to
# <copy>.tester_edits; copy_inputs_intact then lists the path and does not count the edit as a changed input. Returns 1
# (nothing registered) if the path is not in inputs.sha (a new file needs no registration), the file is missing, or it
# already differs from inputs.sha (an edit made without registering — it stays an error). Registering twice is harmless.
tester_edit() {
  _args tester_edit 2 "$@"
  local abs rel="$2" line orig
  case "$rel" in *$'\n'*) _stop 9 "TESTER EDIT PATH HAS A NEWLINE" ;; esac
  copy_guard "$R" "$1"
  abs="$(_acc_abs "$1")" || exit 9
  _plant_path "$abs" "$rel"
  [ -s "$abs.inputs.sha" ] || _stop 9 "no $abs.inputs.sha (the copy was not built by copy_tree/copy_from_base)"
  line="$(P="./$rel" awk 'substr($0, 67) == ENVIRON["P"]' "$abs.inputs.sha" < /dev/null)"
  [ -n "$line" ] || { echo "TESTER EDIT NOT REGISTERED: $rel is not in inputs.sha (a new file needs no registration)"; return 1; }
  [ -f "$abs/$rel" ] || { echo "TESTER EDIT NOT REGISTERED: no such file in the copy: $rel"; return 1; }
  if _is_registered "$abs" "$rel"; then echo "tester edit already registered: $rel"; return 0; fi
  orig="$abs.orig/$rel"
  if [ -e "$orig" ]; then
    echo "TESTER EDIT NOT REGISTERED: $rel has a plant snapshot (a plant_swap is not restored yet); plant_restore it first"
    return 1
  fi
  if [ "$(_acc_sha "$abs/$rel" | cut -c1-64)" != "${line:0:64}" ]; then
    echo "TESTER EDIT NOT REGISTERED: $rel already differs from inputs.sha (edited before registering), nothing clean to snapshot"
    return 1
  fi
  # shellcheck disable=SC2015  # || must fire on any failure of the chain
  mkdir -p "$(dirname "$orig")" && cp -p "$abs/$rel" "$orig" || _stop 8 "SNAPSHOT NOT TAKEN: $rel"
  printf '%s\n' "$rel" >> "$abs.tester_edits" || _stop 8 "tester_edits NOT WRITTEN"
  echo "tester edit registered: $rel (original: $orig)"
}

# plant_swap <copy> <path in the copy> <replacement file> — replace a file IN THE COPY with the mutant. Before the first
# change the original is saved to <copy>.orig/<path> (after checking it against inputs.sha) and is never overwritten.
# A file registered with tester_edit is not checked against inputs.sha (its state is the tester's); its snapshot goes to
# <copy>.plant/<path> and plant_restore returns it to that state.
plant_swap() {
  _args plant_swap 3 "$@"
  local abs rel="$2" mutant="$3" orig line
  copy_guard "$R" "$1"
  abs="$(_acc_abs "$1")" || exit 9
  _plant_path "$abs" "$rel"
  [ -s "$abs.inputs.sha" ] || _stop 9 "no $abs.inputs.sha (the copy was not built by copy_tree/copy_from_base)"
  [ -f "$abs/$rel" ] || { echo "PLANT NOT APPLIED: no such file in the copy: $rel"; return 1; }
  [ -f "$mutant" ] || { echo "PLANT NOT APPLIED: no replacement file: $mutant"; return 1; }
  orig="$(_plant_snap "$abs" "$rel")"
  if [ ! -e "$orig" ]; then
    line="$(P="./$rel" awk 'substr($0, 67) == ENVIRON["P"]' "$abs.inputs.sha" < /dev/null)"
    if [ -n "$line" ] && ! _is_registered "$abs" "$rel" && [ "$(_acc_sha "$abs/$rel" | cut -c1-64)" != "${line:0:64}" ]; then
      echo "PLANT NOT APPLIED: $rel in the copy already differs from inputs.sha, nothing clean to snapshot"
      return 1
    fi
    # shellcheck disable=SC2015  # || must fire on any failure of the chain
    mkdir -p "$(dirname "$orig")" && cp -p "$abs/$rel" "$orig" || _stop 8 "SNAPSHOT NOT TAKEN: $rel"
  fi
  if cmp -s "$mutant" "$abs/$rel"; then echo "PLANT NOT APPLIED (the replacement equals the file): $rel"; return 1; fi
  cp "$mutant" "$abs/$rel" && echo "plant applied: $rel"
}

# plant_restore <copy> <path in the copy> — put the file back from the snapshot <copy>.orig/<path> made by plant_swap
# (never from the work tree) and check it against inputs.sha. The snapshot is removed after a successful restore.
# A file registered with tester_edit comes back from <copy>.plant/<path> to the tester's state, with no sha check.
plant_restore() {
  _args plant_restore 2 "$@"
  local abs rel="$2" orig line
  copy_guard "$R" "$1"
  abs="$(_acc_abs "$1")" || exit 9
  _plant_path "$abs" "$rel"
  [ -s "$abs.inputs.sha" ] || _stop 9 "no $abs.inputs.sha (the copy was not built by copy_tree/copy_from_base)"
  orig="$(_plant_snap "$abs" "$rel")"
  [ -f "$orig" ] || { echo "NOTHING TO RESTORE: no snapshot for $rel (plant_swap was not run on it)"; return 1; }
  cp -p "$orig" "$abs/$rel" || return 1
  line="$(P="./$rel" awk 'substr($0, 67) == ENVIRON["P"]' "$abs.inputs.sha" < /dev/null)"
  if [ -z "$line" ]; then
    _acc_rm_rf "$orig"
    echo "restored: $rel (not in inputs.sha, so no sha check)"
    return 0
  fi
  if _is_registered "$abs" "$rel"; then
    _acc_rm_rf "$orig"
    echo "restored: $rel (the tester's edited state, so no sha check)"
    return 0
  fi
  if [ "$(_acc_sha "$abs/$rel" | cut -c1-64)" = "${line:0:64}" ]; then
    _acc_rm_rf "$orig"
    echo "restored: $rel (sha as at copy time)"
  else
    echo "RESTORED $rel BUT ITS SHA DIFFERS FROM inputs.sha: the copy is no longer the base+DIFF state"
    return 1
  fi
}

# _plant_summary <log> — counts and the first failing names of a vitest or Playwright log.
_plant_summary() {
  printf '%s | %s' \
    "$(grep -E '^\s+(Tests |[0-9]+ (passed|failed))' "$1" | tr -s ' ' | tr '\n' ';')" \
    "$(grep -E '^ (FAIL|×)|^\s+✘|^\s+[0-9]+\) |^\s+\[chromium\] › .*›' "$1" | sed -E 's/^(\s+\[chromium\] › ).*› /\1/' | cut -c1-130 | head -4 | tr '\n' ';')"
}

# plant_run <copy> <label> <path in the copy> <perl expression> <command...>
# Break a file IN THE COPY (perl on a temporary mutant, then plant_swap), run the command from the copy, put the file back
# (plant_restore) and print the verdict: RED (caught) / GREEN - PLANT NOT CAUGHT / INVALID. Return: 0 verdict printed,
# 1 plant not applied, 99 INVALID (the command did not start, or the restore failed). Log: logs/<label>.log.
plant_run() {
  _args plant_run 5+ "$@"
  local abs name="$2" rel="$3" expr="$4" mutant e verdict
  _label_ok "$name"
  copy_guard "$R" "$1"
  abs="$(_acc_abs "$1")" || exit 9
  _plant_path "$abs" "$rel"
  shift 4
  [ -f "$abs/$rel" ] || { echo "$name: PLANT NOT APPLIED: no such file in the copy: $rel"; return 1; }
  mutant="$(mktemp "$S/logs/plant-mutant.XXXXXX")" || _stop 8 "no temporary file"
  if ! { cp "$abs/$rel" "$mutant" && perl -0pi -e "$expr" "$mutant" < /dev/null; }; then
    _acc_rm_rf "$mutant"
    echo "$name: PLANT NOT APPLIED: the perl expression failed"
    return 1
  fi
  if ! plant_swap "$abs" "$rel" "$mutant"; then
    _acc_rm_rf "$mutant"
    echo "$name: PLANT NOT APPLIED"
    return 1
  fi
  _acc_rm_rf "$mutant"
  ( cd "$abs" && "$@" ) > "$S/logs/$name.log" 2>&1 < /dev/null
  e=$?
  if ! plant_restore "$abs" "$rel"; then
    echo "$name: INVALID - the restore failed, the copy is dirty; plant not counted"
    return 99
  fi
  if _acc_invalid $e "$S/logs/$name.log"; then echo "$name: EXIT=$e INVALID - $ACC_WHY; plant not counted"; return 99; fi
  verdict="RED (caught)"
  [ $e -eq 0 ] && verdict="GREEN - PLANT NOT CAUGHT"
  echo "$name: EXIT=$e $verdict | $(_plant_summary "$S/logs/$name.log")"
}

# plant_run_pw <copy> <label> <path in the copy> <perl expression> <playwright args...> — plant_run with the Playwright
# runner of the copy (playwright.acc.config.ts, written by pwsetup) on the brief's port; RED is expected.
plant_run_pw() {
  _args plant_run_pw 5+ "$@"
  local copy="$1" name="$2" rel="$3" expr="$4"
  shift 4
  copy_guard "$R" "$copy"
  [ -f "$(_acc_abs "$copy")/playwright.acc.config.ts" ] || _stop 9 "NO playwright.acc.config.ts IN THE ROOT OF THE COPY: run pwsetup from the root of the copy first"
  port_free
  plant_run "$copy" "$name" "$rel" "$expr" npx playwright test -c playwright.acc.config.ts "$@" --reporter=line
}
