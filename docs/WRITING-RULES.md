---
title: Writing rules
description: Rules for every Markdown file I hand in, with a checklist to run before handing in.
order: 1
---

# Writing rules

These rules apply to every file I hand in: `README.md`, `docs/architecture.md`, `DECISIONS.md`, `VALIDATION.md` and the reflection. Working notes (`docs/assignment/`, the logs) don't have to follow them.

## Who reads it

A busy reviewer who reads each file once. They want to find a requirement, see my answer, and check it against the repo.

## The rules

| # | Rule | What it means in practice |
|---|---|---|
| 1 | Plain English, short sentences | One idea per sentence. A term the reviewer may not know gets a one-line explanation the first time, for example "NCI (non-controlling interest: the 20% of India the group doesn't own)". |
| 2 | Answer first, then why | Each section opens with the answer. No intro paragraph, no summary at the end. |
| 3 | The PDF's words as headings | Headings reuse the PDF's own phrases, such as "The agent topology you would use for the full product, and why", so a reviewer can find each requirement by searching. |
| 4 | Every claim backed | A number from `output/`, or a `file:line`, rule name or commit hash from the repo. If I can't point to one, I cut the claim. |
| 5 | Tables, one diagram, bullets for lists | Tables for comparisons. One simple diagram, of the pipeline. Bullets only when the items really are a list. |
| 6 | No buzzwords | Banned: robust, seamless, leverage, cutting-edge, state-of-the-art, best-in-class, powerful, comprehensive, holistic, synergy, game-changer, next-generation, world-class, delve, empower. |
| 7 | Say what I didn't do | Each gap stated plainly with its reason, for example "No LLM in the engine, because every figure has to be reproducible (D1)". |
| 8 | First person, as I'd say it out loud | "I", never "we". Written the way I'd explain it in the follow-up session. |
| 9 | Length limits | Architecture doc: 6 pages at most. Reflection: 1 page at most. |

## How I measure length

The page count of the printed PDF is the measure; the word budget is only a guide. Headings and tables take room, so a page holds far fewer words than plain prose: printed at 11pt with 1-inch margins, the reflection fit about 250 to 300 words a page, not the 500 I first assumed. So the working budgets are:

| File | Limit | Word budget (`wc -w`) | How I print it |
|---|---|---|---|
| `docs/architecture.md` | 6 pages | 2,200 | `make-pdf`, which draws the diagram |
| Reflection | 1 page | 300 | `pandoc --pdf-engine=xelatex -V fontsize=11pt -V geometry:margin=1in`, on A4 and on Letter |

Before handing in I print both to PDF and check the page count with `pdfinfo`.

## Checklist before handing in

Run on each file; every command should print nothing.

```bash
grep -inwE "robust|seamless|leverage|cutting-edge|state-of-the-art|best-in-class|powerful|comprehensive|holistic|synergy|game-changer|next-generation|world-class|delve|empower" FILE
grep -nwE "we|We|our|Our|us" FILE
grep -inE "^(in summary|to summarize|in conclusion|overall)" FILE
```

Then by hand:

- Each section opens with its answer.
- Each heading can be found in the PDF.
- Each number matches `output/` or a test, and each `file:line` opens on the line it names.
- Each gap I know of is stated, with its reason.
- `wc -w FILE` is within budget.
