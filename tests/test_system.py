import contextlib, io, json, os, sqlite3, tempfile, unittest

from auditor import bench, cli
from auditor.audit import audit, score, summarize, tier
from auditor.gen import make_call
from auditor.llm_checks import LLM, Transient

REVIEW_CALL = {"id": "r1", "ctx": {"due": 5000, "rate": 12.5}, "turns": [
    ["agent", "Hi, I'm an AI assistant and this call is recorded."], ["customer", "ok"], ["agent", "The fee may be waived after review."]]}


def reply(obj):
    return lambda body: {"content": [{"text": json.dumps(obj)}]}


class System(unittest.TestCase):
    def test_gen_is_deterministic(self):
        self.assertEqual(make_call(42), make_call(42))

    def test_score_and_tier(self):
        self.assertEqual(score([]), 0)
        self.assertGreater(score(["PROMISE", "DNC"]), score(["DNC"]))
        self.assertEqual(score(["DNC", "DNC"]), score(["DNC"]))
        self.assertEqual(tier(score(["PII_LEAK"])), "CRITICAL")
        self.assertEqual(tier(0, review=True), "REVIEW")

    def test_uncertain_is_escalated_not_hidden_or_scored(self):
        fs = audit(REVIEW_CALL)
        self.assertEqual([f["status"] for f in fs], ["needs_review"])
        self.assertEqual(summarize(fs), ("review", 0, "REVIEW"))

    def test_llm_confirms_dismisses_or_escalates(self):
        mk = lambda post: LLM(post=post, sleep=lambda s: None)
        v = lambda o: summarize(audit(REVIEW_CALL, mk(reply(o))))[0]
        self.assertEqual(v({"violation": True, "confidence": .95, "reason": "promised"}), "violation")
        self.assertEqual(v({"violation": False, "confidence": .95, "reason": "hedged"}), "clean")
        self.assertEqual(v({"violation": True, "confidence": .4}), "review")
        self.assertEqual(summarize(audit(REVIEW_CALL, mk(lambda b: {"content": [{"text": "sorry"}]})))[0], "review")

    def test_llm_retries_transient_errors_then_gives_up_to_a_human(self):
        calls, sleeps = [], []

        def flaky(body):
            calls.append(1)
            if len(calls) < 3:
                raise Transient()
            return reply({"violation": True, "confidence": .9, "reason": "x"})(body)
        self.assertEqual(summarize(audit(REVIEW_CALL, LLM(post=flaky, sleep=sleeps.append)))[0], "violation")
        self.assertEqual((len(calls), len(sleeps)), (3, 2))

        def down(body):
            raise Transient(retry_after=0)
        fs = audit(REVIEW_CALL, LLM(post=down, retries=2, sleep=lambda s: None))
        self.assertEqual(summarize(fs)[0], "review")
        self.assertIn("LLM unavailable", fs[0]["explanation"])

    def test_semantic_confidence_threshold(self):
        r = {"hallucination": {"flag": True, "confidence": .9, "turn": 2, "evidence": "e", "reason": "r"},
             "unsafe": {"flag": True, "confidence": .5, "turn": 2, "evidence": "e", "reason": "r"},
             "misleading": {"flag": False}}
        out = {f["invariant"]: f["status"] for f in LLM(post=reply(r)).semantic(REVIEW_CALL)}
        self.assertEqual(out, {"LLM_HALLUCINATION": "confirmed", "LLM_UNSAFE": "needs_review"})

    def test_bench_accuracy_determinism_and_report(self):
        res = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as d:
                bench.main(["--n", "4000", "--out", d, "--workers", "2"])
                with open(f"{d}/results.json") as f:
                    res.append(json.load(f))
                self.assertTrue(os.path.exists(f"{d}/report.html"))
                with open(f"{d}/report.html", encoding="utf-8") as h:
                    self.assertIn("Drill-down", h.read())
        for k, m in res[0]["per_inv"].items():
            self.assertGreaterEqual(m["precision"], .98, k)
            self.assertGreaterEqual(m["recall"], .98, k)
        self.assertEqual(res[0]["per_inv"], res[1]["per_inv"])
        self.assertEqual(res[0]["score_hist"], res[1]["score_hist"])

    def test_cli_streams_survives_bad_lines_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            p = f"{d}/c.jsonl"
            with open(p, "w") as f:
                for i in range(30):
                    f.write(json.dumps(make_call(i)[0]) + "\n")
                f.write("{not json\n" + json.dumps({"id": "x", "turns": "nope"}) + "\n\n")
            for _ in range(2):  # rerun must replace, not duplicate
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                    cli.main([p, "--db", f"{d}/a.db", "--batch-size", "7"])
                self.assertEqual(len(buf.getvalue().splitlines()), 30)
            con = sqlite3.connect(f"{d}/a.db")
            self.assertEqual(con.execute("select count(*) from calls").fetchone()[0], 30)
            self.assertEqual(con.execute("select count(*) from errors").fetchone()[0], 4)  # 2 bad lines x 2 runs
            self.assertEqual(con.execute("select count(*) from findings where call_id not in (select id from calls)").fetchone()[0], 0)
            con.close()


if __name__ == "__main__":
    unittest.main()
