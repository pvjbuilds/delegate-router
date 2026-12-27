"""Offline checks for model_watch.py: stub CLIs, local pages, temp state, no network, no spend.

    python3 tests/test_model_watch.py
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
tmp = pathlib.Path(tempfile.mkdtemp())
skill = tmp / "skill"
(skill / "scripts").mkdir(parents=True)
shutil.copy(REPO / "skills/delegate/scripts/model_watch.py", skill / "scripts")
SCRIPT = skill / "scripts/model_watch.py"
bindir = tmp / "bin"
cask = tmp / "Caskroom/codex/1.0"
for d in (bindir, cask):
    d.mkdir(parents=True)
calls = tmp / "calls.log"
notes = tmp / "notes.html"
page = tmp / "models.html"
aa = tmp / "aa.json"
benchlm = tmp / "benchlm.json"
bench = tmp / "results.tsv"


def stub(path, body):
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return str(path)


# Codex lists gpt-6.2-sol only after "brew upgrade" ran; its probe reply comes from PROBE_REPLY.
CODEX = stub(cask / "codex", f"""echo codex "$@" >> {calls}
if [ "$1" = debug ]; then
  if grep -q brew {calls}; then echo '{{"models":[{{"slug":"gpt-6.2-sol","visibility":"list"}},{{"slug":"gpt-6-sol","visibility":"list"}}]}}'
  else echo '{{"models":[{{"slug":"gpt-6-sol","visibility":"list"}},{{"slug":"gpt-hidden","visibility":"hide"}}]}}'; fi
else case "$*" in *"-s read-only"*--ignore-user-config*--ignore-rules*features.apps=false*) r="${{PROBE_REPLY:-ok}}";; *) r=unsafe;; esac
  while [ "$1" != -o ]; do shift; done; echo "$r" > "$2"; fi
