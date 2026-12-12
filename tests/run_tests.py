# -*- coding: utf-8 -*-
"""Esegue tutti i test e produce un rapporto leggibile.

    py tests/run_tests.py [--report rapporto.txt]

- stampa a video l'esito di ogni test;
- con --report scrive un rapporto di testo (versione, data, sistema, esito di ogni test);
- su GitHub Actions scrive anche il riepilogo nella pagina dell'esecuzione.
Termina con codice 1 se un test fallisce.
"""

import argparse
import datetime as dt
import os
import platform
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

ESITI = {"ok": "superato", "fail": "FALLITO", "error": "ERRORE", "skip": "saltato"}


class Result(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []
        self._t0 = 0.0

    def startTest(self, test):
        self._t0 = time.perf_counter()
        super().startTest(test)

    def _add(self, test, status, note=""):
        self.records.append((test, status, note, time.perf_counter() - self._t0))

    def addSuccess(self, test):
        super().addSuccess(test)
        self._add(test, "ok")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._add(test, "fail", self._exc_info_to_string(err, test).strip().splitlines()[-1])

    def addError(self, test, err):
        super().addError(test, err)
        self._add(test, "error", self._exc_info_to_string(err, test).strip().splitlines()[-1])

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._add(test, "skip", reason)


def describe(test):
    """(gruppo, descrizione) leggibili a partire dai nomi dei test."""
    module = test.__class__.__module__.replace("test_", "")
    name = test._testMethodName
    doc = (test._testMethodDoc or "").strip().splitlines()
    text = doc[0] if doc else name.replace("test_", "", 1).replace("_", " ")
    return "%s · %s" % (module, test.__class__.__name__), text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", help="file di testo in cui scrivere il rapporto")
    args = ap.parse_args()

    import apphash
    suite = unittest.defaultTestLoader.discover(HERE, top_level_dir=HERE)
    runner = unittest.TextTestRunner(verbosity=2, resultclass=Result, stream=sys.stdout)
    started = dt.datetime.now(dt.timezone.utc)
    result = runner.run(suite)

    counts = {k: sum(1 for r in result.records if r[1] == k) for k in ESITI}
    ok = result.wasSuccessful()
    commit = os.environ.get("GITHUB_SHA", "")[:7] or "-"
    run_url = ""
    if os.environ.get("GITHUB_RUN_ID"):
        run_url = "%s/%s/actions/runs/%s" % (os.environ.get("GITHUB_SERVER_URL", ""),
                                            os.environ.get("GITHUB_REPOSITORY", ""),
                                            os.environ["GITHUB_RUN_ID"])
    info = [
        ("Programma", "%s %s" % (apphash.APP_NAME, apphash.APP_VERSION)),
        ("Esito complessivo", "SUPERATO" if ok else "NON SUPERATO"),
        ("Test eseguiti", "%d (superati %d, falliti %d, errori %d, saltati %d)" % (
            len(result.records), counts["ok"], counts["fail"], counts["error"], counts["skip"])),
        ("Data (UTC)", started.strftime("%d/%m/%Y %H:%M:%S")),
        ("Sistema", "%s %s (%s)" % (platform.system(), platform.release(), platform.machine())),
        ("Python", platform.python_version()),
        ("Versione del codice (commit)", commit),
    ]
    if run_url:
        info.append(("Registro completo", run_url))

    if args.report:
        lines = ["RAPPORTO DEI TEST AUTOMATICI – %s %s" % (apphash.APP_NAME, apphash.APP_VERSION),
                 "=" * 72, ""]
        lines += ["%-30s %s" % (k + ":", v) for k, v in info]
        lines += ["", "-" * 72, "%-10s %-34s %s" % ("ESITO", "GRUPPO", "TEST"), "-" * 72]
        for test, status, note, secs in result.records:
            group, text = describe(test)
            lines.append("%-10s %-34s %s" % (ESITI[status], group, text))
            if note:
                lines.append("%-10s %-34s   (%s)" % ("", "", note))
        lines += ["", "Rapporto generato automaticamente durante la compilazione."]
        with open(args.report, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write("\n".join(lines) + "\n")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        icon = {"ok": "✅", "fail": "❌", "error": "❌", "skip": "⏭️"}
        md = ["## Test automatici – %s" % ("superati ✅" if ok else "NON superati ❌"), ""]
        md += ["| | |", "|---|---|"] + ["| %s | %s |" % (k, v) for k, v in info] + [""]
        md += ["| Esito | Gruppo | Test |", "|---|---|---|"]
        for test, status, note, secs in result.records:
            group, text = describe(test)
            if note:
                text += " — _%s_" % note.replace("|", "/")
            md.append("| %s %s | %s | %s |" % (icon[status], ESITI[status], group, text))
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(md) + "\n")

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
