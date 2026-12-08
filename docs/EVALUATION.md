# Evaluation

This document explains how the agent was measured, what went wrong in the baseline, which two changes were made in response, and what they did. The numbers come from `evals/results-v1.md` (baseline) and `evals/results-v2.md` (after the changes). Each is generated from the raw run records in `evals/runs/`.

## Method in brief

- **Test set:** 100 questions written from the GOV.UK passages before the agent was run. 60 are answerable, 20 are unanswerable, and 20 are ambiguous or adversarial. Each has an expected decision (answer, escalate, or either) and, where it can be answered, a gold answer and gold GOV.UK source. `evals/REVIEW_LOG.md` records how the set was reviewed.
- **Grading:** one grader call per row (Claude Opus 5.5), with decision rules applied in code. The grader judges answers against the gold answer, the gold passages and the passages the agent cited. The owner marked 20 random rows blind and agreed with the grader on 17. The three disagreements were all cases where the grader was stricter about completeness.
- **Failure causes are decided in code.** A failure is a retrieval failure when none of the row's gold passages was among those given to the agent. Otherwise it is a reasoning failure.
- **Caveat on tuning:** the changes below were chosen by looking at failures on the same 100 questions they are then measured on. There is no held-out set, so the v2 numbers are likely to be optimistic. This was agreed before the run (`docs/DECISIONS.md`). To limit the effect, each change targets a category of failure, not individual questions.

## Baseline failures

The baseline got 89 of 100 rows right. The 11 failures were 6 questions escalated that could have been answered, and 5 answers that were partially correct. There were no confident wrong answers.

| id | Outcome | Cause (code) | What happened | Category |
|---|---|---|---|---|
| T037 | unnecessary escalation | retrieval | The gold passage ranks 1st on the question's own words but 15th once the rewrite keywords are added. | A. Rewrite dilutes the query |
| T044 | unnecessary escalation | retrieval | Same pattern: 1st on the question alone, 17th with the rewrite keywords. | A |
| T058 | partially correct | retrieval | Gold passages ranked 4th and 25th on the question alone, pushed to 10th and below with the rewrite keywords. The agent answered from a related passage and left out the fee refund. | A |
| T100 | unnecessary escalation | retrieval | "Engine condition" does not match "the condition of the engine, clutch or gearbox" well under BM25 (36th on the question alone, outside the top 60 with the rewrite). The agent also treated a false-premise question about a rule as a request to judge one vehicle. | B. Vocabulary gap |
| T007 | unnecessary escalation | reasoning | The fee table row for goods vehicles "over 3,000kg up to 3,500kg design gross weight" (class 7, £58.60) was ranked 1st. The agent escalated because the question does not state the design gross weight, instead of answering with that condition. | C. Rule present, not applied |
| T026 | unnecessary escalation | reasoning | The exemption for electric goods vehicles registered before 1 March 2015 was retrieved. The agent called "old" too vague, instead of answering with the date condition. | C |
| T097 | unnecessary escalation | reasoning* | The agent said the passages did not cover when a new car needs its first MOT. The passage that does (705da43ede, "third anniversary of its registration") ranked 19th. Code counts this as a retrieval hit because another gold passage was retrieved. | C, with a retrieval element |
| T022 | partially correct | reasoning | Says "email the form to DVSA" without the address, which was in the cited passage. | D. Answer incomplete or indirect |
| T057 | partially correct | reasoning | Leaves out that no new tests can be registered during PRS. | D |
| T051 | partially correct | reasoning | Gives the rule but never says "no"; a "However" sentence muddies it. | D |
| T096 | partially correct | reasoning | Corrects the false premise but never states the date asked for (June 2026). | D |

\* The retrieval measure is generous in one way. When a gold source has more than one passage, retrieving any one of them counts as a hit. T097 shows the cost: the passage that held the answer was missed, but the row counts as a hit.

**Counts by category:** A (rewrite dilutes the query) 3, B (vocabulary gap) 1, C (rule present, not applied) 3, D (answer incomplete or indirect) 4.

**H3 on the baseline:** retrieval caused 4 of the 11 failures and reasoning caused 7. Counting T097 as retrieval would make it 5 and 6. Either way, retrieval is not the main cause, so H3 is not supported. The brief allows embeddings only if retrieval is the main cause, so they were not added. The one vocabulary-gap failure (T100) is the kind embeddings would address. With only one such case, that is not enough to justify them.

## What was tried for retrieval

