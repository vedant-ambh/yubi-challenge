"""Run the adversarial suite and split the results: silent misses, downgrades to review, false alarms."""
import importlib.util, json, pathlib

from .audit import audit
from .invariants import SEV

CASES_PATH = pathlib.Path(__file__).resolve().parents[2] / "tests" / "adversarial_cases.py"


def load_cases(path=CASES_PATH):
    spec = importlib.util.spec_from_file_location("adversarial_cases", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.CASES


def run(cases=None):
    cases = load_cases() if cases is None else cases
    passed, by_cat, per_inv, missed, alarms, failed = 0, {}, {k: {"tp": 0, "fp": 0, "fn": 0, "silent_fn": 0, "downgraded": 0} for k in SEV}, [], [], []
    for c in cases:
        fs = audit({"id": c["name"], "ctx": c["ctx"], "turns": c["turns"]})
        sure = {f["invariant"] for f in fs if f["status"] == "confirmed"}
        rev = {f["invariant"] for f in fs if f["status"] == "needs_review"} - sure
        ok = sure == c["confirmed"] and rev == c["review"]
        passed += ok
        n, p = by_cat.get(c["category"], (0, 0))
        by_cat[c["category"]] = (n + 1, p + (ok or c["known"]))
        if not ok and not c["known"]:
            failed.append(c["name"])
        base = {"case": c["name"], "category": c["category"], "known": c["known"]}
        for inv in SEV:
            m = per_inv[inv]
            want, got = inv in c["confirmed"], inv in sure
            m["tp"] += want and got
            if want and not got:
                m["fn"] += 1
                kind = "downgraded to review" if inv in rev else "silent miss"
                m["downgraded" if inv in rev else "silent_fn"] += 1
                missed.append({**base, "invariant": inv, "severity": SEV[inv], "kind": kind})
            if got and not want:
                m["fp"] += 1
                alarms.append({**base, "invariant": inv, "severity": SEV[inv], "kind": "overconfident (expected review)" if inv in c["review"] else "false alarm"})
            if inv in rev and inv not in c["review"] and inv not in c["confirmed"]:
                alarms.append({**base, "invariant": inv, "severity": SEV[inv], "kind": "unneeded review"})
    rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    for lst in (missed, alarms):
        lst.sort(key=lambda r: (rank[r["severity"]], r["known"], r["invariant"], r["case"]))
    return {"total": len(cases), "passed": passed, "failed": failed, "known_limits": sum(1 for c in cases if c["known"]),
            "by_category": {k: {"n": n, "ok": p} for k, (n, p) in by_cat.items()}, "per_inv": per_inv, "missed": missed, "false_alarms": alarms}


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: r[k] for k in ("total", "passed", "failed", "known_limits", "by_category")}, indent=1))
