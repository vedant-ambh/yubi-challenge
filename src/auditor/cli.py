"""Audit transcripts as a stream (JSONL in, JSONL out), constant memory, bad lines go to a dead-letter table.
python -m auditor.cli calls.jsonl --db out/audit.db [--llm --llm-concurrency 4 --semantic-rate 0.1] > results.jsonl"""
import argparse, json, os, sys
from concurrent.futures import ThreadPoolExecutor

from .audit import audit, summarize
from .store import open_db, save, save_errors


def validate(c):
    if not isinstance(c, dict) or not isinstance(c.get("id"), str):
        return "missing string id"
    t = c.get("turns")
    if not isinstance(t, list) or not all(isinstance(x, list) and len(x) == 2 and x[0] in ("agent", "customer") and isinstance(x[1], str) for x in t):
        return "turns must be [[agent|customer, text], ...]"
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("input", help="JSONL file or - for stdin")
    ap.add_argument("--db")
    ap.add_argument("--batch-size", type=int, default=500)
    ap.add_argument("--llm", action="store_true", help="LLM settles uncertain findings (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--llm-concurrency", type=int, default=4)
    ap.add_argument("--semantic-rate", type=float, default=0.0, help="fraction of calls also given LLM semantic checks")
    a = ap.parse_args(argv)
    llm = None
    if a.llm:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit("--llm needs ANTHROPIC_API_KEY")
        from .llm_checks import LLM, sampled
        llm = LLM()

    def process(c):
        fs = audit(c, llm)
        if llm and a.semantic_rate and sampled(c["id"], a.semantic_rate):
            fs += llm.semantic(c)
        return (c, fs, *summarize(fs))

    con = open_db(a.db) if a.db else None
    pool = ThreadPoolExecutor(a.llm_concurrency) if llm else None
    stream = sys.stdin if a.input == "-" else open(a.input, encoding="utf-8")
    n = bad = 0
    try:
        batch, errs = [], []

        def flush():
            nonlocal batch, errs, n
            done = list(pool.map(process, batch) if pool else map(process, batch))  # order preserved
            for c, fs, o, s, t in done:
                print(json.dumps({"id": c["id"], "outcome": o, "score": s, "tier": t, "findings": fs}, ensure_ascii=False))
            if con:
                save(con, done)
                if errs:
                    save_errors(con, errs)
            n, batch, errs = n + len(done), [], []

        for ln, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                c = json.loads(line)
                why = validate(c)
            except ValueError as e:
                c, why = None, f"bad json: {e}"
            if why:
                bad += 1
                errs.append((ln, why, line[:500]))
                print(f"line {ln}: {why}", file=sys.stderr)
                continue
            batch.append(c)
            if len(batch) >= a.batch_size:
                flush()
        flush()
    finally:
        if stream is not sys.stdin:
            stream.close()
        if pool:
            pool.shutdown()
        if con:
            con.close()
    print(f"audited {n}, rejected {bad}", file=sys.stderr)


if __name__ == "__main__":
    main()
