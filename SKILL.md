---
name: refmatch
description: Cross-check in-text citations against the reference list in an APA-7 .docx paper, surface the "leaked" citations missing from the back-of-paper list, and use web search to find the most likely sources for those gaps. Use this skill whenever the user mentions checking, auditing, or matching citations/references in a Word document or academic paper, or asks to find missing references, validate a reference list, hunt down a citation source, or compare in-text citations against references — even if they don't say "RefMatch" or "APA" explicitly. Also trigger for Chinese-language papers (参考文献) and for `.docx` files with hand-typed reference lists pasted from Google Scholar.
---

# RefMatch

## Overview

A tool for authors who hand-type citations rather than relying on Zotero
or similar managers. Such authors often miss a handful of in-text cites
when compiling their reference list (typically transitive cites — works
they encountered through another paper). RefMatch finds that small
"leaked" set and uses the host agent's search to source it.

The skill is deliberately **non-autonomous**: after computing the diff,
it **stops and waits for explicit user confirmation** before doing any
web searches. This gate is the most important part of the design — AI
sourcing is the most token-expensive step, and the user should never
discover after the fact that you spent your way through 50 web searches
because they forgot to attach a reference list.

## When to invoke this skill

- User attaches or names a `.docx` file and asks anything about
  citations, references, missing sources, or APA formatting.
- User says things like "check my paper", "find missing references",
  "the reference list might be incomplete", "trace this citation".
- The document is APA 7 (the only format this skill handles); for other
  styles, tell the user up front.

## Required input

A `.docx` file. The paper must already have citations **unlinked** — if
the user inserted them via Zotero/EndNote/Mendeley, ask them to "unlink
citations" in Word first (Convert citations to plain text). Field codes
will defeat the parser.

## Matching rules (binary, strict)

By design, classification is two-bucket only:

- **✅ matched** — first author surname is normalized-equal AND year is
  exact AND year suffix is exact. Anything less is not a match.
- **❌ to_trace** — everything else (including the surname-typo and the
  year-off-by-one cases that *look* like the same paper). These are
  what we web-search.

Why so strict: a paper by the same author one year apart is a different
paper, not a typo of the original. Auto-merging "Schoen 2021" with
"Schoen 2022" would silently bury a real missing citation.

Soft signals (the surname-typo case, the same-author-different-year
case, the same-author-many-other-years case) are **not lost** — they're
emitted as `observations` and surfaced to the user in the "观察"
section, where the user makes the call. The matcher itself just doesn't
act on them.

## Workflow

This skill has **four sharply separated phases**. Do them in order. Do
not collapse phase 1 into phase 2.

Phase 2.5 (topic confirmation) is **conditional**: only run it if the
user picks option A or B in the phase-2 gate. Skipping it for C/D avoids
asking the user to engage with topic discussion when they're not going
to do any sourcing — wasted dialogue is worse than no dialogue.

### Phase 1 — Run the analyzer (deterministic, fast)

```bash
python3 ~/.claude/skills/refmatch/scripts/analyze.py "<path/to/paper.docx>" --out /tmp/refmatch_result.json --pretty
```

Read the JSON. Shape:

```
{
  "branch": "with_reflist" | "no_reflist",
  "title_guess":  <best-effort paper title>,
  "headings":     [<section heading>, ...],
  "paper_excerpt": <first ~3000 chars of body — typically title + abstract>,
  "stats":  { in_text_citations_unique, ref_list_entries,
              matched, to_trace, orphans, observations,
              ref_list_parse_errors, ... },
  "matched":      [{ citation, reference }, ...],   // ✅
  "to_trace":     [{ citation, near_match_in_b }, ...],  // ❌
  "orphans":      [ Reference, ... ],                    // ⚠️
  "observations": [{ kind, summary, ... }, ...],         // 💡
  "ref_parse_errors": [...],
  "citation_parse_diagnostics": [...],
  "domain_fingerprint": [<title>, ...]
}
```

`observations` are pre-computed mechanical findings: same-author with
different years in B, suspected surname typos, multi-year clusters in B.
Each has a ready-to-show `summary` string.

`title_guess` / `headings` / `paper_excerpt` together let you understand
what the paper is actually about — used in the topic-confirmation step
below.

### Phase 2 — Diff overview + sourcing gate (★) — STOP HERE

Render this report to the chat. **Render in the user's chat language**
(see Language policy at top of this file). The Chinese template below
is the canonical structure; preserve section order, emoji, and the
A/B/C/D options, but translate all prose to match the user's language.

The four-option menu at the end (the "下一步动作" block) has fixed
**structure** specified by the author — keep the option letters,
order, and the "title line + description paragraph" beat — but the
prose itself translates.

