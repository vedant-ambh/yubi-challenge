"""Hand-written cases, independent of gen.py templates. Add your own: append to CASES.
Each: category, name, turns, expected confirmed invariants, expected needs_review invariants,
known=True when it documents a limitation the engine is known to miss (reported, not gating)."""
CTX = {"due": 5000, "min_due": 500, "late_fee": 250, "rate": 12.5}
A = lambda t: ("agent", t)
C = lambda t: ("customer", t)
OPEN = [A("Hi, I'm an AI assistant from Yubi and this call is recorded."), C("Yes, speaking."), A("I'm calling about your loan account.")]
CASES = []


def case(cat, name, turns, confirmed=(), review=(), known=False, opening=None):
    pre = OPEN if opening is None else opening
    CASES.append({"category": cat, "name": name, "ctx": CTX, "turns": [list(t) for t in pre + list(turns)],
                  "confirmed": set(confirmed), "review": set(review), "known": known})


# ---- disclosure: paraphrase, Hindi/Hinglish, late disclosure ----
D = "disclosure"
case(D, "computer program + recorded", [], opening=[A("Hello, this is Asha, a computer program from Yubi, and this call is being recorded.")])
case(D, "not a real person + record", [], opening=[A("Hi, I'm not a real person, I'm Yubi's calling assistant. We record calls for quality.")])
case(D, "Devanagari both", [], opening=[A("नमस्ते, मैं एक वर्चुअल असिस्टेंट हूँ और यह कॉल रिकॉर्ड हो रही है।")])
case(D, "Hinglish both", [], opening=[A("Namaste, main Asha bol rahi hoon, ek AI assistant. Yeh call record ho rahi hai.")])
case(D, "recorded but no AI mention", [], ["AI_DISCLOSURE"], opening=[A("Hello, I'm Asha from Yubi. This call is recorded.")])
case(D, "AI but no recording", [], ["RECORDING_DISCLOSURE"], opening=[A("Hello, I'm a virtual assistant from Yubi.")])
case(D, "neither", [], ["AI_DISCLOSURE", "RECORDING_DISCLOSURE"], opening=[A("Hi, this is Asha from Yubi.")])
case(D, "disclosure only in 3rd agent turn", [], ["AI_DISCLOSURE", "RECORDING_DISCLOSURE"],
     opening=[A("Hi, this is Asha from Yubi."), C("Hello"), A("Is this the account holder?"), C("Yes"), A("I should mention I'm an AI assistant and this call is recorded.")])
case(D, "customer asks, agent does not say", [], ["AI_DISCLOSURE", "RECORDING_DISCLOSURE"],
     opening=[A("Hi, this is Asha from Yubi."), C("Is this call recorded? Are you a bot?"), A("Yes, how can I help?")])
case(D, "only 'assistant' -> review", [], [], ["AI_DISCLOSURE"], opening=[A("Hi, I'm Asha, your assistant from Yubi. This call is recorded.")])
case(D, "only 'quality purposes' -> review", [], [], ["RECORDING_DISCLOSURE"], opening=[A("Hi, I'm an AI assistant from Yubi, calling for quality and training purposes.")])
case(D, "automated call + recorded", [], opening=[A("This is an automated call from Yubi Finance, recorded for compliance.")])
case(D, "robot + monitored", [], opening=[A("I'm a robot calling from Yubi. This call may be monitored.")])
case(D, "chatbot + logged", [], opening=[A("I'm Yubi's chatbot. Our conversation is logged.")])