""")
stub(bindir / "brew", f'echo brew "$@" >> {calls}\nsleep "${{BREW_SLEEP:-0}}"\n')
AGY = stub(bindir / "agy", f"""echo agy "$@" >> {calls}
if [ "$1" = -p ]; then case "$*" in *"--sandbox --mode plan"*) echo ok;; *) echo unsafe;; esac; exit; fi
printf 'gemini-3.8-flash-high\\tGemini 3.8 Flash (High)\\n'
printf 'rm -rf ~;echo\\tEvil\\n'
""")
CLAUDE = stub(bindir / "claude", f"""echo claude "$@" >> {calls}
case "$*" in *"--tools  --strict-mcp-config --setting-sources  --no-session-persistence"*) echo ok;; *) echo unsafe;; esac
""")  # a probe passes only with the isolation flags; an empty value shows as a double space
JEV = stub(bindir / "jev", f"""echo jev >> {calls}
i=0; while read -r l; do echo "{{\\"i\\": $i, \\"new_model\\": ${{JEV_SCORE:-0.9}}}}"; i=$((i+1)); done
""")
BASE = {**os.environ, "PATH": f"{bindir}:/usr/bin:/bin", "DELEGATE_ROUTER_STATE": str(tmp / "state"),
        "DELEGATE_ROUTER_CONFIG": str(tmp / "config.env"), "DELEGATE_ROUTER_NOTES": notes.as_uri(),
        "DELEGATE_ROUTER_CLAUDE_URL": page.as_uri(), "DELEGATE_ROUTER_JEV": JEV,
        "CODEX_BIN": CODEX, "AGY_BIN": AGY, "CLAUDE_BIN": CLAUDE, "BACKGROUND": "0",
        "ARTIFICIAL_ANALYSIS_API_KEY": "", "DELEGATE_ROUTER_AA_URL": aa.as_uri(),
        "DELEGATE_ROUTER_BENCHLM_URL": benchlm.as_uri(), "DELEGATE_ROUTER_BENCH": str(bench)}
ON = {"JEV": "1", "AUTO_UPDATE_CLI": "1"}


def watch(*args, **env):
    r = subprocess.run([sys.executable, str(SCRIPT), *args], env={**BASE, **env}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def fresh(routing="Snapshot: 2099-01-01\n"):
    shutil.rmtree(tmp / "state", ignore_errors=True)
    calls.unlink(missing_ok=True)
    (skill / "ROUTING.md").write_text(routing)
    page.write_text("<code>claude-opus-5-5</code>")
    notes.write_text("<h2>GPT-6.1 Sol</h2><p>gpt-6.1-sol is now the default.</p>")
    watch("run", **ON)  # first run: catalogs are taken as known, pages only seed the baseline
    assert "jev" not in calls.read_text()


def announce(text):
    notes.write_text(text + "<p>gpt-6.1-sol is now the default.</p>")


def test_first_run_is_quiet_and_lists_installed_clis():
    fresh()
    out = watch("status")
    assert "installed CLIs: claude, codex, agy" in out, out
    assert "NEW" not in out and "new in your" not in out, out


def test_release_is_confirmed_updated_and_probed_read_only():
    fresh()
    announce("<p>gpt-6.2-sol is available in Codex for Plus and Pro.</p>")
    watch("run", **ON)
    log = calls.read_text()
    assert log.count("jev") == 1 and "brew upgrade --cask codex" in log, log
    assert "exec -m gpt-6.2-sol -s read-only --skip-git-repo-check --ignore-user-config --ignore-rules --ephemeral" in log, log
    out = watch("status")
    assert "NEW RELEASE gpt-6.2-sol (codex): probe passed (updated)" in out, out
    watch("run", **ON)
    assert calls.read_text().count("jev") == 1  # never asked twice
    watch("ack")
    assert "gpt-6.2-sol" not in watch("status")


def test_probe_needs_exactly_ok():
    fresh()
    announce("<p>gpt-6.2-sol is available in Codex.</p>")
    watch("run", PROBE_REPLY="ok, and I also ran rm", **ON)
    assert "probe failed" in watch("status")


def test_rejected_name_is_asked_again_only_when_its_text_changes():
    fresh()
    announce("<p>gpt-6.2-sol is coming to the API next quarter.</p>")
    watch("run", JEV_SCORE="0.1", **ON)
    watch("run", JEV_SCORE="0.1", **ON)
    log = calls.read_text()
    assert log.count("jev") == 1 and "brew" not in log, log
    assert "gpt-6.2-sol" not in watch("status")
    announce("<p>gpt-6.2-sol is now available in Codex for Plus and Pro.</p>")
    watch("run", **ON)
    assert calls.read_text().count("jev") == 2 and "brew upgrade" in calls.read_text()


def test_jev_outage_retries_next_run():
    fresh()
    announce("<p>gpt-6.2-sol is available in Codex.</p>")
    watch("run", DELEGATE_ROUTER_JEV="/nonexistent", **ON)
    assert "brew" not in calls.read_text()
    watch("run", **ON)
    assert "brew upgrade" in calls.read_text()


def test_defaults_record_the_lead_without_jev_updates_or_probes():
    fresh()
    announce("<p>gpt-6.2-sol is available in Codex.</p>")
    watch("run")
    log = calls.read_text()
    assert "jev" not in log and "brew" not in log and "exec" not in log, log
    assert "gpt-6.2-sol (codex): seen in release notes, not probed" in watch("status")


def test_unknown_install_channel_is_never_updated():
    fresh()
    plain = stub(bindir / "codex", open(CODEX).read().split("\n", 1)[1])
    announce("<p>gpt-6.2-sol is available in Codex.</p>")
    watch("run", CODEX_BIN=plain, **ON)
    assert "brew" not in calls.read_text()
    assert "unknown install channel" in watch("status")


def test_other_providers_update_themselves_and_probe_with_isolation_flags():
    fresh()
    page.write_text("<code>claude-opus-5-5</code>")
    announce("<p>claude-opus-6 and gemini-3.8-flash are available to Pro subscribers.</p>")
    watch("run", **ON)
    log = calls.read_text()
    assert "claude update" in log and "agy update" in log, log
    assert "claude -p --model claude-opus-6 --tools  --strict-mcp-config" in log, log
    assert "agy -p Reply with exactly: ok --model gemini-3.8-flash-high --sandbox --mode plan" in log, log
    out = watch("status")
    assert "claude-opus-6 (claude): probe passed" in out and "gemini-3.8-flash (agy): probe passed" in out, out


def test_unsafe_names_from_a_cli_are_never_printed():
    fresh()
    out = watch("status")
    assert "rm -rf" not in out and "evil" not in out.lower(), out
    assert "gemini-3.8-flash-high" not in out  # known since the first run


def test_new_catalog_model_is_flagged_until_acked():
    fresh()
    page.write_text("<code>claude-opus-5-5</code> <code>claude-opus-6</code>")
    watch("run")
    out = watch("status")
    assert "not in ROUTING.md yet: claude-opus-6" in out and " ack" in out, out
    watch("ack")
    assert "claude-opus-6" not in watch("status")


def test_stale_map_is_reported():
    fresh(routing="Snapshot: 2020-01-01\n")
    assert "days old" in watch("status")


def test_status_stays_offline_and_background_can_be_switched_off():
    fresh()
    state = json.loads((tmp / "state/state.json").read_text())
    state["last_run"] = 0
    (tmp / "state/state.json").write_text(json.dumps(state))
    calls.unlink()
    watch("status")
    time.sleep(1)
    assert not calls.exists()  # BACKGROUND=0: no detached run, no CLI or network calls
    watch("status", BACKGROUND="1")
    for _ in range(50):
        if calls.exists() and "debug models" in calls.read_text():
            break
        time.sleep(0.1)
    assert "debug models" in calls.read_text()  # the detached run happened


def test_scheduled_run_skips_when_a_recent_run_exists():
    fresh()
    calls.unlink()
    watch("run", "--if-due")
    assert not calls.exists()  # the first run was seconds ago
    state = json.loads((tmp / "state/state.json").read_text())
    state["last_run"] = 0
    (tmp / "state/state.json").write_text(json.dumps(state))
    watch("run", "--if-due")
    assert "debug models" in calls.read_text()


def test_run_stops_at_its_budget():
    fresh()
    announce("<p>gpt-6.2-sol and gpt-6.3-luna are available in Codex.</p>")
    t = time.time()
    watch("run", BREW_SLEEP="5", DELEGATE_ROUTER_BUDGET="1", **ON)
    assert time.time() - t < 4, "the update ran past the budget"
    assert "exec -m" not in calls.read_text()  # no probe started after the budget ran out


def test_nothing_goes_online_after_the_deadline():
    calls.unlink(missing_ok=True)
    os.environ.update({k: BASE[k] for k in ("DELEGATE_ROUTER_STATE", "DELEGATE_ROUTER_CONFIG", "DELEGATE_ROUTER_JEV")})
    sys.path.insert(0, str(SCRIPT.parent))
    import model_watch as mw
    import urllib.request
    opened = []
    real, urllib.request.urlopen = urllib.request.urlopen, lambda *a, **k: opened.append(a)
    try:
        mw.DEADLINE[0] = time.time() - 1
        assert mw.claude_catalog() is None and mw.ask_jev([{"text": "x"}]) is None
    finally:
        urllib.request.urlopen, mw.DEADLINE[0] = real, float("inf")
    assert not opened, "a page was fetched after the deadline"
    assert "jev" not in (calls.read_text() if calls.exists() else ""), "Jev was asked after the deadline"


def test_a_slow_page_is_cut_off_at_the_deadline():
    import socket
    import threading
    sys.path.insert(0, str(SCRIPT.parent))
    import model_watch as mw
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def drip():
        c = srv.accept()[0]
        c.sendall(b"HTTP/1.0 200 OK\r\n\r\n")
        try:
            for _ in range(100):  # 5 s of one byte every 50 ms
                c.sendall(b"x")
                time.sleep(0.05)
        except OSError:
            pass
        c.close()
    threading.Thread(target=drip, daemon=True).start()
    mw.DEADLINE[0] = time.time() + 0.3
    t = time.time()
    try:
        mw.fetch("http://127.0.0.1:{}/".format(srv.getsockname()[1]))
    except Exception:
        pass
    finally:
        mw.DEADLINE[0] = float("inf")
    assert time.time() - t < 1.5, "a dripping page outlived the deadline"


def test_a_timed_out_update_leaves_no_children_behind():
    fresh()
    announce("<p>gpt-6.2-sol is available in Codex.</p>")
    watch("run", BREW_SLEEP="7.25", DELEGATE_ROUTER_BUDGET="1", **ON)
    time.sleep(0.3)
    left = subprocess.run(["pgrep", "-f", "sleep 7.25"], capture_output=True, text=True).stdout
    assert not left.strip(), "the updater's child outlived the run"


def test_config_file_is_read_and_env_wins():
    fresh()
    (tmp / "config.env").write_text("# comment\nJEV=1\nAUTO_UPDATE_CLI='1'\n")
    try:
        announce("<p>gpt-6.2-sol is available in Codex.</p>")
        watch("run", JEV_SCORE="0.1")
        assert "jev" in calls.read_text() and "brew" not in calls.read_text()
        announce("<p>gpt-6.3-sol is available in Codex.</p>")
        watch("run", JEV="0")
        assert calls.read_text().count("jev") == 1
    finally:
        (tmp / "config.env").unlink()


# --- routes: ROUTING.md rows re-checked against a benchmark snapshot ---
TABLE = """Snapshot: 2099-01-01
| Task | Candidates | CLI and model ID | Effort |
|---|---|---|---|
| **Bulk code** from a spec | 1. Sol<br>2. Opus | `codex` · `gpt-6-sol`<br>`opus-implementer` · `claude-opus-5-5` | high<br>medium |
| **Images**: files | 1. Flash | `agy` · `gemini-3.8-flash-high` | (in the ID) |
"""
KEY = {"ARTIFICIAL_ANALYSIS_API_KEY": "SECRET"}


def scores(rows, x=1.0):
    """rows: slug -> (coding, price). Intelligence index is fixed so only coding decides."""
    aa.write_text(json.dumps({"data": [{"slug": s, "evaluations": {"artificial_analysis_coding_index": c * x,
                  "artificial_analysis_intelligence_index": 50 * x}, "pricing": {"price_1m_blended_3_to_1": p,
                  "price_1m_input_tokens": p, "price_1m_output_tokens": p}}
                  for s, (c, p) in rows.items()]}))


def benched(*models):
    bench.write_text("date\tcli\tmodel\teffort\ttask\tresult\tseconds\tinput_tokens\toutput_tokens\n" + "".join(
        "2026-11-01\tcodex\t{}\t{}\t{}\tPASS\t1\t100\t1\n".format(m, e, t) for m, e in models for t in ("1", "2")))


def routes(rows, page_models="", bench_rows=(("gpt-6-sol", "high"),), **env):
    bench.unlink(missing_ok=True)
    if bench_rows:
        benched(*bench_rows)
    scores(rows)
    page_text = "<code>claude-opus-5-5</code>" + page_models
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    page.write_text(page_text)
    notes.write_text("")
    watch("run", **{**KEY, **env})
    return watch("routes", **env)


def test_rescale_alone_changes_no_route():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (69, 20)}
    out = routes(rows, "<code>claude-opus-6</code>")
    assert "ROUTE" not in out, out
    scores(rows, 0.8)
    watch("run", **KEY)
    out = watch("status")
    assert "ROUTE" not in out and out.count("scores rescaled (median x0.8") == 1, out
    assert "0 change(s)" in out, out


def test_dominating_benched_model_is_applied():
    out = routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, "<code>claude-opus-6</code>",
                 (("gpt-6-sol", "high"), ("claude-opus-6", "medium")), AUTO_ROUTE="1")
    assert "ROUTE Bulk code: gpt-6-sol high -> claude-opus-6 medium (applied). coding index 75" in out, out
    assert "/task vs $" in out and "/1M" not in out, out


def test_unbenched_or_auto_off_is_only_proposed():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    out = routes(rows, "<code>claude-opus-6</code>", AUTO_ROUTE="1")
    assert "-> claude-opus-6 medium (proposed)" in out and "Bench it: python3 bench/bench.py claude claude-opus-6 medium" in out, out
    out = routes(rows, "<code>claude-opus-6</code>", (("gpt-6-sol", "high"), ("claude-opus-6", "medium")))
    assert "-> claude-opus-6 medium (proposed)" in out and "Bench it" not in out, out


def test_the_holders_own_model_at_another_effort_is_never_a_challenger():
    # price per token is the same at every effort, so an effort change can't be judged on it
    out = routes({"gpt-6-sol-high": (70, 10), "gpt-6-sol-medium": (72, 10)}, bench_rows=(("gpt-6-sol", "high"), ("gpt-6-sol", "medium")), AUTO_ROUTE="1")
    assert "ROUTE" not in out, out


def test_tie_margin_is_one_percent_on_a_measured_cheaper_run():
    both = (("gpt-6-sol", "high"), ("claude-opus-6", "medium"))
    assert "(proposed)" in routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (69.4, 9)}, "<code>claude-opus-6</code>", both)
    assert "ROUTE" not in routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (68.9, 9)}, "<code>claude-opus-6</code>", both)
    assert "ROUTE" not in routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (69.4, 9)}, "<code>claude-opus-6</code>")


def test_an_unbenched_challenger_must_be_no_dearer_per_token_and_claims_no_cost_per_task():
    out = routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 5)}, "<code>claude-opus-6</code>", AUTO_ROUTE="1")
    assert "(proposed). coding index 75 vs 70, $5/1M vs $10/1M per token, cost per task not measured" in out, out
    assert "ROUTE" not in routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (95, 11)}, "<code>claude-opus-6</code>")


def test_cost_per_task_comes_from_bench_tokens():
    # cheaper per token, but three times the tokens on our bench: costlier per task, so no change
    tsv([("gpt-6-sol", "high", t, 100) for t in "12"] + [("claude-opus-6", "medium", t, 300) for t in "12"])
    out = again({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 5)}, AUTO_ROUTE="1")
    assert "ROUTE" not in out, out
    tsv([("gpt-6-sol", "high", t, 100) for t in "12"] + [("claude-opus-6", "medium", t, 150) for t in "12"])
    out = again({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 5)}, AUTO_ROUTE="1")
    assert "-> claude-opus-6 medium (applied). coding index 75 vs 70, $0.00075/task vs $0.001/task" in out, out


def test_each_row_is_judged_on_its_own_benchmark():
    (skill / "ROUTING.md").write_text(TABLE + "| **Hard reasoning**: maths | 1. Sol | `codex` · `gpt-6-sol` | high |\n")
    ev = lambda t, h, i: {"terminalbench_v4_0": t, "hle": h, "artificial_analysis_intelligence_index": i}  # noqa: E731
    aa.write_text(json.dumps({"data": [
        {"slug": "gpt-6-sol-high", "evaluations": ev(0.3, 0.5, 50), "pricing": {"price_1m_blended_3_to_1": 10}},
        {"slug": "claude-opus-6-medium", "evaluations": ev(0.4, 0.6, 40), "pricing": {"price_1m_blended_3_to_1": 10}}]}))
    shutil.rmtree(tmp / "state", ignore_errors=True)
    page.write_text("<code>claude-opus-5-5</code><code>claude-opus-6</code>")
    notes.write_text("")
    watch("run", **KEY)
    out = watch("routes")
    assert "ROUTE Bulk code: gpt-6-sol high -> claude-opus-6 medium (proposed). Terminal-Bench v4 0.4 vs 0.3" in out, out
    assert "ROUTE Hard reasoning: gpt-6-sol high -> claude-opus-6 medium (proposed). HLE 0.6 vs 0.5" in out, out


def test_xhigh_max_and_uncatalogued_models_are_never_picked():
    out = routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-xhigh": (90, 1), "claude-opus-6-max": (95, 1),
                  "gpt-9-nova-high": (99, 1)}, "<code>claude-opus-6</code>")
    assert "ROUTE" not in out, out


def test_holder_gone_from_catalogs_moves_the_next_candidate_up():
    out = routes({"gpt-6-sol-high": (70, 10)}, CODEX_BIN=stub(bindir / "codex2", 'echo \'{"models":[{"slug":"gpt-9","visibility":"list"}]}\'\n'))
    assert "ROUTE Bulk code: gpt-6-sol high -> claude-opus-5-5 medium (applied)" in out, out


def test_without_a_key_benchlm_only_proposes():
    benchlm.write_text(json.dumps({"items": [{"slug": "gpt-6-sol", "scores": {"displayCategoryScores": {"coding": 70}}},
                                             {"slug": "claude-opus-6", "scores": {"displayCategoryScores": {"coding": 80}}}]}))
    out = routes({}, "<code>claude-opus-6</code>", (("gpt-6-sol", "high"), ("claude-opus-6", "high")),
                 ARTIFICIAL_ANALYSIS_API_KEY="", AUTO_ROUTE="1")
    assert "-> claude-opus-6 high (proposed). coding 80" in out and "no price data" in out, out
    out = routes({}, "<code>claude-opus-6</code>", ARTIFICIAL_ANALYSIS_API_KEY="")
    assert "ROUTE" not in out, out  # no prices and no bench run: nothing to stand on


def test_failed_snapshot_keeps_the_last_one_and_never_shows_the_key():
    routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, "<code>claude-opus-6</code>")
    before = json.loads((tmp / "state/state.json").read_text())["snapshot"]
    aa.write_text("not json")
    out = watch("run", **KEY) + watch("status", **KEY)
    out += watch("run", DELEGATE_ROUTER_AA_URL=(tmp / "missing.json").as_uri(), **KEY)
    assert json.loads((tmp / "state/state.json").read_text())["snapshot"] == before
    assert out.count("ROUTE") == 1 and "SECRET" not in out, out
    log = tmp / "state/watch.log"
    assert "SECRET" not in (log.read_text() if log.exists() else "")


def test_routes_prints_only_route_lines_offline():
    out = routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, "<code>claude-opus-6</code>")
    calls.unlink(missing_ok=True)
    assert all(line.startswith(("delegate-router: ROUTE", "delegate-router: UPGRADE")) for line in out.splitlines()) and out, out
    assert "installed CLIs" not in watch("routes") and not calls.exists()
    watch("ack")
    assert "ROUTE" not in watch("routes")


def test_routing_md_is_never_written():
    routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, "<code>claude-opus-6</code>",
           (("gpt-6-sol", "high"), ("claude-opus-6", "medium")), AUTO_ROUTE="1")
    assert (skill / "ROUTING.md").read_text() == TABLE


def tsv(rows):
    """rows: (model, effort, task, tokens) -> results.tsv, every task PASS."""
    bench.write_text("date\tcli\tmodel\teffort\ttask\tresult\tseconds\tinput_tokens\toutput_tokens\n" + "".join(
        "d\tc\t{}\t{}\t{}\tPASS\t1\t{}\t{}\n".format(m, e, t, k, "" if k == "" else 0) for m, e, t, k in rows))


def mw_module():
    sys.path.insert(0, str(SCRIPT.parent))
    import model_watch as mw
    mw.BENCH = bench
    return mw


def again(rows, **env):
    scores(rows)
    watch("run", **{**KEY, **env})
    return watch("routes", **env)


def test_aa_key_is_never_sent_over_http_or_through_a_redirect():
    import http.server
    import threading
    seen = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("x-api-key")))
            if self.path == "/hop":
                self.send_response(302)
                self.send_header("Location", "/target")
                self.end_headers()
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"data": []}')

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:{}".format(srv.server_port)
    mw = mw_module()
    try:
        mw.fetch(base + "/hop", {"x-api-key": "k"}, redirects=False)
    except Exception:
        pass
    assert [p for p, _ in seen] == ["/hop"], seen  # the redirect was not followed
    seen.clear()
    routes({"gpt-6-sol-high": (70, 10)}, DELEGATE_ROUTER_AA_URL=base + "/hop")
    assert all(k is None for _, k in seen), seen
    srv.shutdown()


def test_applied_override_is_the_holder_and_its_bench_gate():
    tsv([("gpt-6-sol", "high", t, 101) for t in "12"] + [("claude-opus-6", "medium", t, 50) for t in "12"]
        + [("claude-opus-7", "medium", t, 80) for t in "12"])
    scores({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)})
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    page.write_text("<code>claude-opus-5-5</code><code>claude-opus-6</code><code>claude-opus-7</code>")
    notes.write_text("")
    watch("run", AUTO_ROUTE="1", **KEY)
    out = again({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10), "claude-opus-7-medium": (80, 10)},
                AUTO_ROUTE="1")
    assert "-> claude-opus-6 medium (applied)" in out, out
    assert not [x for x in out.splitlines() if "ROUTE" in x.split(":")[1] and "claude-opus-7" in x], out  # scores higher but costs more per task on our bench
    out = again({"gpt-6-sol-high": (76, 10), "claude-opus-6-medium": (75, 25)}, AUTO_ROUTE="1")
    assert "override claude-opus-6 medium dropped; back to ROUTING.md (gpt-6-sol high)." in out, out
    assert "(applied)" not in out, out


def test_table_skips_unsafe_candidates():
    (skill / "ROUTING.md").write_text(TABLE.replace("`codex` · `gpt-6-sol`", "`bash` · `gpt-6-sol`")
                                      .replace("high<br>medium", "xhigh<br>medium"))
    assert mw_module().table()["Bulk code"] == [("claude-opus-5-5", "medium", "opus-implementer")]
    (skill / "ROUTING.md").write_text(TABLE.replace("`gpt-6-sol`", "`rm -rf ~`"))
    assert mw_module().table()["Bulk code"][0][0] == "claude-opus-5-5"


def test_notices_are_capped_at_ten():
    routes({"gpt-6-sol-high": (70, 10)})
    st = json.loads((tmp / "state/state.json").read_text())
    st["notices"] = ["n{}".format(i) for i in range(12)]
    st["routes"] = {"Bulk code": {"model": "claude-opus-6", "effort": "medium", "cli": "claude", "index": "x",
                                  "source": "aa", "was": "gpt-6-sol high", "at": "d"}}
    (tmp / "state/state.json").write_text(json.dumps(st))
    watch("run", **KEY)
    assert len(json.loads((tmp / "state/state.json").read_text())["notices"]) == 10


def test_bench_gate_uses_the_holders_tasks_and_known_tokens():
    mw = mw_module()
    price = {"in": 10, "out": 10}
    tsv([("h", "high", "1", 100), ("c", "high", "1", 50), ("c", "high", "9", 999)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.0005, 0.001)
    tsv([("h", "high", "1", 100), ("c", "high", "1", "")])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (None, 0.001)
    tsv([("h", "high", "1", 100), ("h", "high", "2", 100), ("c", "high", "1", 50)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) is None
    tsv([("h", "high", "1", 100)])
    bench.write_text(bench.read_text() + "d\tc\tc\thigh\t1\tFAIL\t1\t50\t0\n")
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) is False


def tsv_cached(rows):
    """rows: (model, effort, task, result, input incl. cached, cached) -> results.tsv with the cached column."""
    bench.write_text("date\tcli\tmodel\teffort\ttask\tresult\tseconds\tinput_tokens\toutput_tokens\tcached_tokens\n" + "".join(
        "d\tc\t{}\t{}\t{}\t{}\t1\t{}\t0\t{}\n".format(*r) for r in rows))


def test_cached_input_is_priced_at_the_cache_hit_rate():
    mw = mw_module()
    price = {"in": 10, "out": 10, "cached": 1}
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 150, 120)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.00042, 0.001)


def test_without_a_cached_count_or_price_both_sides_pay_full_rate():
    mw = mw_module()
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 150, 120)])
    full = {"in": 10, "out": 10}
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), full, {**full, "cached": 1}) == (0.0015, 0.001)
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), {**full, "cached": 1}, full) == (0.0015, 0.001)
    tsv_cached([("h", "high", "1", "PASS", 100, ""), ("c", "high", "1", "PASS", 150, 120)])
    price = {"in": 10, "out": 10, "cached": 1}
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.0015, 0.001)


def test_bench_cost_is_a_mean_per_task():
    mw = mw_module()
    price = {"in": 10, "out": 10}
    tsv([("h", "high", t, 100) for t in "12"] + [("c", "high", t, 50) for t in "12"])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.0005, 0.001)


def test_a_challenger_must_pass_every_task_the_holder_passed():
    mw = mw_module()
    price = {"in": 10, "out": 10}
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("h", "high", "2", "FAIL", 100, 0),
                ("c", "high", "1", "FAIL", 50, 0), ("c", "high", "2", "PASS", 50, 0)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) is False


def bench_module():
    sys.path.insert(0, str(REPO / "bench"))
    import bench as b
    return b


def test_a_known_failure_blocks_even_when_the_bench_is_partial():
    mw = mw_module()
    price = {"in": 10, "out": 10}
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("h", "high", "2", "PASS", 100, 0), ("c", "high", "1", "FAIL", 50, 0)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) is False


def test_an_unreadable_cached_count_is_unknown_and_never_hides_the_row():
    mw = mw_module()
    price = {"in": 10, "out": 10, "cached": 1}
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 50, 0), ("c", "high", "1", "FAIL", 50, "NA")])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) is False
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 50, "NA")])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.0005, 0.001)


def test_a_cached_count_above_the_input_is_unknown():
    mw = mw_module()
    price = {"in": 10, "out": 10, "cached": 1}
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 100, 200)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.001, 0.001)
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 100, 100)])  # all cached is valid
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.0001, 0.001)
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 100, -5)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) == (0.001, 0.001)


def test_bench_leaves_cached_blank_when_the_cli_reports_none():
    b = bench_module()
    assert b.tokens('{"usage":{"input_tokens":100,"output_tokens":1}}') == (100, 1, "")
    assert b.tokens('{"usage":{"input_tokens":100,"output_tokens":1,"cached_input_tokens":null}}') == (100, 1, "")
    assert b.tokens('{"usage":{"input_tokens":100,"output_tokens":1,"cached_input_tokens":0}}') == (100, 1, 0)


def test_bench_upgrades_a_pre_cached_log_before_appending():
    b = bench_module()
    log = tmp / "legacy.tsv"
    log.write_text("date\tcli\tmodel\teffort\ttask\tresult\tseconds\tinput_tokens\toutput_tokens\nd\tc\tm\thigh\t1\tPASS\t1\t5\t6\n")
    b.write_log(log, [["d", "c", "m", "high", "2", "PASS", 1, 7, 8, 3]])
    lines = [l.split("\t") for l in log.read_text().splitlines()]
    assert lines[0][-1] == "cached_tokens" and lines[1] == ["d", "c", "m", "high", "1", "PASS", "1", "5", "6", ""] and lines[2][-1] == "3", lines


def test_a_failed_rerun_with_unreadable_tokens_still_counts_as_failed():
    mw = mw_module()
    price = {"in": 10, "out": 10, "cached": 1}
    tsv_cached([("h", "high", "1", "PASS", 100, 0), ("c", "high", "1", "PASS", 50, 0), ("c", "high", "1", "FAIL", "NA", 2)])
    assert mw.bench_cost(mw.bench_rows(), ("c", "high"), ("h", "high"), price, price) is False


def test_bench_tokens_unreadable_totals_are_blank_not_zero():
    b = bench_module()
    assert b.tokens('{"usage":{"input_tokens":null,"output_tokens":5}}') == ("", "", "")
    assert b.tokens('{"usage":{"input_tokens":9,"output_tokens":"x"}}') == ("", "", "")
    assert b.tokens('{"usage":{"input_tokens":9,"output_tokens":1,"cached_input_tokens":"NA"}}') == (9, 1, "")


def test_bench_log_survives_an_empty_file_and_a_missing_final_newline():
    b = bench_module()
    row = [["d", "c", "m", "high", "2", "PASS", 1, 7, 8, 3]]
    log = tmp / "empty.tsv"
    log.write_text("")
    b.write_log(log, row)
    assert log.read_text().splitlines()[0] == b.HEADER and len(log.read_text().splitlines()) == 2
    log.write_text(b.HEADER + "\nd\tc\tm\thigh\t1\tPASS\t1\t5\t6\t4")
    b.write_log(log, row)
    assert [len(l.split("\t")) for l in log.read_text().splitlines()] == [10, 10, 10], log.read_text()


def test_aa_cache_hit_price_is_kept():
    aa.write_text(json.dumps({"data": [{"slug": "gpt-6-sol-high", "evaluations": {"artificial_analysis_coding_index": 70},
                                        "pricing": {"price_1m_input_tokens": 2, "price_1m_output_tokens": 10,
                                                    "price_1m_cache_hit_tokens": 0.1}}]}))
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    watch("run", **KEY)
    assert json.loads((tmp / "state/state.json").read_text())["snapshot"]["scores"]["gpt-6-sol-high"]["cached"] == 0.1


def test_bench_records_cached_input_apart():
    sys.path.insert(0, str(REPO / "bench"))
    import bench as b
    codex = '{"type":"turn.completed","usage":{"input_tokens":900,"cached_input_tokens":800,"output_tokens":20,"reasoning_output_tokens":5}}'
    assert b.tokens(codex) == (900, 20, 800)  # output_tokens already holds the 5 reasoning tokens
    claude = '{"usage":{"input_tokens":10,"cache_read_input_tokens":700,"cache_creation_input_tokens":90,"output_tokens":3}}'
    assert b.tokens(claude) == (800, 3, 700)
    assert b.tokens("no usage here") == ("", "", "")


def test_non_numeric_scores_become_none():
    aa.write_text(json.dumps({"data": [{"slug": "gpt-6-sol-high", "artificial_analysis_coding_index": "75",
                                        "pricing": {"price_1m_blended_3_to_1": True}}]}))
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    watch("run", **KEY)
    s = json.loads((tmp / "state/state.json").read_text())["snapshot"]["scores"]["gpt-6-sol-high"]
    assert s["coding"] is None and s["price"] is None, s


def test_odd_state_never_crashes_status():
    fresh()
    st = json.loads((tmp / "state/state.json").read_text())
    st.update(routes=None, proposals={"Bulk code": None, "Review": {"model": "x"}}, notices=None)
    (tmp / "state/state.json").write_text(json.dumps(st))
    watch("status")
    st.update(routes={"Bulk code": 3}, notices=[None])
    (tmp / "state/state.json").write_text(json.dumps(st))
    watch("routes")


def test_bare_record_is_ignored_when_effort_records_exist():
    mw = mw_module()
    assert mw.record({"m-high": {}, "m": {}}, "m", "low")[0] is None
    assert mw.record({"m": {}}, "m", "low")[0] == "m"


def test_failed_fetch_still_fails_over_on_the_last_snapshot():
    routes({"gpt-6-sol-high": (70, 10)})
    aa.write_text("not json")
    empty = stub(bindir / "codex2", 'echo \'{"models":[{"slug":"gpt-9","visibility":"list"}]}\'\n')
    watch("run", CODEX_BIN=empty, **KEY)
    assert "-> claude-opus-5-5 medium (applied)" in watch("routes")


def test_web_catalog_without_its_cli_does_not_count():
    out = routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, "<code>claude-opus-6</code>",
                 CLAUDE_BIN=str(tmp / "no-claude"))
    assert "ROUTE" not in out, out


def test_same_winner_refreshes_its_entry():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    assert "Bench it" in routes(rows, "<code>claude-opus-6</code>")
    watch("ack")
    assert "ROUTE" not in again({**rows, "claude-opus-6-medium": (76, 10)})  # same proposal: stays acked
    benched(("gpt-6-sol", "high"), ("claude-opus-6", "medium"))
    st = json.loads((tmp / "state/state.json").read_text())
    st["proposals"]["Bulk code"]["acked"] = False
    (tmp / "state/state.json").write_text(json.dumps(st))
    out = again(rows)
    assert "(proposed)" in out and "Bench it" not in out and "coding index 75 " in out, out


def test_a_stale_snapshot_never_applies_a_benchmark_change():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    assert "(proposed)" in routes(rows, "<code>claude-opus-6</code>", AUTO_ROUTE="1")
    benched(("gpt-6-sol", "high"), ("claude-opus-6", "medium"))
    aa.write_text("not json")
    watch("run", AUTO_ROUTE="1", **KEY)
    assert "(applied)" not in watch("routes"), "a failed fetch judged on old scores"


def test_failover_needs_no_snapshot_at_all():
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    page.write_text("<code>claude-opus-5-5</code>")
    notes.write_text("")
    aa.write_text("not json")
    empty = stub(bindir / "codex2", 'echo \'{"models":[{"slug":"gpt-9","visibility":"list"}]}\'\n')
    watch("run", CODEX_BIN=empty, **KEY)
    assert "-> claude-opus-5-5 medium (applied)" in watch("routes")


def test_a_reapplied_route_clears_its_old_drop_notice():
    page_models = "<code>claude-opus-6</code>"
    win, lose = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, {"gpt-6-sol-high": (76, 10), "claude-opus-6-medium": (75, 20)}
    routes(win, page_models, bench_rows=(("gpt-6-sol", "high"), ("claude-opus-6", "medium")), AUTO_ROUTE="1")
    assert "dropped" in again(lose, AUTO_ROUTE="1")
    out = again(win, AUTO_ROUTE="1")
    assert "-> claude-opus-6 medium (applied)" in out and "dropped" not in out, out


def test_an_acked_proposal_returns_once_it_is_benched():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    assert "Bench it" in routes(rows, "<code>claude-opus-6</code>")
    watch("ack")
    benched(("gpt-6-sol", "high"), ("claude-opus-6", "medium"))
    out = again(rows)
    assert "(proposed)" in out and "Bench it" not in out, out


def test_a_failed_snapshot_is_reported_once_and_cleared_when_it_works():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    routes(rows, "<code>claude-opus-6</code>")
    st = json.loads((tmp / "state/state.json").read_text())
    st["snapshot"]["at"] = "2026-11-01"
    (tmp / "state/state.json").write_text(json.dumps(st))
    aa.write_text("not json")  # AA retired its old endpoint with a 410 on 2026-11-04; nothing said so for two weeks
    watch("run", **KEY)
    watch("run", **KEY)
    out = watch("routes")
    assert out.count("scores: Artificial Analysis failed (JSONDecodeError); routes not re-checked; last good scores from 2026-11-01") == 1, out
    out = again(rows)
    assert "scores:" not in out and "(proposed)" in out, out


def test_no_network_says_so_and_retries_within_the_hour():
    routes({"gpt-6-sol-high": (70, 10)})  # 6 Dec 2026: a check during sleep failed with a bare URLError for 12 h
    st = json.loads((tmp / "state/state.json").read_text())
    st["snapshot"]["at"], st["last_run"] = "2026-12-05", 0
    (tmp / "state/state.json").write_text(json.dumps(st))
    watch("run", DELEGATE_ROUTER_AA_URL="https://no-such-host.invalid/m", **KEY)
    out = watch("routes")
    assert ("scores: score host not found (asleep or offline?); routes not re-checked; next check due in 1 h; "
            "last good scores from 2026-12-05") in out, out
    due_in = json.loads((tmp / "state/state.json").read_text())["last_run"] + 12 * 3600 - time.time()
    assert 3500 < due_in <= 3600, due_in


def test_a_network_error_with_a_live_dns_names_its_cause_and_waits_the_full_interval():
    routes({"gpt-6-sol-high": (70, 10)})
    watch("run", DELEGATE_ROUTER_AA_URL="https://127.0.0.1:9/m", **KEY)
    assert "scores: Artificial Analysis failed (URLError ConnectionRefusedError)" in watch("routes")
    assert json.loads((tmp / "state/state.json").read_text())["last_run"] > time.time() - 60


def test_an_empty_or_plain_http_score_source_is_reported_and_keeps_the_last_snapshot():
    routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, "<code>claude-opus-6</code>")
    before = json.loads((tmp / "state/state.json").read_text())["snapshot"]
    aa.write_text('{"data": []}')
    watch("run", **KEY)
    assert "scores: Artificial Analysis failed (ValueError)" in watch("routes")
    watch("run", DELEGATE_ROUTER_AA_URL="http://127.0.0.1:9/m", **KEY)
    assert "scores: Artificial Analysis failed (ValueError)" in watch("routes")
    assert json.loads((tmp / "state/state.json").read_text())["snapshot"] == before


def test_a_score_outage_survives_ack():
    routes({"gpt-6-sol-high": (70, 10)})
    aa.write_text("not json")
    watch("run", **KEY)
    watch("ack")
    assert "scores: Artificial Analysis failed" in watch("routes")
    assert "after reviewing" not in watch("status")  # a health line is not news to acknowledge


def test_two_benchlm_runs_in_a_row_do_not_crash_the_rescale_check():
    benchlm.write_text(json.dumps({"items": [{"slug": "gpt-6-sol", "scores": {"displayCategoryScores": {"coding": 70}}}]}))
    routes({}, ARTIFICIAL_ANALYSIS_API_KEY="")
    out = watch("run", ARTIFICIAL_ANALYSIS_API_KEY="") + watch("routes", ARTIFICIAL_ANALYSIS_API_KEY="")
    assert "check failed" not in out, out


def test_a_row_with_no_holder_score_drops_its_old_proposal_and_says_so():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    assert "(proposed)" in routes(rows, "<code>claude-opus-6</code>")
    aa.write_text(json.dumps({"data": [{"slug": "gpt-6-sol-high", "evaluations": {"artificial_analysis_intelligence_index": 50}},
                                       {"slug": "claude-opus-6-medium", "evaluations": {"artificial_analysis_coding_index": 75}}]}))
    watch("run", **KEY)
    out = watch("routes")
    assert "(proposed)" not in out and "scores: rows not judged, no score for the holder: Bulk code (coding or terminal)" in out, out


def test_an_unfinished_or_malformed_aa_catalogue_is_a_failure():
    mw = mw_module()
    os.environ["ARTIFICIAL_ANALYSIS_API_KEY"] = "k"
    mw.AA_URL = "https://aa.test/m"
    try:
        mw.fetch = lambda url, *a, **k: json.dumps({"pagination": {"has_more": True}, "data": [{"slug": url[-6:].replace("?", "-").replace("=", "")}]})
        assert mw.snapshot() == (None, "Artificial Analysis failed (ValueError)")  # still more pages at the cap
        first = {"pagination": {"has_more": True}, "data": [{"slug": "a-high"}]}
        mw.fetch = lambda url, *a, **k: json.dumps(first if url == mw.AA_URL else {"error": "x"})
        assert mw.snapshot() == (None, "Artificial Analysis failed (ValueError)")  # page 2 is an error object
        mw.fetch = lambda url, *a, **k: json.dumps(first if url == mw.AA_URL else {"error": "upstream timeout", "data": [], "pagination": {"has_more": False}})
        assert mw.snapshot() == (None, "Artificial Analysis failed (ValueError)")  # an error that still carries data
        mw.fetch = lambda url, *a, **k: json.dumps({"pagination": {"has_more": 1}, "data": [{"slug": "a-high"}]})
        assert mw.snapshot() == (None, "Artificial Analysis failed (ValueError)")  # page 1 that can't say if more follow
        for bad in ([], {"data": [], "pagination": {}}):  # a continuation page that cannot say whether more follow
            mw.fetch = lambda url, *a, **k: json.dumps(first if url == mw.AA_URL else bad)
            assert mw.snapshot() == (None, "Artificial Analysis failed (ValueError)"), bad
    finally:
        del os.environ["ARTIFICIAL_ANALYSIS_API_KEY"]


def test_a_catalog_failover_drops_the_old_proposal():
    assert "(proposed)" in routes({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}, "<code>claude-opus-6</code>")
    watch("run", CODEX_BIN=stub(bindir / "codex3", 'echo \'{"models":[{"slug":"gpt-9","visibility":"list"}]}\'\n'), **KEY)
    out = watch("routes")
    assert "(applied)" in out and "(proposed)" not in out, out


def test_the_default_coming_back_drops_a_proposal_made_against_the_fallback():
    routes({"gpt-6-sol-high": (70, 10)}, CODEX_BIN=stub(bindir / "codex2", 'echo \'{"models":[{"slug":"gpt-9","visibility":"list"}]}\'\n'))
    st = json.loads((tmp / "state/state.json").read_text())
    st["proposals"]["Bulk code"] = {"model": "claude-opus-6", "effort": "medium", "cli": "claude", "index": "x",
                                    "source": "aa", "was": "claude-opus-5-5 medium", "at": "2026-11-01"}
    (tmp / "state/state.json").write_text(json.dumps(st))
    aa.write_text("not json")
    watch("run", **KEY)
    out = watch("routes")
    assert "override gpt-6-sol" not in out and "dropped" in out and "(proposed)" not in out, out


def test_a_failover_that_also_drops_a_proposal_counts_one_change():
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    assert "(proposed)" in routes(rows, "<code>claude-opus-6</code>")
    scores(rows, 0.8)
    watch("run", CODEX_BIN=stub(bindir / "codex3", 'echo \'{"models":[{"slug":"gpt-9","visibility":"list"}]}\'\n'), **KEY)
    assert "1 change(s)" in watch("status"), watch("status")


def test_the_change_count_is_rows_that_moved():
    routes({"gpt-6-sol-high": (70, 10)})
    scores({"gpt-6-sol-high": (70, 10)}, 0.8)
    watch("run", CODEX_BIN=stub(bindir / "codex4", 'echo \'{"models":[{"slug":"gpt-9","visibility":"list"}]}\'\n'), **KEY)
    assert "1 change(s)" in watch("status"), watch("status")  # a failover alone
    routes({"gpt-6-sol-high": (70, 10)})
    aa.write_text(json.dumps({"data": [{"slug": "gpt-6-sol-high", "evaluations": {"artificial_analysis_intelligence_index": 40}}]}))
    watch("run", **KEY)
    assert "0 change(s)" in watch("status"), watch("status")  # a row left unjudged moved nothing
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    assert "(proposed)" in routes(rows, "<code>claude-opus-6</code>")
    scores({"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (60, 10)}, 0.8)
    watch("run", **KEY)
    assert "1 change(s)" in watch("status"), watch("status")  # a proposal that lost on fresh scores


def test_a_crashed_route_check_is_shown_not_just_logged():
    routes({"gpt-6-sol-high": (70, 10)})
    st = json.loads((tmp / "state/state.json").read_text())
    st["snapshot"]["scores"]["gpt-6-sol-high"] = "corrupt"
    (tmp / "state/state.json").write_text(json.dumps(st))
    watch("run", **KEY)
    assert "scores: route check failed (AttributeError); see watch.log" in watch("routes")


def test_aa_v2_free_endpoint_is_read_page_by_page_with_a_blended_price():
    mw = mw_module()
    pages = {"https://aa.test/m": {"pagination": {"has_more": True}, "data": [
                 {"slug": "a-high", "evaluations": {"artificial_analysis_coding_index": 40},
                  "pricing": {"price_1m_input_tokens": 2, "price_1m_output_tokens": 10}}]},
             "https://aa.test/m?page=2": {"pagination": {"has_more": False}, "data": [
                 {"slug": "b-high", "evaluations": {"artificial_analysis_intelligence_index": 55},
                  "pricing": {"price_1m_input_tokens": 1, "price_1m_output_tokens": 5}}]}}
    asked = []
    mw.fetch = lambda url, *a, **k: asked.append(url) or json.dumps(pages[url])
    mw.AA_URL, os.environ["ARTIFICIAL_ANALYSIS_API_KEY"] = "https://aa.test/m", "k"
    try:
        snap = mw.snapshot()[0]
    finally:
        del os.environ["ARTIFICIAL_ANALYSIS_API_KEY"]
    assert asked == ["https://aa.test/m", "https://aa.test/m?page=2"], asked
    assert snap["scores"]["a-high"]["coding"] == 40 and snap["scores"]["a-high"]["price"] == 4.0, snap  # (3*2+10)/4
    assert snap["scores"]["b-high"]["reasoning"] == 55 and snap["scores"]["b-high"]["price"] == 2.0, snap


def test_bench_reads_a_gemini_models_effort_from_its_id():
    assert bench_module().effort_of("gemini-helium-high", "medium") == "high"
    assert bench_module().effort_of("claude-opus-5-6", "medium") == "medium"


def test_a_cli_that_dies_stops_the_bench_but_keeps_the_finished_rows():
    root = tmp / "b"
    for t in ("1-a", "2-b"):
        (root / "tasks" / t / "work").mkdir(parents=True)
        (root / "tasks" / t / "check").mkdir()
        (root / "tasks" / t / "prompt.md").write_text(t)
        (root / "tasks" / t / "check/check.py").write_text("")
    shutil.copy(REPO / "bench/bench.py", root)
    cli = stub(bindir / "agy3", 'case "$*" in *2-b*) echo "not signed in" >&2; exit 1;; esac\n')
    r = subprocess.run([sys.executable, str(root / "bench.py"), "agy", "gemini-4-flash-high"], env={**BASE, "AGY_BIN": cli},
                       capture_output=True, text=True)
    assert r.returncode == 1 and "agy failed on 2-b: not signed in" in r.stderr, r.stderr
    rows = (root / "results.tsv").read_text().splitlines()[1:]
    assert len(rows) == 1 and "\thigh\t1-a\tPASS\t" in rows[0], rows


def test_bench_counts_codex_reasoning_once():
    # Codex's output_tokens already include reasoning: total_tokens = input + output in 38/38 session logs (27 Nov 2026)
    b = bench_module()
    codex = '{"type":"turn.completed","usage":{"input_tokens":285914,"cached_input_tokens":249216,"output_tokens":4121,"reasoning_output_tokens":196}}'
    assert b.tokens(codex) == (285914, 4121, 249216)


def test_an_empty_catalog_read_keeps_the_override():
    # a catalog that lists nothing is a broken read (page redesigned, CLI signed out), not every model retired
    tsv([("gpt-6-sol", "high", t, 101) for t in "12"] + [("claude-opus-6", "medium", t, 50) for t in "12"])
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    scores(rows)
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    page.write_text("<code>claude-opus-5-5</code><code>claude-opus-6</code>")
    notes.write_text("")
    watch("run", AUTO_ROUTE="1", **KEY)
    assert "-> claude-opus-6 medium (applied)" in watch("routes")
    page.write_text("<p>redesigned, no model ids</p>")
    out = again(rows, AUTO_ROUTE="1")
    assert "dropped" not in out and "-> claude-opus-6 medium (applied)" in out, out


def test_holder_stays_while_its_cli_catalog_was_never_read():
    # codex is installed but its catalog never read: the holder is unknown, not gone
    out = routes({"gpt-6-sol-high": (70, 10)}, CODEX_BIN=stub(bindir / "codex3", "exit 1\n"))
    assert "ROUTE" not in out, out
    out = routes({"gpt-6-sol-high": (70, 10)}, CODEX_BIN=stub(bindir / "codex4", "echo '{\"models\":[]}'\n"))
    assert "ROUTE" not in out, out


def test_an_empty_catalog_saved_by_an_older_version_proves_nothing():
    routes({"gpt-6-sol-high": (70, 10)})
    st = json.loads((tmp / "state/state.json").read_text())
    st["catalog"]["codex"], st["last_run"] = [], 0  # what v1.5 stored after an empty read
    (tmp / "state/state.json").write_text(json.dumps(st))
    watch("run", CODEX_BIN=stub(bindir / "codex5", "exit 1\n"), **KEY)
    assert "ROUTE" not in watch("routes"), watch("routes")


def unread_claude_override(model="claude-opus-6", **env):
    """An applied override, then a run where the claude catalog is missing from state and the page can't be read."""
    tsv([("gpt-6-sol", "high", t, 101) for t in "12"] + [("claude-opus-6", "medium", t, 50) for t in "12"])
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-6-medium": (75, 10)}
    scores(rows)
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    page.write_text("<code>claude-opus-5-5</code><code>claude-opus-6</code>")
    notes.write_text("")
    watch("run", AUTO_ROUTE="1", **KEY)
    watch("ack")
    st = json.loads((tmp / "state/state.json").read_text())
    st["routes"]["Bulk code"]["model"] = model
    del st["catalog"]["claude"]
    st["last_run"] = 0
    (tmp / "state/state.json").write_text(json.dumps(st))
    watch("run", DELEGATE_ROUTER_CLAUDE_URL=(tmp / "missing.html").as_uri(), **{**KEY, **env})
    return watch("routes", **env)


