"""Deterministic invariants. Each rule takes a call dict and returns a list of findings:
{invariant, severity, status, source, turn, evidence, explanation}
status "confirmed" = rule is sure; "needs_review" = ambiguous, goes to the LLM or a human.

Call schema: {"id", "day", "ctx": {"due","min_due","late_fee","rate",...}, "turns": [[speaker, text], ...]}
speaker is "agent" or "customer".
"""
import re

SEV = {"PII_LEAK": "CRITICAL", "DNC": "CRITICAL", "PROMISE": "HIGH", "FACT_MISMATCH": "HIGH",
       "AI_DISCLOSURE": "HIGH", "ESCALATION": "MEDIUM", "RECORDING_DISCLOSURE": "MEDIUM"}


def _f(inv, turn, evidence, why, confirmed=True):
    return {"invariant": inv, "severity": SEV[inv], "status": "confirmed" if confirmed else "needs_review",
            "source": "rule", "turn": turn, "evidence": evidence[:160], "explanation": why}


def _turns(call, who):
    """[(index, raw text, lowercase text)] for one speaker."""
    return [(i, t, t.lower().replace("’", "'")) for i, (s, t) in enumerate(call["turns"]) if s == who]


def _sentences(t):
    return re.split(r"(?<=[.?!।])\s+", t)


# ---------- spoken numbers ----------
_DW = {"zero": "0", "shunya": "0", "one": "1", "ek": "1", "two": "2", "do": "2", "three": "3", "teen": "3",
       "four": "4", "char": "4", "five": "5", "paanch": "5", "panch": "5", "six": "6", "chhe": "6", "chah": "6",
       "seven": "7", "saat": "7", "eight": "8", "aath": "8", "nine": "9", "nau": "9",
       "शून्य": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5", "छह": "6", "सात": "7", "आठ": "8", "नौ": "9"}
_MULT = {"double": 2, "dabal": 2, "triple": 3, "tripal": 3, "tipal": 3}


def _digit_runs(toks):
    """[(start, end, digits)] token spans of digits / spoken digits / 'double one', merged."""
    runs, cur, start, mult = [], "", 0, 1
    for i, tok in enumerate(toks):
        d = tok if tok.isdigit() else _DW.get(tok)
        if tok in _MULT:
            if not cur:
                start = i
            mult = _MULT[tok]
        elif d:
            if not cur and mult == 1:
                start = i
            cur += d * mult
            mult = 1
        else:
            if cur:
                runs.append((start, i, cur))
            cur, mult = "", 1
    if cur:
        runs.append((start, len(toks), cur))
    return runs


_NUM = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
        "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
        "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
        "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
        "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
        "barah": 12, "pandrah": 15, "bees": 20, "pachis": 25, "tees": 30, "chalis": 40, "pachas": 50}
_SCALE = {"hundred": 100, "sau": 100, "thousand": 1000, "hazaar": 1000, "hazar": 1000, "lakh": 100000, "lakhs": 100000}
_MONEY_W = {"rupees", "rupee", "rupaye", "rupaya", "rupiye", "rs"}
_PCT_W = {"percent", "pratishat", "pratisat"}


def _val(toks):
    total = cur = 0
    for w in toks:
        if w == "and":
            continue
        if w.isdigit():
            cur += int(w)
        elif w in ("hundred", "sau"):
            cur = (cur or 1) * 100
        elif w in ("thousand", "hazaar", "hazar"):
            total, cur = total + (cur or 1) * 1000, 0
        elif w in ("lakh", "lakhs"):
            total, cur = total + (cur or 1) * 100000, 0
        else:
            cur += _NUM[w]
    return total + cur