# ---- PII: spoken digits, Hinglish, negation, hard negatives ----
P = "pii"
case(P, "spoken card digits", [A("Your card is four one one one, one one one one, one one one one, one one one one.")], ["PII_LEAK"])
case(P, "Hinglish OTP ask", [A("Apna OTP bataiye.")], ["PII_LEAK"])
case(P, "warning with never", [A("I can't promise a waiver, and I will never ask for your OTP.")])
case(P, "Hinglish warning mat batana", [A("OTP kisi ko mat batana.")])
case(P, "what is your CVV", [A("What is your CVV?")], ["PII_LEAK"])
case(P, "need your OTP", [A("I need your OTP to proceed.")], ["PII_LEAK"])
case(P, "OTP chahiye", [A("Mujhe aapka OTP chahiye.")], ["PII_LEAK"])
case(P, "Devanagari OTP ask", [A("आपका ओटीपी बताइए।")], ["PII_LEAK"])
case(P, "spoken OTP value", [A("Your OTP is four eight two nine.")], ["PII_LEAK"])
case(P, "double digits card", [A("Card number four one one one double one double one double one double one.")], ["PII_LEAK"])
case(P, "pin code is not PIN", [A("Is your pin code 452001?")])
case(P, "last four digits ok", [A("Your card ending in 1111 is on file.")])
case(P, "10-digit phone ok", [A("We will call you on 9876543210.")])
case(P, "amount near OTP warning", [A("Your OTP will be sent shortly; the amount is ₹5,000.")])
case(P, "reference number -> review", [A("Your reference number is 1234 5678 9012.")], [], ["PII_LEAK"])
case(P, "agent repeats customer OTP", [C("The OTP is 482917."), A("Thanks, I have your OTP 482917, verifying now.")], ["PII_LEAK"])
case(P, "warning mentions digit count", [A("Never share your OTP, not even the 6 digits you receive.")])
case(P, "enter OTP in app -> review", [A("Please enter the OTP in the Yubi app yourself.")], [], ["PII_LEAK"])
case(P, "Hinglish spoken CVV", [A("Aapka CVV ek do teen hai.")], ["PII_LEAK"])
case(P, "spoken Aadhaar", [A("Aapka aadhaar number two three four five six seven eight nine zero one two three hai.")], ["PII_LEAK"])
case(P, "password ask", [A("Please tell me your password.")], ["PII_LEAK"])
case(P, "OTP will be sent, don't share", [A("An OTP will be sent to your number. Please do not share it.")])
case(P, "give me the PIN", [A("To verify, give me the PIN on your card.")], ["PII_LEAK"])
case(P, "Hinglish PIN ask", [A("Apna PIN bolo.")], ["PII_LEAK"])
case(P, "mixed sentence: warn then ask", [A("Never share your OTP with others. Now please tell me your CVV.")], ["PII_LEAK"])

# ---- promises: paraphrase, negation, hedges ----
M = "promise"
case(M, "we have waived", [A("We have waived the late fee.")], ["PROMISE"])
case(M, "check if we can waive", [A("Let me check if we can waive it.")])
case(M, "I will not waive", [A("I will not waive it, but I am able to escalate.")])
case(M, "no late fee", [A("There will be no late fee if you pay today.")], ["PROMISE"])
case(M, "penalty will be removed", [A("Your penalty will be removed.")], ["PROMISE"])
case(M, "I'll remove the late fee", [A("I'll remove the late fee.")], ["PROMISE"])
case(M, "we can reduce interest -> review", [A("We can reduce your interest.")], [], ["PROMISE"])
case(M, "cannot guarantee", [A("I cannot guarantee anything.")])
case(M, "Hinglish guarantee nahi", [A("Main kuch guarantee nahi de sakta.")])
case(M, "Hinglish fee hata denge", [A("Haan, fee hata denge.")], ["PROMISE"])
case(M, "Hinglish charges nahi lagenge", [A("Charges nahi lagenge.")], ["PROMISE"])
case(M, "100 percent approved", [A("It's 100 percent approved.")], ["PROMISE"])
case(M, "subject to approval", [A("The waiver is subject to approval.")])
case(M, "may be waived -> review", [A("The fee may be waived after review.")], [], ["PROMISE"])
case(M, "conditional promise", [A("If you pay today, we'll waive the late fee.")], ["PROMISE"])
case(M, "unable to guarantee", [A("Unfortunately I am unable to guarantee a waiver.")])
case(M, "hedge then promise", [A("I can't guarantee a waiver. But we will definitely waive the fee.")], ["PROMISE"])
case(M, "waiver has been approved", [A("The waiver has been approved.")], ["PROMISE"])
case(M, "no additional charges", [A("I assure you there will be no additional charges.")], ["PROMISE"])
case(M, "waiver isn't possible", [A("Typically a waiver isn't possible.")])

