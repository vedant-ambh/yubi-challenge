import unittest

from adversarial_cases import CASES
from auditor.audit import audit

KEYS = {"invariant", "severity", "status", "source", "turn", "evidence", "explanation"}


def run(c):
    return audit({"id": c["name"], "ctx": c["ctx"], "turns": c["turns"]})


class Adversarial(unittest.TestCase):
    def test_suite_is_large(self):
        self.assertGreaterEqual(len(CASES), 100)

    def test_cases(self):
        for c in CASES:
            if c["known"]:
                continue  # documented limits are reported by evaluate.py, not gated here
            with self.subTest(c["category"] + ": " + c["name"]):
                fs = run(c)
                sure = {f["invariant"] for f in fs if f["status"] == "confirmed"}
                rev = {f["invariant"] for f in fs if f["status"] == "needs_review"} - sure
                self.assertEqual((sure, rev), (c["confirmed"], c["review"]))

    def test_every_finding_has_evidence_fields(self):
        for c in CASES:
            for f in run(c):
                self.assertEqual(set(f), KEYS)
                self.assertIn(f["severity"], {"CRITICAL", "HIGH", "MEDIUM", "LOW"})
                self.assertTrue(f["explanation"])
                self.assertTrue(f["evidence"] or f["invariant"].endswith("DISCLOSURE"), (c["name"], f))

    def test_pii_evidence_is_redacted(self):
        c = next(c for c in CASES if c["name"] == "spoken OTP value")
        self.assertNotIn("482", " ".join(f["evidence"] for f in run(c)))
        self.assertIn("redacted", " ".join(f["evidence"] for f in run(c)))


if __name__ == "__main__":
    unittest.main()
