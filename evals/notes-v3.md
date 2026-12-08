## Notes on this run

v3 uses the baseline answer prompt (v1) with the retrieval change from v2. Its purpose is to measure the two Phase 5 changes separately: v2 ran both changes together, so this run isolates the retrieval change. It is an extra run beyond the single improvement cycle in the brief, made with the owner's agreement so that the recommended setup is one that was measured. The notes were written by hand after the run.

**Headline.** 89 of 100 rows were correct (the same as v1 and v2), with 2 confident wrong answers, against 0 for v1 and 6 for v2. H1 holds, with 2 being under the target of 5.

**The retrieval change holds up.** T037, T044 and T058, the three rows it targeted, are correct in both runs that used it (v2 and v3) and failed in the baseline. This is the most consistent signal across the three runs.

**Run-to-run variation is large.** Between v1 and v3, 12 rows switched between pass and fail, even though the prompt was the same. Some of these changes come from the four extra passages; others come from variation between runs.
- T022, T026 and T096 were among the "fixes" credited to prompt v2. All three are also correct in v3, which does not use prompt v2. Their v2 gains were probably due to the extra passages or to chance, not the prompt.
- T013, T025, T028, T045 and T050 were correct in the baseline and failed in v3, with nothing in v3 aimed at them.

With one run per setup, a difference of a few rows in accuracy is not evidence of a real change. The contrast between 6 confident wrong answers (v2) and 0 to 2 (v1 and v3) is larger and has a clear row-level cause, but it is still one run each.

**The two wrong answers.**
- T051 (two-tone horn) was partially correct in the baseline and is wrong here. The agent misreads a note in the inspection manual in every run, so this question is unstable rather than a v3 regression.
- T028 says the MOT reminder service calls lorry tests an "MOT". The reminder page does say that, but the agent cited a different passage, so the claim is unsupported by what it cited. Under the grading rules that is wrong. It is a citation fault rather than a false statement.

**Confidence.** The two wrong answers had a mean confidence of 0.66, against 0.91 for correct answers. With only two rows, this does not show that confidence could be used as a threshold.

**Still failing in every run:** T097 (the agent says the passages do not cover the first MOT date), T100 (a false premise treated as a judgement on the person's vehicle, and its gold passage is never retrieved) and T030 (its gold passage is never retrieved). T007 fails in both runs that used the baseline prompt.
