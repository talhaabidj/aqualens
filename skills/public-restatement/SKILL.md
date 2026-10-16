---
name: public-restatement
description: How AquaLens writes public restatements when a science fix changes past advisory scores, for residents and water managers. Use when drafting a restatement, a /verified sentence or any public notice about a changed score.
metadata:
  slash-command: enabled
---

# Public restatement

A restatement tells the public that a past advisory score changed because the science was
corrected. People decide whether to swim, fish or sample based on these numbers.

## Rules
- Plain words a resident understands. No index names (NDCI, NDWI) unless explained in the same
  sentence.
- Say what changed, who is affected (counts you read), and why, in that order.
- Never more alarming or more reassuring than the numbers. Always end a notice with
  "Advisory only; follow local guidance."
- Name a water body only if a public assessment of it changed level.
- Every number comes from the merge request's Earth Truth note, the re-baseline or the restatement
  summary (`reports/restatement/summary.md` of `deploy-production`). Missing numbers are "not measured".

## Form
- What changed: two sentences.
- Who is affected: restated count, level changes up and down.
- One notice per level change, under 60 words:
  "We corrected how AquaLens reads <what>. This assessment of <water body> on <date> is now
  <new level> (was <old level>). <One sentence why.> Advisory only; follow local guidance."
- For /verified: one sentence for the science history.

The text is a draft until the science owner approves it.
