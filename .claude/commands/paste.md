---
description: Save a solution pasted from LeetCode into the current attempt file
argument-hint: "<paste your LeetCode code>"
---
Pasted code:
$ARGUMENTS

1. Read `.session.json`. If no attempt is in progress, say so in one line and tell him to run `/today` first. Stop.
2. If the pasted code above is empty, reply only: "Paste your code now." When he pastes it in his next message, continue from step 3 with that code.
3. Open the attempt file named in `.session.json` (`file`). Keep its header docstring exactly as is. Replace everything below the header with:
   1. The imports and helper classes LeetCode provides implicitly, only the ones the code uses: `from typing import List, Optional`, `ListNode`, `TreeNode`, `Node`, `heapq`, `collections`, etc.
   2. His pasted code, **byte-for-byte unchanged**. Do not fix, reformat, rename, or comment on it.
4. If the code is not Python (e.g. C++, Java), save it next to the attempt file with the same name and the right extension (`.cpp`, `.java`) instead, and skip the imports step.
5. Run `py -3.15 <file>` once to confirm it at least imports without a syntax error. Do not run tests yet; that is `/done`'s job.
6. Reply in 2 lines:
   - "Saved to <file> (<N> lines)." plus the syntax check result.
   - "Did LeetCode accept it? Run `/done` (or `/done failed`)."