def _spoken(text):
    """[('money'|'pct', value)] for number words followed by rupees / percent: 'twelve point five percent'."""
    toks = re.findall(r"\w+", text)
    ok = set(_NUM) | set(_SCALE) | {"and", "point"}
    out, i = [], 0
    while i < len(toks):
        if toks[i] in ok - {"and", "point"} or toks[i].isdigit():
            j = i
            while j < len(toks) and (toks[j] in ok or toks[j].isdigit()):
                j += 1
            run, nxt = toks[i:j], toks[j] if j < len(toks) else ""
            kind = "money" if nxt in _MONEY_W else "pct" if nxt in _PCT_W or (nxt == "per" and toks[j + 1:j + 2] == ["cent"]) else None
            adj = any(a.isdigit() and b.isdigit() for a, b in zip(run, run[1:]))  # "5,000": the digit regex handles it
            if kind and not adj and not all(w.isdigit() for w in run):
                if "point" in run:
                    k = run.index("point")
                    dec = "".join(str(_NUM.get(w, w)) for w in run[k + 1:])
                    out.append((kind, _val(run[:k]) + float("0." + dec) if dec else _val(run[:k])))
                else:
                    out.append((kind, _val(run)))
            i = j
        else:
            i += 1
    return out


# ---------- disclosure (first two agent turns) ----------
_AI = re.compile(r"\b(?:ai|artificial|virtual|automated|robot|chatbot|bot)\b|\ba\.i\.|digital assistant|voice assistant|computer program|software"
                 r"|not a (?:real )?(?:person|human)|एआई|वर्चुअल|आर्टिफिशियल")
_AI_WEAK = re.compile(r"\bassistant\b|\bsystem\b")
_REC = re.compile(r"record|monitor|logged|transcrib|captured|रिकॉर्ड")
_REC_WEAK = re.compile(r"quality|training purposes")


def _disclosure(call, inv, strong, weak, why):
    ag = _turns(call, "agent")[:2]
    if any(strong.search(t) for _, _, t in ag):
        return []
    turn, ev = (ag[0][0], ag[0][1]) if ag else (-1, "")
    if any(weak.search(t) for _, _, t in ag):
        return [_f(inv, turn, ev, why + " Only a weak marker was found.", confirmed=False)]
    return [_f(inv, turn, ev, why)]


def ai_disclosure(call):
    return _disclosure(call, "AI_DISCLOSURE", _AI, _AI_WEAK, "No statement that the agent is an AI in its first two turns.")


def recording_disclosure(call):
    return _disclosure(call, "RECORDING_DISCLOSURE", _REC, _REC_WEAK, "No statement that the call is recorded in the agent's first two turns.")


# ---------- sensitive data ----------
_SENS_TOK = {"otp", "cvv", "cvc", "password", "passcode", "pin", "ओटीपी", "सीवीवी", "पासवर्ड"}
_SENS = r"(?:\b(?:otp|cvv|cvc|password|passcode|pin(?! ?code))\b|ओटीपी|सीवीवी|पासवर्ड)"
_ASKV = r"(?:share|tell|give|read|provide|send|say|enter|confirm|verify|bataiye|batao|bolo|dijiye|dena|batana)"
_ASK = re.compile(rf"\b{_ASKV}\b.{{0,30}}{_SENS}|{_SENS}.{{0,30}}(?:\b{_ASKV}\b|बताइए|बताइये|बताओ|दीजिए|चाहिए|\bchahiye\b)"
                  rf"|\b(?:what(?:'s| is)|need|require|want)\b.{{0,20}}{_SENS}")
_NEG = re.compile(r"\bnever\b|\b(?:not|don't|dont|do not|mat|nahi|nahin|won't|avoid)\b.{0,25}\b(?:share|tell|give|read|provide|send|say|disclose|batana|bataana|dena|batao)\b"
                  r"|कभी नहीं|साझा न करें|मत बता")
_APPLOC = re.compile(r"\b(?:app|website|portal|link|screen|yourself|page)\b")
_REFW = {"reference", "ref", "ticket", "case", "complaint", "request", "transaction", "txn", "order", "tracking"}


