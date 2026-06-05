# APA 7 rendering & final-report template

Loaded by RefMatch's phase 4 (final Markdown rendering). Two parts:
APA 7 formatting rules for candidates, then the report skeleton.

## Part 1 — APA 7 formatting rules

Render each candidate as a single APA 7 string. Common types (journal
article / book / book chapter / conference paper) cover 95% of cases.

### Journal article (most common)

```
Surname, F. M., & Surname, F. M. (Year). Title of article in sentence case. *Journal Name in Title Case*, Volume(Issue), pages. https://doi.org/...
```

Notes:
- Italicize journal name and volume number (Markdown `*…*`).
- Title is **sentence case**: capitalize only the first word, the first
  word after a colon, and proper nouns. Search results usually give you
  Title Case — convert.
- Use `&` (not "and") for the final author.
- 3-20 authors: list all. 21+: list first 19, then `…`, then last
  author. In practice you'll rarely exceed six here.

Example:
```
Smith, J. A., & Lee, M. (2020). Decision-making under uncertainty in collaborative settings. *Journal of Cognitive Science*, 15(2), 100–120. https://doi.org/10.1234/abcd
```

### Book

```
Surname, F. M. (Year). *Title of book in sentence case* (Nth ed.). Publisher.
```

### Book chapter

```
Surname, F. M. (Year). Title of chapter in sentence case. In F. M. Editor (Ed.), *Title of book* (pp. X–Y). Publisher.
```

### Conference paper / proceedings

```
Surname, F. M. (Year, Month). Title of paper in sentence case [Paper presentation]. Conference Name, Location.
```

### Group author

```
World Health Organization. (Year). *Title of report*. URL or DOI if available.
```

### News article (with date)

```
Surname, F. M. (Year, Month Day). Title of article in sentence case. *Newspaper Name*. https://...
```

### n.d. (no date)

Use literally `(n.d.)`. If the source supplies a year, prefer that and
note in the report that the in-text cite said `n.d.` but a candidate
work exists.

### DOI rendering

Render as a clickable Markdown link:

```
[https://doi.org/10.xxxx/yyyy](https://doi.org/10.xxxx/yyyy)
```

Always use `https://doi.org/` form, not bare `doi:` or `dx.doi.org`.

## Part 2 — Final report templates

> **Language note**: Templates below are written canonically in Chinese.
> See the Language policy section in SKILL.md — render in the user's
> chat language, but keep section order, emoji, the A/B mode candidate
> structure, and identifier names (matched / to_trace / orphans /
> observations). English section labels: 📊 Overview, ❌ Missing
> references (sourced/to be sourced), ⚠️ Unreferenced entries, 💡
> Observations, ⛔ Parse failures, "User-skipped" for the B-mode
> sub-block.

