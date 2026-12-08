## Notes on this run

These notes were written by hand after the run. The numbers above are generated from `evals/runs/v1.jsonl`.

**Why the grader changed after the run.** Grader v1 checked any extra detail in an answer only against the gold passages. It never saw the other passages the agent cited. Each of its 16 "wrong" verdicts gave as its reason an extra fact that the agent had taken from a passage it cited. With the cited text in view, 15 of those rows became correct and one (T057) partially correct. For example, T018 was marked wrong for giving DVSA's appeals email address, which is in the cited GOV.UK appeal guidance. Grader v2 is also shown the text of the cited passages. The agent's answers were not re-run or changed, and both sets of verdicts are kept. This was a measurement fault and not an agent improvement, so the baseline is the grader v2 result.

**Spot audit of the re-graded rows.** Each row that moved was checked against its cited passages. Most upgrades are sound. For example, T008's Certificate of Exemption is in the testing guide's taxi section, and T024's "owners may still request a test" is in the inspection manual. One upgrade is doubtful. In T098 the agent says a £75 charge might be fine "unless it includes separate repair work", and nothing in the cited passage says that. This row should be partially correct at best. It is left as the grader marked it, because changing verdicts by hand would undermine the measurement. It does mean grader v2 may be slightly lenient on inferences the agent draws. The owner's blind hand check is the independent test of the grader.

**What the agent got wrong or missed.** These rows feed the Phase 5 failure analysis.

- **Escalated when it could have answered (6):**
  - T007 (van test class and fee) and T097 (first MOT at one year): the answering passage was retrieved, but the agent said it was not there.
  - T026 (old electric van): the agent called the question unclear, even though the gold rule is in the passages.
  - T037 and T044: the gold passage was not retrieved.
  - T100: the agent treated a false-premise question as a request to judge one vehicle.
- **Partially correct (5):** T022 leaves out the email address. T051 and T096 state the rule but never give the direct answer. T057 and T058 each leave out one point of the gold answer.
- **Retrieval misses:** a gold passage was not retrieved for 5 of the 66 rows with a gold source (T030, T037, T044, T058, T100). T030 was still answered correctly from tester guidance.
- **No guard fired.** Every answer had at least one valid inline citation. Some answers contain a sentence of the agent's own reasoning with no citation, for example T001's "that means its first MOT is due by March 2027". The guard allows this by design.

**Limits of this result.** It is one run, and the rewrite step varies between runs (see `docs/DECISIONS.md`), so a difference of a few rows between runs is within noise. The test set has 100 questions, so "0 confident wrong answers in 100" is consistent with a true rate of up to about 3%. That figure is the 95% upper bound by the rule of three.

**Reading the hand check.** The owner marked the 20 rows in one pass and judged every answer correct. The marks were given in chat and entered into the file by Claude Code. The three disagreements (T022, T057 and T058) are all the same kind: the owner said correct and the grader said partially correct, because each answer leaves out one point of the gold answer. These are the missing email address, the rule that no new tests can be registered during PRS, and the fee refund. So on this sample the grader is stricter than a person about completeness, and no disagreement involves a wrong answer. The sample did not include T098, the doubtful upgrade noted above, so the check cannot confirm or rule out leniency on inferences.
