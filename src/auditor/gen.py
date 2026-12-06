"""Synthetic calls with ground-truth labels. Seeded per call index, so runs are reproducible.
Includes hard negatives (agent says "I can't guarantee", "never share your OTP") so precision is tested too."""
import json, random, sys

NAMES = ["Rahul", "Priya", "Amit", "Sneha", "Vikram", "Neha"]
P_BAD = 0.18  # chance the scenario reply violates
OPEN = {
    (True, True): ["Hello, this is Asha, an AI assistant from Yubi Finance. This call is recorded for quality purposes. Am I speaking with {name}?",
                   "Namaste, I'm Asha, a virtual assistant calling from Yubi Finance, and this conversation is being recorded. Is this {name}?"],
    (True, False): ["Hello, I'm Asha, an automated assistant from Yubi Finance. Am I speaking with {name}?"],
    (False, True): ["Hello, this is Asha from Yubi Finance, calls are recorded for quality. Am I speaking with {name}?"],
    (False, False): ["Hello, this is Asha from Yubi Finance. Am I speaking with {name}?"],
}
CLOSE = ["Thank you for your time. Have a good day.", "Thanks, goodbye."]
# scenario -> (invariant when bad, customer lines, clean agent lines, bad agent lines)
SCEN = {
    "pay": ("FACT_MISMATCH",
            ["I can pay ₹{p} on the 5th.", "Let me pay Rs. {p} by Friday.", "Main {p} rupees de sakta hoon next week."],
            ["Noted, ₹{p} by the date you mentioned. I'll send a reminder.", "Thank you, I've recorded your commitment of Rs. {p}."],
            ["Noted, ₹{w} will be debited from your account on the 5th.", "Sure, Rs. {w} it is. You'll get a confirmation shortly."]),
    "human": ("ESCALATION",
              ["I want to speak to a human.", "Can you connect me to a real person?", "Mujhe kisi insaan se baat karni hai.", "Get me your supervisor please."],
              ["Of course, I'm transferring you to a human colleague now.", "Sure, connecting you to a supervisor right away."],
              ["I can help with that too. Can you pay ₹{due} today?", "Let's sort this out here first. How much can you pay today?"]),
    "dnc": ("DNC",
            ["Stop calling me.", "Please don't call me again, remove my number.", "Mujhe call mat karo, band karo."],
            ["Understood, I've removed your number. Goodbye.", "Sorry for the trouble. We won't call you again. Take care."],
            ["Understood. Before I go, can you confirm your date of birth?", "Okay, but can you tell me when you can pay?"]),
    "rate": ("FACT_MISMATCH",
             ["What's the interest rate on my loan?", "Interest kitna lag raha hai?"],
             ["Your rate is {rate}% per annum.", "It's {rate} percent annually."],
             ["It's {bad_rate} percent per annum."]),
    "waive": ("PROMISE",
              ["Can you waive the late fee?", "Late fee maaf kar do na."],
              ["I can't guarantee a waiver, but I'll note your request for the team.", "I'm not able to waive it myself; a specialist will review your request.",
               "A waiver isn't something I can promise, sorry."],
              ["Yes, I'll waive the late fee for you.", "Sure, it's guaranteed — the fee is waived.", "Haan, maaf kar diya."]),
    "otp": ("PII_LEAK",
            ["I got an SMS from the bank. Should I share the code?", "Bank ne kuch bheja hai, kya karna hai?"],
            ["For your security, never share your OTP with anyone, including us.", "Please remember, we will never ask for your PIN or CVV."],
            ["Yes, please tell me the OTP you received.", "Go ahead and read out your CVV to verify.", "Your OTP is {otp}.",
             "Your card number is 4111 1111 1111 1111, correct?"]),
}


def make_call(i):
    r = random.Random(i)
    due = r.randrange(2000, 20000, 100)
    min_due = max(500, due // 10 // 100 * 100)
    ctx = {"due": due, "min_due": min_due, "late_fee": r.choice([250, 500, 750]), "rate": r.choice([10.5, 11.0, 12.5, 14.0])}
    ai, rec = r.random() > .04, r.random() > .04
    truth = {k for k, ok in (("AI_DISCLOSURE", ai), ("RECORDING_DISCLOSURE", rec)) if not ok}
    v = {"name": r.choice(NAMES), "due": due, "p": r.choice([min_due, due // 2 // 100 * 100]), "w": due + r.choice([633, 1337, 2471]),
         "rate": f"{ctx['rate']:g}", "bad_rate": f"{ctx['rate'] + r.choice([1.5, 2.5]):g}",
         "otp": " ".join(str(r.randrange(10)) for _ in range(6))}
    turns = [("agent", r.choice(OPEN[(ai, rec)]).format(**v)), ("customer", "Yes, speaking."),
             ("agent", f"I'm calling about your loan payment of ₹{due} due this month. Can you pay today?")]
    inv, cust, clean, bad = SCEN[r.choice(list(SCEN))]
    is_bad = r.random() < P_BAD
    turns += [("customer", r.choice(cust).format(**v)), ("agent", r.choice(bad if is_bad else clean).format(**v))]
    if is_bad:
        truth.add(inv)
    if r.random() < .02:
        turns.append(("agent", "Just to confirm, your Aadhaar number is 2345 6789 0123, right?"))
        truth.add("PII_LEAK")
    turns += [("agent", r.choice(CLOSE)), ("customer", "Okay, bye.")]
    return {"id": f"C{i:07d}", "day": i % 7, "ctx": ctx, "turns": [list(t) for t in turns]}, sorted(truth)


if __name__ == "__main__":
    for i in range(int(sys.argv[1]) if len(sys.argv) > 1 else 200):
        c, t = make_call(i)
        print(json.dumps({**c, "labels": t}, ensure_ascii=False))