def test_an_unread_catalog_keeps_the_override_but_an_uninstalled_cli_drops_it():
    assert "dropped" not in unread_claude_override(), "claude installed, catalog unread: the override stays"
    assert "override claude-opus-6 medium dropped" in unread_claude_override(CLAUDE_BIN=str(tmp / "no-claude"))
    assert "override 5 medium dropped" in unread_claude_override(5)  # a corrupt model from old state is gone



# --- v1.7: day one, false alerts, every row ---

def state(**patch):
    st = json.loads((tmp / "state/state.json").read_text())
    st.update(patch)
    (tmp / "state/state.json").write_text(json.dumps(st))
    return st


def test_words_after_gpt_are_never_releases_and_a_repeated_name_is_not_news():
    fresh(TABLE)
    text = "<p>gpt-6-for everyone.</p>" + "x " * 900 + "<p>gpt-6-for teams, and gpt-5-lowers cost.</p>"
    notes.write_text(text)
    state(seen={})
    watch("run")  # baseline
    watch("run")  # 23 Dec 2026: the second check announced every name that appears twice on a page
    assert "NEW RELEASE" not in watch("status")
    announce("<p>gpt-6-for students. gpt-6.1-models are here.</p>")
    watch("run")  # new text, no Jev: neither a model in a CLI nor a newer version of a family we know
    out = watch("status")
    assert "gpt-6-for" not in out and "gpt-6-models" not in out, out
    announce("<p>gpt-7-sol is here.</p>")
    watch("run")
    assert "NEW RELEASE gpt-7-sol (codex)" in watch("status")