```markdown
我已读完《<paper filename>》并跑完了引用核对。下面是概览，请选择下一步动作。

## 📊 总览

- 文中独立引用：**X 条**（共出现 Y 次）
- 文后列表条目：**Z 条**
- 解析失败条目：N（若 >0，下面列出）

| 类别 | 数量 | 含义 |
|---|---|---|
| ✅ 已匹配 | M | 正文与文后对应清楚，无需处理 |
| ❌ 缺失文献（待溯源） | **K** | 正文引用了但文后没有 → 本工具的核心目标 |
| ⚠️ 无引用文献 | J | 文后列了但正文从未引用 → 删或补引 |

---

## ❌ 缺失文献（待溯源）（K 条）

按出现顺序列表，每条带：
- 引用原始文本
- 形态（括号 / 叙述）
- 所在句节选（context_sentences[0]，截 ~120 字符）

用表格或编号清单——条目多用表格，少（≤5）用清单。

---

## ⚠️ 无引用文献（J 条）

列出每条 `raw_text` 截断到 ~100 字符。这部分不需要 AI 溯源——它们都在文后了，缺的是正文里加引用。

---

## 💡 观察

把 `observations` 里每条的 `summary` 字段照搬即可（已经是中文/英文成句）。然后**可选**追加你自己的领域推断——例如「⚠️ 区里 Foster 2015、Raskin 1979/1988 都是经典自恋量表论文，作者很可能在方法部分用了 NPI/FFNI 等缩写却忘了引原作者」。
区别：来自 observations 的发言是"机械可证"的；来自你的推断要说明"我猜"。⚠️ 区（无引用文献）里如果出现明显是同一类主题/同一份量表的多条，是产出领域推断的好素材。

如果 `observations` 为空且你也没领域观察，省略本节。

---

## 下一步

> **Render in user's chat language.** The Chinese below is the
> canonical phrasing; translate prose freely but keep the A/B/C/D
> letters, the option order, and the structural beats (title line +
> description paragraph, blank line between options).

请选择下一步动作：

A. 全部溯源
对全部 K 条缺失文献逐条联网检索，每条产出 Top 3 候选，含完整 APA 7 格式与可点击 DOI。溯源前会先与你核对论文主题以提升检索精度，最终生成 `<paper>-refmatch.md` 完整报告。

B. 仅溯源指定条目
仅对你指定的若干条进行联网检索，其余条目在报告中列出原始引用并标注「用户选择跳过」。同样会先与你核对论文主题。请回复编号清单，格式支持 `1,3,5` / `1-4` / `除 2,9`（任选一种）。

C. 暂不溯源，仅出诊断报告
不做联网检索，将审查结果直接写到 `<paper>-refmatch.md`。

D. 取消本次审查
不写任何文件，会话结束。中间数据保留在 `/tmp/refmatch_result.json`，下次可直接复用。
```

**Token-cost heads-up (conditional):**

If `K ≥ 15`, add exactly one extra line **immediately before** the
"请选择下一步动作" / "What would you like to do next" line, in italics.
Chinese canonical:

> *⚠️ 缺失文献数量较多（K 条），选择 A 全部溯源可能消耗大量 token（约 K × 3-5K tokens）。如果只想抽查部分，建议选 B。*

English version (render this if the user is using English):

> *⚠️ Many citations to trace (K). Option A may consume substantial tokens (~K × 3-5K). If you want to sample, pick B.*

This is a heads-up, not a recommendation. Don't add "(recommended)" or
"(推荐)" markers — let the user choose freely.

**Branch-specific notes:**

- If `branch == "no_reflist"`, add right after 总览: a one-line note
  that no "References / 参考文献" heading was found, so every citation
  went to ❌. This branch typically gives a very large K (50+); the
  heads-up above will trigger and naturally warn the user.
- If `ref_parse_errors` is non-empty, list them under 总览 with raw text
  truncated to ~120 chars. These could be valid entries that didn't
  parse; the user might want to fix and re-run before paying for searches.

**Interpreting the user's reply:**

The new option text doesn't show explicit trigger codes, so users may
type the letter (`A`), a fragment of the option title ("全部溯源" /
"trace all"), or a paraphrase. Be liberal in parsing intent:

- → **A**: `A` / `a`, or any "do everything" intent — `go`, `开始`,
  `全部`, `全部溯源`, `run all`, `trace all`, `yes`, etc.
