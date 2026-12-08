# Rollout

How I would introduce this agent into a real support team that answers MOT questions, such as a garage chain's customer service desk or a motoring organisation's helpline. The plan assumes the team already has a helpdesk, where every conversation is logged and can be tagged.

The evaluation shows an agent that hands over reliably (34 of 34 questions that had to be handed over) and is usually right when it answers (2 confident wrong answers in 100). It also shows two things the plan must respect. Run-to-run variation is large. And a small prompt change can turn a safe agent into an unsafe one (0 to 6 confident wrong answers). So the plan widens slowly, measures on live traffic, and treats every prompt change as a new release that must pass the test set again.

## 1. Before the pilot

- **Freeze a release.** Fix the prompt version, models, retrieval settings and passage snapshot, and record them. Any change after this point is a new release.
- **Re-run the test set on the release**, three times, and confirm the range: confident wrong answers stay under 5 in every run, and every question that must be handed over is handed over.
- **Add a held-out set.** Ask two team members who have not seen the failures to write 50 questions from real tickets. Mark them before the agent sees them. This is the honest baseline for the pilot.
- **Agree the hand-over wording and route** with the team lead (see section 4), and test that a hand-over lands in the right queue with the conversation attached.

## 2. Pilot design

- **Shadow mode first, for two weeks.** The agent drafts a reply for every incoming question in scope, but a person sends every reply. The person marks each draft as sendable as is, sendable after editing, or wrong. This measures accuracy on real questions with no customer exposure.
- **Then assisted live, for four weeks.** For the first question types only (section 3), the agent's answer goes straight to the customer, with a visible "talk to a person" option. Everything else stays in shadow mode.
- **Size:** at least 300 live answered conversations before any decision. That is enough to tell a wrong-answer rate around 1% from one around 5%, which 100 test questions cannot.
- **Control:** compare against the same question types handled by people over the same weeks, on reopen rate and customer satisfaction.

## 3. Which questions go to the agent first

Start where the guidance is short, stable and factual. In the recommended setup, the failures on these types were hand-overs (for example T007, a van's fee class), not wrong answers. The rejected v2 prompt did give wrong answers here (the VAT on fees, postal reminders, duplicate certificates), which is why every prompt change is re-tested before release.

1. **Fees:** maximum fees by vehicle class, VAT, retest fees.
2. **Dates and deadlines:** when the first MOT is due, how early you can test, appeal deadlines.
3. **Process:** booking, reminders, certificates, how to appeal, what to do if the MOT has run out.

Keep these with people until the evidence supports moving them:

- **Inspection rules** (tyres, brakes, lights, horns). These passages are long, and their conditions sit in lists and notes. The confident wrong answer that recurred across runs (T051, two-tone horns) and the v2 tyre-depth error both came from misreading them.
- **Anything about a specific vehicle**, whether it will pass, is safe, or was failed correctly. The agent already hands these over, and that should stay a hard rule, not a measured one.
- **Tester-facing questions**, unless the team serves test stations.

## 4. The escalation path

- **Every hand-over carries a reason** (not in sources, vehicle-specific judgement, off topic, unclear). It is routed by reason: vehicle-specific questions go to someone with technical knowledge, and "unclear" goes back to the general queue.
- **The customer is told plainly** that a person will reply, and roughly when. The agent never makes them repeat the question: the hand-over carries the conversation and the passages that were retrieved.
- **A person can always be requested**, at any point, and that request is never counted as a failure of the customer.
- **Target:** a handed-over conversation reaches a person within the team's normal first-response time. If hand-overs queue behind other work, the pilot is making service worse.

## 5. The weekly review

Thirty minutes each week, with the team lead, one agent-side owner and one front-line team member:

- **Read every answer a customer reopened or marked unhelpful**, and a random sample of 30 answered conversations. Mark each one: correct, partially correct, or wrong. Use the same definitions as the evaluation, so the numbers are comparable.
- **Read 20 random hand-overs.** Could the agent have answered? Over-cautious hand-overs were the largest failure type in testing.
- **Check that GOV.UK has not changed.** Re-run ingestion, and list any pages updated since the snapshot. Changed pages trigger a re-run of the affected test questions before the next answer from them.
- **Log every wrong answer** with its question, answer, cited passage and cause, using the categories in `docs/EVALUATION.md`. Fixes are made as a new release and re-tested; never edit live.

## 6. Success measures

| Measure | Target for widening | How it is measured |
|---|---|---|
| Confident wrong answers | under 1 in 100 answered conversations, and none involving safety | weekly review sample plus every reopened conversation |
| Hand-over correctness | over 95% of hand-overs were genuinely needed or reasonable | weekly sample of 20 |
| Share of in-scope questions answered without a person | over 60% | helpdesk tags |
| Reopen rate on agent answers | no worse than for people on the same question types | helpdesk |
| Customer satisfaction | no worse than for people on the same question types | existing survey |
| Model cost per resolved conversation | under 5p | the cost log, which records every call |

The H1 target in this project (under 5 in 100) is a test-set bar. For live customers the bar is stricter, because a wrong answer about an MOT can lead someone to drive an unroadworthy car or miss a deadline.

## 7. Conditions for widening or stopping

**Widen** to the next question type only when the current types have met every target above for two consecutive weeks, on at least 300 answered conversations, and the next type has passed its own shadow-mode period.

**Pause** the live agent and return to shadow mode, the same day, if any of these happens:

- a wrong answer about safety or a legal requirement reaches a customer;
- confident wrong answers exceed 2 in 100 over any week;
- GOV.UK changes a page in scope and the affected questions have not been re-tested;
- hand-overs are not reaching a person within the normal response time.

**Stop** the pilot if, after six weeks, the agent cannot meet the targets on the first question types, or if the team spends more time checking its answers than it saves.
