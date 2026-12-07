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
| 1 | Short sentences, one idea each | Under 20 words. If a sentence has an "and", a "which" or a "because" carrying a second idea, split it in two. |
| 2 | No semicolons, no colons joining two ideas | Two ideas are two sentences. A colon may still start a list or a label, as in "**Trial balance (TB):** a list of every account". |
| 3 | Plain words | Use the everyday word. Explain a needed finance or tech word the first time, in a few words. Example: "NCI (the 20% of India the group doesn't own)". |
| 4 | Answer first, then why | Each section opens with the answer. No intro paragraph, no summary at the end. |
| 5 | The PDF's words as headings | Headings reuse the PDF's own phrases, such as "The agent topology you would use for the full product, and why". A reviewer can then search for each requirement. |
| 6 | Every claim backed | A number from `output/`, or a `file:line`, rule name or commit hash from the repo. If I can't point to one, I cut the claim. |
| 7 | Lists and tables over long paragraphs | A paragraph is three sentences at most. Steps, options and examples go in a list. Comparisons go in a table. One simple diagram, of the pipeline. |
| 8 | No buzzwords | Banned: robust, seamless, leverage, cutting-edge, state-of-the-art, best-in-class, powerful, comprehensive, holistic, synergy, game-changer, next-generation, world-class, delve, empower. |
| 9 | Say what I didn't do | State each gap plainly, with its reason. Example: "No LLM in the engine, because every figure has to be reproducible (D1)". |
| 10 | First person, as I'd say it out loud | "I", never "we". Written the way I'd explain it in the follow-up session. |
| 11 | Write like `docs/understanding-the-data.md` | It defines its terms in a short list before using them, keeps paragraphs short, and puts the detail in tables. |
| 12 | Length limits | Architecture doc: 6 pages at most. Reflection: 1 page at most. |

## How I measure length

The page count of the printed PDF is the measure. The word budget is only a guide. Headings and tables take room, so a page holds fewer words than plain prose. At 11pt with 1-inch margins, the reflection fit about 250 to 300 words a page. I had first assumed 500. So the working budgets are:

| File | Limit | Word budget (`wc -w`) | How I print it |
|---|---|---|---|
| `docs/architecture.md` | 6 pages | 2,200 | `make-pdf`, which draws the diagram |
| Reflection | 1 page | 300 | `pandoc --pdf-engine=xelatex -V fontsize=11pt -V geometry:margin=1in`, on A4 and on Letter |

Before handing in I print both to PDF and check the page count with `pdfinfo`.

## Checklist before handing in

Run these on each file. Every command should print nothing.

```bash
grep -inwE "robust|seamless|leverage|cutting-edge|state-of-the-art|best-in-class|powerful|comprehensive|holistic|synergy|game-changer|next-generation|world-class|delve|empower" FILE
grep -nwE "we|We|our|Our|us" FILE
grep -inE "^(in summary|to summarize|in conclusion|overall)" FILE
python3 -c 'import re,sys; t=open(sys.argv[1]).read(); t=re.sub(r"\A---\n.*?\n---\n","",t,flags=re.S); t=re.sub(r"```.*?```","",t,flags=re.S); t=re.sub(r"`[^`\n]+`","CODE",t).replace(".**",". **"); P=[p.strip() for l in t.splitlines() if l and l[0]!="#" for p in (l.strip("|").split("|") if l[0]=="|" else [l]) if p.strip() and not set(p.strip())<=set("-: ")]; [print("semicolon:",p[:70]) for p in P if ";" in p]; [print(len(s.split()),"words:",s[:70]) for p in P for s in re.split(r"(?<=[.!?])\s+",p) if len(s.split())>20]' FILE
```

The last command reads prose and table cells. It skips the frontmatter, code blocks and backticked code, which are quoted data. It prints each semicolon and each sentence over 20 words. Quotes stay word for word, so a hit inside a quote is not fixed. The colon rule is checked by hand.

Then by hand:

- Each section opens with its answer.
- Each heading can be found in the PDF.
- Each number matches `output/` or a test, and each `file:line` opens on the line it names.
- Each gap I know of is stated, with its reason.
- `wc -w FILE` is within budget.
