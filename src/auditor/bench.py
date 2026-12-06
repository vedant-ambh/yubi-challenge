"""Simulate N calls, audit them in parallel, store results, write results.json + report.html."""
import argparse, json, os, time
from collections import Counter
from multiprocessing import Pool

from .audit import audit, summarize
from .gen import make_call
from .invariants import INVARIANTS
from .evaluate import run as run_adversarial
from .report import render
from .store import open_db, save

CHUNK = 2000


def work(rng):
    out = []
    for i in range(*rng):
        call, truth = make_call(i)
        t = time.perf_counter()
        fs = audit(call)
        us = (time.perf_counter() - t) * 1e6
        out.append((call, fs, *summarize(fs), truth, us))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100_000)
    ap.add_argument("--out", default="out")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    db = f"{a.out}/audit.db"
    for ext in ("", "-wal", "-shm"):
        if os.path.exists(db + ext):
            os.remove(db + ext)
    con = open_db(db)
    conf = {k: [0, 0, 0, 0] for k in INVARIANTS}  # tp, fp, fn, support
    lat, hist, outcomes, ex = [], Counter(), Counter(), {k: {"fn": [], "fp": []} for k in INVARIANTS}
    t0 = time.perf_counter()
    with Pool(a.workers) as pool:  # streamed: memory stays flat, only latencies are kept
        for rows in pool.imap_unordered(work, [(s, min(s + CHUNK, a.n)) for s in range(0, a.n, CHUNK)]):
            save(con, [(c, fs, o, s, t) for c, fs, o, s, t, _, _ in rows])
            for c, fs, o, s, _, truth, us in rows:
                lat.append(us)
                hist[s // 10 * 10] += 1
                outcomes[o] += 1
                v = {f["invariant"] for f in fs if f["status"] == "confirmed"}
                for k, m in conf.items():
                    p, t = k in v, k in truth
                    m[0] += p and t
                    m[1] += p and not t
                    m[2] += t and not p
                    m[3] += t
                    if p != t and len(ex[k]["fp" if p else "fn"]) < 10:
                        ex[k]["fp" if p else "fn"].append(c["id"])
    con.close()
    wall = time.perf_counter() - t0
    lat.sort()
    per_inv = {}
    for k, (tp, fp, fn, sup) in conf.items():
        pr, rc = tp / (tp + fp) if tp + fp else 1.0, tp / (tp + fn) if tp + fn else 1.0
        per_inv[k] = {"tp": tp, "fp": fp, "fn": fn, "support": sup, "precision": pr, "recall": rc,
                      "f1": 2 * pr * rc / (pr + rc) if pr + rc else 0.0}
    cps = a.n / wall
    res = {"n": a.n, "workers": a.workers, "wall_s": wall, "calls_per_s": cps, "headroom_x": cps / (100_000 / 86400),
           "audit_us": {q: lat[int(f * (len(lat) - 1))] for q, f in (("p50", .5), ("p95", .95), ("p99", .99))},
           "per_inv": per_inv, "score_hist": dict(sorted(hist.items())), "outcomes": dict(outcomes), "examples": ex}
    with open(f"{a.out}/results.json", "w") as f:
        json.dump(res, f, indent=1)
    with open(f"{a.out}/adversarial.json", "w") as f:
        json.dump(run_adversarial(), f, indent=1)
    render(a.out)
    print(f"{a.n:,} calls in {wall:.1f}s = {cps:,.0f} calls/s ({res['headroom_x']:,.0f}x the 100k/day need); "
          f"audit p99 {res['audit_us']['p99']:.0f}us -> {a.out}/report.html")
    for k, m in per_inv.items():
        print(f"  {k:22s} P={m['precision']:.3f} R={m['recall']:.3f} (n={m['support']})")


if __name__ == "__main__":
    main()