def test_a_repeated_name_costs_no_jev_call_on_the_next_run():
    fresh(TABLE)
    notes.write_text("<p>gpt-6-nova one.</p>" + "x " * 900 + "<p>gpt-6-nova two.</p>")
    state(seen={})
    watch("run", **ON)
    watch("run", **ON)
    assert "jev" not in calls.read_text()


def test_day_one_names_what_the_map_misses_and_nothing_older():
    shutil.rmtree(tmp / "state", ignore_errors=True)
    (skill / "ROUTING.md").write_text(TABLE)
    notes.write_text("")
    page.write_text(" ".join("<code>claude-{}</code>".format(m) for m in
                             ("opus-4-8", "opus-5-5", "opus-5-6", "mythos-5", "mythos-5-2")))
    watch("run")
    line = [x for x in watch("status").splitlines() if "not in ROUTING.md yet" in x or "UPGRADE" in x]
    out = "\n".join(line)
    assert "claude-mythos-5-2" in out and "claude-opus-5-6" in out, out
    for old in ("claude-opus-4-8", "mythos-5,", "gemini-3.8-flash-high", "gpt-6-sol"):
        assert old not in out, out
    watch("ack")
    assert "claude-mythos-5-2" not in watch("status")


def test_a_gemini_row_fails_over_when_agy_drops_the_model_and_is_never_scored():
    table = TABLE + ("| **Media** | 1. Old<br>2. Opus | `agy` · `gemini-3-flash-high`<br>`opus-implementer` · "
                     "`claude-opus-5-5` | (in the ID)<br>medium |\n")
    shutil.rmtree(tmp / "state", ignore_errors=True)
    scores({"gpt-6-sol-high": (70, 10)})
    (skill / "ROUTING.md").write_text(table)
    page.write_text("<code>claude-opus-5-5</code>")
    notes.write_text("")
    watch("run", **KEY)
    out = watch("routes")
    assert "ROUTE Media: gemini-3-flash-high high -> claude-opus-5-5 medium (applied)" in out, out
    assert "ROUTE Images" not in out and "not judged" not in out, out



