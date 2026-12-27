# Changelog

## v1.7.1 (2026-12-27)

**Fixed**
- Retired models are no longer reported as new. A CLI can list an old model again, and release notes keep naming old ones;
  `status` announced both (`gpt-5.5`, `gpt-5.1-codex`, even `gpt-5-lowers` from a sentence about GPT-5 costs). Now a model is
  skipped when a newer version of its family is known, or when no CLI lists it and it is a whole GPT or Gemini generation
  behind. False lines saved by an earlier version disappear by themselves, and with Jev on, old names cost no call.

## v1.7.0 (2026-12-23)

Coming from v1.6 or older: `git pull`, then run `./install.sh` once to turn the new settings on.

**Added**
- **Newer versions take over.** When your CLI lists a newer version of a routed model and it answers a one-word,
  read-only test call, every row uses it. `AUTO_UPGRADE`, asked at install, default yes; an existing install only hears
  about them until you re-run the installer. ROUTING.md is never written, and LOCAL.md still wins.
- **Self-update**, off by default (`AUTO_UPDATE_SELF`): fast-forwards your clone to the newest release tag on the official
  `main`. Local edits, own commits, other branches and forks are left alone, with a line in `status`.
- A new install names what the map doesn't cover on its first check, instead of marking everything as known.
- `Never route:` line in ROUTING.md: a family listed there is never picked, proposed or announced.

**Fixed**
- All eight rows move on when a model is retired. Images, Media and Single-file text were never checked, so they still
  pointed at Gemini 3.8 Flash weeks after `agy` dropped it.
- False `NEW RELEASE` lines such as `gpt-6-for`: a name used twice on a page looked new on the second check. Without Jev, a
  name must now be in one of your CLIs or be a newer version of a known family.
- A route switched on scores goes back to the map when the map's own first pick changes.
- A score check that fails while the machine is offline says so and runs again after 1 h, not 12.
- Bench: works with Claude Code 2.1.355, keeps finished rows when a CLI fails, records a Gemini model's effort from its ID,
  and `--selfcheck` no longer trips on stale bytecode.

