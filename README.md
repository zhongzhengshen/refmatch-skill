# RefMatch

> An Agent Skill that cross-checks the in-text citations in an APA-7 `.docx`
> paper against its reference list, surfaces the citations that "leaked"
> (cited in the body but missing from the list), and uses web search to
> find the most likely source for each gap.

[English](#english) · [中文](#中文)

---

## English

### What it does

Many authors hand-type their citations instead of using Zotero/EndNote.
With that workflow it's easy to **cite a work in the text but forget to
add it to the reference list** — typically a transitive citation (a work
you met through another paper). Checking 90+ citations by eye is slow and
error-prone.

RefMatch automates exactly that diff:

1. Parses the `.docx` — splits body vs. reference list, extracts every
   in-text citation and every reference entry (tables included, since
   APA puts tables after the references).
2. Computes a strict diff into four buckets:
   - ✅ **matched** — cited and listed
   - ❌ **missing** — cited but not in the list (the thing you came for)
   - ⚠️ **unreferenced** — listed but never cited
   - 💡 **observations** — mechanical hints (year typos, surname
     near-misses, same-author multi-year clusters)
3. **Stops and reports** before doing anything expensive, then lets you
   choose: trace all / trace some / diagnose only / cancel.
4. On your go-ahead, web-searches each missing citation and returns the
   top 3 candidates with full APA-7 formatting and clickable DOIs.
5. Renders a tidy Markdown report for you to verify by hand.

### Design principles

- **Trace only the diff, not the whole bibliography.** The accuracy and
  speed both come from sourcing just the handful that actually leaked.
- **Three-way division of labour.** Deterministic parsing/diff runs in
  Python (reliable, reproducible); fuzzy web sourcing runs in the host
  agent (judgement); the human makes the calls (topic, scope, final
  verification).
- **A hard stop before spending.** Web search is the most token-expensive
  step, so the skill never auto-searches — it shows you the overview and
  waits for an explicit choice.

### Requirements

- A host that supports Agent Skills (e.g. Claude Code, or any agent that
  loads `SKILL.md`-style skills) with web search available for phase 3.
- Python 3.9+ with [`python-docx`](https://pypi.org/project/python-docx/):
  ```bash
  pip install python-docx
  ```
- Input must be `.docx`, APA 7, with citations **unlinked** (plain text,
  not Zotero/EndNote field codes — use "Convert citations to plain text"
  in Word first).

### Installation

**Option A — clone into your skills folder (Claude Code):**

```bash
git clone https://github.com/zhongzhengshen/refmatch-skill.git ~/.claude/skills/refmatch
```

**Option B — download and drop in:** grab the repo as a ZIP from GitHub,
unzip it, and place the folder (containing `SKILL.md`) into your agent's
skills directory.

After installing, just ask your agent something like *"use refmatch to
check the citations in this paper"* and attach a `.docx`.

### How it runs

```
.docx → [Python] parse + diff → [STOP] overview & choose A/B/C/D
        → (if A/B) confirm topic → [Agent] web-source missing refs
        → render <paper>-refmatch.md
```

You can also run the parser standalone to see the raw diff JSON:

```bash
python3 scripts/analyze.py path/to/paper.docx --out result.json --pretty
```

### Scope & limitations

- APA 7 only. Other citation styles aren't supported.
- `.docx` only (no PDF). Citations must be unlinked.
- AI sourcing is best-effort — transitive citations carry little
  disambiguating signal, so some will come back with no confident
  candidate. The final call is always yours.

### Language

The skill renders its prose in **your chat language** (Chinese paper +
Chinese chat → Chinese report; English → English). Section structure,
emoji, option letters, and APA formatting stay fixed across languages.

### License

[MIT](LICENSE)

---

## 中文

### 这是什么

很多作者手敲引用、不用 Zotero。这种写法很容易**正文引了某篇、却忘了把它整理进文后参考文献列表**——典型是"转引"（通过别的论文了解到的文献）。靠肉眼核对 90 多条引用又慢又容易看花眼。

RefMatch 就是自动做这个差集比对：

1. **解析 `.docx`**：切分正文与参考文献列表，提取全部文中引用和文后条目（含表格——APA 标准把表格放在 References 之后，表里常有引用）。
2. **严格比对**，分四类：
   - ✅ **已匹配**——引了也列了
   - ❌ **缺失文献**——引了但列表里没有（核心目标）
   - ⚠️ **无引用文献**——列了但正文从没引
   - 💡 **观察**——机械线索（年份笔误、姓氏近似、同作者多年份簇）
3. **先停下报告**，再让你选：全部溯源 / 指定几条 / 仅诊断 / 取消。
4. 你确认后，对每条缺失文献联网检索，给出 Top 3 候选 + 完整 APA 7 格式 + 可点 DOI。
5. 生成排版清晰的 Markdown 报告，供你人工核对。

### 设计理念

- **只追差集，不重做整份**：准确和高效都来自"只溯源真正漏掉的那一小撮"。
- **三方分工**：确定性的解析/比对用 Python（稳、可复现）；模糊的联网溯源交给宿主 agent（要判断）；人来拍板（定主题、定范围、终核对）。
- **花钱前强制刹车**：联网检索最费 token，所以绝不自动搜——先给你看概览，等你明确选择。

### 运行环境

- 支持 Agent Skill 的宿主（如 Claude Code，或任何能加载 `SKILL.md` 的 agent），第 3 阶段需要联网搜索能力。
- Python 3.9+ 和 [`python-docx`](https://pypi.org/project/python-docx/)：
  ```bash
  pip install python-docx
  ```
- 输入须为 `.docx`、APA 7 格式、引用已 **unlink**（普通文本，不能是 Zotero/EndNote 的域代码——先在 Word 里"转换为纯文本"）。

### 安装

**方式 A — clone 到 skills 目录（Claude Code）：**

```bash
git clone https://github.com/zhongzhengshen/refmatch-skill.git ~/.claude/skills/refmatch
```

**方式 B — 下载放入**：从 GitHub 下载仓库 ZIP，解压后把含 `SKILL.md` 的文件夹放进你 agent 的 skills 目录。

装好后，直接对 agent 说类似 *"用 refmatch 帮我核对这篇论文的引用"* 并附上 `.docx` 即可。

### 适用范围与局限

- 仅支持 APA 7，不支持其他引用格式。
- 仅支持 `.docx`（不支持 PDF），引用须已 unlink。
- AI 溯源是尽力而为——转引文献信息量有限，部分会查不到可信候选。最终判断永远在你。

### 语言

skill 会用**你的聊天语言**渲染（中文论文 + 中文对话 → 中文报告；英文 → 英文报告）。章节结构、emoji、选项字母、APA 格式跨语言保持固定。

### 许可证

[MIT](LICENSE)

---

🤖 Built with [Claude Code](https://claude.com/claude-code).