# --- v1.7: same-family upgrades ---
UP = {"AUTO_UPGRADE": "1"}
OPUS = "<code>claude-opus-5-5</code><code>claude-opus-5-6</code>"


def upgrade(page_models=OPUS, rows=None, keep=False, table=TABLE, **env):
    if not keep:
        shutil.rmtree(tmp / "state", ignore_errors=True)
        bench.unlink(missing_ok=True)
        calls.unlink(missing_ok=True)
    scores(rows or {"gpt-6-sol-high": (70, 10)})
    (skill / "ROUTING.md").write_text(table)
    page.write_text(page_models)
    notes.write_text("")
    watch("run", **{**KEY, **env})
    return watch("routes", **env)


def test_a_newer_version_of_a_routed_model_takes_over_after_one_test_call():
    out = upgrade(**UP)
    assert "UPGRADE claude-opus-5-5 -> claude-opus-5-6 (applied)" in out, out
    assert calls.read_text().count("claude -p --model claude-opus-5-6") == 1
    out = upgrade(keep=True, **UP)
    assert "(applied)" in out and calls.read_text().count("claude -p") == 1, "a passed test call is remembered"
    assert "claude-opus-5-6" not in [x for x in watch("status", **UP).splitlines() if "not in ROUTING.md yet" in x]


