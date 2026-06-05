# RefMatch

> An Agent Skill that cross-checks the in-text citations in an APA-7 `.docx`
> paper against its reference list, surfaces the citations that "leaked"
> (cited in the body but missing from the list), and uses web search to
> find the most likely source for each gap.

[English](#english) · [中文](#中文)

---

## English

### Overview

Researchers who enter their citations by hand, without using a reference
manager such as Zotero, often cite a work in the text yet forget to add it
to the reference list. These omissions are usually transitive citations
(works encountered through another paper), and reconciling every in-text
citation against the reference list by hand is slow and laborious.
RefMatch automates that reconciliation:

1. **Parses the `.docx`** — separates the body from the reference list and
   extracts every in-text citation and every reference entry. Tables are
   included, since APA 7 places them after the reference section and they
   often cite their sources.
2. **Computes a strict diff** into four categories:
   - ✅ **Matched** — cited and listed
   - ❌ **Missing** — cited but absent from the list (the primary target)
   - ⚠️ **Unreferenced** — listed but never cited
   - 💡 **Observations** — mechanical hints (year typos, near-miss
     surnames, same-author multi-year clusters)
3. **Pauses and reports** before doing anything costly, then lets you
   choose: source all / source selected / diagnose only / cancel.
4. On your confirmation, **web-searches each missing citation** and returns
   the top three candidates with full APA-7 formatting and clickable DOIs.
5. **Renders a clear Markdown report** for you to verify by hand.

### Design principles

- **Reconcile the difference, not the whole bibliography.** Accuracy and
  speed both come from sourcing only the handful of citations that actually
  went missing.
- **A clear division of labour.** Deterministic parsing and diffing run in
  Python (reliable and reproducible); fuzzy web sourcing runs in the host
  agent (judgement); the researcher makes the decisions (topic, scope, and
  final verification).
- **An explicit stop before spending.** Web search is the most
  resource-intensive step, so the skill never searches on its own — it
  presents the overview and waits for your decision.

### Requirements

- A host that supports Agent Skills (e.g. Claude Code, or any agent that
  loads `SKILL.md`-style skills), with web search available for the
  sourcing step.
- Python 3.9+ with [`python-docx`](https://pypi.org/project/python-docx/):
  ```bash
  pip install python-docx
  ```
- Input must be a `.docx` file in APA 7 style, with citations **unlinked**
  (plain text rather than Zotero/EndNote field codes — use "Convert
  citations to plain text" in Word first).

### Installation

**Option A — clone into your skills folder (Claude Code):**

```bash
git clone https://github.com/zhongzhengshen/RefMatch-Skill.git ~/.claude/skills/refmatch
```

**Option B — download and drop in:** download the repository as a ZIP from
GitHub, unzip it, and place the folder (the one containing `SKILL.md`) into
your agent's skills directory.

Once installed, ask your agent something like *"use refmatch to check the
citations in this paper"* and attach a `.docx`.

### How it runs

```
.docx → [Python] parse + diff → [STOP] overview & choose A/B/C/D
        → (if A/B) confirm topic → [Agent] web-source missing refs
        → render <paper>-refmatch.md
```

You can also run the parser on its own to inspect the raw diff as JSON:

```bash
python3 scripts/analyze.py path/to/paper.docx --out result.json --pretty
```

### Scope and limitations

- APA 7 only; other citation styles are not supported.
- `.docx` only (no PDF), and citations must be unlinked.
- AI sourcing is best-effort. Transitive citations carry little
  disambiguating information, so some will return without a confident
  candidate. The final judgement is always yours.

### Language

The skill renders its prose in **your chat language** (a Chinese paper with
a Chinese conversation yields a Chinese report; English yields English). The
section structure, emoji, option letters, and APA formatting stay consistent
across languages.

### License

[MIT](LICENSE)

---

## 中文

### 简介

习惯手动录入引用、不使用 Zotero 等文献管理工具的研究者，经常会在正文中引用某篇文献，却忘记将其补入文后的参考文献列表。这类遗漏多为转引（通过其他论文了解到的文献），靠人工逐一核对文中引用和文献列表非常耗时耗力，RefMatch 正是用来自动完成这项核对：

1. **解析 `.docx`**：切分正文与参考文献列表，提取全部文中引用与文后条目。表格内容一并纳入——APA 7 规范将表格置于参考文献之后，而表格中常含引用。
2. **执行严格比对**，归为四类：
   - ✅ **已匹配**——既引用、也列出
   - ❌ **缺失文献**——已引用但列表中缺失（核心目标）
   - ⚠️ **无引用文献**——已列出但正文从未引用
   - 💡 **观察**——机械线索（年份笔误、姓氏近似、同作者多年份簇）
3. **先暂停并汇报**，再交由你选择：全部溯源 / 指定溯源 / 仅诊断 / 取消。
4. 经你确认后，**对每条缺失文献联网检索**，给出 Top 3 候选，附完整 APA 7 格式与可点击 DOI。
5. **生成排版清晰的 Markdown 报告**，供你人工核对。

### 设计理念

- **只核对差集，不重建整份文献表。** 准确与高效，都源于"仅溯源真正遗漏的那一小部分"。
- **明确的职责分工。** 确定性的解析与比对由 Python 完成（稳定、可复现）；模糊的联网溯源交由宿主 agent（需要判断）；研究者负责决策（确定主题、范围与最终核对）。
- **动用资源前的明确停顿。** 联网检索是最耗资源的步骤，因此 skill 绝不自行检索——它先呈现概览，等待你的决定。

### 运行环境

- 支持 Agent Skill 的宿主（如 Claude Code，或任何可加载 `SKILL.md` 式 skill 的 agent），溯源步骤需具备联网搜索能力。
- Python 3.9+ 及 [`python-docx`](https://pypi.org/project/python-docx/)：
  ```bash
  pip install python-docx
  ```
- 输入须为 `.docx` 文件、APA 7 格式，且引用已 **unlink**（普通文本，而非 Zotero/EndNote 域代码——请先在 Word 中"转换为纯文本"）。

### 安装

**方式 A — clone 至 skills 目录（Claude Code）：**

```bash
git clone https://github.com/zhongzhengshen/RefMatch-Skill.git ~/.claude/skills/refmatch
```

**方式 B — 下载放入**：从 GitHub 下载仓库 ZIP，解压后将含 `SKILL.md` 的文件夹放入你 agent 的 skills 目录。

安装后，向 agent 说明类似 *"用 refmatch 帮我核对这篇论文的引用"* 并附上 `.docx` 即可。

### 适用范围与局限

- 仅支持 APA 7，不支持其他引用格式。
- 仅支持 `.docx`（不支持 PDF），且引用须已 unlink。
- AI 溯源为尽力而为：转引文献可供消歧的信息有限，部分条目可能无法返回可信候选。最终判断始终在你。

### 语言

skill 会以**你的对话语言**输出（中文论文配中文对话即生成中文报告；英文则生成英文报告）。章节结构、emoji、选项字母与 APA 格式在不同语言下保持一致。

### 许可证

[MIT](LICENSE)