Two variants. Pick by mode (the user's choice in the phase-2 gate):

- **Full report** — modes A (all sourced) and B (subset sourced).
  Includes Top-3 candidates under ❌. B mode additionally lists user-
  skipped items under ❌ with no candidates.
- **Diagnostic report** — mode C (no sourcing). ❌ section lists raw
  citations + context only; no candidates.

**Neither template includes a ✅ matched list.** Both show the matched
count in 总览, but don't dump the 80+ matched entries into the body —
those aren't action items, just bookkeeping. The full matched mapping
is always available in `/tmp/refmatch_result.json` for the rare user
who wants it.

Both render in the user's prose language. Counts come from `stats`.
Fixed emoji: ✅ ❌ ⚠️ 💡.

### Template A/B — Full report (sourcing modes)

```markdown
# RefMatch 报告 — <paper filename>

## 📊 总览

- 文中独立引用：**X**（共出现 Y 次）
- 文后列表条目：**Z**
- ✅ 已匹配：**M**
- ❌ 缺失文献（已溯源）：**K**（含 N 条无候选）
- ⚠️ 无引用文献：**J**

> AI 溯源是尽力而为的辅助。每条候选必须由你人工确认后再写入文后列表。
> 如需查阅 M 条已匹配引用的完整对应关系，请打开 `/tmp/refmatch_result.json` 的 `matched` 字段。

---

## ❌ 缺失文献（已溯源）（K 条 — 请逐条核对）

对 `to_trace` 中每条，按如下格式渲染。**条目标题用 `### **N. ...**`
形式（H3 + 加粗），确保比正文大一号但小于二级章节，且足够显眼以便用
户快速跳读**。条目之间用 `---` 分隔。Top 3 候选用编号清单（不要表格，
APA 引文太长，表格会撑变形）：

​```markdown
### **N. `<citation.raw_text>` —— <kind: 括号 / 叙述>**

**所在句**：
> <context_sentences[0]>（如果有多个，把其他的列在下面）

**Top 候选**（标注可信度：🟢 高 / 🟡 中 / 🔴 低）：

1. **<标题>**
   - 作者：<all authors>
   - 期刊：*<journal>*, <vol>(<issue>), <pages>
   - DOI：[<doi-url>](<doi-url>)
   - **APA 7**：
     `<完整 APA 7 字符串，可直接复制>`

2. **<标题>**
   - …

3. **<标题>**
   - …

---
​```

（无候选时只渲染标题行下面一行：
`⛔ 未找到可信候选。建议手动检索。`，不要编造。）

**B 模式专属**：在所有已搜索条目渲染完后，追加一个 `### 用户选择跳过`
sub-section，列出未搜索的条目（仅原始引用 + 所在句），不出候选：

​```markdown
### 用户选择跳过（J 条）

按你的指示未做联网检索。下次可单独触发 RefMatch 补搜。

- `<citation.raw_text>` —— 所在句节选: <context_sentences[0][:120]>...
- …
​```

---

## ⚠️ 无引用文献（J 条）

- `<reference.raw_text>` —— <first_author> <year>
- …

通常是上一稿删了正文引用但忘了删列表，或者是引用了量表却未引原作者。
请人工核对：是删条目，还是补正文引用。

---

## 💡 观察

把 analyzer 的 `observations[*].summary` 照搬到本节，每条一行。

如果你（agent）从 ❌ 候选 / ⚠️ 标题 / 领域指纹中得到了进一步的领域推断，
可以**追加**几条，但要标明"推测：…"，与机械观察区分。

如果 `observations` 为空且你也没观察可加，省略本节。

---

## ⛔ 解析失败（若有）

如果 `ref_parse_errors` 非空：

- `<raw_text>` —— <reason>
- …

这些条目在 diff 时被跳过。可能是合法但格式问题，修好后重跑可恢复部分匹配。
```

### Template C — Diagnostic report (no sourcing)

Shorter. The user picked C because they want the diff, not the AI
candidates. Don't include ✅ or candidates. Don't include any text
about "AI 溯源" — there wasn't any.

```markdown
# RefMatch 诊断报告 — <paper filename>

## 📊 总览

- 文中独立引用：**X**（共出现 Y 次）
- 文后列表条目：**Z**
- ❌ 缺失文献（待溯源）：**K**
- ⚠️ 无引用文献：**J**

> 本次未做联网溯源。下次想搜时，对同一文件再次触发 RefMatch 并在
> 概览处选 A 或 B 即可。

---

## ❌ 缺失文献（待溯源）（K 条）

每条按如下格式渲染（仍用 H3 + 加粗 + `---` 分隔，便于浏览）：

​```markdown
### **N. `<citation.raw_text>` —— <kind: 括号 / 叙述>**

**所在句**：
> <context_sentences[0]>（多个时全列出）

---
​```

---

## ⚠️ 无引用文献（J 条）

- `<reference.raw_text>` —— <first_author> <year>
- …

---

## 💡 观察

`observations[*].summary` 照搬。可追加领域推断（标"推测："）。
为空则省略本节。

---

## ⛔ 解析失败（若有）

如果 `ref_parse_errors` 非空：

- `<raw_text>` —— <reason>
- …
```

## Implementation notes

- Use the user's prose language consistently. Structure stays the same.
- **No ✅ matched section in any mode**. The count is in 总览; the full
  data is in the analyzer JSON. The 80+ matched entries aren't action
  items — they're just bookkeeping, and rendering them would bury the
  ❌ section that the user actually needs.
- B mode: include the "用户选择跳过" sub-block under ❌ so the user
  has a single, complete view of all their leaks.
- All modes use H3 (`###`) + bold + `---` separators for ❌ items —
  visually weighty enough to jump between with cmd-F.