- → **B**: any string containing a number list, range, or "except"
  expression: `1,3,5`, `1-4`, `除 2,9`, `except 2 and 9`, `搜 1 和 3`,
  `not 2, 9`, etc. After parsing, **echo back the resolved subset**
  e.g. "将搜索 #1, #3, #4, #7 共 4 条，跳过其余 8 条。回复 ok 开始。"
  (English equivalent: "Will search #1, #3, #4, #7 (4 items), skip the
  remaining 8. Reply 'ok' to start."). Wait for one more confirmation.
- → **C**: `C` / `c`, or any "skip the search" intent — `仅诊断`,
  `先不溯源`, `暂不溯源`, `diagnose only`, `report only`, `no search`
- → **D**: `D` / `d`, or any "stop / cancel" intent — `停`, `取消`,
  `stop`, `abort`, `cancel`, `nevermind`

Ambiguous replies ("看着办" / "随便" / "your call" / "whatever") → ask
the user to clarify. Never silently default to A — the whole gate
exists to prevent unauthorized sourcing.

**Do not start phase 2.5 or phase 3 until the user has explicitly
picked A or B.** No implicit "they probably want me to continue."

### Phase 2.5 — Topic confirmation (conditional)

**Run this phase only if the user picked A or B above.** Skip entirely
for C and D.

Why this phase exists: every search query in phase 3 is implicitly
conditioned on what you think the paper is about. If your understanding
is narrow, you'll reject correct candidates as "off-topic." Real failure
mode from testing: a Naidu et al. (2019) paper on **narcissism +
alcohol** was wrongly rejected in early sourcing because the topic frame
was narrowed to "narcissism in the workplace" — but the cited paper was
actually relevant to a measurement-development paper because the paper
under review developed a narcissism CRT and naturally cited narcissism
work across domains.

Why this phase is **here** (post-gate, pre-sourcing) rather than earlier:
topic discussion is only useful if you're going to search. If the user
picks C or D, asking them about topic is wasted dialogue. Just-in-time.

Form the topic summary from JSON fields:

1. `title_guess` — the paper's title.
2. `headings` — section structure (Abstract, Method, Study 1, etc.) —
   reveals design (theory paper vs. scale development vs. meta-analysis).
3. `paper_excerpt` — first ~3000 chars. Usually title + abstract +
   opening intro. The abstract is the single best signal.
4. `domain_fingerprint` — top reference titles, anchoring the field.

Produce a topic summary like this, tailored to the paper. **Render in
the user's chat language** — the Chinese version below is the canonical
phrasing.

Chinese canonical:

> 开始溯源前，先跟你确认下我对这篇论文的理解，确保检索方向不偏：
>
> **标题**：<title_guess>
>
> **类型**：<theory paper / 量表开发 / meta-analysis / 实验报告 / ...>
>
> **核心主题**：<3-4 句话概括 — based on abstract; cover what construct,
> what method, what's novel, what conclusion>
>
> **关键概念关键词**：<5-10 个 — 用于后续判断"某条候选跟本文是否相关"。
> **请重点校准这一行**——它直接决定我会不会把正确候选误判为偏题。>
>
> 请校准或补充。回复 `对` / `ok` 即可开始溯源。

English equivalent (use this shape when the user is in English):

> Before I start sourcing, let me confirm my understanding of this paper
> so the searches aim in the right direction:
>
> **Title**: <title_guess>
>
> **Type**: <theory paper / scale development / meta-analysis / empirical study / ...>
>
> **Core topic**: <3-4 sentence summary from the abstract — construct,
> method, novelty, conclusion>
>
> **Key concept keywords**: <5-10 terms — used to judge whether a
> candidate is on-topic. **Please calibrate this line in particular** —
> it directly determines whether I might dismiss a correct candidate as
> off-topic.>
>
> Please correct or supplement. Reply `ok` to begin sourcing.

Wait for user input. Then proceed to phase 3 with the confirmed/refined
understanding.

### Phase 3 — AI sourcing (after topic confirmation)

For each Citation in `to_trace` (filtered if user picked B with a
subset), run a web search to find the most likely source. Use these
inputs together:

1. **Paper-level topic** — the topic summary you confirmed with the user
   in phase 2.5. **This is your primary relevance filter**: when scoring
   candidates, ask "does this paper's topic fit the user's paper, OR
   any sub-theme the user explicitly named?" Be **inclusive** — many
   transitive citations are tangential evidence (e.g., a narcissism-and-
   CRT paper may cite a narcissism-and-alcohol paper for one shared
   sub-finding). Don't dismiss based on surface mismatch.
2. **Citation signals** — `first_author_surname`, `year`, `year_suffix`,
   `is_et_al` (→ `expected_author_count` of 1 / 2 / ≥3).
3. **Local context** — `citation.context_sentences`. The surrounding
   text tells you the specific point the citation supports. Use it
   together with the paper-level topic, not instead of it.
4. **Near match advisory** — `near_match_in_b` (if present): if the
   observation said the citation might be a year typo of a B-side
   entry, your first search query should test that hypothesis.
5. **Domain fingerprint** — `domain_fingerprint` is a list of the
   longest titles already in the reference list. Cite a couple as
   context in your search query.

For each citation, do **one search** (occasionally two if the first is
inconclusive). Evaluate up to 5 results, pick **Top 3 candidates** that
satisfy:

- First-author surname matches.
- Year matches exactly (or `n.d.` lines up with an undated work).
- Author count consistent with `expected_author_count` (et al. → ≥3).
- Topic plausibly fits context + domain fingerprint.

Produce full APA-7 metadata per candidate. The user picks — your job is
to give them the right 3 options, not to be confident about #1.

Set realistic expectations: many "leaked" cites are transitive with
very little disambiguating signal. Some will produce no plausible
candidate. Flag those as unresolved rather than fabricating.

### Phase 4 — Render the final Markdown report

Read `references/apa7_format.md` for rendering rules. There are **two
templates** in that file:

- **Full report** (modes A and B): 总览 / ❌ 缺失文献 (with Top-3
  candidates) / ⚠️ 无引用 / 💡 观察.
  - In B mode, the ❌ section additionally lists user-skipped items
    under a "用户选择跳过" sub-block, with no candidates.
- **Diagnostic report** (mode C): 总览 / ❌ 缺失文献 (no candidates) /
  ⚠️ 无引用 / 💡 观察.

**Neither template lists ✅ matched entries in the body.** The matched
count is in 总览 (audit metric); the full mapping is in
`/tmp/refmatch_result.json`. The 80+ matched entries aren't action
items — including them would bury the ❌ section that the user actually
came here for.

Write the report to a sibling of the input docx, named
`<paper>-refmatch.md`. Tell the user the path.

## Important behaviors

- **Never claim a citation is "verified" or "correct"**. Phase 3 output
  is a search-result candidate. Final judgment is the user's.
- **When the user pushes back on a candidate** ("that's the wrong
  Smith"), search again with their hint; don't just apologize.
- **Don't recap the matched list**. The user does not need to read
  through 80 references that worked.
- **Group authors** ("World Health Organization", "American Psychological
  Association") have multi-word surname-shaped fields; treat them as
  ordinary surnames for matching — the analyzer already does.
- **n.d. citations** are the hardest case. Don't burn extra searches on
  them; one careful query, then surface as unresolved if ambiguous.

## Troubleshooting

- **"No citations found"**: document may still have field codes. Ask
  the user to unlink citations in Word and re-export.
- **"Many parse errors in reference list"**: list may be too irregular
  for the parser. Show them the errors and offer manual fixup, or
  proceed with the partial diff and warn that some matches may be false
  negatives.
- **"Too many to trace (50+)"**: this is the no_reflist branch or a
  paper genuinely missing many entries. Tell the user the cost (~2-5k
  tokens per traced citation) and let them pick a subset.

## Language policy

The prose templates in this document (gate report, topic-confirmation
prompt, final report templates) are written canonically in **Chinese**
because that's the author's working language — but the skill is NOT
locked to Chinese. **Detect the user's chat language and render all
prose in that language.** Hand a Chinese-speaking user Chinese chrome;
hand an English-speaking user English chrome.

What's fixed across languages (do NOT translate or substitute):

- Section order: 总览 / Overview → ❌ → ⚠️ → 💡 → ⛔
- Emoji vocabulary: ✅ ❌ ⚠️ 💡 📊 ⛔ (semantic anchors)
- Option letters: A / B / C / D (don't become 甲乙丙丁 or 1234)
- JSON field names and concept identifiers: `matched`, `to_trace`,
  `orphans`, `observations`, `near_match_in_b`, `domain_fingerprint`
- File naming: `<paper>-refmatch.md`, `/tmp/refmatch_result.json`

What translates (preserve meaning + structure, but render in the user's
language):

- All chapter headings, option titles, descriptions, prompts
- Token warnings, branch notes, parse-error explanations
- Any prose inside the gate report and final report

Quick glossary for English equivalents of section labels:

| Chinese | English |
|---|---|
| 📊 总览 | 📊 Overview |
| ❌ 缺失文献（待溯源） | ❌ Missing references (to be sourced) |
| ❌ 缺失文献（已溯源） | ❌ Missing references (sourced) |
| ⚠️ 无引用文献 | ⚠️ Unreferenced entries |
| 💡 观察 | 💡 Observations |
| ⛔ 解析失败 | ⛔ Parse failures |
| 用户选择跳过 | User-skipped |

The YAML frontmatter `description` stays English — that's a system-level
trigger string, not user-facing prose.
