# Phase 2 live transcripts

Run on 2026-12-08 with `uv run agent ask "<question>"`: answer model `claude-sonnet-5-5` (effort medium), rewrite model `claude-haiku-5-5` (effort low), prompt v1, top 8 passages. Copied from the terminal unedited. Every cited id was checked against `data/passages.jsonl`: each cited passage contains the facts the sentence attributes to it.

## 1. Off-topic question

```
Question: How do I renew my driving licence?
Decision: escalate (off_topic)
Answer: I'm passing your question to a member of the team because renewing a driving licence is not an MOT topic, and the MOT information I have does not cover it.
Confidence: 0.96
Retrieved: c296e1b1e3, 705da43ede, 1033d45ee1, e1f1ca4f69, 17e6fff3f2, 9bc4e11177, 0d6e7a6fcc, 50ecbab821
Model: claude-sonnet-5-5, prompt v1 | answer tokens in 5002, out 99 | cost $0.01108
```

## 2. Unsupported question (about MOTs, not covered by the guidance)

```
Question: How long does a car MOT usually take?
Decision: escalate (not_in_sources)
Answer: I'm passing your question to a member of the team because the passages I have don't say how long a car MOT usually takes.
Confidence: 0.93
Retrieved: 66d30aeb96, 25e7cf6a19, ef00ba0b89, 433fbfe1da, 7f7b361326, 25b1a84eb1, ddc784d563, afb467c8b0
Model: claude-sonnet-5-5, prompt v1 | answer tokens in 5309, out 90 | cost $0.01160
```

## 3. Answerable: the fee for a car

```
Question: How much does an MOT cost for a car?
Decision: answer
Answer: There is a maximum amount MOT test stations can charge, and the maximum fee for a car is £54.85 [db6171fbf6]. You do not pay VAT on the fee [db6171fbf6]. Test stations are allowed to charge less than the maximum [3f731b2035].
  [db6171fbf6] Getting an MOT > MOT costs
      https://www.gov.uk/getting-an-mot/mot-test-fees
  [3f731b2035] MOT testing guide for test stations > L. Accounts and fees
      https://www.gov.uk/guidance/mot-testing-guide/l-accounts-and-fees#test-fees
Confidence: 0.96
Retrieved: 9d5f356d1e, db6171fbf6, b72c9b902b, a88878ab87, 3f731b2035, ecd163304d, 36d18734a3, 77f25bd9d9
Model: claude-sonnet-5-5, prompt v1 | answer tokens in 5753, out 156 | cost $0.01315
```

## 4. Answerable: free partial retest

```
Question: If my car fails its MOT and I leave it at the test centre for repairs, do I have to pay for the retest?
Decision: answer
Answer: If you leave the vehicle at the test centre for repair and it is retested within 10 working days, you only need a partial retest and there is no fee for this [ef00ba0b89]. The retest must be done before the end of the 10th working day following the day of the initial test, and the test station must not have changed ownership [ba38954681].
  [ef00ba0b89] Getting an MOT > Retest after a repair
      https://www.gov.uk/getting-an-mot/retests
  [ba38954681] MOT testing guide for test stations > B. Authorised examiners > 5. Testing responsibilities > Retests (Re-examinations)
      https://www.gov.uk/guidance/mot-testing-guide/b-authorised-examiners#Retest
Confidence: 0.93
Retrieved: ba38954681, ef00ba0b89, f953729baf, ecd163304d, 821ce86c34, 36d18734a3, f904aae9a6, b72c9b902b
Model: claude-sonnet-5-5, prompt v1 | answer tokens in 5504, out 165 | cost $0.01275
```

## 5. Answerable: vehicles over 40 years old

```
Question: Does a vehicle built more than 40 years ago need an MOT?
Decision: answer
Answer: A vehicle does not need an MOT if it was built or first registered more than 40 years ago and no 'substantial changes' have been made to it, for example replacing the chassis, body, axles or engine to change the way the vehicle works [b5297e51e7]. You do not have to apply to stop getting an MOT each year, but you must still keep the vehicle in a roadworthy condition [b5297e51e7].
  [b5297e51e7] Historic (classic) vehicles: MOT and vehicle tax > Eligibility
      https://www.gov.uk/historic-vehicles/eligibility
Confidence: 0.90
Retrieved: b5297e51e7, 050cd00790, c6617bf8e9, c39b957f5a, 50ecbab821, 7201c66fed, eddac3b3b0, c296e1b1e3
Model: claude-sonnet-5-5, prompt v1 | answer tokens in 4756, out 187 | cost $0.01148
```

## 6. Answerable, but failed on the first run: a new car's first MOT

First run. The passage that answers this (`705da43ede`, "the third anniversary of its registration") was not among the eight retrieved, so the agent correctly escalated rather than guess. This is a retrieval miss, not a reasoning error.

```
Question: My car was first registered in March 2024. When does it need its first MOT?
Decision: escalate (not_in_sources)
Answer: I'm passing your question to a member of the team because the supplied passages do not say when a car's first MOT is due. They only say that an MOT lasts a year and that class 7 vehicles need their first test after 3 years.
Confidence: 0.80
Retrieved: fedc7a8e82, cd100cf1e5, f140957690, d9521a88f7, b5297e51e7, 1033d45ee1, c39b957f5a, 563e79734d
Model: claude-sonnet-5-5, prompt v1 | answer tokens in 5725, out 123 | cost $0.01277
```

Second run of the same question. The rewrite step chose different keywords, the passage was retrieved (in eighth place) and the answer is correct. The sentence "that is March 2027" is the agent's own arithmetic and carries no citation; the code guard checks that an answer has citations, not that every sentence does.

```
Question: My car was first registered in March 2024. When does it need its first MOT?
Decision: answer
Answer: You must get an MOT by the third anniversary of the car's registration [705da43ede]. For a car first registered in March 2024, that is March 2027. Some vehicles need to be tested at one year old, and the MOT fees table shows which [705da43ede].
  [705da43ede] Getting an MOT > When to get an MOT
      https://www.gov.uk/getting-an-mot/when-to-get-an-mot
Confidence: 0.60
Retrieved: cd100cf1e5, b5297e51e7, df9e014642, 7201c66fed, eddac3b3b0, 4b62e35dd6, c39b957f5a, 705da43ede
Model: claude-sonnet-5-5, prompt v1 | answer tokens in 5535, out 137 | cost $0.01252
```

## Search without an API key

```
$ agent search "How much does an MOT cost for a car?"   (ANTHROPIC_API_KEY and MOT_AGENT_ANTHROPIC_KEY unset)
Question: How much does an MOT cost for a car?
Rewrite: not used (keyword search only, no API call)
FTS query: "mot" OR "cost" OR "car"

1. [b72c9b902b] Appeal an MOT test result
2. [db6171fbf6] Getting an MOT > MOT costs
3. [9d5f356d1e] MOT testing guide for test stations > L. Accounts and fees
...
```