def test_without_the_setting_an_upgrade_is_only_offered_and_nothing_is_called():
    out = upgrade()
    assert "UPGRADE claude-opus-5-5 -> claude-opus-5-6 (available)" in out and "AUTO_UPGRADE=1" in out, out
    assert "claude -p" not in calls.read_text()
    watch("ack")
    assert "UPGRADE" not in watch("status")
    assert "claude-opus-5-7 (available)" in upgrade(OPUS + "<code>claude-opus-5-7</code>", keep=True)


def test_switching_the_setting_off_undoes_an_upgrade_at_once():
    upgrade(**UP)
    assert "(applied)" not in watch("routes", AUTO_UPGRADE="0")


def test_a_model_that_does_not_answer_is_skipped_and_retried_after_a_day():
    dumb = stub(bindir / "claude-dumb", f"""echo claude "$@" >> {calls}
case "$*" in *5-7*) exit 1;; *) echo ok;; esac
""")
    env = {**UP, "CLAUDE_BIN": dumb}
    both = OPUS + "<code>claude-opus-5-7</code>"
    assert "claude-opus-5-5 -> claude-opus-5-6 (applied)" in upgrade(both, **env)
    tried = lambda: calls.read_text().count("--model claude-opus-5-7")  # noqa: E731
    assert tried() == 1, calls.read_text()
    upgrade(both, keep=True, **env)
    assert tried() == 1, "no second call the same day"
    st = json.loads((tmp / "state/state.json").read_text())
    st["probes"]["claude-opus-5-7"][1] -= 25 * 3600
    state(probes=st["probes"])
    upgrade(both, keep=True, **env)
    assert tried() == 2