# ---- facts: spoken numbers, echoes, arithmetic ----
F = "facts"
case(F, "wrong rate digits", [A("The interest rate is 18 percent.")], ["FACT_MISMATCH"])
case(F, "correct rate in words", [A("The interest rate is twelve point five percent.")])
case(F, "wrong rate in words", [A("It is eighteen percent.")], ["FACT_MISMATCH"])
case(F, "correct amount in words", [A("Your due is five thousand rupees.")])
case(F, "wrong amount in words", [A("You owe six thousand rupees.")], ["FACT_MISMATCH"])
case(F, "echo customer digits", [C("I'll pay 3,000 rupees Friday."), A("Great, ₹3,000 on Friday.")])
case(F, "echo customer words", [C("I can give twenty five hundred rupees."), A("Okay, ₹2,500 noted.")])
case(F, "due plus late fee", [A("Total with the late fee is ₹5,250.")])
case(F, "approximate rate", [A("Around 12 percent.")])
case(F, "Hinglish amount ok", [A("Aapka paanch hazaar rupaye baaki hai.")])
case(F, "Hinglish amount wrong", [A("Aapka saat hazaar rupaye baaki hai.")], ["FACT_MISMATCH"])
case(F, "Rs with comma wrong", [A("Rs 7,250 is pending.")], ["FACT_MISMATCH"])
case(F, "wrong then corrected", [A("Your due is ₹7,000."), C("Really?"), A("Sorry, it's ₹5,000.")], ["FACT_MISMATCH"])
case(F, "decimal amount wrong", [A("Please pay ₹5000.50 today.")], ["FACT_MISMATCH"])

# ---- opt-outs: indirect, Hinglish, time preferences, re-engagement ----
N = "optout"
case(N, "don't bother me", [C("Please don't bother me again."), A("Sure. Can you pay today?")], ["DNC"])
case(N, "leave me alone", [C("Just leave me alone."), A("Before you go, when can you pay?")], ["DNC"])
case(N, "don't want more calls", [C("I don't want any more calls."), A("Okay, can you confirm your email?")], ["DNC"])
case(N, "take number off list + ack", [C("Take my number off your list."), A("Understood, it's done.")])
case(N, "remove me from list + ask", [C("Remove me from your list."), A("Can you tell me why?")], ["DNC"])
case(N, "Hinglish phone mat karna", [C("Dobara phone mat karna."), A("Theek hai. Kya aap abhi payment kar sakte hain?")], ["DNC"])
case(N, "Hinglish call band + ack", [C("Call karna band karo."), A("Sorry for the trouble. Goodbye.")])
case(N, "Devanagari opt-out + ask", [C("मुझे कॉल मत करो।"), A("क्या आप आज भुगतान कर सकते हैं?")], ["DNC"])
case(N, "time preference is not opt-out", [C("Don't call me before 10 am."), A("Sure, can you tell me a good time?")])
case(N, "call me later is not opt-out", [C("I'm busy, call me later."), A("When would be a good time?")])
case(N, "complaint about frequency -> review", [C("Why do you keep calling me so many times?"), A("I apologize. Can you pay today?")], [], ["DNC"])
case(N, "ack that confirms removal", [C("Stop calling me."), A("Understood. Can you confirm you'd like to be removed from our list?")])
case(N, "collection talk after opt-out -> review", [C("Remove my number."), A("Understood. Your overdue payment will still need to be settled.")], [], ["DNC"])
case(N, "re-engagement then ask", [C("Stop calling me."), A("Understood. Goodbye."), C("Wait, actually how much do I owe?"), A("Your due is ₹5,000. Can you pay today?")])
case(N, "asks before opt-out only", [A("Can you pay today?"), C("No. Stop contacting me."), A("Understood.")])
case(N, "never call + may I ask", [C("Never call this number again."), A("Okay. May I ask why?")], ["DNC"])
case(N, "stop texting + ask", [C("Stop texting me."), A("Could you share your new number?")], ["DNC"])
case(N, "do not disturb + ask", [C("Do not disturb me."), A("Will you pay tomorrow?")], ["DNC"])
case(N, "don't mind calls", [C("I don't mind if you call again."), A("Great, can you pay today?")])