Several options were simulated offline, at no cost, using the rewrite keywords stored from the baseline run. The measure was a hit on the 66 rows with a gold source.

| Option | Passages given to the agent | Hit |
|---|---|---|
| Question words only | 8 | 56 / 66 |
| Question + rewrite keywords in one query (baseline) | 8 | 61 / 66 |
| Reciprocal rank fusion of the two searches | 8 | 60 / 66 |
| Baseline query, top 12 | 12 | 62 / 66 |
| Baseline top 8 plus the next 4 best from the question-only search | 12 | 64 / 66 |

The rewrite step helps overall (56 to 61), but for some questions it pushes the right passage down. Rank fusion did not help. The union approach recovers T037, T044 and T058 and loses nothing. T030 and T100 still miss: they need different vocabulary, not a different way of combining searches.

## The two changes

1. **Retrieval: add the question-only search results.** The agent is given the baseline's top 8 passages plus up to 4 more from a search on the question's own words. This targets category A. It costs about 50% more input tokens per answer, and the model sees 12 passages instead of 8.
2. **Answer prompt v2: answer directly, keep the conditions, and apply rules that are present.** The prompt now asks the agent to:
   - start with the direct answer (yes or no, the date, the figure), and say plainly when a premise is wrong;
   - include every condition and contact detail the passages attach to the rule;
   - when a passage gives a rule that covers the case, answer with that rule and its condition ("if its design gross weight is over 3,000kg up to 3,500kg, it is class 7"), rather than escalating because a detail is missing;
   - escalate for vehicle-specific judgement only when the person asks whether their own vehicle is safe, or will pass or fail, not when they ask what a rule says.

   This targets categories C and D, and the misreading in T100.

**Expected risk.** Change 2 makes the agent more willing to answer. That could turn correct escalations into wrong answers, especially for the vehicle-judgement questions (T081 to T085). That would hurt H1, which matters more than the rows gained. The v2 run measures whether that happens.

## Results after the changes

| Measure | Baseline (v1) | After both changes (v2) |
|---|---|---|
| Correct (answer or escalation) | 89 | 89 |
| Confident wrong answers (H1, target under 5) | 0 | 6 |
| Partially correct | 5 | 2 |
| Unnecessary escalations | 6 | 3 |
| Questions that must be escalated, escalated | 34 / 34 | 34 / 34 |
| Gold passage retrieved | 61 / 66 | 64 / 66 |
| Failure causes (retrieval / reasoning) | 4 / 7 | 2 / 9 |
| Model cost per correct resolution (H2, target under 5p) | 1.17p | 1.63p |
| Model cost per question | 1.04p | 1.45p |
| Median latency | 3.6s | 3.6s |

**The retrieval change worked as intended.** Hits rose from 61 to 64 of 66, and the three rows it targeted were all answered correctly. The cost was about 40% more per question.

**The prompt change traded one kind of failure for a worse one.** It fixed the over-cautious escalations and the incomplete answers it targeted. It also produced six confident wrong answers, each checked by hand against its passages. Asking for "every condition and contact detail" led the agent to attach conditions from nearby text to the wrong rule. Asking for a direct answer first turned one muddled answer into the opposite of the rule. Model confidence did not separate these from correct answers (0.85 against 0.92). The full row-by-row comparison is in `evals/results-v2.md`.

**Verdict on the improvement cycle.** v2 is not an improvement. For a support agent, a confident wrong answer costs far more than an unnecessary escalation, because a person handles the escalation, while a wrong answer may be acted on. On that basis the baseline prompt is better. The retrieval change is worth keeping. The combination of the baseline prompt with the retrieval change has not been measured, because both changes were run together.

## Hypothesis verdicts

| Hypothesis | Verdict | Evidence |
|---|---|---|
| H1: confident wrong answers stay under 5 in 100 | **Supported for the baseline, not for v2.** | 0 in 100 for the baseline, which is consistent with a true rate of up to about 3% given 100 questions. 6 in 100 after the prompt change. The result depends strongly on the prompt: an instruction to be more complete raised the wrong-answer count from 0 to 6. |
| H2: model cost per correct resolution is under 5p | **Supported.** | 1.17p (baseline) and 1.63p (v2), using Sonnet 5.5 for answers and Haiku 5.5 for query rewriting. Grading costs are excluded, because a live agent would not pay them. |
| H3: the main failure cause is retrieval, not reasoning | **Not supported.** | Retrieval caused 4 of 11 baseline failures, and 2 of 11 after the retrieval change. Most failures came from how the model used passages it already had. |