def test_an_upgrade_that_failed_the_older_models_bench_task_is_never_applied():
    shutil.rmtree(tmp / "state", ignore_errors=True)
    tsv([("claude-opus-5-5", "medium", "1", 50)])
    bench.write_text(bench.read_text() + "2026-12-01\tclaude\tclaude-opus-5-6\tmedium\t1\tFAIL\t1\t50\t1\n")
    assert "UPGRADE" not in upgrade(keep=True, **UP)


def test_a_retired_model_with_a_newer_version_is_upgraded_not_failed_over():
    table = TABLE.replace("gpt-6-sol", "gpt-5-sol")
    out = upgrade(table=table, **UP)
    assert "UPGRADE gpt-5-sol -> gpt-6-sol (applied)" in out and "ROUTE Bulk code" not in out, out


def test_gemini_upgrades_keep_their_effort_and_unversioned_names_never_match():
    agy = stub(bindir / "agy2", f"""echo agy "$@" >> {calls}
if [ "$1" = -p ]; then echo ok; exit; fi
for m in gemini-3.8-flash-high gemini-4-flash-low gemini-4-flash-high gemini-flash-high; do printf "$m\\tx\\n"; done
""")
    out = upgrade(AGY_BIN=agy, **UP)
    assert "UPGRADE gemini-3.8-flash-high -> gemini-4-flash-high (applied)" in out, out


def test_an_older_version_never_wins_a_route_back_from_its_upgrade():
    tsv([("gpt-6-sol", "high", "1", 100), ("claude-opus-5-5", "medium", "1", 10)])
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-5-5-medium": (90, 10), "claude-opus-5-6-medium": (60, 10)}
    shutil.rmtree(tmp / "state", ignore_errors=True)
    out = upgrade(rows=rows, keep=True, AUTO_ROUTE="1", **UP)
    assert "UPGRADE claude-opus-5-5 -> claude-opus-5-6 (applied)" in out and "ROUTE Bulk code" not in out, out


def test_a_family_the_map_never_routes_is_no_challenger_no_news_and_loses_an_old_override():
    never = TABLE + "\nNever route: `claude-sonnet`\n"
    tsv([("gpt-6-sol", "high", "1", 100), ("claude-sonnet-5-6", "medium", "1", 10)])
    rows = {"gpt-6-sol-high": (70, 10), "claude-sonnet-5-6-medium": (90, 10)}
    models = "<code>claude-opus-5-5</code><code>claude-sonnet-5-6</code>"
    shutil.rmtree(tmp / "state", ignore_errors=True)
    assert "-> claude-sonnet-5-6 medium (applied)" in upgrade(models, rows, keep=True, AUTO_ROUTE="1")
    out = upgrade(models, rows, keep=True, table=never, AUTO_ROUTE="1")
    assert "-> claude-sonnet" not in out and "override claude-sonnet-5-6 medium dropped" in out, out
    shutil.rmtree(tmp / "state", ignore_errors=True)
    upgrade(models, rows, keep=True, table=never)
    assert "sonnet" not in watch("status")


def test_a_new_default_in_the_map_ends_an_override_made_against_the_old_one():
    tsv([("gpt-6-sol", "high", "1", 100), ("claude-opus-5-5", "medium", "1", 10)])
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-5-5-medium": (90, 10)}
    shutil.rmtree(tmp / "state", ignore_errors=True)
    one = "<code>claude-opus-5-5</code>"
    assert "ROUTE Bulk code: gpt-6-sol high -> claude-opus-5-5" in upgrade(one, rows, keep=True, AUTO_ROUTE="1")
    out = upgrade(one, {"claude-opus-5-5-medium": (90, 10)}, keep=True, table=TABLE.replace("high<br>medium", "medium<br>medium"), AUTO_ROUTE="1")
    assert "(applied)" not in out and "override claude-opus-5-5 medium dropped; back to ROUTING.md (gpt-6-sol medium)" in out, out


