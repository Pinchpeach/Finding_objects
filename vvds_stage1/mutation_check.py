#!/usr/bin/env python3
"""Mutation check of ``fetch_vvds.py``: each mutant is a copy of the tool with ONE rule broken; the offline tests must fail on every one.

Never touches the original (its MD5 is compared before and after), never imports a mutant into this process, and never lets a request leave the machine:
the child processes run with ``HTTPS_PROXY`` / ``https_proxy`` pointed at a closed local port, so even a mutant that sends a request to the real host
fails to connect (the tests talk to 127.0.0.1, which ``NO_PROXY`` keeps direct).

Run:  cd vvds_stage1 && python3 mutation_check.py          (about 10 s per mutant)
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "fetch_vvds.py"

MUTANTS = [
    ("host check removed", 'if (p.hostname or "").lower() != allow_host:', "if False:"),
    ("credentials in URL allowed", "if p.username or p.password:", "if False:"),
    ("scheme check removed", "if p.scheme not in allow_schemes:", "if False:"),
    ("port check removed", "if allow_ports is not None and p.port not in allow_ports:", "if False:"),
    ("ledger allows one more (> instead of >=)", "if n >= self.budget:", "if n > self.budget:"),
    ("redirects followed by requests", "resp = session.get(url, stream=True, allow_redirects=False,", "resp = session.get(url, stream=True, allow_redirects=True,"),
    ("redirect host not checked before sending", "rules.check(url)  # BEFORE the ledger line and the send: a refused URL costs nothing", "pass"),
    ("redirect hop limit raised", "for _ in range(rules.max_hops + 1):", "for _ in range(rules.max_hops + 5):"),
    ("HTML accepted as a file", 'if expect_file and (kind == "html" or "html" in ctype.lower()):', "if False:"),
    ("partial download allowed", "if len(urls) > ledger.remaining():", "if False:"),
    ("declared size not checked", "if cl and cl.isdigit() and int(cl) > max_bytes:", "if False:"),
    ("counted size not checked", "if buf.tell() > max_bytes:", "if False:"),
    ("whole body read before the size check", "stream=True, allow_redirects", "stream=False, allow_redirects"),
    ("ASCII stored as plain text", 'if kind == "ascii":', "if False:"),
    ("HTTP error taken as a file", "if not 200 <= status < 300:", "if False:"),
    ("FITS not recognised", 'if data.startswith(b"SIMPLE  ="):', "if False:"),
    ("backstop one above the ledger", "cap = ledger.remaining()", "cap = ledger.remaining() + 1"),
    ("duplicate URLs allowed", "if len(set(urls)) != len(urls):", "if False:"),
    ("empty plan allowed", "if not urls:", "if False:"),
    ("connect limit back to the first run's 10 s", "TIMEOUT_S = (75, 120)", "TIMEOUT_S = (10, 120)"),
    ("extra header sent", "resp = session.get(url, stream=True,", 'resp = session.get(url, headers={"From": "x"}, stream=True,'),
]


def md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def main() -> int:
    before = md5(TOOL)
    src = TOOL.read_text(encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "HTTPS_PROXY": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9", "HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"}
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", str(HERE / "test_fetch_vvds.py")]
    base = subprocess.run(cmd, capture_output=True, text=True, env={**env, "VVDS_TOOL": str(TOOL)}, cwd=HERE, timeout=900)
    print(f"original: returncode={base.returncode} ({base.stdout.strip().splitlines()[-1] if base.stdout.strip() else ''})")
    if base.returncode != 0:
        print(base.stdout[-2000:])
        return 1
    killed = survived = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, old, new in MUTANTS:
            if src.count(old) != 1:
                print(f"BAD MUTANT {name!r}: the text occurs {src.count(old)} times")
                return 1
            mutant = Path(tmp) / "fetch_vvds.py"
            mutant.write_text(src.replace(old, new), encoding="utf-8")
            r = subprocess.run(cmd, capture_output=True, text=True, env={**env, "VVDS_TOOL": str(mutant)}, cwd=HERE, timeout=900)
            fail = next((x for x in r.stdout.splitlines() if x.startswith("FAILED")), "")
            if r.returncode != 0:
                killed += 1
                print(f"killed   {name}  [{fail[7:90]}]")
            else:
                survived += 1
                print(f"SURVIVED {name}")
    after = md5(TOOL)
    print(f"mutants={len(MUTANTS)} killed={killed} survived={survived}; original md5 {'unchanged' if before == after else 'CHANGED'} ({after})")
    return 0 if survived == 0 and before == after else 1


if __name__ == "__main__":
    sys.exit(main())