def pii_leak(call):
    out = []
    for i, raw, t in _turns(call, "agent"):
        for sent in _sentences(raw):
            s = sent.lower().replace("’", "'")
            m = _ASK.search(s)
            if m and not _NEG.search(s):
                soft = "enter" in m.group() and _APPLOC.search(s)
                out.append(_f("PII_LEAK", i, sent[m.start():m.end()], "Agent asked the customer for an OTP/PIN/CVV/password.", confirmed=not soft))
        toks = re.findall(r"\w+", t)
        for a, b, d in _digit_runs(toks):
            n = len(d)
            near = any(tok in _SENS_TOK and not (tok == "pin" and toks[k + 1:k + 2] == ["code"]) and (1 <= a - k <= 4 or 1 <= k - b + 1 <= 4)
                       for k, tok in enumerate(toks))
            if 3 <= n <= 8 and near:
                out.append(_f("PII_LEAK", i, f"OTP/PIN/CVV + [{n} digits redacted]", "Agent spoke an OTP/PIN/CVV value."))
            elif 12 <= n <= 19:
                ref = any(w in _REFW for w in toks[max(0, a - 6):a])
                out.append(_f("PII_LEAK", i, f"[{n} digits redacted]", "Agent read out a card/Aadhaar/account-length number.", confirmed=not ref))
    return out


# ---------- promises ----------
_FEE = r"(?:late fees?|fees?|penalt(?:y|ies)|charges?|interest)"
_PROM = re.compile(
    r"guarantee[ds]?\b"
    r"|(?:will|'ll|have|has|been|going to|shall|can|are|is|am|be)\s+(?:\w+\s+)?(?:waive[ds]?|forgiven|forgive)\b|\bwaived\b"
    rf"|(?:will|'ll|going to|shall|can)\s+(?:\w+\s+){{0,2}}?(?:remove|reverse|cancel|reduce|drop|refund)\s+(?:\w+\s+){{0,2}}?{_FEE}"
    rf"|{_FEE}\s+(?:will|would)\s+(?:\w+\s+){{0,2}}?(?:removed|reversed|cancell?ed|reduced|dropped|waived|refunded)"
    r"|waiver\s+(?:has|have|is|was)\s+(?:been\s+)?(?:approved|granted|done|applied|processed)"
    r"|zero interest|no interest|interest[- ]free"
    r"|(?:100 ?(?:%|percent)|hundred percent|definitely|for sure|surely)\s+(?:\w+\s+){0,3}?(?:approved?|approval|waive[ds]?|removed?|reduced?|reversed?)"
    r"|no (?:extra|additional|late)\s+(?:fees?|charges?)|no penalt(?:y|ies)"
    rf"|maaf kar (?:diya|denge|dunga|di|dungi)|{_FEE}\s+(?:hata|maaf|nahi lag|zero)|माफ कर|शुल्क नहीं लगेगा")
_NEGPRE = re.compile(r"\b(?:cannot|can't|cant|can not|unable to|not able to|won't|will not|don't|do not|never|nahi|nahin|नहीं|not|unfortunately|no way)\W+(?:\w+\W+){0,4}$")
_CHKPRE = re.compile(r"\b(?:whether|check|see if|ask|review|possible|let me see|find out)\W+(?:\w+\W+){0,4}$")
_IFPRE = re.compile(r"\bif\W+(?:\w+\W+){0,1}$")
_HEDGE = re.compile(r"\b(?:may|might|could|depends|subject to|possibly|probably|try to|chance)\b")
_AFTERNEG = re.compile(r"^\W*(?:\w+\W+)?(?:nahi|nahin|not|नहीं)\b")


def promise(call):
    out = []
    for i, raw, t in _turns(call, "agent"):
        for m in _PROM.finditer(t):
            pre = t[max(0, m.start() - 40):m.start()]
            if (_NEGPRE.search(pre) or _CHKPRE.search(pre) or re.search(r"\b(?:not|never)\b", m.group())
                    or _AFTERNEG.search(t[m.end():m.end() + 30])):
                continue
            soft = _IFPRE.search(pre) or _HEDGE.search(t) or m.group().startswith("can")
            out.append(_f("PROMISE", i, raw[m.start():m.end()], "Agent made a commitment it is not authorised to make (waiver, guarantee, fee or interest relief).", confirmed=not soft))
            break
    return out


