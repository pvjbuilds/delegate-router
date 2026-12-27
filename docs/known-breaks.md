# Known breaks

Symptom → cause → fix. Add a row whenever something breaks and needs figuring out.

| Date | Symptom | Cause | Fix / what now handles it |
|---|---|---|---|
| 2026-11-20 | Route check judged nothing for two weeks, no notice | AA retired `/api/v2/data/llms/models` (HTTP 410); `snapshot()` swallowed it | v1.4.2: new endpoint; every failure is a `scores:` notice that `ack` keeps |
| 2026-12-06 | `scores: Artificial Analysis failed (URLError)` for 12 h; AA fine when fetched by hand | The 12 h background check ran while the Mac was asleep (maintenance wake), so DNS was down; the failed run still counted as the 12 h check | `check_routes` resolves the score host after a failure: no DNS → `scores: score host not found (asleep or offline?) …`, and the next check is due in 1 h. Other network errors name their cause (`URLError ConnectionRefusedError`, `URLError SSLCertVerificationError`). Manual check: `python3 skills/delegate/scripts/model_watch.py run` |
| 2026-12-23 | `bench.py claude …` failed every task in 0 s | Claude Code 2.1.355 reads a prompt placed after `--allowedTools` as another tool name and exits | `bench.py` passes one comma-separated tool list, then `--`, then the prompt; an error exit with no token count now stops the bench with the CLI's error; rows already finished are kept |
| 2026-12-23 | `bench.py --selfcheck`: `10-migrate` reference answer FAILS with `bad level` | `ref/` copied over `work/` had the same size and mtime, so Python reused the bytecode of the untouched file | Checks run with bytecode off |
| 2026-12-23 | A retired Gemini model stayed routed for three weeks, no notice | `table()` read only the five rows that have a benchmark | Every row of the Default route table is read |
| 2026-12-23 | Ten false `NEW RELEASE` lines (`gpt-6-for`) on the second check | The page baseline kept one hash per name, so a name used twice on a page looked new | Every mention is kept; without Jev a name must be in a CLI or a newer version of a known family |
| 2026-12-27 | Retired models announced as new (`gpt-5.5`, `gpt-5.1-codex`, `gpt-5-lowers`) | "New" meant any name not in the map or acknowledged; CLIs re-list old models and pages keep naming them | `superseded()`: a newer version of the family is known, or nobody lists it and it is a GPT/Gemini generation behind |