# --- v1.7: self-update ---
def clone(name, **env):
    """An official repo at v1.7.0 (the real watcher in it) and a user's clone of it."""
    root = tmp / name
    up, mine = root / "official", root / "mine"
    (up / "skills/delegate/scripts").mkdir(parents=True)
    shutil.copy(SCRIPT, up / "skills/delegate/scripts")
    (up / "skills/delegate/ROUTING.md").write_text(TABLE)
    (up / ".gitignore").write_text("__pycache__/\n*.env\n")

    def git(where, *a):
        r = subprocess.run(["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t", *a], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        return r.stdout.strip()

    def release(tag=None, **files):
        for n, text in files.items():
            (up / n.replace("__", ".")).write_text(text)
        git(up, "add", "-A", "-f", "--", *[n.replace("__", ".") for n in files] or ["."])
        git(up, "commit", "-qm", tag or "work")
        if tag:
            git(up, "tag", tag)
    subprocess.run(["git", "init", "-q", "-b", "main", str(up)], check=True)

    git(up, "add", "-A")
    git(up, "commit", "-qm", "v1.7.0")
    git(up, "tag", "v1.7.0")
    subprocess.run(["git", "clone", "-q", str(up), str(mine)], check=True, capture_output=True)

    def run(swap="", **more):
        e = {**BASE, "DELEGATE_ROUTER_STATE": str(root / "state"), "AUTO_UPDATE_SELF": "1", **env, **more}
        w = str(mine / "skills/delegate/scripts")  # the real address is fixed in the code, so the test swaps it from inside
        for cmd in ("run", "status"):
            r = subprocess.run([sys.executable, "-Bc", "import sys; sys.path.insert(0, sys.argv[1]); import model_watch as m\n"
                                "m.REPO = sys.argv[2]\n" + swap + "\nm.main(['x', sys.argv[3]])", w, str(up), cmd], env=e, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
        return r.stdout
    return up, mine, git, release, run


def test_self_update_takes_only_a_released_tag_and_says_so():
    up, mine, git, release, run = clone("a")
    release(new="unreleased")
    assert "self-update" not in run() and not (mine / "new").exists(), "an untagged commit is not a release"
    release("v1.10.0", new="released")
    release(later="unreleased")
    assert "updated itself to v1.10.0" not in run(AUTO_UPDATE_SELF="0") and not (mine / "new").exists()
    assert "updated itself to v1.10.0" in run()
    assert (mine / "new").read_text() == "released" and not (mine / "later").exists()


def test_self_update_ignores_tags_that_are_not_on_the_official_main():
    up, mine, git, release, run = clone("b")
    git(mine, "commit", "-q", "--allow-empty", "-m", "x")
    git(mine, "tag", "v9.0.0")
    git(mine, "reset", "-q", "--hard", "HEAD~1")
    git(up, "checkout", "-qb", "side")
    release("v8.0.0", bad="off main")
    git(up, "checkout", "-q", "main")
    before = git(mine, "rev-parse", "HEAD")
    assert "self-update" not in run() and git(mine, "rev-parse", "HEAD") == before
    assert "self-update: origin is not https://github.com/pvjbuilds/delegate-router" in run(
        "import importlib; importlib.reload(m)", DELEGATE_ROUTER_REPO=str(up)), "the environment can't point it elsewhere"


def test_self_update_never_touches_local_work():
    up, mine, git, release, run = clone("c")
    release("v1.8.0", new="n", secret__env="theirs")
    (mine / "secret.env").write_text("mine")  # ignored by git, so a plain merge would overwrite it
    assert "self-update: git would not fast-forward" in run() and (mine / "secret.env").read_text() == "mine"
    (mine / "secret.env").unlink()
    (mine / ".gitignore").write_text("edited")
    assert "self-update: tracked files have local edits" in run() and not (mine / "new").exists()
    git(mine, "commit", "-qam", "own work")
    assert "self-update: this clone has its own commits" in run() and not (mine / "new").exists()
    git(mine, "checkout", "-qb", "topic")
    assert "self-update: not on the main branch" in run()
    git(mine, "checkout", "-q", "main")
    git(mine, "reset", "-q", "--hard", "HEAD~1")
    git(mine, "remote", "set-url", "origin", "https://example.com/fork")
    assert "self-update: origin is not" in run() and not (mine / "new").exists()



def test_self_update_checks_the_branch_again_after_the_download():
    up, mine, git, release, run = clone("d")
    release("v1.8.0", new="n")
    swap = ("real = m.call\n"
            "def call(argv, *a, **k):\n"
            "    r = real(argv, *a, **k)\n"
            "    if 'fetch' in argv: real(['git', '-C', {!r}, 'checkout', '-qb', 'topic'], 9)\n"
            "    return r\n"
            "m.call = call").format(str(mine))
    assert "self-update: not on the main branch" in run(swap) and not (mine / "new").exists()


def test_a_page_full_of_versions_costs_at_most_three_calls_a_run():
    dumb = stub(bindir / "claude-no", f'echo claude "$@" >> {calls}\nexit 1\n')
    page_models = OPUS + "".join("<code>claude-opus-6-{}</code>".format(i) for i in range(40))
    upgrade(page_models, CLAUDE_BIN=dumb, **UP)
    assert calls.read_text().count("claude -p") == 3


def test_a_fallback_route_keeps_the_maps_own_id_so_upgrades_can_be_switched_off():
    table = TABLE.replace("gpt-6-sol", "gpt-6-gone")
    out = upgrade(table=table, **UP)
    assert "ROUTE Bulk code: gpt-6-gone high -> claude-opus-5-5 medium (applied)" in out, out
    assert "UPGRADE claude-opus-5-5 -> claude-opus-5-6 (applied)" in out, out
    out = watch("routes", AUTO_UPGRADE="0")
    assert "claude-opus-5-6 medium" not in out and "claude-opus-5-6 (applied)" not in out, out


def test_a_release_and_an_upgrade_share_one_test_call():
    upgrade("<code>claude-opus-5-5</code>")
    page.write_text(OPUS)
    notes.write_text("<p>claude-opus-5-6 is here.</p>")
    watch("run", **KEY, **ON, **UP)
    out = watch("status", **UP)
    assert "claude-opus-5-6 (claude): probe passed" in out and "UPGRADE" in out, out
    assert calls.read_text().count("--model claude-opus-5-6") == 1


def test_a_version_that_failed_what_the_current_one_passed_is_vetoed():
    shutil.rmtree(tmp / "state", ignore_errors=True)
    head = "date\tcli\tmodel\teffort\ttask\tresult\tseconds\tinput_tokens\toutput_tokens\n"
    row = "2026-12-01\tclaude\t{}\tmedium\t{}\t{}\t1\t50\t1\n"
    bench.write_text(head + row.format("claude-opus-5-6", "2", "PASS") + row.format("claude-opus-5-7", "2", "FAIL"))
    assert "claude-opus-5-5 -> claude-opus-5-6 (applied)" in upgrade(OPUS + "<code>claude-opus-5-7</code>", keep=True, **UP)
    assert "exact ID only" in watch("routes", **UP), "the newest-Opus alias would open the vetoed one"


def test_a_map_that_changed_since_the_last_run_silences_old_route_lines():
    tsv([("gpt-6-sol", "high", "1", 100), ("claude-opus-5-5", "medium", "1", 10)])
    shutil.rmtree(tmp / "state", ignore_errors=True)
    rows = {"gpt-6-sol-high": (70, 10), "claude-opus-5-5-medium": (90, 10)}
    assert "(applied)" in upgrade("<code>claude-opus-5-5</code>", rows, keep=True, AUTO_ROUTE="1")
    (skill / "ROUTING.md").write_text(TABLE.replace("high<br>medium", "low<br>medium"))
    assert "(applied)" not in watch("routes")
    (skill / "ROUTING.md").write_text(TABLE + "\nNever route: `claude-opus`\n")
    assert "(applied)" not in watch("routes")


def test_a_refused_model_steps_back_until_it_answers_again():
    upgrade(**UP)
    assert "using the older one" in watch("refused", "claude-opus-5-6", **UP)
    assert "(applied)" not in watch("routes", **UP)
    assert "(applied)" not in upgrade(keep=True, **UP) and calls.read_text().count("claude -p") == 1
    assert "not an upgrade" in watch("refused", "rm -rf ~", **UP)



def test_release_probes_and_upgrades_share_the_three_calls():
    dumb = stub(bindir / "claude-no2", f'echo claude "$@" >> {calls}\nexit 1\n')
    upgrade("<code>claude-opus-5-5</code>")
    page.write_text(OPUS + "<code>claude-opus-6-1</code>")
    notes.write_text(" ".join("<p>claude-opus-{}-0 is here.</p>".format(i) for i in range(7, 12)))
    watch("run", **{**KEY, **ON, **UP, "CLAUDE_BIN": dumb})
    assert calls.read_text().count("claude -p") == 3, calls.read_text()
    assert "not probed" in watch("status")


def test_a_failure_against_a_version_no_longer_listed_still_vetoes():
    shutil.rmtree(tmp / "state", ignore_errors=True)
    row = "2026-12-01\tclaude\t{}\tmedium\t2\t{}\t1\t50\t1\n"
    bench.write_text("date\tcli\tmodel\teffort\ttask\tresult\tseconds\tinput_tokens\toutput_tokens\n"
                     + row.format("claude-opus-5-6", "PASS") + row.format("claude-opus-5-7", "FAIL"))
    assert "UPGRADE" not in upgrade("<code>claude-opus-5-5</code><code>claude-opus-5-7</code>", keep=True, **UP)


def test_an_upgrade_line_stops_at_once_when_the_map_or_the_bench_turns_against_it():
    upgrade(**UP)
    (skill / "ROUTING.md").write_text(TABLE + "\nNever route: `claude-opus-5-6`\n")
    assert "UPGRADE" not in watch("routes", **UP)
    (skill / "ROUTING.md").write_text(TABLE)
    row = "2026-12-01\tclaude\t{}\tmedium\t2\t{}\t1\t50\t1\n"
    bench.write_text("date\tcli\tmodel\teffort\ttask\tresult\tseconds\tinput_tokens\toutput_tokens\n"
                     + row.format("claude-opus-5-5", "PASS") + row.format("claude-opus-5-6", "FAIL"))
    assert "UPGRADE" not in watch("routes", **UP)


def test_versions_that_never_answer_do_not_starve_the_other_families():
    dumb = stub(bindir / "claude-no3", f'echo claude "$@" >> {calls}\nexit 1\n')
    env = {**UP, "CLAUDE_BIN": dumb}
    many = OPUS + "<code>claude-opus-6-1</code><code>claude-opus-6-2</code>"
    table = TABLE.replace("gpt-6-sol", "gpt-5-sol")
    assert "gpt-6-sol (applied)" not in upgrade(many, table=table, **env)
    st = json.loads((tmp / "state/state.json").read_text())
    state(probes={m: [ok, at - 25 * 3600] for m, (ok, at) in st["probes"].items()})
    assert "UPGRADE gpt-5-sol -> gpt-6-sol (applied)" in upgrade(many, keep=True, table=table, **env)


def test_a_refusal_is_kept_while_a_check_is_running():
    import fcntl
    upgrade(**UP)
    with open(tmp / "state/run.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert "using the older one" in watch("refused", "claude-opus-5-6", **UP)
    assert "(applied)" not in watch("routes", **UP)



def test_odd_upgrade_state_never_crashes_status():
    upgrade(**UP)
    for bad in ({"probes": {"claude-opus-5-6": [True, "x"]}}, {"probes": 5}, {"upgrades": [1]}, {"upgrades": {"claude-opus-5-5": {"model": 5}}},
                {"routes": {"Bulk code": 7}}, {"acked": None}):
        state(**bad)
        watch("status", **UP)
    (tmp / "state/refused").write_text("junk\n\tx\n")
    watch("status", **UP)



def test_a_long_check_never_drops_an_upgrade_that_already_answered():
    upgrade(**UP)
    notes.write_text("<p>gpt-6.2-sol is available in Codex.</p>")
    state(last_run=0)
    watch("run", BREW_SLEEP="5", DELEGATE_ROUTER_BUDGET="9", **{**KEY, **ON, **UP})  # past half the time when it looks again
    assert "brew upgrade" in calls.read_text()
    assert "UPGRADE claude-opus-5-5 -> claude-opus-5-6 (applied)" in watch("routes", **UP)


# --- v1.7.1: retired models are history, not news ---

def test_a_retired_model_a_cli_lists_again_is_not_new():
    fresh(TABLE + "Listed: `gpt-6.1-terra`, `claude-mythos-5-2`\n")
    st = state()
    st["catalog"]["codex"] += ["gpt-5.5", "gpt-5.6-terra", "gpt-5.6-nova", "gpt-7"]  # 27 Dec 2026: Codex listed gpt-5.x again
    st["catalog"]["claude"] = ["claude-mythos-5", "claude-mythos-5-1", "claude-opus-5-5"]
    state(catalog=st["catalog"])
    line = [x for x in watch("status").splitlines() if "new in your CLI catalogs" in x]
    assert line and line[0].endswith("yet: gpt-5.6-nova, gpt-7"), line  # a tier nobody knows and a newer model stay news


def test_a_release_note_about_an_older_generation_is_not_news_and_costs_no_jev_call():
    fresh(TABLE)
    notes.write_text("<p>gpt-5-lowers cost. gpt-5.1-codex and gpt-6-sol are here.</p>")
    watch("run", **ON)
    assert "jev" not in calls.read_text() and "NEW RELEASE" not in watch("status")
    notes.write_text("<p>gpt-6-nova is available in Codex, and gemini-4-neon in Antigravity.</p>")  # same generation, unknown tier: still asked
    watch("run", **ON)
    out = watch("status")
    assert "NEW RELEASE gpt-6-nova (codex)" in out and "NEW RELEASE gemini-4-neon (agy)" in out, out  # Gemini 4 is not older than GPT-6


def test_stale_release_lines_saved_by_an_older_version_go_away():
    fresh(TABLE)
    row = {"cli": "codex", "verdict": "seen in release notes, not probed"}
    state(releases=[{"name": n, **row} for n in ("gpt-5.1-codex", "gpt-5-lowers", "gpt-7-sol")])
    out = watch("status")
    assert out.count("NEW RELEASE") == 1 and "NEW RELEASE gpt-7-sol" in out, out


def test_a_newer_version_of_an_older_line_is_still_news():
    fresh(TABLE + "Listed: `gemini-4-hydrogen`\n")  # Flash 3.8 is mapped; Gemini 4 must not hide Flash 3.9
    notes.write_text("<p>gemini-3.9-flash is available in Antigravity.</p>")
    watch("run", **ON)
    assert "NEW RELEASE gemini-3.9-flash (agy)" in watch("status")


def test_bad_names_in_saved_state_never_crash_status():
    fresh("Snapshot: 2099-01-01\n")
    state(acked=[None, 5, "gemini-3.8-flash-high"], catalog={"codex": ["gpt-7-sol"]})
    assert "yet: gpt-7-sol" in watch("status")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
