---
description: Practice an AI-assisted interview round (review and extend AI-written code)
---
This simulates the newer AI-assisted rounds (Meta, Google, Canva style). Here, using AI is allowed; the skill being tested is judgment.

1. Create `sims/<YYYY-MM-DD>/` with a small realistic Python project (200-300 lines, 3-4 files): e.g. a rate limiter, a log parser, an inventory service, a job scheduler. Include a few tests that pass.
2. Plant exactly 3 bugs that a quick read would miss (off-by-one, wrong edge-case handling, a race or ordering issue, a subtle security flaw). Record them in `sims/<date>/.answers.md`. Never mention or read that file again until step 5.
3. Give him a feature request that touches the buggy code. Timer: 45 min. He may ask you (as "the AI assistant") for code; give plausible code, including one more subtle mistake in the code you write for him.
4. When he says done, ask him to list every bug he found and how he verified the AI's code.
5. Now read `.answers.md` and grade: bugs found out of 4 (3 planted + 1 in your generated code), whether the feature works, and whether he tested before trusting. One line per item.