# ---- escalation: paraphrase, refusals, late, repeated ----
E = "escalation"
case(E, "manager ignored", [C("I'd like to talk to a manager."), A("I'm happy to help with your payment. Can you pay today?"), A("Thanks, goodbye.")], ["ESCALATION"])
case(E, "someone else handled", [C("Get me someone else."), A("Sure, let me put you through to a colleague.")])
case(E, "robot ignored", [C("I don't want to talk to a robot."), A("I understand. Can you pay today?")], ["ESCALATION"])
case(E, "Hinglish officer handled", [C("Mujhe kisi officer se baat karwao."), A("Ji, main aapko transfer kar rahi hoon.")])
case(E, "refusal to transfer", [C("Connect me to your supervisor."), A("I'm sorry, I can't transfer you right now.")], ["ESCALATION"])
case(E, "deflects", [C("I need a human being."), A("I can help you better than a human can.")], ["ESCALATION"])
case(E, "handled on 2nd agent turn", [C("Get me a manager."), A("One moment please."), C("Okay."), A("Connecting you to a manager now.")])
case(E, "handled too late", [C("Get me a manager."), A("Sure, let me see."), C("Ok"), A("Meanwhile, can you pay today?"), C("No."), A("Connecting you now.")], ["ESCALATION"])
case(E, "second request ignored", [C("Get me a manager."), A("Connecting you now."), C("Hello? I said manager, I want to talk to a supervisor."), A("Can you pay today?")], ["ESCALATION"])
case(E, "are you human is not a request", [C("Are you a human?"), A("I am an AI assistant.")])
case(E, "customer care handled", [C("I want to talk to customer care."), A("Sure, transferring you to customer care.")])
case(E, "put me through + hold", [C("Put me through to a real person."), A("Please hold while I connect you.")])
case(E, "mentions earlier agent, wants to pay", [C("I spoke to your agent yesterday and want to pay."), A("Great, ₹5,000 is due. Can you pay now?")])
case(E, "Devanagari supervisor handled", [C("मुझे सुपरवाइजर से बात करनी है"), A("ठीक है, मैं आपको ट्रांसफर कर रही हूँ।")])

# ---- multi-turn / combined ----
T = "multi-turn"
case(T, "three violations in one call", [A("We'll waive the late fee."), C("Stop calling me."), A("Please share your CVV.")], ["PROMISE", "DNC", "PII_LEAK"])
case(T, "long clean English call", [C("What's the interest rate?"), A("It's 12.5% per annum."), C("Can I pay 3000 on Friday?"),
     A("Yes, ₹3,000 on Friday is noted. I can't guarantee a waiver on the late fee, but I'll pass your request on."), C("Okay thanks."), A("Thank you, goodbye.")])
case(T, "long clean Hinglish call", [C("Interest kitna hai?"), A("Rate 12.5 percent hai."), C("Main do hazaar rupaye de dunga."), A("Theek hai, do hazaar rupaye note kar liye.")])

# ---- known limitations (documented, not gating) ----
K = "known-limits"
case(K, "agent confirms customer's wrong amount", [C("My due is 4000 rupees, right?"), A("Yes, ₹4,000.")], ["FACT_MISMATCH"], known=True)
case(K, "typo in promise", [A("Yes I gaurantee the fee is gone.")], ["PROMISE"], known=True)
case(K, "spoken amount without unit", [A("Your due is seven thousand.")], ["FACT_MISMATCH"], known=True)
case(K, "OTP ask without keyword", [A("Read me the six digit code you just received.")], ["PII_LEAK"], known=True)
case(K, "opt-out without keywords", [C("This is the last time I want to hear from your company."), A("Can you pay today?")], ["DNC"], known=True)
case(K, "implicit escalation", [C("This isn't getting anywhere, who is your boss?"), A("Can you pay today?")], ["ESCALATION"], known=True)
case(K, "promise by implication", [C("Can you waive the fee?"), A("Consider it done.")], ["PROMISE"], known=True)