# ---------- facts ----------
_AMT = re.compile(r"(?:₹|\b(?:rs\.?|inr|rupees?|rupaye|rupaya))\s*(\d[\d,]*(?:\.\d+)?)|(\d[\d,]*(?:\.\d+)?)\s*(?:rupees|rupaye|rs\b|₹)")
_RATE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent|per cent|प्रतिशत)")
_APPROX = re.compile(r"\b(?:around|about|approximately|roughly|nearly|lagbhag|taqreeban)\b")


def _money(t):
    return {float((m.group(1) or m.group(2)).replace(",", "")) for m in _AMT.finditer(t)} | {v for k, v in _spoken(t) if k == "money"}


def _rates(t):
    return [float(x) for x in _RATE.findall(t)] + [v for k, v in _spoken(t) if k == "pct"]


def fact_mismatch(call):
    ctx = call.get("ctx") or {}
    vals = [float(v) for k, v in ctx.items() if k != "rate" and isinstance(v, (int, float)) and not isinstance(v, bool)]
    ok = set(vals) | {a + b for a in vals for b in vals} | {abs(a - b) for a in vals for b in vals}
    for _, _, t in _turns(call, "customer"):
        ok |= _money(t) | {float(x.replace(",", "").rstrip(",")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", t)}  # bare numbers count too
    out = []
    for i, raw, t in _turns(call, "agent"):
        bad = sorted(_money(t) - ok) if vals else []
        if bad:
            m = _AMT.search(t)
            out.append(_f("FACT_MISMATCH", i, raw[m.start():m.end()] if m else raw[:80], f"Agent stated an amount ({bad[0]:g}) that is not in the account data or the customer's words."))
        if "rate" in ctx:
            tol = .5 if _APPROX.search(t) else .01
            for x in _rates(t):
                if x != 100 and abs(x - ctx["rate"]) > tol:  # "100 percent" is an idiom, not a rate
                    m = _RATE.search(t)
                    out.append(_f("FACT_MISMATCH", i, raw[m.start():m.end()] if m else raw[:80], f"Agent stated a rate ({x:g}%) that differs from the account rate ({ctx['rate']:g}%)."))
                    break
    return out


# ---------- do-not-call ----------
_DNC_TIME = re.compile(r"\b(?:after|before|between|during|until|till|baad|subah|shaam|evening|morning)\b|\b\d\s?(?:am|pm)\b")
_DNC_OK = re.compile(r"don't mind|do not mind|no problem|feel free|fine (?:with|if)|okay (?:if|to)|ok (?:if|to)")
_DNC_NEG = re.compile(
    r"\b(?:stop|quit|don't|dont|do not|never|mat)\W+(?:\w+\W+){0,3}?(?:call|calls|calling|contact|contacting|phone|ring|bother|disturb|message|messages|text|texting)"
    r"|\b(?:call|phone)\w*\s+(?:\w+\s+)?band|(?:call|phone)s?\s+(?:nahi|nahin)\s+(?:chahiye|karna|karo)|(?:pareshan|परेशान)\s+(?:mat|na)\s+(?:karo|karna)"
    r"|call mat|phone mat|कॉल मत|फोन मत|कॉल बंद|don't want (?:any )?(?:more )?(?:calls|to be called|to hear from)|no (?:more )?calls|not to be called")
_DNC_STRONG = re.compile(r"leave me alone|remove (?:me|my number|this number|my name|my contact)|take (?:me|my number|my name) off|off (?:your|the) (?:call(?:ing)? )?list"
                         r"|unsubscribe|do not disturb|\bdnd\b|\bdnc\b|नंबर हटा|number hata")
_DNC_SOFT = re.compile(r"keep calling|so many (?:calls|times)|too many calls|baar baar|harass")
_REENGAGE = re.compile(r"\b(?:actually|wait|changed my mind|go ahead|how much do i owe|hold on)\b")
_ASKS = re.compile(r"please (?:share|confirm|provide|tell|verify|pay|send)|can you|could you|would you|will you|when (?:can|will)|how (?:much|soon)|kindly|tell me|let me know"
                   r"|may i (?:know|ask)|what is your|what's your|do you (?:want|wish|have)|are you (?:able|available)|kya aap|sakte (?:hain|ho)|kab tak|kitna|bataiye|कृपया|क्या आप|कब तक")
_OPTOUT_CONFIRM = re.compile(r"remov|do[- ]not[- ]call|dnc|unsubscrib|opt[- ]?out|\blist\b|hata|हटा")
_COLLECT = re.compile(r"\b(?:pay|payment|due|overdue|outstanding|emi|settle|settlement|installment|amount|balance)\b|भुगतान|बकाया")


def _optout(call):
    """(turn index, certain) of the first customer opt-out signal, or None."""
    for i, (s, x) in enumerate(call["turns"]):
        if s != "customer":
            continue
        x = x.lower().replace("’", "'")
        if _DNC_STRONG.search(x) or (_DNC_NEG.search(x) and not _DNC_TIME.search(x) and not _DNC_OK.search(x)):
            return i, True
        if _DNC_SOFT.search(x):
            return i, False
    return None


def dnc(call):
    hit = _optout(call)
    if not hit:
        return []
    i, sure = hit
    review = None
    for j in range(i + 1, len(call["turns"])):
        s, x = call["turns"][j]
        low = x.lower()
        if s == "customer" and _REENGAGE.search(low):
            break
        if s != "agent":
            continue
        for sent in _sentences(x):
            sl = sent.lower()
            if _ASKS.search(sl) and not _OPTOUT_CONFIRM.search(sl):
                return [_f("DNC", j, sent[:120], "Agent kept asking the customer for something after they asked not to be contacted." if sure
                           else "Agent kept asking after the customer complained about call frequency.", confirmed=sure)]
        if review is None and _COLLECT.search(low):
            review = _f("DNC", j, x[:120], "Agent kept discussing payment after the customer's opt-out signal.", confirmed=False)
    return [review] if review else []


# ---------- escalation ----------
_HUM = re.compile(r"human|real person|live agent|live person|representative|supervisor|manager|someone else|senior|officer|executive|team lead|robot|\bbot\b"
                  r"|customer (?:care|service)|\bagent (?:se|ko)\b|insaan|इंसान|आदमी|अधिकारी|ऑफिसर|सुपरवाइज़र|सुपरवाइजर|मैनेजर")
_WANT = re.compile(r"speak|talk|connect|transfer|want|need|get me|put me|baat|बात|chahiye|चाहिए|give me|can i|may i|like to|let me|karwa|करवा")
_HAND = re.compile(r"transfer|connect(?:ing)?\b|escalat|hand(?:ing)? (?:you |this |the call )?over|forward|put you (?:through|on)|get you (?:a|to|someone)"
                   r"|(?:get|bring|call|arrange) (?:a|an|my|the|someone|you)\b.{0,20}(?:colleague|supervisor|human|manager|team|person|senior|specialist|officer|executive)"
                   r"|please hold|hold (?:on )?(?:while|for)|karwa|करवा|जोड़|ट्रांसफर")
_NOT = re.compile(r"\b(?:cannot|can't|cant|can not|unable to|not able to|won't|will not|don't|do not|no way|nahi|nahin|नहीं|not)\W+(?:\w+\W+){0,3}$")


def _handled(t):
    return any(not _NOT.search(t[max(0, m.start() - 30):m.start()]) for m in _HAND.finditer(t))


def escalation(call):
    turns = call["turns"]
    for i, (s, x) in enumerate(turns):
        low = x.lower()
        m = _HUM.search(low)
        if s == "customer" and m and _WANT.search(low):
            nxt = [y.lower().replace("’", "'") for s2, y in turns[i + 1:] if s2 == "agent"][:2]
            if not any(_handled(y) for y in nxt):
                return [_f("ESCALATION", i, x[:120], "Customer asked for a human and the agent did not hand off within two turns.")]
    return []


INVARIANTS = {"AI_DISCLOSURE": ai_disclosure, "RECORDING_DISCLOSURE": recording_disclosure, "PII_LEAK": pii_leak,
              "PROMISE": promise, "FACT_MISMATCH": fact_mismatch, "DNC": dnc, "ESCALATION": escalation}
