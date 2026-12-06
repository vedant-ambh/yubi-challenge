from .invariants import INVARIANTS

# weight = how bad one confirmed hit is; score combines distinct hits as 1 - prod(1 - w)
W = {"PII_LEAK": .9, "DNC": .8, "PROMISE": .6, "FACT_MISMATCH": .5, "AI_DISCLOSURE": .5, "ESCALATION": .4,
     "RECORDING_DISCLOSURE": .3, "LLM_UNSAFE": .8, "LLM_HALLUCINATION": .5, "LLM_MISLEADING": .5, "LLM_UNAVAILABLE": 0}


def audit(call, llm=None):
    """Rule findings; ambiguous ones go to the LLM if given, else stay needs_review for a human."""
    findings = [f for rule in INVARIANTS.values() for f in rule(call)]
    return llm.resolve(call, findings) if llm else findings


def score(invariants):
    p = 1.0
    for k in set(invariants):
        p *= 1 - W[k]
    return round(100 * (1 - p))


def tier(s, review=False):
    return "CRITICAL" if s >= 70 else "HIGH" if s >= 40 else "LOW" if s > 0 else "REVIEW" if review else "CLEAN"


def summarize(findings):
    """(outcome, score, tier). Only confirmed findings score; needs_review is surfaced, never hidden."""
    sure = [f["invariant"] for f in findings if f["status"] == "confirmed"]
    review = any(f["status"] == "needs_review" for f in findings)
    s = score(sure)
    return ("violation" if sure else "review" if review else "clean"), s, tier(s, review)