**Routes** (the maintainer's picks, 2026-12-23)
- Claude Opus 5.6 at low effort replaces Claude Opus 5.5 at medium as the Claude delegate.
- Must be right: GPT-6.2 Sol at high effort first, Claude Opus 5.6 second.
- Hard reasoning and Review: GPT-6.3 Astra at high effort.
- The Gemini rows move from Gemini 3.8 Flash, which `agy` no longer offers, to Gemini 4 Hydrogen.
- Claude Sonnet is never routed. Gemini Helium is listed, not routed.
- These are direct picks; the new efforts were not benched for their rows.

## v1.6.0 (2026-11-27)

**Fixed**
- The bench counted Codex reasoning tokens twice. Codex's `output_tokens` already include
  `reasoning_output_tokens`, so they are no longer added on top. Codex rows recorded before this
  release overstate output by the reasoning share (about 5% on a sample run).
- An incomplete model catalog no longer moves a route. An empty catalog read keeps the last good
  list (empty lists saved by earlier versions are cleared), and a model whose CLI is installed but
  whose catalog was never read counts as unknown, not gone: its override stays and the row's
  default does not fail over.

**Routes**
- Gemini 4 Hydrogen is benched and listed, not routed: `agy` reports no token counts, so its cost
  per task is unmeasured.

## v1.5.0 (2026-11-20)

**Routes**
- GPT-6.2 Astra takes Hard reasoning and Review (low effort). On our bench it passed 10/10, as
  GPT-6 Astra did, for less per task and faster.
- GPT-6.2 Sol at medium effort replaces GPT-6.1 Sol in every row (the maintainer's pick): it
  passed 10/10 and scores above GPT-6.1 Sol at high on independent indexes.

**Changed**
- Cost per task prices cached input at the model's cache-hit rate. `bench.py` records a
  `cached_tokens` column; AA's `price_1m_cache_hit_tokens` is kept with each score. Rows from
  before the column, or a model with no cache price, put both sides on the full input rate.
- The `$x/task` figure is a mean per task; it was the total over the holder's tasks.
- A challenger must pass every bench task the holder passed; passing as many in total is no
  longer enough.

**Fixed (found in review)**
- A challenger's known failure on a task the holder passed counts even when its bench is partial.
- A blank, unreadable or impossible `cached_tokens` value is treated as unknown (both sides pay the
  full input rate), and an unreadable token column no longer hides a FAIL row.
- `bench.py` writes a blank cached count when the CLI reports none, upgrades a `results.tsv` from
  before the column, and repairs an empty file or a missing final newline.

**Docs**
- README rewritten: Jev up front, FAQ for common questions, current routes, refreshed diagram.

## v1.4.2 (2026-11-20)

**Fixed**
- Artificial Analysis retired `/api/v2/data/llms/models` on 2026-11-04 (HTTP 410). The route check
  now reads the replacement, `/api/v2/language/models/free`, page by page. Its blended price is
  worked out from the input and output prices (3:1), as AA blends it.
- A failed score fetch is no longer silent: `routes` and `status` show
  `scores: <source> failed (<error>); routes not re-checked; last good scores from <date>`
  (or `no good scores yet`) until a fetch works. A crashed route check says so too.
- A row whose holder has no score drops its old proposal and is named in
  `scores: rows not judged, ...`; a catalog failover, or the default coming back, drops a
  proposal judged against the holder that left.
- Without an AA key, a second BenchLM run no longer fails the rescale check.

**Docs**
- README: what Jev does and what it costs, up front; your own agent keeps the routes current.

**Known limit**
- AA's free tier carries no Terminal-Bench or HLE scores, and no coding index for most models,
  so Bulk code, Trivial edits, Must be right and Hard reasoning are skipped and named in a
  `scores: rows not judged` line; only Review is judged today.

## v1.4.1 (2026-11-01)

**Docs**
- The README diagram shows another subscription first and the bench that gates route changes.
- README: install with an AI agent, which model a Codex host picks, how this differs from
  OpenRouter or LiteLLM; FAQ entries are headings, so they can be linked.
- `docs/social-preview.png` for the GitHub social preview.

## v1.4.0 (2026-11-01)

**Changed**
- Routing prefers a model on another of your subscriptions (OpenAI via `codex`, Anthropic via
  `claude`/`opus-implementer`, Google via `agy`), so delegated work spreads across your plans.
  It falls back to the host's plan only when no other is installed, and says so. Must be right
  and Trivial edits keep their plain order. A `LOCAL.md` can turn this off.
- Each route is judged on the score that fits it: coding index (Terminal-Bench v4 while AA
  publishes none) for code, Terminal-Bench v4 for Must be right, HLE for Hard reasoning, the
  intelligence index for Review.
- Cost is cost per task, measured: the tokens each model spent on `bench/` at its input and
  output prices. Only a measured run is applied. An unbenched model is proposed only if it scores
  higher and costs no more per token, and the alert says its cost per task is not measured.
- Without an AA key, BenchLM only proposes models the bench already passed.

## v1.3.1 (2026-11-01)

**Fixed**
- The route check no longer proposes the holder's own model at a higher effort. AA's price per
  token is the same at every effort, so such a change always looked free; it costs 2-3x per task.
- `watch.log` says "no aa coding score" instead of "no aa record" when a model has a record but
  no score on the row's index.

## v1.3.0 (2026-11-01)

**Added**
- Routes that keep themselves current: the 12 h check re-checks the Default route rows against
  a fresh benchmark snapshot (Artificial Analysis with an optional key, else BenchLM) and
  alerts when a model your CLIs list beats a holder. `AUTO_ROUTE=1` applies benched changes;
  `model_watch.py routes` prints only the route lines. README: "Routes that keep themselves
  current".
- Bulk code now routes to GPT-6.1 Terra at medium first, GPT-6.1 Sol at high second.

## v1.2.0 (2026-10-27)

**Added**
- Your own rules: the skill reads `~/.config/delegate-router/LOCAL.md` (or under
  `$XDG_CONFIG_HOME`) first when it exists, and where it disagrees with SKILL.md or
  ROUTING.md, it wins. It sits outside the repo, so `git pull` never touches it. README:
  "Your own rules".

**Fixed**
- `uninstall.sh --purge` deleted the whole config folder. It now removes `config.env` and the
  state folder and keeps `LOCAL.md`. The install test covers both.

## v1.1.0 (2026-10-27)

**Added**
- `bench/`: a routine-task bench for the maintainer. `bench.py` runs one model CLI (`codex`,
  `claude` or `agy`) on ten tasks; a hidden check grades a temp copy of each result, and pass,
  seconds and tokens go to `bench/results.tsv`. `--selfcheck` proves the checks of tasks 6–10
  fail on the untouched files and pass on a reference answer, with no model call. `--task N` runs one task.
- Tasks 6 to 10 are hard on purpose: a bug fix whose causes sit in other files, a `git bisect`
  where some commits can't run, reading a table and a chart from a screenshot, a long
  version-range spec (73 hidden cases), and a signature change through indirect calls.
- An image route: screenshots, scanned pages and charts go to GPT-6.1 Terra (`codex exec -i`),
  with Gemini 3.8 Flash as fallback.

**Changed**
- ROUTING.md: benchmarks pick a new model's first route; the bench decides whether it keeps it.
  This replaces "don't run trial calls to confirm them".
- ROUTING.md lists Claude Haiku 5.5 (`claude-haiku-5-5`) as not routed, replacing Haiku 4.5,
  and names GPT-6.1 Terra, so the watcher counts both as covered.
- The offline check now includes `python3 bench/bench.py --selfcheck`.

**Bench result, 2026-10-27:** GPT-6.1 Sol high and GPT-6.1 Terra medium both passed 10/10.
Code stays with Sol: the bench doesn't yet test the long agentic work where trackers put Sol
ahead.

## v1.0.1 (2026-09-30)

- README requirements line and keywords.

## v1.0.0 (2026-09-30)

- First public release: the delegate skill, ROUTING.md, `model_watch.py`, optional Jev scout,
  `opus-implementer` agent, `install.sh` and `uninstall.sh`.
