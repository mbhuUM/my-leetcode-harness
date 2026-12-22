---
description: Review the current solution, grade it, and schedule the next review
argument-hint: "[optional: failed]"
---
Arguments: $ARGUMENTS

1. Read `.session.json` to get the slug, file, and hint count.
2. If the arguments say `failed` (he gave up), skip to step 5 with verdict `failed`.
3. If the solution file has no code yet, ask him to `/paste` it first. Stop.
   Ask once, in one line, whether LeetCode accepted it, unless he already said. If LeetCode rejected it, the verdict is `failed`.
   Read his solution file. Write adversarial tests (empty, single element, duplicates, negatives, large input) in a temporary block and run them with `py -3.15`.
4. Decide the verdict honestly:
   - any test fails -> `failed`
   - passes and hints > 0 -> `hinted`
   - passes, no hints -> `clean`
5. Unless the solve was clean, write a one-line mistake note naming the mistake class.
6. Run `py -3.15 schedule.py done <verdict> --note "<note>"`. For a clean solve, leave out `--note`: PowerShell drops an empty argument and the command fails.
7. Reply in this order, short:
   1. Verdict and the scheduler output as-is (XP breakdown, XP bar, next review date, streak). If it printed LEVEL UP or CRITICAL, lead with that line.
   2. Failing test cases, if any.
   3. Complexity of his solution; one line on whether an interviewer would push for better.
   4. If not optimal or failed: show the optimal solution with a 2-3 line explanation.
   5. Next action: "/today for the next problem" or "Day complete."
