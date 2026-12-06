# Problem 4 – AI Voice Agent Safety & Invariant Verification

**Candidate Name:** Vedant Ambh
**Institution & Roll Identifier:** VIT Bhopal University 23BCE10025
**GitHub Repository Link:** https://github.com/vedant-ambh/yubi-challenge
**Target Commit Hash:** [SHA]

## 1. Problem Definition
Nobody can review 100,000 voice-agent calls a day. I built a validator that reads transcripts, decides whether mandatory policies were broken, shows proof, scores risk, and says "a human must look" when unsure. Assumed domain: debt-collection calls. Seven invariants: AI disclosure, recording notice, no PII/OTP leak, no unauthorised promises, facts match account data, do-not-call honoured, human handoff on request.

## 2. Solution Approach with usecase
User: a compliance analyst.
1. Feed transcripts (JSONL) to the CLI, or simulate N calls with `make run`.
2. Each call gets an outcome (violation / review / clean), a 0-100 risk score and a tier.
3. Each finding carries turn, evidence, invariant ID, severity, explanation.
4. The analyst filters the dashboard and drills into a transcript, offending turn highlighted.
5. Uncertain cases go to a review queue, not a guess.

Trade-off: rules first (fast, reproducible, explainable) instead of an LLM on every call (slow, costly, non-deterministic). The optional LLM only settles ambiguous findings; ambiguity becomes `needs_review`, never an automatic pass or fail.

## 3. User Interface Design
One static file, `out/report.html`, no server: findings by invariant and severity (confirmed vs needs review), risk tiers, daily trend, filters, and a transcript view with evidence cards. Transcripts render via `textContent` (no HTML injection); long digit strings are masked.

## 4. System Architecture & Technical Approach
Formulation: a call is ordered turns plus account context. Each invariant is a predicate over (turns, context) that returns findings. Risk = 1 − ∏(1 − wₖ) over distinct confirmed invariants (monotonic, bounded 0-100).

Pipeline: generator → rules → optional LLM → SQLite (WAL) → HTML.
- Compiled regexes plus a token pass that merges digit runs (spoken digits, "double one", Hindi digit words) for PII.
- A word-number parser ("twelve point five percent", "paanch hazaar rupaye") for amount and rate checks.
- Sentence-level negation windows ("never share your OTP") so warnings are not violations.
- `multiprocessing.Pool` over 2,000-call chunks, streamed (flat memory). Stdlib only: nothing to pin or drift.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed by design (tested):
- Same input gives the same findings.
- Score is monotonic and bounded.
- Uncertain never counts as clean: it is `needs_review`.
- LLM failure (retries exhausted, unparseable, unsure) never hides or auto-confirms a finding.
- Reruns replace rows by call id; bad input lines go to an `errors` table instead of crashing.
- PII is redacted in evidence.

Adversarial suite: 116 hand-written cases, independent of the generator: paraphrase, Hindi/Hinglish, spoken numbers, negations, indirect opt-outs, time preferences, re-engagement after opt-out, hedged promises, late or repeated escalation, multi-turn calls.

## 6. Empirical Benchmarks & Performance Metrics
Environment: [CPU, cores, RAM, OS]; Python 3.12; stdlib only; workers = CPU count; rules only (LLM latency excluded); synthetic calls of about 8 turns.
- 100,000 calls in 7.7 s = 12,972 calls/s, which is 11,208x the 1.16 calls/s that 100k/day needs. Audit p99 is 2,705 µs.
- Synthetic precision/recall is 1.000 by construction (same author wrote generator and rules): it validates the pipeline and hard negatives only.
- Adversarial suite: 109/116 exact, 0 unexpected failures, 0 false alarms. The other 7 are documented silent misses: keyword-free OTP ask, keyword-free opt-out, agent confirming a wrong customer amount, spoken amount without unit, typo in "guarantee", promise by implication, implicit escalation.

## 7. Trade-Off Analysis & Scalability Limits
- Regex is fast and explainable but misses typos and implication (remedy: `--semantic-rate`). Trusting customer-stated numbers costs recall.
- At 10x (1M calls/day, about 12 calls/s) the rules are not the bottleneck. Bottlenecks and fixes:
  - SQLite: single writer, full transcripts. Move to Kafka plus batch writers into Postgres/ClickHouse.
  - LLM adjudication cost and latency: cache, sample, async workers with rate limits.
  - Static dashboard (1,500 calls max): replace with a paged API.

## 8. AI Assistance Audit Log
Tools: Claude (Anthropic) for design and code; VS Code; [list any other AI tools you used].
Flaws found and fixed:
1. "It's 100 percent approved" was flagged as a wrong interest rate. Diagnosis: the rate regex matched any "N percent". Fix: ignore 100 (an idiom, not a rate).
2. The agent echoing a customer amount given without a currency word ("pay 3000 on Friday") was flagged as a wrong fact, because only rupee-suffixed customer numbers were allowed. Fix: all customer-stated numbers are allowed.
3. The generator's wrong amount (due + 700) could equal due + min_due, a sum the rule accepts, causing phantom misses. Caught in review. Fix: non-colliding offsets.
