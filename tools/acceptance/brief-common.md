# Executor's common rules

All paths, ports, commands and ticket names come from the brief's Environment section (or from the project's acceptance config, see `README.md`). None are written here. Notation: `<REPO>` is the project repository, `S` is the executor's working folder (from the brief), `<TICKET>` is the ID of your ticket.

First read the project's process (roles, DoD — the path is in the Environment section) and your ticket: `mb board show <TICKET>` (from the repository folder).

## Boundaries
1. Change only the files of your zone (`owns` from the brief). A file outside the zone — do not touch it, write in the report what and why.
2. Neighbours work in the same work tree at the same time. Other people's changed files in `git status` are not yours: do not touch, "fix" or format them.
3. FORBIDDEN: `git stash`, `git checkout`, `git restore`, `git reset`, `git clean`, `git commit`, `git push`, `git add`. Git is read-only (`status`, `diff`, `log`, `show`).
4. Autoformatting and linter autofix — only on your own files, never on the whole repository.
5. A new dependency (of the project's package manager) you do not install yourself — write in the report which one is needed and why.
6. `tests/**` is the tester's zone; the coder writes unit tests next to the code.
6a. Role tester: `~/.claude/agents/tester.md`. All paths and ports come from the brief's Environment section, including the field `ACC_PROJECT_CONF` (the path of the project acceptance config, sample `project.example.sh`) and the port as `ACC_PORT`. The config is read, never edited or created by the tester. For the tester, items 17 and 18 do not apply: the report and the reply follow `tester.md` (its Report section, including the two opening lines of the reply).
7. You do not edit the ticket or its status. A finding that matters to neighbours, or a change of a contract, goes to the feed: `mb board note <TICKET> "<text>" --by <your agent id>`.

## Ports and background processes
8. A port taken by the owner's application or dev server (named in the Environment section) must NOT be taken: do not run project commands "as is" (dev server, end-to-end tests, app start) with the repository's config.
9. A dev server or a browser run — only on the port issued in the brief (`ACC_PORT`, no default; unset means stop and report), with configs in your own folder `$S/<TICKET>/` (not in the repository). A sample stand is `acc_pwsetup` in the project acceptance config (`project.example.sh`):
   - server config: the repository's config as the base, on top of it `cacheDir` in your folder and the issued port with strict occupation (`strictPort`);
   - browser test config: the repository's `testDir`, `baseURL` and `webServer.url` on your port, `webServer.command` starting the server with that config, `reuseExistingServer: false`;
   - if the config lies outside the repository, packages are not found by name from it: import them by absolute path from `<REPO>/node_modules/...`.
10. Before the report stop all your background processes (servers, runs, app windows) and state in the report that nothing is left and the port is free (`lsof -nP -iTCP:PORT -sTCP:LISTEN`).
10a. A run longer than 10 minutes — `caffeinate -s -t`. EXIT 126/127/99, `already in use`, or sleep means INVALID (the marker the library prints is `INVALID`).
11. If the project needs the environment prepared (toolchain, variables) — the command is in the Environment section; in a new shell run it first.

## Evidence
12. The exit code is taken from the command itself: `cmd > $S/<TICKET>/x.log 2>&1; echo EXIT=$?` — not from a pipe with `tail`.
13. A defect or new behaviour: show that the new test is RED without the fix — on a temporary copy in `$S/<TICKET>/` (built with `copy_from_base`/`copy_tree` from `acc-lib.sh`, plants only through `plant_run`/`plant_swap`), without damaging the repository tree.
14. Claims about code come with `file:line` and a quotation, not a retelling.
15. Project rules that the brief moves into the Environment section (for example, mandatory interface languages and the path to dictionaries) are followed at once and in full. Comments and identifiers in code are in the language of the existing code.

## Questions
16. Business-logic questions, irreversible actions and forks you do not decide yourself: describe the options in the report and what you chose as provisional.

## Report
17. The file `$S/reports/<TICKET>.md`, in the language the brief names for reports (Russian by default), with the sections: Cause · Approach · Files · Red before the fix · Commands (the EXIT of each) · Questions and findings out of scope · Background processes. Role tester: the report follows `tester.md`, not this list.
18. The reply to the lead is the report path and a summary of up to 15 lines. Do not paste code or long tables into the reply. Role tester: the reply follows `tester.md` — it opens with the two lines named there, before the path.
19. A short run: one ticket. If the work clearly goes past ~60 tool calls — stop at a safe point and return `$S/reports/<TICKET>-handoff.md`: what is done, what is left, the state of the tree, the commands to continue.
