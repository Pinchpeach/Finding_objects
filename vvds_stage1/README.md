# VVDS stage 1 (CESAM download, 6-request budget)

What this folder is: the one-off collection of the VVDS final-release list (Le Fevre et al. 2013, A&A 559, A14, arXiv:1307.0545; files published by CeSAM)
for the stage-1 step of the VVDS plan of the research-direction session (`SCIENTIFIC_REVIEW_2026-12-17.md` §9.4-9.8 on its branch).  Raw data lives on this
branch only (never on `main`).

## Approval and scope

* Question to the user (research-direction session log, 2026-12-17T01:37:44Z): "VVDS 목록을 CESAM에서 요청 상한 6건으로 내려받아 `validation-data` 가지에 보관하는 1단계를 진행해도 될까요?"
  User answer 07:56:26Z: "ㄱㄱ" (verified by the evaluation session in that log).  The scope is that sentence.
* CESAM only (`cesam.lam.fr`); VizieR/CDS 0 requests.  At most 6 actual HTTP requests including retries and redirect hops; counted apart from the E7b ledger (295/1,400).
* Stage 1 only.  The answer columns (quality flag, redshift, SSR/PSR weights, type/classification names, spectrum columns) are not opened until the
  stage-2 rules are locked.  Allowed to read: identifier, coordinates, field name, photometric magnitudes and errors, TSR weight, masks.
* Summary rules (evaluation session): no per-file row counts, no identifier-prefix distributions, no counts by flag or type; only totals of the merged files.

## Files

| file | what |
|---|---|
| `fetch_vvds.py` | the only code that talks to CESAM; the rules and why are in its docstring |
| `test_fetch_vvds.py` | 34 offline tests (local server; the SERVER counts what arrived) |
| `mutation_check.py` | 20 mutants of the tool (one broken rule each); all must be killed |
| `request_ledger.jsonl` | one `send` line BEFORE every request, a `recv` line after; the budget is the number of `send` lines |
| `sha256_manifest.csv` | per received file: size, kind, SHA-256 of the received bytes and of the stored file |
| `page/`, `get/` | per command: the stored files, `run_info.json`, `http_cap.jsonl` (the `V2_HTTP_CAP` backstop's own count) |

An ASCII table is stored gzipped only (so that `git show` / `git log -p` cannot print values); nobody reads the files except through the
column-allow-list reader written after the file list is confirmed.  Do not `cat`/`head`/`zcat` them.

## Commands

    python3 -I fetch_vvds.py status      # ledger count, no request
    python3 -I fetch_vvds.py page        # 1 request: the download page, digest printed, stop
    python3 -I fetch_vvds.py get --urls-file urls.txt   # only after the evaluation session confirmed the list (1 + n <= 6)
    PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider test_fetch_vvds.py
    python3 mutation_check.py            # child processes get a dead proxy: no mutant can reach the real host

## Checks run before each request (2026-12-17)

* `pytest`: 34 passed (host/scheme/port/credentials rules, ledger, redirects hop by hop, HTML is not a file, declared and counted size limits, gzip-only storage,
  no partial download, the 7th request never reaches the server, default headers only, the timeouts, `V2_HTTP_CAP` backstop ends the process with exit 87 after exactly 2 requests).
* `mutation_check.py`: 21 mutants, 21 killed, 0 survived, original MD5 unchanged.  (Before the first request: 20 mutants, 34 tests, timeouts (10, 60).)

## Request log

| # | UTC | what | result |
|---|---|---|---|
| 1 | 08:12:11Z | `GET /vvdspub/vvds_download.php` (timeouts 10/60) | ReadTimeout after 15 s (3-5 s of that is the throttle pause); nothing received |
| 2 | 08:17:41Z | same URL, timeouts 75/120 (the one retry the plan allowed) | `ConnectionError` after 18 s (3-5 s of that is the throttle pause); harness line: `[agent-proxy] cesam.lam.fr:443 - ws_closed_mid_exchange (the tunnel to the egress proxy closed before the exchange completed)`; no HTTP status; nothing received |

Ledger after request 2: 2 of 6 sent, 4 left.  Per the evaluation session's rule, nothing more is sent after a failed retry; the next step is a decision by the sessions / the user.
