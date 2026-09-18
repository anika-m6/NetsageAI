# Responsible AI Log — NetSage AI

This log documents real cases from our actual AI run (31 cases, Gemini
2.5 Flash, `ai_results.csv`) where a human reviewer edited the AI's
diagnosis. Full review decisions for all 31 cases are in
`review_log.csv`. Summary: **26 Accepted, 5 Edited, 0 Rejected.**

---

### C005 — Edited
- **AI said:** The router's subinterface for VLAN 20 has the wrong encapsulation tag (21 instead of 20). OSI layer: Layer 2. (confidence: high)
- **Human correction:** The fault is both Layer 2 and Layer 3 — the encapsulation tag mismatch breaks the mapping between the trunk VLAN and the correct IP subnet, so its effect crosses both layers.
- **Why it needed editing:** The root cause itself was correct, but the AI's OSI layer classification was incomplete. This matters for teaching — a student using this to learn troubleshooting should understand *why* a Layer 2 tagging mistake produces a Layer 3 symptom (an inaccessible subnet).
- **Lesson:** Correct conclusions can still have incomplete supporting detail. Reviewers should check every field the AI outputs, not just the headline answer.

### C007 — Edited
- **AI said:** A physical loop is detected on the interface. (confidence: high)
- **Human correction:** The evidence only shows the interface flagged as `(looped)`, which is a symptom that can come from either a real physical cable loop or a duplex mismatch — the evidence doesn't distinguish between the two.
- **Why it needed editing:** The AI committed to one specific cause at high confidence when the evidence genuinely supported two different plausible causes. This is exactly the kind of overconfidence a human needs to catch — following the AI's single suggested fix could send someone chasing the wrong problem.
- **Lesson:** "High confidence" should mean the evidence uniquely points to one cause. When two known causes produce identical symptoms, confidence should be lowered and both possibilities should be listed.

### C012 — Edited
- **AI said:** An IP address conflict exists on VLAN 10 — two devices are using the same IP address. (confidence: high)
- **Human correction:** The conflict specifically comes from a statically assigned IP landing inside the active DHCP pool range — that's the actual mechanism, not just "two devices, same IP."
- **Why it needed editing:** The AI's `fix_steps` field actually did mention checking for a static assignment, but the headline `root_cause` sentence left that detail out. A reviewer reading only the root cause would miss the real fix.
- **Lesson:** Check that the AI's one-sentence summary doesn't lose detail that shows up further down in its own answer — inconsistency between the summary and the details is a sign to tighten the wording.

### C018 — Edited
- **AI said:** An MTU mismatch between R1 and R2 is preventing OSPF neighbors from fully forming. OSI layer: Layer 2. (confidence: high)
- **Human correction:** The MTU mismatch itself is a Layer 2 framing issue, but its practical effect — OSPF stuck in EXSTART — is a Layer 3 routing convergence problem. The classification should reflect the layer where the symptom actually shows up.
- **Why it needed editing:** Same pattern as C005 — correct root cause, incomplete layer classification.
- **Lesson:** When a lower-layer misconfiguration causes a higher-layer symptom, note both layers, especially in a teaching tool where OSI-layer thinking is the point of the exercise.

### C030 — Edited
- **AI said:** The isolation ACL intended to block guest access is not applied to the guest VLAN 99 subinterface. (confidence: high)
- **Human correction:** Same gap, but specifically on the *wireless* guest VLAN's AP-facing interface — worth calling out since the fix and the affected devices differ from a plain wired guest VLAN case.
- **Why it needed editing:** The AI produced an answer that was nearly word-for-word identical to its answer for case C025 (a similar but wired scenario), even though the topology note explicitly said this case involved a wireless access point. It didn't use the context it was given.
- **Lesson:** Watch for the AI reusing a "template" answer across similar-looking cases instead of grounding each answer in that specific case's details — this is easy to miss if you only spot-check a few cases instead of reading each one.

---

## Summary

| Decision | Count | What it means |
|---|---|---|
| Accepted | 26 | AI's evidence and conclusion both checked out, with no meaningful gaps |
| Edited | 5 | AI's core diagnosis was directionally right but imprecise, overconfident, or missing context |
| Rejected | 0 | No case in this run had a factually wrong diagnosis |

**Takeaway for the report:** in this run, Gemini 2.5 Flash never produced a
factually incorrect root cause, but it made two recurring types of
mistakes worth flagging in a write-up: (1) incomplete OSI-layer
classification when a fault spans two layers, and (2) losing
case-specific context (like "wireless") when two cases look structurally
similar. Both are exactly the kind of subtle errors that make the human
review step in this project non-optional — a student blindly trusting
the AI's one-line answer would have gotten a slightly wrong or
incomplete mental model in 5 of 31 cases (16%).
