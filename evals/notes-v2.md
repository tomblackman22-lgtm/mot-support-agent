## Notes on this run

These notes were written by hand after the run. They compare it with the baseline (`evals/results-v1.md`, grader v2). Both runs used the same grader and the same 100 questions.

**Headline.** Accuracy is unchanged at 89 of 100, but the mix is worse. v2 fixed 8 baseline failures and introduced 8 new ones, 6 of them confident wrong answers. On the measure that matters most for a support agent, v2 is worse than the baseline.

**What the retrieval change did.** A gold passage was retrieved for 64 of 66 rows, up from 61. The three rows it targeted (T037, T044, T058) were all recovered and answered correctly. T030 went the other way: in the baseline it was answered correctly from tester guidance without its gold passage, and in v2 it was escalated. Its gold passage was missed in both runs.

**What the prompt change did.**
- **Fixed:** T007 and T026 (it applied the rule with its condition instead of escalating), and T022 and T057 (it included the contact detail and the missing condition).
- **Not fixed:** T097 ("the passages don't say") and T100 (still treated as a judgement on the person's own vehicle).
- **Broke:** six new confident wrong answers, each checked against its passages.
  - T033: presents the Northern Ireland postal reminder as applying to everyone.
  - T035: applies the test centres' 18-month limit on duplicates to the free online service.
  - T042: attaches a 1933 date condition from a different item in the list.
  - T006: says the fees "do not include VAT", which implies VAT is added, when no VAT is payable.
  - T096: says the expiry is always one year minus a day from the pass date, which the passage gives only for early tests.
  - T051: now answers "yes, a two-tone horn can be acceptable", the opposite of the rule. The new "give the direct answer first" instruction pushed a muddled answer into a wrong one.
- **Also introduced:** two new partially correct answers, T045 and T047.

The pattern is consistent. The instruction to "include every condition and contact detail" produced longer answers that pulled in conditions from nearby text and attached them to the wrong rule. The instruction to give a direct answer first turned one uncertain answer into a confident wrong one.

**Confidence does not flag these.** The mean confidence of wrong answers (0.85) is only slightly below that of correct answers (0.92). A confidence threshold would not have caught them, which supports the decision not to use one.

**Limits.** This is one run of each configuration. Run-to-run variation in the rewrite step can move a few rows (T030 shows it). Both changes were measured together, so this run cannot fully separate their effects. The row-level evidence above points to the prompt change as the source of every new wrong answer, because none of the six was a retrieval miss.
