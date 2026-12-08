# Evaluation

This document explains how the agent was measured, what went wrong in the baseline, which two changes were made in response, and what they did. The numbers come from `evals/results-v1.md` (baseline) and `evals/results-v2.md` (after the changes). Each is generated from the raw run records in `evals/runs/`.

## Method in brief

- **Test set:** 100 questions written from the GOV.UK passages before the agent was run. 60 are answerable, 20 are unanswerable, and 20 are ambiguous or adversarial. Each has an expected decision (answer, escalate, or either) and, where it can be answered, a gold answer and gold GOV.UK source. `evals/REVIEW_LOG.md` records how the set was reviewed.
- **Grading:** one grader call per row (Claude Opus 5.5), with decision rules applied in code. The grader judges answers against the gold answer, the gold passages and the passages the agent cited. The owner marked 20 random rows blind and agreed with the grader on 17. The three disagreements were all cases where the grader was stricter about completeness.
- **Failure causes are decided in code.** A failure is a retrieval failure when none of the row's gold passages was among those given to the agent. Otherwise it is a reasoning failure.
- **Caveat on tuning:** the changes below were chosen by looking at failures on the same 100 questions they are then measured on. There is no held-out set, so the v2 numbers are likely to be optimistic. This was agreed before the run (`docs/DECISIONS.md`). To limit the effect, each change targets a category of failure, not individual questions.

## The measures in plain English

- **Correct:** the agent either answered and the answer was right, or handed over a question that should be handed over. This is out of 100.
- **Confident wrong answer (H1):** the agent chose to answer and the answer was wrong. "Wrong" means it said something the GOV.UK passages do not support, contradicted the expected answer, or answered a question that should have been handed over. These are the answers a customer might act on.
- **Partially correct:** nothing the agent said was wrong, but it left out something the person needed, such as a deadline or a condition. This is counted separately from wrong.
- **Unnecessary escalation:** the agent handed over a question it could have answered. It costs a person's time but does not mislead anyone.
- **Hand-over rate on questions that must be handed over:** of the 34 questions the guidance cannot or should not answer (off topic, not covered, a verdict on someone's own vehicle, too vague), how many the agent handed over.
- **Gold passage retrieved:** for the 66 questions with a GOV.UK source, whether at least one passage from that source was among those given to the agent.
- **Failure cause (H3):** a failure is a retrieval failure if no gold passage was retrieved, and a reasoning failure if one was and the agent still went wrong. Code decides this, not a model.
- **Model cost per correct resolution (H2):** the cost of the agent's own model calls (rewrite and answer) across all 100 questions, divided by the number answered or handed over correctly. Grading is excluded, because a live agent would not pay for it.
- **Grader agreement:** of 20 rows marked by hand without seeing the grader's verdict, how many the grader marked the same way.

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

Three runs were made on the same 100 questions with the same grader. v3 was added after v2 to separate the two changes: it uses the baseline prompt with the new retrieval. It goes one run beyond the single improvement cycle in the brief, with the owner's agreement, so that the recommended setup is one that was measured.

| Measure | v1 baseline | v2 both changes | v3 retrieval change only |
|---|---|---|---|
| Correct (answer or escalation) | 89 | 89 | 89 |
| Confident wrong answers (H1, target under 5) | 0 | 6 | 2 |
| Partially correct | 5 | 2 | 4 |
| Unnecessary escalations | 6 | 3 | 5 |
| Questions that must be escalated, escalated | 34 / 34 | 34 / 34 | 34 / 34 |
| Gold passage retrieved | 61 / 66 | 64 / 66 | 64 / 66 |
| Failure causes (retrieval / reasoning) | 4 / 7 | 2 / 9 | 2 / 9 |
| Model cost per correct resolution (H2, target under 5p) | 1.17p | 1.63p | 1.58p |
| Model cost per question | 1.04p | 1.45p | 1.41p |
| Median latency | 3.6s | 3.6s | 3.5s |

**The retrieval change worked, and it held up across runs.** Hits rose from 61 to 64 of 66. The three rows it targeted (T037, T044 and T058) failed in the baseline and were correct in both runs that used the change. It costs about 35% more per question, because the model reads 12 passages instead of 8.

**The prompt change traded one kind of failure for a worse one.** v2 produced six confident wrong answers, each checked by hand against its passages. Asking for "every condition and contact detail" led the agent to attach conditions from nearby text to the wrong rule. Asking for a direct answer first turned one muddled answer into the opposite of the rule. Its apparent gains were also smaller than they looked: three of the rows it seemed to fix (T022, T026 and T096) are also correct in v3, which does not use it. Model confidence did not separate the wrong answers from the correct ones (0.85 against 0.92).

**Run-to-run variation is as large as the changes being measured.** Between v1 and v3, 12 rows switched between pass and fail. Several of them had nothing aimed at them. All three runs land on 89 correct. A single run of 100 questions cannot detect a change in accuracy of a few points. The differences that can be trusted are those with a clear cause at row level: the three retrieval recoveries, and the v2 wrong answers that trace back to its new instructions. Repeated runs are recorded in `docs/IDEAS.md` as the next step.

**Verdict on the improvement cycle.** The recommended setup is v3: the baseline prompt plus the retrieval change. It is now the default in `config.yaml`. It is not more accurate than the baseline overall. It fixes a specific class of retrieval failure for about 0.4p more per question and keeps confident wrong answers under the target. The v2 prompt is rejected. For a support agent, a confident wrong answer costs far more than an unnecessary escalation, because a person handles the escalation, while a wrong answer may be acted on.

## Hypothesis verdicts

| Hypothesis | Verdict | Evidence |
|---|---|---|
| H1: confident wrong answers stay under 5 in 100 | **Supported for the recommended setup, but sensitive to the prompt.** | 0 in 100 for the baseline and 2 for the recommended setup (v3). 6 in 100 with the v2 prompt, where an instruction to be more complete caused them. With 100 questions, 2 observed wrong answers is consistent with a true rate of up to about 7% (95% upper bound), so "under 5" is supported by these runs but not proven. |
| H2: model cost per correct resolution is under 5p | **Supported.** | 1.17p (baseline), 1.63p (v2) and 1.58p (v3), using Sonnet 5.5 for answers and Haiku 5.5 for query rewriting. Grading costs are excluded, because a live agent would not pay them. There is plenty of headroom: the agent could read three times as many passages and stay under 5p. |
| H3: the main failure cause is retrieval, not reasoning | **Not supported.** | Retrieval caused 4 of 11 baseline failures, and 2 of 11 after the retrieval change. Most failures came from how the model used passages it already had: escalating when the answer was present, leaving out a point, or misreading a condition. |
