# 🧠 Singularity

**A personal AI memory system for Claude Code, Codex, Gemini CLI, and Grok Build CLI** — your assistant remembers what matters, finds it in milliseconds, and gets smarter with every mistake.

Singularity turns an [Obsidian](https://obsidian.md) vault into a living, self-maintaining memory for your AI assistant: knowledge is **captured automatically where the client supports hooks**, **indexed on save**, **retrieved semantically** (crosslingual — the query language need not match the note's, ~15–70 ms), and **fed back into new Claude/Gemini sessions**. All four clients share the same vault, CLI, and portable skills; Grok gets the capture nudge but static (not injected) recall, and Codex support currently has no runtime hook. A set of disciplined skills, agents, and multi-agent councils keeps the assistant's reasoning honest.

Since **v0.3.0** the same engine also ships **[Website Factory](#website-factory--reference-to-release-pipeline)** — a reference-to-release pipeline that compiles a brief into a released motion/3D site, letting no unvetted external code into your project without passing a deterministic quarantine and QA gates.

> Engine codename: **Singularity** · CLI: **`mb`** (memory brain) · Platforms: **Windows / macOS / Linux**

---

## Why?

Every AI coding session starts from zero. Decisions get re-litigated, solved bugs get re-debugged, and hard-won insights evaporate when the context window closes. Singularity closes that loop:

| Problem | Singularity's answer |
|---|---|
| "We already solved this last month…" | **Semantic search** over your whole vault: `mb search "how did we fix the reload bug"` → answer in ~20 ms |
| Insights die at the end of a session | **Auto-capture**: a Stop-hook blocks session end *once* and asks the assistant to persist what it learned |
| New session knows nothing | **Session recall**: a SessionStart-hook injects date, active tasks, pending plans, and health warnings into every session |
| The assistant repeats the same mistake | **Self-learning pipeline**: `report` → preventive rule embedded *at the exact execution point* → `LEARNED` |
| Notes rot, links break, knowledge silos | **Memory curator**: finds broken links, orphan notes, and *suggests* semantic wikilinks (never writes without approval) |
| Big decisions made on vibes | **Multi-agent councils**: adversarial investigator/critic/validator/historian rounds with falsification and calibrated confidence |

Everything lives in **plain Markdown inside your Obsidian vault** — no proprietary database and no cloud dependency for the memory layer. (Your chosen AI client may still use a hosted model.) You read and edit the same notes the assistant does; Obsidian's graph, backlinks, and Dataview dashboards work out of the box.

---

## Architecture at a glance

```mermaid
graph TB
    subgraph CC["Claude Code / Codex / Gemini / Grok"]
        MAIN["session"]
        SK["33 manifest-managed skills<br/>15 portable, 18 Claude-only"]
        AG["10 agents + 3 councils<br/>(Claude-only)"]
    end
    subgraph HOOKS["Hooks (deterministic)"]
        H1["SessionStart → project brain,<br/>digest nag, doctor warnings"]
        H2["Stop → auto-capture gate"]
        H3["PreToolUse → module context (opt-in),<br/>vault guard (audit by default)"]
        H4["UserPromptSubmit → workflow chain,<br/>Jev size hint (opt-in)"]
        H5["SubagentStop → agent contract check"]
    end
    subgraph ENGINE["Engine (python)"]
        D["search daemon<br/>warm multilingual model<br/>TCP 127.0.0.1, ~15-70ms"]
        W["watcher<br/>on-save incremental index"]
        NI["mb nightly<br/>index → digest/curator/config<br/>snapshot → trend → markers sweep"]
        DR["mb doctor / mb curator / mb status"]
        RF["mb reflect<br/>offline adoption telemetry<br/>(counts/rates only, no content)"]
    end
    subgraph VAULT["Obsidian Vault = memory"]
        NOTES["*.md notes<br/>frontmatter + wikilinks + tags<br/>+ project registry (~/.singularity.json)"]
        IDX[(".mb/memory_index<br/>embeddings.npy + metadata.json")]
        CTX[(".mb/context.json<br/>per-project brain notes")]
    end

    H1 -.context.-> MAIN
    H2 -.capture nudge.-> MAIN
    H3 -.module/guard.-> MAIN
    MAIN --> SK --> AG
    SK -- "mb search" --> D --> IDX
    SK -- "mb learn / note new / project add" --> NOTES
    NOTES -- save --> W --> IDX
    NI --> IDX
    NI -.reload.-> D
    H1 -.reads.-> CTX
    MAIN -.transcripts.-> RF
```

**Key design decisions** (reverse-engineered and battle-tested from a production system, then rebuilt cross-platform):

- **No vector database.** `sentence-transformers` + brute-force cosine over a `numpy` array. Up to ~1M chunks this is milliseconds — and infinitely debuggable.
- **Warm-model daemon.** The embedding model loads once (~10 s) and stays in RAM; every query after that is ~15–70 ms over local TCP. If the daemon dies, the client auto-restarts it — or falls back to a cold one-off search instead of failing.
- **Chunk = one `##` section.** Each chunk is embedded as `"{title} - {section}: {content}"`, so headers carry meaning. Wikilinks, tags, and aliases go into chunk metadata for filtered and graph-aware search.
- **Multilingual model** (`paraphrase-multilingual-MiniLM-L12-v2`): query in Russian, find notes written in English — and vice versa.
- **Token economy first.** Compact pipe-delimited output, 150-char excerpts, metadata trimming: a search result costs ~80 % fewer tokens than reading files, on every one of dozens of lookups per session.
- **Rules become hooks.** Critical discipline is enforced by deterministic code (hooks), not by hoping the model remembers an instruction.
- **Python core + thin platform layer.** All OS-specific code (Task Scheduler / launchd / systemd, process spawning, keyring) is isolated in `singularity/platform/`.

---

## Installation

### Prerequisites

- **Python ≥ 3.10** ([python.org](https://python.org), `winget install Python.Python.3.12`, `brew install python`, or your distro's package)
- **Git**
- **Obsidian** (recommended, not required — the engine works on any folder of Markdown)
- ~1.5 GB disk for the venv + model cache (CPU-only torch; no GPU needed)

### One command

```powershell
# Windows (PowerShell)
git clone <repo-url> D:\Singularity
cd D:\Singularity
.\install\install.ps1
```

```sh
# macOS / Linux
git clone <repo-url> ~/singularity
cd ~/singularity
./install/install.sh
```

If that fails with `permission denied`, the executable bit did not survive the
way this copy reached you — run `sh install/install.sh` instead. The wrapper is
`#!/bin/sh`-compatible, so invoking the interpreter directly is equivalent.

The wrappers are ~20 lines each; all logic lives in `install/install.py`, which walks six phases:

1. **Python env** — creates `.venv` and installs dependencies.
2. **Vault** — asks for your vault path, creates the memory folder tree (`learnings/`, `decisions/`, `howto/`, `incidents/`, `rules/`, `reference/`, `changelog/`, `templates/`, `_moc/`), binds it via `~/.singularity.json`.
3. **Local model + first index + daemon** — explicitly adopts or downloads the embedding snapshot once (~470 MB) into the configured `hf_cache`, writes a pinned local manifest, starts the daemon, and builds the first index inside that warm process. Search/index runtime opens only that local snapshot (`local_files_only`); it never silently falls back to Hugging Face.
4. **Client wiring** — registers seven managed hook entries in `~/.claude/settings.json`: SessionStart; two UserPromptSubmit (the workflow-chain router and the Jev size hint, a no-op until `mb jev on`); Stop (auto-capture); two PreToolUse checks (module context, opt-in; vault guard, audit by default); and SubagentStop (the agent contract check). Your existing settings are backed up and preserved; every entry we own is marked `"_mb": true` for clean uninstall. Then, **if they are installed**, the installer wires OpenAI Codex, Google Gemini and xAI Grok Build to the same memory (see [Other CLI clients](#other-cli-clients--codex-gemini--grok)).
5. **CLIs on PATH** — makes `mb`, `imgqa` and the other console scripts callable by name. macOS/Linux: symlinks them into `~/.local/bin` (and prints the exact `export PATH=…` line if that directory is not on your `PATH` — it never edits your shell rc for you). Windows: appends the venv `Scripts` directory to your **user** `PATH`, so open a new terminal afterwards. Only links that resolve back into this engine are ever created or removed, and `mb doctor`'s `D7-cli-on-path` reports the end state.
6. **Scheduler + verify** — registers the nightly index rebuild and the on-save watcher with your OS scheduler (Task Scheduler / launchd / systemd — all with missed-run catch-up), then finishes with `mb doctor`.

> ⚠️ **`reel` is experimental.** The video-editing CLI (`reel`, plus the `reel-editor` skill) ships in v0.9.0 as a feature **still in development**: its subcommand contract is still moving, backward compatibility is not promised, and it has no `mb doctor` check of its own. Usable, but not something to build automation on yet.

The installer also delivers the **code style rules** (`singularity/rules/code-style/`, today JavaScript and TypeScript): each file is linked into `~/.claude/rules/` as `singularity-code-style-<language>.md`, so Claude Code loads it when it reads or edits a matching file; every client's session start names the file in one line; and the coder, tester, web-implementer and reviewer agents read it first. A project's written rules win over it. A break of a rule in new or changed code is fixed before the work is accepted: the writing agents check their own diff, the reviewer checks it rule by rule (`MODE=STYLE` when there is no full review), and the board does not close a ticket with code until the result is given (`mb board accept ... --style`). One limit: Claude Code matches such a rule only against files **inside the session folder** — for a file outside it the session-start line and the agent's first step are what apply. `mb uninstall` removes only the installer's own files from `~/.claude/rules/`, and the managed blocks in the Codex, Gemini and Grok profiles.

Re-running the installer is safe — it refreshes and re-verifies instead of breaking things. To remove everything (hooks, scheduled jobs, daemon) **without touching your vault**: `mb uninstall`. Already have Singularity installed? See [docs/UPGRADE.md](docs/UPGRADE.md) for exactly what changes on upgrade, and [docs/ROLLBACK.md](docs/ROLLBACK.md) to turn any specific new feature back off.

### Verify

```
mb doctor
```

You want a summary with `PASS` well into the double digits and no `FAIL` (real example from this repo's own dev machine: `PASS 19 | WARN 3` — the WARNs were "nightly job not yet migrated", "watcher not currently running", "vault guard disabled by default", all benign). Anything broken gets a status (`FAIL`/`WARN`/`AUTH`/`SKIP`), a reason, and a fix hint; `mb doctor --fix` repairs the light stuff. `mb doctor --fix --heavy` may adopt/download a missing embedding model, restart the daemon, and rebuild the index — the recovery path for an existing installation that predates the local-model manifest.

### Other CLI clients — Codex, Gemini & Grok

Singularity is native to Claude Code, but the installer also wires **OpenAI Codex CLI**, **Google Gemini CLI** and **xAI Grok Build CLI** to the same memory — the same vault, `mb` CLI, SEM-FIRST rule, and skills. Each client is detected and configured **only if it is already installed**; Singularity never installs a third-party CLI for you. Exactly which skills go to which client is declared in one place, `install/skill_manifest.py` — every installer computes its list from it (so the clients cannot drift apart into independently-maintained lists), and every skill excluded from a client carries a recorded, human-readable reason (e.g. the three council skills stay Claude-only because they spawn Claude subagent personas via the Agent/Task tool — Codex/Gemini have no subagent executor, and Grok's `spawn_subagent` has not been adapted for them — not a silent omission).

**Codex** gets a managed profile block in `~/.codex/AGENTS.md` (identity, vault path, `mb` CLI, SEM-FIRST, shortcuts — marker-delimited, your own text untouched) plus the portable skills junctioned into `~/.codex/skills/`. **Codex currently has no runtime hook and no `mb doctor` health check of its own** (unlike Gemini's `E*-gemini` block) — this is an honest, current limitation, not an oversight: verify a Codex install by checking `~/.codex/AGENTS.md` and `~/.codex/skills/` directly, or `mb hooks status --json` (which reports Codex as `supported: false` for the capture hook specifically, since Codex never receives one).

**Gemini prerequisites (you install these yourself):**

- **Node.js ≥ 20** and the official CLI: `npm install -g @google/gemini-cli@latest` (minimum tested **0.50.0**; hooks/skills need ≥ 0.26).
- **Auth** is Gemini's own — Google OAuth, `GEMINI_API_KEY`, or Vertex AI. Singularity never reads, copies, or stores your credentials.

**What the installer does for Gemini** (idempotent; re-running refreshes):

- A managed block in `~/.gemini/GEMINI.md` (engine + vault paths, SEM-FIRST, capture rule, shortcuts) — delimited by `SINGULARITY:BEGIN/END`; your own text outside it is never touched.
- The 15 portable skills (of 33 total — the rest, including the three council skills, stay Claude-only, see `install/skill_manifest.py`) junctioned into `~/.gemini/skills/`. Foreign skills you added are left alone.
- Two named hooks in `~/.gemini/settings.json` (backed up as `settings.json.bak-<ts>` before every change; foreign hooks/keys preserved): `singularity-session-start` injects the same live memory context Claude gets, and `singularity-after-agent` nudges you once per substantial session to capture insights — a passive `systemMessage`, so it never disturbs `--output-format json` automation.

An absent client is a clean skip; an old version keeps the profile but warns that skills/hooks may be ignored.

**Onboarding:**

```bash
gemini                        # start a session — SessionStart injects your memory context
/memory show                  # see the managed GEMINI.md block
/skills list                  # your Singularity skills, discovered and Enabled
mb search "what do we know about the daemon"   # SEM-FIRST works from inside Gemini
gemini -p "summarise the vault" --output-format json   # headless: clean JSON, hooks don't leak
```

**Good to know:** activating a skill may ask for one-time consent, and Gemini may prompt to trust the workspace — both are Gemini's own security, not something Singularity bypasses. The capture nudge is a reminder only (no retry, no extra model turn); opt out with `mb config set auto_capture false`. Gemini's own experimental *Auto Memory* is separate and does not replace vault capture.

**Lifecycle:** re-run the installer (or `mb doctor --fix`) any time to refresh; `mb doctor` reports Gemini health under the `E*-gemini` checks; `mb uninstall` removes **only** Singularity-owned artifacts (the managed block, our two named hooks, and skill links that resolve back into the engine) — foreign content, credentials, Node, the Gemini CLI and your vault are untouched, and every settings mutation leaves a timestamped backup.

**Grok Build CLI (xAI)** — supported at the capability tier its contract actually proves (grok **0.2.111**, pinned by `tests/fixtures/grok/`):

- **Prerequisites (you install these yourself):** the official CLI — `curl -fsSL https://x.ai/cli/install.sh | bash` (macOS/Linux/Git Bash) or `irm https://x.ai/cli/install.ps1 | iex` (Windows PowerShell); auth is Grok's own (`grok login` / `XAI_API_KEY`, see [x.ai docs](https://docs.x.ai)). Singularity never installs, updates or authenticates Grok.
- **What the installer does** (idempotent; config root is `$GROK_HOME` when set, else `~/.grok` — the CLI's own resolution order): a managed `SINGULARITY:BEGIN/END` block in `<grok-home>/AGENTS.md` (identity, vault path, SEM-FIRST, capture rule, shortcuts — Grok loads it into every session); the same 15 portable skills junctioned into `<grok-home>/skills/` (a native skill wins name-dedup over any `~/.claude` compat copy, so this is the one effective source); and one Singularity-owned hook file `<grok-home>/hooks/singularity.json` with the **Stop capture nudge** — registered only when the probed version is ≥ 0.2.111, where the stop-gate contract is proven.
- **Capability truth** (each observed on the real CLI, not promised): **capture nudge — yes**, block-mode like Claude, at most once per substantial session, honors `auto_capture`; when it fires it costs one extra model round (`num_turns` +1 in headless JSON — schema otherwise identical, stderr clean). **Dynamic session-start recall — no**: Grok ignores hook stdout and `additionalContext` on SessionStart/UserPromptSubmit, so recall is a *static instruction* in the managed AGENTS.md block (the agent runs `mb search` itself) rather than injected live context. **`mb reflect` analytics — yes**: top-level Grok sessions are counted (subagent children excluded via their `session_kind` marker); skill invocations are not measurable in Grok transcripts and honestly stay 0.

```bash
grok inspect          # verify: managed AGENTS.md block + 15 skills discovered
grok                  # interactive session — AGENTS.md instructions loaded
grok -p "summarise the vault" --output-format json   # headless: clean JSON
mb hooks status       # grok: mode=block, installed/effective state
```

**Lifecycle:** `mb doctor` reports Grok health under `F1..F4-grok` (version, profile, skills, capture hook; default path is offline and never starts a session); `mb doctor --fix` re-runs only the safe registrar; `mb uninstall` removes exactly the managed AGENTS.md block, the `singularity.json` hook file (only if it is ours) and skill links resolving into the engine — sessions, `config.toml`, credentials and the Grok CLI itself are never touched.

---

## Usage

A guided tour of every part of the system, grouped by topic, with copyable commands and real output — not just a flag reference.

### The window: ten commands

`mb --help` shows ten, not the full surface of 23 — four for working with memory, two for health, and four that front everything else:

```
Memory   search · learn · note · ingest
Health   status      (+ stats, reflect, journey)
         doctor
Care     curator     (+ digest, nightly)
Model    llm
Machine  service     (daemon, index, model, watch, backup, selftest, sessions)
         setup       (config, project, hooks, init, uninstall)
```

A bare `mb` answers with one line of state; `mb help --all` prints every command.

Two shapes here, deliberately different. `service` and `setup` are **groups** — names that are not commands and exist only to front others. `curator` and `status` are **hosts** — real commands that additionally answer for a sibling: `mb curator nightly` and `mb status stats` work, while `mb curator` still prints the curator report it always did. No command gained a second name.

The mechanism is a rewrite, not a wrapper: `mb service daemon start` becomes `mb daemon start` before the parser sees it. Every direct path documented below keeps working exactly as written, so skills, hooks and scripts need no changes — use the short paths when typing, the direct ones when scripting.

### First five minutes

```bash
mb status                                      # which vault, index and services am I using?
mb search "what do we know about this project" # search memory before reading files
mb learn "The non-obvious fact worth keeping" --task MY-TASK
mb curator                                     # report vault problems; changes nothing
```

That is the everyday loop: **check → search → work → capture → curate**. Everything below is for configuring or diagnosing that loop.

| I want to… | Go to |
|---|---|
| Find or save knowledge | [Search](#search-your-memory-the-command-youll-use-constantly) · [Capture](#capture-knowledge) · [Auto-indexing](#everything-indexes-itself) |
| Separate several codebases | [Projects](#multi-project-memory) · [Project brain & module context](#project-brain--module-context) |
| Turn journals into durable knowledge | [Digest & nightly](#digest-and-nightly-orchestration) · [Curator](#curator-vault-health-and-semantic-lint) |
| Swallow an external document into the wiki | [Ingest cycle](#ingest-cycle--from-a-document-to-an-updated-wiki) |
| Keep assistant writes safe | [Vault guard](#vault-guard) · [Health, backup & config](#health-stats-backup--config) |
| Use the assistant workflows | [Skills](#skills--say-the-trigger-word-in-any-session) · [Agents](#agents--spawned-for-heavy-lifting) · [Solo workflow](#the-solo-workflow-optional-but-recommended) |
| Inspect adoption or use Obsidian | [Reflect](#adoption-telemetry-with-mb-reflect) · [Obsidian](#obsidian-side) |
| Run Claude Code on a local GGUF | [Local LLM](#local-llm-backend) |

### Search your memory (the command you'll use constantly)

```bash
mb search "how does the auto-capture hook decide to block"
mb search "why was TCP chosen over a unix socket"      # any language works
mb search "reload bug" --top 10                        # more results
mb search "..." --type decision                        # learning|decision|howto|incident|rule|reference
mb search "..." --tags search,daemon                   # frontmatter + inline #tags
mb search "..." --links "Doctor_Plan"                  # only notes linked to [[Doctor_Plan]]
mb search "..." --path-prefix rules/                   # scope to a folder
mb search "..." --project myproj                       # scope to one project, a group, general, or personal
mb search "..." --memory-only --max-per-file 1         # diversify results across memory notes
mb search "..." --explain                              # show how filtering/scoring was applied
mb search "..." --with-sources                         # also search ingested raw documents
mb search "..." --with-code --repos api,web            # also search your source repos
mb search "..." --json --full                          # machine-readable / untruncated
```

Output is compact by design: `file | score | [type] | title/section | excerpt`. Scores ≥ 0.5 are strong matches; below ~0.3 rephrase the query.

When Jev is enabled, search reads the candidates and drops those that do not answer the query (`jev_min_relevance`, default 0.20), so an empty result is a legitimate answer and the CLI says how many candidates were rejected; `--no-jev` shows the raw ranking. How retrieval quality is measured is described in [docs/rag-eval.md](docs/rag-eval.md).

### The inbox — capture now, classify later (opt-in)

`mb learn` and `mb note new` both ask, at the worst possible moment, which type this is and where it goes. When the honest answer is "no idea yet, but I must not lose it":

```bash
mb config set inbox_enabled true
mb inbox add "config is not re-read after set - check reload"
mb inbox list
mb inbox suggest inbox/config-not-re-read.md         # type guess + possible duplicates
mb inbox approve inbox/config-not-re-read.md incident
```

**Nothing leaves the inbox without you saying so.** `suggest` proposes and writes nothing; `approve` is the only command that files, and it refuses (rather than guesses) on an unknown type or an occupied destination. Captures carry `type: inbox`, are never indexed and never reported by the curator — a draft must not be ranked against knowledge, and `suggest` must not offer a capture as a duplicate of itself. Filing keeps the original `captured:` stamp: provenance is when you thought it, not when you tidied it.

### Exact tokens: hybrid search

Embeddings answer "what is this about", which is why they miss `IndexLockedError` or `--per-signal` — an identifier carries almost no semantic mass. Search therefore blends BM25 with the vector ranking (Reciprocal Rank Fusion, so the two incomparable scales are never summed). It is on by default (`hybrid_search`); `mb config set hybrid_search false` returns to the pure vector ranking, and `--hybrid` asks for the blend on a machine that turned it off. Text inside fenced code blocks of a note is indexed, so an exact error string or command can be found.

The lexical half cannot take first place with a weak match: when the fused winner is not the vector ranking's first hit, it keeps rank 1 only if it holds at least `lexical_top1_coverage` (default 0.5) of the query's idf mass, otherwise the vector's first hit leads and the lexical evidence still orders the rest. Measured on 346 queries: recall@1 0.752 -> 0.799, cross-lingual 0.671 -> 0.824, recall@5 unchanged. `mb config set lexical_top1_coverage 0` restores the plain fusion.

### Capture knowledge

```bash
mb learn "Watcher needs venv python on PATH — Task Scheduler runs with a minimal env" --task MY-TASK
mb learn "..." --task MY-TASK --head "Reload bug root cause"   # adds a semantic heading, not just a timestamp
mb learn "..." --task MY-TASK --project personal               # explicit personal-space routing
mb learn "..." --task MY-TASK --force                          # bypass dedup, always append
mb note new decision "Switch to TCP transport"     # creates a note from templates/
```

Worth recording: the non-obvious, the surprising, anything that took more than one attempt, and decisions (with **owner + source** — a decision nobody owns isn't a decision). Not worth recording: anything git already shows. Code goes in as `file:line`, never pasted. `mb learn` deduplicates against the last 10 sections of the target file automatically (exact match, prefix containment, or ~90% similarity) — a near-repeat insight is skipped with the matched heading printed, not silently re-appended, unless you pass `--force`.

**Secrets are masked before anything reaches disk.** The vault is a git repository, so a key that lands in a note is in history on every machine the vault has ever reached — which is why this runs on the write path and not as a later audit. Known shapes (`sk-`, `ghp_`, `AKIA`, `xox`, `AIza`, PEM blocks, `user:password@host`, `Bearer …`, and `token=`-style assignments carrying real entropy) become `sk-XXXXXXXX`: the type marker survives so a later reader can tell what was here, the entropy does not. The capture is kept, not refused — an insight is worth having with one token removed, and a capture that fails outright teaches the assistant to stop capturing. Honest boundary: this catches known shapes. It is protection against accident, not against an attacker, and not against a credential that looks like prose.

**Mostly you won't do this by hand.** The assistant does it: skills auto-append phase notes to the active task's learnings doc, and the Stop-hook nudges once per substantial session if nothing was captured.

### Everything indexes itself

Save a note in Obsidian → the watcher asks the already-warm daemon to re-index just that file (~5–15 s) → it's searchable. CLI update/rebuild, nightly, and selftest use the same daemon RPC, so the model stays loaded once in one process instead of being reloaded by every command. A nightly full rebuild (with missed-run catch-up when the machine was off) is the safety net. Manual controls if you ever need them:

```bash
mb daemon start|stop|restart|status|reload
                            # reload = re-read ~/.singularity.json AND the indexes;
                            # restart = the remedy when reload cannot rebind it
                            # in place (a changed `model`, above all)
mb model status             # verify pinned local snapshot + manifest
mb model install            # explicit one-time adopt/download + daemon restart
mb model migrate            # move THIS machine to the recommended embedder: install,
                            # re-embed every corpus, restart (resumable; --dry-run)
mb index rebuild            # full
mb index update             # incremental (mtime+size diff)
mb index inspect <path>     # chunk-level view of one file in the current index
mb watch                    # run the watcher in the foreground
```

### Multi-project memory

One vault can serve several projects (or none) without their knowledge bleeding together. Register a project once — the assistant's `mb-onboard` skill does this for you conversationally, or run it yourself:

```bash
mb project add singularity D:/Singularity --group core --about "Personal AI memory engine"
mb project list
# singularity: D:/Singularity  group=core  about=Personal AI memory engine

mb project detect                        # resolve the current directory to a project
# singularity

mb project detect D:/Singularity/some/nested/dir --json
# {"cwd": "D:/Singularity/some/nested/dir", "project": "singularity"}

mb project remove singularity             # unregister only; never deletes the project or vault notes
```

Detection is **deepest-path-wins**: the most specific registered path containing your cwd matches, so nested projects never get confused with their parent. Once a project is registered:

- `mb search "..." --project singularity` (or `--project core` for the whole group) scopes results to it; unscoped searches still see everything.
- `mb learn` / `mb note new` auto-detect the project from your current directory and stamp `project: singularity` into the note's frontmatter — you don't have to specify it by hand every time.
- A note with **no** `project:` frontmatter, or the literal value `general`, is treated as project-agnostic (`general`) — the common case for anything not tied to one codebase (this repo's own vault documentation, for example).
- **Personal space** is separate from projects and never reached by accident: only `--project personal` explicitly, or a note living under a path listed in `personal_roots` (`~/.singularity.json`), is ever classified `personal`. Personal notes are never proposed by `mb digest`, never surfaced by `mb curator`'s suggestions, and never picked up by cwd-based auto-detection.

### Project brain & module context

Two SessionStart/PreToolUse mechanisms that hand the assistant exactly the context it needs, right when it needs it — both authored via `.mb/context.json` (hand-edited today, or via the `mb-onboard` skill for the brain-note part):

```jsonc
// .mb/context.json
{
  "singularity": {
    "brain_note": "reference/Singularity Brain.md",
    "context_map": {
      "hooks": {
        "globs": ["singularity/hooks", "install/register_hooks.py"],
        "note": "reference/Singularity Hooks Architecture.md"
      }
    }
  }
}
```

- **Project brain** — every SessionStart in a registered project's directory injects a budgeted excerpt (`brain_max_lines`, default 40) of `brain_note`, labeled `Project brain (singularity)` in the context. Keep it to what the assistant should know in *every* session of that project — key decisions, architecture, gotchas — not the whole design doc.
- **Module context** (opt-in — enable with `mb config set module_context_enabled true`) — before the assistant's first edit in a session to a path matching one of `context_map`'s `globs` (longest-prefix match, e.g. anything under `singularity/hooks/`), it gets a once-per-session excerpt of that module's own `note`. Good for "read this before touching this specific subsystem" rules that don't belong in the general project brain.

Both fail open silently (a missing/unreadable note just means no block that session, never a crash) and both respect the same path-traversal guard, so a malformed `context.json` entry can't leak a file from outside the vault.

### What the vault learned — `mb journey`

```bash
mb journey --days 30                 # everything that arrived in the window
mb journey --days 7 --project myproj # scoped
mb journey --days 30 --json          # machine-readable
```
```
== mb journey — 2026-07-30 .. 2026-08-05 (7d) ==
  334 entries: learning 130, reference 99, task 39, rule 31, decision 17, howto 12, incident 3
  learning entries span 21 task(s)

2026-08-05
  [rule     ] A warm daemon serves the code it started with
  [decision ] SEARCH D1 - hybrid is on by default
```

Two sources, because knowledge arrives in two shapes. A **note** counts on the day it was `created:`, never its mtime — a note edited today did not become knowledge today, and mtime would float every touched file to the top and bury the six real decisions of a month. A **learnings file** counts once per timestamped `##` section, not once per file: those files are appended to for months, so the file's own date says nothing. Journal folders (`daily/`, `_moc/`) are excluded for the same reason — sixty dailies would bury six decisions.

Report-only, like every other curation surface here: it proposes nothing and changes nothing.

### Splitting a note that outgrew its budget

A project-brain note is read into every session, so it lives under `brain_max_lines`. Past that line the excerpt is truncated — and truncation is the wrong remedy, because the tail of a brain note is the newest part, not the least important. What the budget wants is a note shaped like an **index**:

```bash
mb note split "reference/Singularity Brain.md" --dry-run   # show the plan
mb note split "reference/Singularity Brain.md"
```

The note becomes a parent holding an intro and a linked list of sections, plus one child per `##` section, linked back. Nothing is lost: every non-blank source line lands in the parent or exactly one child, and the command refuses rather than writing a partial split if any destination is occupied. The truncation notice in the session context now names both the scale and the remedy (`… 82/40 lines; mb note split <path>`).

### Digest and nightly orchestration

Learnings accumulate in `learnings/active/` all day; `mb digest` is how they turn into permanent, cross-referenced knowledge instead of just piling up.

```bash
mb digest plan
```
```
== mb digest plan -- index:ok sources:1 targets:1 ==

learnings/active/T.md / Some insight
   0.67  reference/Atomic.md  [reference]
```
(real output, this repo's own dev vault — a learning about "atomic file writes" correctly matched an existing "Atomic writes" reference note)

That's a **suggestion**, never an automatic merge: read the source section, fold it into the target note yourself (or have the assistant do it), then tell the journal it's handled so it never resurfaces:

```bash
mb digest mark learnings/active/T.md "Some insight"
mb digest mark --all              # mark every entry currently in the plan
mb digest plan --project myproj   # scope to one project's learnings
```

`mb nightly` is the automation behind this: scheduled once a day (`nightly_schedule_time`, default 03:00), or run by hand any time —

```bash
mb nightly
```
```
== mb nightly 2026-07-13T10:09:10 ==
  index: ok
  digest: ok
  curator: ok
  config: ok
  markers: ok
  trend: ok
```

— it updates the index, refreshes the digest/curator/config snapshots, appends one row to a trend history (so you can watch backlog size over time), and sweeps stale per-session marker files. If the index writer lock is held (the on-save watcher mid-update), the `index` step reports `skipped` rather than racing it — everything else still runs against the last committed generation. The next SessionStart after a nightly run with a real backlog shows the top 3 concrete actions (rate-limited to once per 72h, never a bare "you have pending work" nag):

```
digest backlog (3 actionable): learnings/active/T.md#Some insight -> reference/Atomic.md (0.67); ... — `mb digest plan` / `mb digest mark`
```

### Curator, vault health and semantic lint

```bash
mb curator
```

Three layers, all report-only — **curator never writes to your vault**, every finding needs your (or the assistant's) approval before anything changes:

1. **Mechanics** (free, no model): broken wikilinks, missing mandatory frontmatter, decisions without an owner/source, duplicate titles.
2. **Semantic suggestions**: notes that are topically related (cosine > 0.65 on whole-note embeddings) but have no wikilink between them yet — a candidate to link, not a duplicate.
3. **Semantic lint** (chunk-level, a stricter bar — cosine > 0.90): near-duplicate content, possibly split across two sections or two notes; supersession candidates (a much newer note saying nearly the same thing as a much older one, ≥60 days apart); and `.mb/context.json` issues — a `brain_note`/module note that's missing, or one that's grown past its line budget and is silently being truncated at runtime.

Real example (a seeded test vault, illustrating all three lint findings at once):

```
Duplicate sections (same file, cosine>0.9): 1
   0.96  reference/Atomic.md :: Main content  <->  Duplicate content
Duplicate sections (cross file, cosine>0.9): 0
Supersession candidates (gap>=60d): 0
Context budget/reference issues: 2
   [over_budget] demo-project: reference/BigBrain.md
   [missing_note] demo-project/core: reference/DoesNotExist.md
```

Here, `Atomic.md` really did have the same paragraph typed twice under different headings (a genuine duplicate, worth trimming); `BigBrain.md` is a registered project-brain note that's grown to 82 lines against a 40-line budget (still works, just silently truncated — worth shortening); and one module's context note points at a file that no longer exists (worth fixing or removing the mapping). `mb curator --json` gives you the same three layers as one machine-readable document.

### Searching your own past sessions (opt-in, off by default)

`mb search` answers from the vault: what somebody decided to write down. A great deal never gets written down, and "where did we discuss `IndexLockedError`" had no answer at all — while the transcripts sat on disk being walked by `mb reflect` every night, counted, and discarded.

```bash
mb config set session_search_enabled true   # nothing is stored until you do this
mb sessions index                           # or let `mb nightly` do it
mb search "IndexLockedError" --sessions
mb sessions status                          # rows, size, covered clients
mb sessions purge                           # delete the store outright
```

**This is the only feature in the engine that stores conversation text**, so the contract is deliberately narrow and was written before the code (`decisions/TRANSCRIPTS D1` in the vault):

* **Off by default**, and `mb sessions status` says which it is — a store that is off and a store that is empty look identical from the outside.
* **Its own database** (`.mb/sessions.db`), not the memory index. `mb search` without `--sessions` returns exactly what it returned before this existed — by construction, a different store, not by filtering. Verified against the recorded evaluation baseline: 0 drift across 66 queries.
* **Redacted on the way in**, by the same sanitiser as `mb learn`. A transcript is the likeliest carrier of a secret in the whole system: it holds whatever was on screen, including the output of a command that printed a key.
* **Finite and deletable.** `session_search_retention_days` (default 90) prunes on every run; `mb sessions purge` removes the store, leaving your transcripts and vault untouched. An opt-in that cannot be undone is not opt-in.
* **FTS5, not embeddings** — a question about a past session is almost always "where did we talk about *this exact thing*", which is a lexical query. Summaries lose precisely the token you came looking for.

**Coverage is Claude transcripts only.** Gemini and Grok are discovered by `mb reflect` for counting, but their message shapes are not parsed here yet — `mb sessions status` and `mb doctor`'s `B6b-sessions` both say so rather than letting "sessions are searchable" stand while two of four clients are silently absent.

### Vault guard

PreToolUse check that flags a new note or config edit landing somewhere unexpected — a safety net against "the assistant created a note in the wrong folder" or "edited the machine config by hand instead of through `mb config set`."

**On by default in `audit` mode** since v0.6.3: it only annotates the write, never blocks. The default flipped because the failure it catches is silent by construction — a note written with a client's Write tool skips `templates/`, so the required frontmatter and sections are simply absent and nobody notices for weeks. `"deny"` blocks outright and stays explicit opt-in: watch what `audit` flags for a few sessions first, and switch only once you're confident nothing legitimate trips it.

A value you set explicitly is now recorded even when it happens to equal the current default, so **pinning it survives the default changing later**. Before v0.11.2 that was not true: `save()` dropped any key equal to `DEFAULT_CONFIG`, which meant an install could never pin the value the default already had — and a later default change reached every machine. If you upgraded across such a change, check the setting rather than assuming it held. An unparseable `config.json` makes the hook stay silent rather than act on a default nobody could have expressed.

```bash
mb config set vault_guard_mode deny         # block unexpected writes
mb config set vault_guard_enabled false     # or turn the check off entirely
```

### Adoption telemetry with mb reflect

```bash
mb reflect --days 30
```
```
== mb reflect — last 30d, 43 top-level sessions (claude=40, gemini=3) ==
  by project: general=43
  search_then_read   17/43  (40%)
  vault_touch        18/43  (42%)
  code_edits         12/43  (28%)
  eligible_research  9/43  (21%)
  skill_invocation   19/43  (44%)
excluded: codex (no runtime hook / no discoverable transcript in this integration)
```
(real output — this repo's own dev machine, 43 actual Claude/Gemini sessions from the last 30 days; Grok sessions are counted the same way once they exist — `grok=N` appears in the by-client line, with subagent child sessions excluded)

Reading it: **43 top-level sessions** is the denominator every rate below is measured against — regardless of whether they touched Singularity at all, so a session that searched, read, and captured is never excluded from its own denominator. `search_then_read` (40%) — a search was followed by actually reading something, not fired and ignored. `vault_touch` (42%) — the vault was read or written at all. `code_edits` (28%) — a successful edit happened outside the vault. `eligible_research` (21%) — real search/read activity with **zero** code edits: pure investigation sessions, which a naive "did they edit code" metric would completely miss. `skill_invocation` (44%) — an engine-owned skill fired at least once.

Nothing here is a raw prompt, a tool argument, a session id, or a transcript path — only counts and rates, snapshotted to `.mb/reflect-last.json` and a 90-day trend history. See [Performance & privacy](#performance--privacy) below for how that's verified, not just claimed.

### Health, stats, backup & config

`mb status` also reports what the running daemon has been doing since it started — searches, errors, reloads, and p50/p95 latency. Counts and durations only: no query text, no paths, nothing that would make a counter unsafe to keep on by default.

```bash
mb status
```
```
vault: D:\obsidian\memory brain
index: 2139 chunks, generation, age 1.9h, schema 3
daemon: up (pid 12345, orphan=False)
watcher: alive (heartbeat 4.2s ago)
scheduler[nightly]: registered=True
scheduler[watch]: registered=True
disk(.mb): 41.2 MB
capture hooks: enabled (source: explicit); installed: claude=yes, gemini=yes, codex=no, grok=yes
```
(real output — index/daemon/watcher/scheduler/disk/hooks in one snapshot; `mb status --json` adds `backlog` (digest actionable count) and `cache_age` (hours since each nightly snapshot last refreshed))

Use these commands for progressively deeper checks:

```bash
mb doctor                  # broad diagnostic; reports findings without repairing them
mb doctor --fix            # safe/light repairs
mb doctor --fix --heavy    # may install missing local model, restart daemon, rebuild index
mb selftest                # temporary note -> index -> find -> delete -> verify gone
mb stats                   # notes/chunks/types/coverage; never note body content
```

`mb selftest` is the end-to-end check to run after installation, an upgrade, or suspicious search behavior. It creates a unique note under `_selftest/`, exercises the whole indexing/search/deletion pipeline, and cleans the note up even if the test fails.

Manage the client capture hooks explicitly when you need to pause or resume automatic capture:

```bash
mb hooks status --json     # desired/installed/effective state for each client
mb hooks disable           # turn auto-capture off without uninstalling anything
mb hooks enable            # turn it back on
```

Backups are checksummed snapshots of the config and index pointer, not copies of every Markdown note:

```bash
mb backup create
mb backup list
mb backup verify <id>      # always verify before restoring
mb backup restore <id>     # changes current config/index pointer; Markdown notes are untouched
```

Prefer the validated CLI over editing `~/.singularity.json` by hand. Values are JSON when possible, so booleans and numbers keep their types:

```bash
mb config validate
mb config get min_score
mb config set min_score 0.35
mb config set auto_capture false
```

`mb init` is a low-level recovery/manual-binding command; the normal installer already runs it. Put the global `--vault` option **before** the command:

```bash
mb --vault "D:/path/to/my vault" init
```

This binds the selected vault in `~/.singularity.json`, creates the standard folders, and writes config (defaults if none exists). It does not install hooks, background jobs, or dependencies; use the platform installer for a complete installation. Run `mb <command> --help` whenever you need the full flag reference.

### The ticket board

Work is tracked as tickets on a kanban board that the lead session runs and executors work from:

```bash
mb note new ticket "<title>" --project X --kind task --owns <path> --goal "..." --criteria "..." --level T-lite
mb board                         # columns
mb board next                    # ready tickets with closed blockers
mb board start ID [ID ...]       # backlog/ready -> in-progress in one call (rules enforced)
mb board assign ID --assignee "coder · sonnet · medium" --agent <agent id>
mb board note ID "text" --by <agent id>      # executors write to the feed
mb board accept ID --verdict "<what was run, the numbers>" \
    --style "clean: <who checked what>"   # or "n/a: <why>"; verdict + review -> done
mb board move ID STATUS          # any other move (back to in-progress, blocked)
mb board edit ID --level L [--level-reason "why"]            # T0 | T-lite | T-full | check
mb board refine ID --from FILE --check                       # lint a refinement file, write nothing
mb board refine ID --from FILE --tester <agent id> [--analyst <agent id>]   # write it into the ticket
mb board check                   # invariants of the whole board
```

A `feature`, `task`, `bug` or `chore` ticket, and any other with `owns` (an epic excepted), closes only through `accept` with `--style`, the result of the code style check of its last diff: `move ID done` refuses it with `no_style`.

Tickets live in `tickets/<project>/` in the vault. The lead session writes tickets and accepts the result; executors do the work (the `team-lead` skill carries the rubric).

**`owns`.** The files and areas a ticket may change; two tickets of one project whose entries overlap cannot both be in progress (`owns_overlap`). Entries overlap when some path fits both. A path fits an entry when it equals it, lies inside it as a directory (entries without a mask only), or matches it as a mask: `*` and `**` take any characters, `/` included, `**/` is zero or more directories, `{a,b}` is either variant; `{a}`, unclosed and nested braces, `?` and `[` are ordinary characters. So `src/app/*.test.ts` and `src/app/main.ts` may run side by side. Against a mask, an entry without one is a file when its last segment has a dot and no trailing `/`, unless the mask's constant start (before the first `*`) lies inside it (`.git` against `.git/hooks/*`); otherwise it is a directory, so write a dotted directory as `name.v2/`.

**Refinement.** A ticket carries a `level`: `T0` (documents, configs, byte-identical refactors), `check` (a check or tests-only ticket), `T-lite` or `T-full`; `T0` and `check` skip refinement, so their `--level-reason` is mandatory. A `T-lite` or `T-full` ticket is refined before work starts: `mb board refine` takes a file with exactly `## Requirements`, `## Acceptance criteria` and `## Scenarios`, lints the trace between them and writes all three in one update. What a refine replaces (requirement lines, draft criteria, scenario blocks) is kept verbatim in the feed; the analyst (default `lead`) and the tester must differ, letter case aside; the ticket must be in backlog, ready or blocked and carry each section heading once.

```
## Requirements
- G-1 [closed: evidence|lead|owner] question -> decision (reason)     # or: Gaps: none - <what was tried>
- FR-1 The system ...
- NFR-1 ... (a number or a named check)                              # or: NFR: none - <reason>
## Acceptance criteria
- [ ] AC-1 (FR-1, NFR-1) observable result                           # every FR and NFR is named
- [ ] DoD: tests EXIT 0, docs updated
## Scenarios
@S-1 @positive @FR-1                                                 # one @S-n, one type, >=1 requirement
Scenario: title
  Given ...
  When ...
  Then ...
```

Every FR needs a scenario, and each type (`@positive`, `@negative`, `@edge`, `@risk`) is either present or waived with `No @risk: <reason>`; a reason has at least three words. The lint checks the form of the trace only, not whether the requirements are right.

For `feature`, `task`, `bug` and `chore` tickets, `backlog -> ready` and `ready -> in-progress` are refused with `not_refined` while the level is not chosen or a `T-lite` / `T-full` ticket does not pass the lint; returns from review or blocked are not gated, and `mb board check` reports it for `ready` tickets. A ticket created before levels existed has no `level` key and is exempt until one is set. `--force-reason` bypasses the gate; the feed line of a forced move names what was bypassed.

### Skills — say the trigger word in any session

| Skill | Say… | What happens |
|---|---|---|
| `mb-search` | *sem, find it in memory, what do we know about X* | Semantic search before any grep/file-reading |
| `mb-memory` | *um, remember this in the vault* | Structured capture following the note contract (routes to learning/decision/howto/reference/**personal** via `--project personal`) |
| `mb-onboard` | *onboard this project, add this project to memory* | Registers a project (`mb project add`), authors a starter brain note, wires it into `.mb/context.json` |
| `mb-triage` | *triage this, sort out this error* | Inverse Trust: `mb search` over incidents/rules **before** touching code; captures only a recurring root-cause class |
| `mb-llm-delegate` | *delegate to local model* | Offloads a generation/edit task to the local `mb llm` model while you orchestrate |
| `workflow-helper` | *fw, wh, next* | Guides you through the solo dev workflow, one phase at a time |
| `grill` | *grill me, grill auto* | Adversarial self-interrogation before a plan/design: hidden assumptions, scope gaps — self-resolves from code+memory first |
| `confidence-calibration` | *conf, how sure are you* | Confidence computed from an evidence budget (Σ=100 %), never eyeballed |
| `memory-curator` | *curator, check vault health* | Vault health: broken links, orphans, semantic link suggestions, **chunk-level near-duplicates, supersession candidates, context-budget issues** (approval required, never auto-writes) |
| `compaction-plan` | *cp, save the session state* | Snapshots session state (≤120 lines) to the vault before a context clear; next session offers to resume, git-reconciles, then deletes the plan |
| `report` / `error-reports` | *you got it wrong / process reports* | Mistake → PENDING note → preventive rule embedded where it will actually fire → `LEARNED` |
| `council` | *council, X vs Y, trade-off* | Architectural decision by adversarial multi-agent rounds (**Claude-only** — spawns Claude subagent personas; Codex/Gemini have no subagent executor and Grok's `spawn_subagent` is not adapted for them, see `install/skill_manifest.py`) |
| `planning-council` | *plc, break down the task* | Decomposition + Klein pre-mortem + three-point estimation (Claude-only) |
| `observation-council` | *oc, why is X happening* | Hypothesis-driven root cause hunt: every hypothesis must survive a falsification attempt (Claude-only) |

### Agents — spawned for heavy lifting

The agents share one canonical rulebook (`singularity/agents/AGENT_SHARED_PREAMBLE.md`, shipped with the engine and deployed next to them — lazy-loaded by section):

- **investigator** — 8-phase deep research, root-cause ×3, gap analysis
- **critic** — devil's advocate: risk taxonomy, "Argument → How to Disprove" tables, never auto-approves
- **validator** — fact-checker: claims verified against code and vault, 2+ independent sources
- **reviewer** — three-pass code review (correctness → patterns → edge cases) with severity grading
- **historian** — "have we done this before?": prior art from vault + git history, stale-flags on findings
- **coder** — executes a fully-specified plan, verifies its own edits (`git diff --stat`), refuses to freelance

Every engine agent carries its own defaults in its frontmatter: `model`, `effort`, and for coder, reviewer and investigator a tool allowlist and a turn limit (`maxTurns`); the allowlist cut coder's first request from ~35k to ~19k tokens. A return check (the SubagentStop hook) reads the agent's transcript and sends it back once when a step its profile requires is missing; each run is logged to `<vault>/.mb/agent-contract.jsonl`. `mb config set agent_contract_enforce false` keeps the log and stops the blocking.

Councils orchestrate them in parallel rounds with a machine-parseable contract (`HAVE SOMETHING TO ADD / NOTHING TO ADD / NEED DATA:`), anti-sycophancy rules (agreement without a new argument counts as nothing), and calibrated confidence thresholds before any verdict.

### The solo workflow (optional but recommended)

Say **`fw`** at the start of a task. The workflow lives in your vault (`workflow/`), loads one phase at a time, and every phase ends with an automatic learnings append:

```
Step-Back → Approach → Investigation → Grill → Planning
→ Implementation → Review (3 passes) → Verify (actually run it!)
→ Commit → Docs + Self-learn
```

Small tasks legally skip phases (marked, not silent). The final phase asks one question — *"finalize learnings?"* — and turns any mistakes made along the way into rules.

### Obsidian side

- Install the **Dataview** plugin → `_moc/Dashboard.md` shows live lists of active tasks, recent decisions, and incidents; `_moc/Orphans.md` shows unlinked notes.
- The graph view and backlinks are fed by the wikilinks the assistant writes.
- `.mb/` (indexes, daemon state, config) is excluded from Obsidian's own indexing.
- Templates for every note type live in `templates/` — usable via Templater or `mb note new`.

### Local LLM backend

Singularity can run Claude Code against a local GGUF model through `llama-server`. Modern `llama-server` builds expose Anthropic's `/v1/messages` endpoint natively, so the recommended path connects Claude Code **directly** — no router or manual environment variables required.

#### Setup and repair

```bash
mb llm setup --dir E:/llama.cpp   # Windows (can auto-download llama.cpp)
mb llm setup --dir ~/llama.cpp    # macOS/Linux (verify a manual installation)
```

`setup` is idempotent: run it again whenever the environment changes. It creates the `llm` config section, verifies/repairs the server binary and model arguments, checks GGUF paths and the Claude CLI, and prepares an isolated Claude Code profile. On Windows it can download the current CUDA `llama.cpp` release automatically; on macOS/Linux install `llama-server` yourself and set `server_bin`. Singularity does **not** download model weights.

Add at least one local model with `mb llm add <name> <gguf>` (it lands in
`~/.singularity.json` under `llm.models`):

```jsonc
{
  "llm": {
    "server_bin": "E:/llama.cpp/llama-server.exe",
    "server_host": "127.0.0.1",
    "server_port": 8080,
    "models": {
      "qwen3-30b": {
        "gguf": "E:/models/qwen3-30b-a3b-q4.gguf",
        "args": ["-ngl", "99", "-c", "16384", "-fa", "on", "--jinja"]
      }
    }
  }
}
```

Run `mb llm setup` once more after editing: it reports missing files, repairs known argument issues, and warns if tool calling is not configured.

#### Everyday use

```bash
mb llm add q9b /models/q9b.gguf -- -ngl 99 --jinja   # register (validated, atomic)
mb llm remove q9b                     # unregister; refuses while it is being served
mb llm list                           # configured models; active one is marked
mb llm start qwen3-30b                # switch from any running model, then health-check
mb llm code                           # interactive Claude Code on the active local model
mb llm code -- -p "Summarize this repo" # pass Claude CLI arguments after --

mb llm status --json                  # model, PID, port, liveness and start time
mb llm logs server -n 100             # inspect recent server output
mb llm stop
```

`mb llm code` points Claude Code at the running server and uses a separate `~/.claude-local` profile. It keeps useful Singularity skills and agents, but removes hooks, enabled plugins, MCP configuration, and the full global instruction file that can overwhelm a smaller model or create tool loops. Your normal hosted-Claude profile is not modified. The command exits with Claude Code's own exit code.

Only one model is active at a time: `mb llm start <model>` stops the current server before loading the next one. The same server also remains available to OpenAI-compatible clients at `http://<host>:<port>/v1`.

#### Advanced configuration

The complete `llm` section supports health timeouts, custom Claude profile paths, and an optional external router for future multi-model/routing setups:

```jsonc
{
  "llm": {
    "server_bin": "C:/llama.cpp/llama-server.exe",
    "server_host": "127.0.0.1",       // default
    "server_port": 8080,               // default
    "server_ready_path": "/health",    // default
    "health_timeout_s": 120,           // default; deadline for server AND router health-poll
    "router": {                        // optional advanced path; not needed by mb llm code
      "cmd": ["ccr", "start"],         // or e.g. ["litellm", "--config", "litellm.yaml"]
      "host": "127.0.0.1",
      "port": 3456,
      "ready_path": "/health"
    },
    "models": {
      "qwen3-30b": {
        "gguf": "C:/models/qwen3-30b-a3b-q4.gguf",
        "args": ["-ngl", "99", "-c", "16384", "--jinja"]
      },
      "qwen27b": {                     // large-context example (validated on an RTX 5090, 32 GB)
        "gguf": "E:/models/ThinkingCap-Qwen3.6-27B-Q4_K_M.gguf",
        "args": ["-ngl", "99", "-c", "131072", "-fa", "on", "--jinja",
                 "-ctk", "q8_0", "-ctv", "q8_0"]
      }
    }
  }
}
```

`--jinja` (or `--chat-template ...`) in a model's `args` is required for tool-calling; `mb llm setup` and `mb llm start` warn if neither is present.

If `router` is configured, `mb llm start` health-checks and supervises both processes and prints the `ANTHROPIC_BASE_URL` export command for an external client; inspect it with `mb llm logs router`. `mb llm code` still uses the direct native endpoint and does not need the router.

**Large context on limited VRAM.** To fit a big `-c` window, quantize the KV cache with `-ctk q8_0 -ctv q8_0` (roughly halves KV memory; requires flash-attention `-fa on`). Measured on the 27B Q4_K_M above (native 256K context): ~20 GB VRAM at `-c 16384`, ~24 GB at `-c 131072` with q8_0 KV — so 128K is the practical ceiling on a 32 GB GPU; a full 256K fp16 cache does not fit.

**Cross-machine:** only the paths inside `llm` change (`server_bin`, each model's `gguf`, maybe ports) — the commands are identical on every machine, since all runtime state (`llm.state.json`, `llm-server.log`, `llm-router.log`) lives under the vault's `.mb/`.

---

## Ingest cycle — from a document to an updated wiki

Capturing a document as one more note is nearly worthless. The value is in the **fan-out**: an article about retention policy should touch the retention rule, the nightly howto and two design docs — each gaining a line with a citation. That is what makes knowledge compound instead of pile up.

```bash
mb ingest add "D:\docs\article.md" --title "Retention policy" --json
mb ingest index                       # the watcher does NOT see .mb/ — catch the corpus up
mb ingest plan <source_id> --json     # up to 15 pages, each with WHY it was proposed
mb note new reference "Retention policy" --from-source <source_id>
mb ingest mark <source_id> --notes "rules/retention.md,howto/nightly.md"
mb ingest log --limit 10
```

* **The raw document is kept byte-for-byte** under `.mb/sources/`, outside the Obsidian tree — the vault graph, `mb search`, `mb curator` and `mb digest` never see it by construction, not by filter. `mb search --with-sources` is the deliberate escalation.
* **Every proposed edit carries evidence** (`why`: which passage matches which section). No evidence → no edit. "Nothing to add here" is a legitimate, recorded outcome.
* **The engine never writes a note.** Storage, provenance, candidates and journals are deterministic; the retelling and the edits belong to the `mb-ingest` skill.
* **No network in the engine**: `mb ingest add` reads a file or stdin and refuses URLs with the command that works (`--stdin --origin <url>`).

Two report-only commands come with it:

```bash
mb curator contradictions      # same subject, opposite claim — CANDIDATES with evidence tokens
mb curator gaps                # what is missing: unprocessed sources, open questions, pages nobody wrote
```

> ⚠️ `.mb/sources/` is the only data in the vault a rebuild cannot recreate. `mb backup create` covers it with checksums, `mb doctor` FAILs if the registry outlives its files, and `mb ingest export <dir>` copies everything out. Full guide: **[docs/wiki-loop.md](docs/wiki-loop.md)**.

## Search your code

*New in **v0.5.0**.* A third corpus over your source repositories, so "how did we implement retry" is answerable from the code as fast as "why did we choose X" is answerable from memory.

```bash
mb config set code_repos_dir "<path/to/your/repos>"   # the PARENT of your repos
mb index rebuild --code                               # first build
mb search "how is retry implemented" --with-code
mb search "retry" --code-only --repos api,web
```

* **Code is never in the default result set.** `mb search` without flags returns exactly what it returned before this feature existed — verified against a recorded 10-query baseline, 0/10 drift ([docs/code-index-baseline.md](docs/code-index-baseline.md)). `--with-code` is the deliberate escalation, the same shape as `--with-sources`.
* **Chunks are symbols, not files or lines.** A hit is one function/class/method with its signature and docstring: `api/retry.py | 0.61 | [function] | retry_with_backoff | …`. Regex boundaries, not an AST — no parser dependency, and unknown code degrades into overlapping windows instead of failing. Measured on a real 440-file root: **1.7%** of chunks fell back.
* **Unset `code_repos_dir` is the off switch**, and every entry point refuses rather than building an empty index you would read as "no matches".
* **Nothing about it can touch your memory index.** Separate directory, separate generation pointer, separate writer lock, separate chunk-schema version; `mb curator` and `mb digest` cannot see it. Delete `.mb/code_index/` any time — unlike `.mb/sources/`, it is 100% derived and one command rebuilds it, which is why `mb doctor` never FAILs over it.
* **No watcher, on purpose.** `mb nightly` catches it up and `mb doctor` WARNs past `code_index_max_age_days` (default 7).

Full guide, constants, budgets and the privacy audit: **[docs/code-index.md](docs/code-index.md)**.

## Website Factory — reference-to-release pipeline

*New in **v0.3.0**.* The same engine that runs your memory also ships a pipeline for building motion/3D websites. Its premise: the best components already exist in external ecosystems (React Bits, Motion Primitives, three.js examples, GSAP, Remotion, 21st) — the hard part is getting one into *your* project without importing an unknown dependency, a hostile install script, or an effect that tanks your frame budget. Website Factory is that missing middle: external code brings the variety, and a **deterministic trust layer** (quarantine, license classification, perf/a11y gates) decides what is allowed to land.

It is a **compiler, not a generator** — it does not hallucinate a site, it adapts a *specific, vetted* source pattern along a typed route with hard human gates:

```
brief → design scout (moodboard) → design analysis (brief) → stack profile
      → pattern scout (ranked candidates) → quarantine intake (REJECT/ADAPT/PASS)
      → adaptation recipe → implementation loop → motion/3D + a11y + fidelity QA
      → visual-regression baseline → promotion to local golden catalog
```

Every arrow has a typed artifact as its **resume-point** (the run survives a provider outage or a restart), and five of them are **hard owner gates** — the pipeline does work up to the gate and *stops*, it never self-approves. The visual baseline in particular is owner-only by construction (a tool cannot bless its own screenshots).

### The trust-layer CLIs (deterministic, no LLM)

Four standalone commands do the measurable work; they are pure Python (Pillow/scipy at most) so they are fast, scriptable, and CI-friendly. The heavy ML for background removal lives in a **separate venv** so the main install stays light.

```bash
imgqa            # image-QA: real transparency, edge fringe/halo, cutout correctness on 3 backgrounds
design-scout     # collect licensed design references from open sources → moodboard.html
pattern-scout    # brief → ranked shortlist of installable motion/3D/component patterns (+licenses)
component-intake # fetch WITHOUT executing → sha256 provenance, license class, lifecycle-script ban,
                 #   hidden network/eval scan, dependency review, esbuild check → PASS / ADAPT / REJECT
```

`component-intake` is the security boundary: an external component is fetched into a quarantine workspace and **never executed** during vetting; it emits a typed `intake-report.json` and only a `PASS`/`ADAPT` verdict (with a full adaptation recipe) lets its DNA cross into a feature branch. A `REJECT` ends that candidate's branch with a typed reason and never touches the rest of the run.

### The skills and agents

Fourteen new **skills** drive the pipeline conversationally (all Claude-only — each one interprets rendered images or drives multi-agent tooling, so they need Claude's multimodal/agent capabilities):

| Stage | Skills |
|---|---|
| Reference & analysis | `design-reference-scout`, `design-analysis`, `design-fidelity-audit` |
| Asset QA | `image-asset-qa`, `bg-remove`, `video-visual-review`, `contrast-and-a11y-check` |
| Pattern sourcing & adaptation | `pattern-source-scout`, `component-intake`, `pattern-adapter` |
| Implementation & motion QA | `motion-3d-implementer`, `motion-qa`, `visual-regression-bootstrap` |
| Orchestration | `website-factory` (drives the whole state graph) |

Two new **agents** form the implementation loop (WSF-11): **web-implementer** applies exactly one slice from a validated recipe and then stops, and **web-viewer** judges the live slice against deterministic gate evidence (motion-qa, a11y, fidelity) and returns a structured verdict — the implementer never grades its own work.

### Running it

```bash
# conversational: the website-factory skill walks the state graph, one owner gate at a time
#   say: "build the site through the pipeline" / "what's the next stage" / "resume the factory"

# pipeline status is COMPUTED, never stored — a stage is "done" when its typed
# artifact exists and parses, so status is always truthful after any manual edit:
mb search "website factory next stage"   # or drive the skill, which reports the gate you're blocked on
```

Status is derived from the evidence tree the tools already write (moodboard, candidates, intake reports, recipes, QA reports), so there is no separate state file to drift out of sync. A successfully adapted pattern is promoted into a **local golden catalog** only after a second real application or an explicit owner decision — the first golden, `letter-glitch-wall`, was promoted exactly this way.

For the full stage-by-stage contract (typed inputs/outputs, resume-points, gate ownership) see the ratified decisions in the vault: `mb search "E09 state graph" --type decision`.

---

## Configuration

Everything lives in `~/.singularity.json` — the MACHINE config, not the vault: a vault travels between machines and every absolute path inside it is wrong on arrival (v0.9.0). It is created by the installer and validated on every load — `mb config validate`). `mb config get <key>` / `mb config set <key> <value>` read/write it atomically. A sanitized, git-trackable snapshot (`config.example.json`, secrets redacted, paths home-relativized) is regenerated on every save.

```jsonc
{
  "model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
  "min_score": 0.30,                  // search cutoff
  "daemon_port": 0,                    // 0 = auto-pick; actual port written to .mb/daemon.port
  "excerpt_chars": 150,
  "batch_size": 64,                    // embedding batch size
  "code_repos_dir": null,              // optional: index your code repos too
  "hf_cache": "...",                   // model cache location (keep off the system drive)
  "connectors": {},                    // optional external integrations (off by default)
  "skip_dirs": [".obsidian", ".mb", ".git", ".trash", "templates"],
  "skip_path_parts": ["learnings/archive"],

  // --- capture discipline ---------------------------------------------------
  "auto_capture": true,                // Stop-hook capture gate on/off (`mb hooks enable|disable`)

  // --- multi-project (registry via `mb project add/remove/list/detect`) ----
  "projects": {},                      // {id: {path, group?, about?}}; reserved ids: general, personal
  "personal_roots": [],                // vault-relative roots auto-classified as personal

  // --- project brain / module context (SessionStart / PreToolUse) ----------
  "brain_max_lines": 40,               // per-project brain-note excerpt budget
  "session_context_max_lines": 200,    // total SessionStart injection budget
  "module_note_max_lines": 60,         // per-module context-note excerpt budget
  "module_context_enabled": false,     // PreToolUse module-context hook — opt-in, default off

  // --- vault guard (PreToolUse) ---------------------------------------------
  "vault_guard_enabled": true,         // on by default (v0.6.3+); audit only annotates
  "vault_guard_mode": "audit",         // "audit" (warn only) or "deny" (block)

  // --- digest planner (`mb digest plan|mark`) -------------------------------
  "digest_score_threshold": 0.45,      // min cosine to surface a merge candidate
  "digest_top_k": 3,                   // max candidate targets per learning section

  // --- nightly orchestration (`mb nightly`) ---------------------------------
  "nightly_schedule_time": "03:00",           // daily trigger, HH:MM
  "nightly_nag_rate_limit_hours": 72,         // min hours between SessionStart digest nags
  "markers_retention_days": 30,               // nightly sweep age for .mb/markers/*
  "nightly_trend_retention_days": 180,        // nightly-history.jsonl row retention

  // --- adoption telemetry (`mb reflect`) ------------------------------------
  "reflect_window_days": 30,           // default lookback window
  "reflect_retention_days": 90         // reflect-history.jsonl row retention
}
```

`module_context_enabled` defaults to **off**, and `vault_guard_enabled` ships **on in `audit`** (v0.6.3+) — annotating writes, never blocking. Neither flips on upgrade: an install that has ever saved its config carries explicit values for both. See [docs/UPGRADE.md](docs/UPGRADE.md) and [docs/ROLLBACK.md](docs/ROLLBACK.md) for what changes when you pull a newer version and how to turn any of it back off.

Vault resolution order: `--vault` flag → `MB_HOME` env → `~/.singularity.json` pointer → default.

---

## Project layout

```
singularity/
├── cli.py                 # `mb` — the single entry point
├── config.py              # vault discovery + config (+ atomic_write_json, shared by every snapshot writer)
├── projects.py            # multi-project registry: CRUD, deepest-path-wins cwd detection
├── capture.py             # capture-time project resolution, bounded dedup (mb learn/note new)
├── context_map.py         # .mb/context.json loader + budgeted project-brain excerpt builder
├── module_context.py      # per-module context matching (PreToolUse, opt-in)
├── vault_guard.py         # out-of-band note/config write guard (PreToolUse, audit by default)
├── digest.py              # learnings -> reference/rule/howto/decision merge candidates (report-only)
├── curator.py             # vault health: broken links/orphans, semantic link suggestions,
│                           #   chunk-level near-duplicates, supersession candidates, context budgets
├── nightly.py              # `mb nightly` orchestration: index -> digest/curator/config snapshot -> trend -> markers sweep
├── reflect.py              # `mb reflect` privacy-safe adoption telemetry (offline transcript walk)
├── watch.py                # on-save incremental indexing (watchdog)
├── doctor.py                # install verification (PASS/WARN/FAIL/FIXED/SKIP/AUTH)
├── status.py                # unified health snapshot (index/daemon/watcher/scheduler/disk/hooks/cache age)
├── stats.py                 # memory analytics from index metadata + vault scan (no content)
├── backup.py                 # checksummed config + index-pointer snapshot/restore
├── session_activity.py       # normalized per-session activity + capture-decision core (client-neutral)
├── hooks_state.py             # capture-hook desired/installed/effective state, per client
├── llm.py                     # local llama-server setup/lifecycle + isolated Claude launcher (`mb llm`)
├── selftest.py                # end-to-end pipeline check (create/index/find/delete)
├── hooks/
│   ├── session_start.py       # inject memory context into every session (Claude + Gemini share this)
│   ├── stop_capture.py        # auto-capture gate (blocks stop once, BOM-proof)
│   ├── user_prompt_submit.py  # UserPromptSubmit workflow-chain router (classifies the task, injects the chain)
│   ├── jev_router.py          # UserPromptSubmit Jev size hint (own process and budget; no-op until `mb jev on`)
│   ├── subagent_stop.py       # SubagentStop contract check: sends a subagent back once if a required step is missing (preamble read, memory searched, confidence calibrated, diff checked)
│   ├── gemini_session_start.py / gemini_after_agent.py   # Gemini adapters over the shared cores
│   ├── grok_stop_capture.py   # Grok Stop-gate capture adapter (camelCase wire, GRK-04)
│   ├── module_context.py      # PreToolUse module-context adapter (Claude)
│   ├── vault_guard.py          # PreToolUse vault-guard adapter (Claude)
│   └── capture_decision.py     # shared per-session capture marker helper
├── search/
│   ├── chunking.py        # md → ## section chunks (+wikilinks/tags/aliases/project meta)
│   ├── indexer.py         # full rebuild + incremental (mtime+size diff), transactional generations,
│   │                       #   cross-process writer lock, load_committed_index (shared committed-gen reader)
│   ├── encoder.py         # sentence-transformers, normalized embeddings
│   ├── engine.py          # cosine search, filters, trim_meta, compact format
│   ├── daemon.py          # warm TCP daemon, search + index ndjson protocol
│   ├── client.py          # auto-start, search + index RPC
│   └── model_store.py     # pinned local snapshot manifest + explicit install
├── platform/              # ALL OS-specific code lives here
│   ├── scheduler.py       # Task Scheduler / launchd / systemd (+missed-run catch-up)
│   ├── proc.py            # detached process spawn per OS
│   └── secrets.py         # keyring (DPAPI/Keychain/SecretService) + file fallback
├── imgqa/                 # `imgqa` CLI — deterministic image QA (transparency/fringe/edges)
├── scout/                 # `design-scout` CLI — licensed design references → moodboard.html
├── providers/            # `pattern-scout` CLI + provider catalog (21st/React Bits/three.js/…)
├── intake/               # `component-intake` CLI — quarantine fetch, vet, adaptation recipe
├── golden/               # local golden pattern registry (promote on 2nd use / owner decision)
└── factory/              # `factory-status` — computed E09 pipeline stage/next-gate
starters/                  # profile-family scaffolds (static-lite; react-3d planned)
install/                   # install.py + thin ps1/sh wrappers + hook/skill registration +
│                           #   skill_manifest.py (single source of client -> skill support)
tests/                     # contract tests (no ML deps needed): pip install -e ".[dev]" && pytest -q
bin/                       # `mb` shims added to PATH
docs/                      # UPGRADE.md, ROLLBACK.md, rag-eval.md, incoming-fork-baseline.md
```

Plus, in your **`~/.claude/`**: 33 skills (`skills/*/SKILL.md`) and 10 agents (`agents/*.md`).
And in your **vault**: `rules/` (core discipline + agent preamble), `workflow/` (router + 10 phases), `templates/`, `_moc/` dashboards.

---

## Troubleshooting

| Symptom | Do this |
|---|---|
| Anything feels broken | `mb doctor --fix` — it diagnoses structure, deps, index, daemon, scheduler, and hooks |
| Install/upgrade succeeded but the full pipeline seems wrong | `mb selftest` — safely exercises create → index → search → delete and cleans up its temporary note |
| `mb` is using the wrong vault | `mb status` to confirm it; recover explicitly with `mb --vault "D:/correct vault" init` (this binds/initializes only — it is not a full install) |
| Search returns nothing | `mb daemon status` → `mb index rebuild` → check `min_score` isn't too high |
| Search is slow (~10 s) | That's a cold start (daemon was down); the query still works and the daemon auto-restarts. Antivirus killing background python? Add `.venv\Scripts\pythonw.exe` to exclusions |
| New note not searchable | Is `mb watch` running? (`mb doctor` checks the at-login job). Manual: `mb index update` |
| Local model starts but Claude Code loops or tools fail | Run `mb llm setup` to validate arguments, ensure `--jinja` (or a chat template) is configured, and launch through `mb llm code` so it uses the isolated local profile |
| Pip/model downloads fail (corporate TLS) | pip: trusted hosts are pre-configured in `.venv/pip.ini`; the explicit `mb model install` step uses `truststore` (OS certificate store). Search/index runtime never downloads weights |
| Broken wikilinks / messy vault | `mb curator` — validation + fix suggestions |
| Want it gone | `mb uninstall` — removes hooks, scheduler jobs, daemon; **never touches the vault** |

Logs: `<vault>/.mb/daemon.log`, `watch.log`, `mb.log`. Last doctor run: `.mb/doctor-last.json`.

---

## Performance & privacy

**Performance** (measured, not estimated — real machine, this repo's own live vault): `SessionStart`'s own file-only logic (`build_context()`) runs in ~1 ms warm, ~2–20 ms on a cold file-cache hit, comfortably inside its 100 ms-at-p95 budget. The full **subprocess** invocation each hook actually runs as (Claude Code spawns a fresh interpreter per hook call) measures ~140–160 ms end-to-end — almost entirely Python interpreter startup (~110–130 ms, confirmed by timing a bare `python -c "pass"` the same way), not the hook's own work. `mb reflect`'s offline transcript walk processes 40+ real sessions (including transcripts >20 MB) in under 3 seconds.

**Privacy**: every snapshot/journal the engine writes under `<vault>/.mb/` (`digest.json`, `*-last.json`, `nightly-history.jsonl`, `reflect-last.json`/`reflect-history.jsonl`) holds only counts, rates, scores, vault-relative paths, and short labels (skill/tool/client names) — never prompt text, tool-call arguments, transcript file paths, or session ids. `mb reflect` in particular never reads outside each client's own session-transcript directory and never writes anything beyond aggregate counts (verified against this machine's real transcripts, including a synthetic-secret-marker test and a manual inspection of the resulting on-disk snapshot). `mb stats`/`mb curator` compute over index metadata and frontmatter only, never persisting note body content into any report.

---

## Roadmap

- [x] **CI matrix** — Windows / macOS / Linux × Python 3.10/3.11/3.12, `.github/workflows/ci.yml` (fast gate on every push; opt-in heavy ML smoke and real-Gemini-CLI / real-Grok-CLI E2E via `workflow_dispatch`)
- [x] **Website Factory** (v0.3.0) — reference-to-release motion/3D pipeline: deterministic trust-layer CLIs (`imgqa`/`design-scout`/`pattern-scout`/`component-intake`), 14 skills + 2 loop agents, E09 state graph with hard owner gates (see [Website Factory](#website-factory--reference-to-release-pipeline))
- [ ] **Codex health checks** — Codex gets an install phase (profile + skill junctions) but no `mb doctor` block and no runtime hook yet, unlike Gemini's `E*-gemini` checks (see "Other CLI clients" above) — verify manually for now
- [x] **Code index** (v0.5.0) — semantic search over your source repos, opt-in per query via `--with-code` (see [Search your code](#search-your-code))
- [ ] **RU score calibration** — tuned `min_score` from a bilingual query→note benchmark
- [ ] **Connectors** — optional pluggable integrations (issue trackers, logs, chat), secrets via OS keyring, off by default

## Credits

Architecture reverse-engineered from an earlier production AI memory system (macOS/bash), then redesigned cross-platform and personal. The full reverse-engineering study, design docs, task specs, and decision log live in the vault (`02_New_System_Design/`, `03_Tasks/`, `04_Plans/`) — and yes, they're semantically searchable: `mb search "why no vector database"`. See [CHANGELOG.md](CHANGELOG.md) for what shipped and when.

---

*Singularity: your assistant's memory should outlive the context window.*
