# readers_spec Design

純邏輯 Format Reader：把 Markdown 與 `*.toml.example` 轉成 `Part` dict。只用 `re` 與 `model`（`norm_hash`、`disambiguate_fqns`、`make_part`）。所有常數/正規式都在 `import.txt`（前綴 `SPEC_`）。所有回傳的集合一律是 `sorted(set(...))` 產生的 `list`，絕不回傳 Python `set`。行號一律 1-based（`enumerate(text.splitlines(), start=1)`）。

錯誤訊息（固定字串）：
- `uri` 不是 `str` 或是空字串 → `raise ValueError("uri must be a non-empty str")`
- `text` 不是 `str` → `raise ValueError("text must be a str")`

端到端 dry-run（Markdown）：
`uri="a.md"`，`text="# Doc\n\nIntro line\n\n## Config\n- `--dry-run` flag\n- second\n```\n## not heading\n```\ntail"`
- `spec_split_blocks` → 4 個 block：`{start:3,end:3,context_path:["# Doc"],body:"Intro line"}`、`{6,6,["# Doc","## Config"],"- `--dry-run` flag"}`、`{7,7,["# Doc","## Config"],"- second"}`、`{11,11,["# Doc","## Config"],"tail"}`（第 9 行在 fence 內被跳過）。
- `spec_breadcrumb_fqn` → `"a.md::Doc"`、`"a.md::Doc > Config"` ×3。
- `spec_assign_fqns` → `"a.md::Doc"`、`"a.md::Doc > Config"`、`"a.md::Doc > Config#2"`、`"a.md::Doc > Config#3"`。
- 第 2 個 block 的 anchors：`symbols=["DryRun","dry_run"]`，其他 list 皆空，`ignored=False`。

### classify_section
- 拿到：context_path: list[str] | None
- 交出：str（"reference" / "snapshot" / "active"）
- 要做的事：joined = "\n".join(context_path or [])（None 視為 []，把所有標題用換行串成一個字串，不寫迴圈也不寫 comprehension）；subs = SPEC_H1_LINE_RE.sub("", joined)（SPEC_H1_LINE_RE 為 re.compile(r"^#[^\S\n].*$", re.MULTILINE)：整行刪除所有 level-1 H1，即單一 "#" 後接任何非換行空白字元，包含空格 "# " 與 tab "#\t"；"## x"、"### x"、"#### x" 等 level >= 2 的子標題因第二個字元是 "#" 而全部保留檢查；讓產品名稱裡的字不會把整份文件判成非約束；不要用 startswith("# ")，那樣會漏掉 tab）；若 SPEC_REFERENCE_RE.search(subs)（參考的結構|參考對象|\bReferences?\b，大小寫敏感）回傳 "reference"；否則若 SPEC_SNAPSHOT_RE.search(subs)（現在的結構|20\d{2}-\d{2}-\d{2}|舊版快照|Changelog|Migration\s+History，IGNORECASE）回傳 "snapshot"；否則回傳 "active"；整個函式只有一個 `or` 與兩個早退 if，不寫迴圈、不寫 any()/comprehension。
- 例子：["# Product References"] → "active"；["#\tProduct References"] → "active"；["#\tProduct Changelog", "## Config"] → "active"；["# Doc", "## 1. Reference Structure"] → "reference"；["#\tDoc", "##\tReferences"] → "reference"；["# Doc", "## changelog"] → "snapshot"；["# Doc", "### 2024-05-01 notes"] → "snapshot"；["# Doc", "#### Migration History"] → "snapshot"；["## 現在的結構", "### References"] → "reference"；["# Doc", "## Config"] → "active"；[] → "active"；None → "active"

### spec_backtick_spans
- 拿到：text: str
- 交出：list[str]
- 要做的事：spans = SPEC_BACKTICK_RE.findall(text)（成對抓取 `...`，不跨行，任意長度，這樣短的 span 也會正確消耗其結尾反引號）；用 list comprehension 回傳 [s for s in spans if 2 <= len(s) <= 80]，保留出現順序、不去重、不 strip。
- 例子："a `x` b `ab` `c d`" → ["ab", "c d"]；"no ticks" → []；"`" + "a"*81 + "`" → []；"`--dry-run` and `make_part`" → ["--dry-run", "make_part"]

### spec_flag_names
- 拿到：span: str
- 交出：list[str]
- 要做的事：m = SPEC_FLAG_RE.match(span)（^--([a-z][a-z0-9-]{2,})$）；若不符回傳 []；name = m.group(1)；snake = name.replace("-", "_")；camel = "".join(p.capitalize() for p in name.split("-") if p)；回傳 [snake, camel]（固定這個順序）。
- 例子："--dry-run" → ["dry_run", "DryRun"]；"--verbose" → ["verbose", "Verbose"]；"--x" → []；"--Foo" → []；"dry-run" → []

### spec_find_paths
- 拿到：text: str
- 交出：list[str]
- 要做的事：回傳 sorted(set(SPEC_PATH_RE.findall(text)))；SPEC_PATH_RE 的副檔名順序把 toml.example/jsonl/json 放在 js 之前，並以 (?!\w) 作非字元邊界，所以 ".json" 絕不會被截成 ".js"、"x.com" 不會被當成 ".c"。
- 例子："Read config.toml.example and docs/spec.md" → ["config.toml.example", "docs/spec.md"]；"see data.json, a.js" → ["a.js", "data.json"]；"visit x.com" → []；"" → []

### spec_find_literals
- 拿到：text: str
- 交出：list[str]
- 要做的事：nums = SPEC_NUMBER_RE.findall(text)（\b\d+(?:\.\d+)?\b）；回傳 sorted(set(nums))[:12]（字串排序、去重、最多 12 個）。
- 例子："limit 12 and 3.5 and 12" → ["12", "3.5"]；"sha256 v2" → []；"1 2 3 4 5 6 7 8 9 10 11 12 13" → ["1", "10", "11", "12", "13", "2", "3", "4", "5", "6", "7", "8"]；"" → []

### spec_find_links
- 拿到：text: str
- 交出：list[str]
- 要做的事：對 SPEC_LINK_RE.findall(text) 的每個內容字串，以 "," 切開，每段 strip()，丟掉空字串；用一個 set comprehension 收集後回傳 sorted list。
- 例子："<!-- @link: model.make_part, b -->" → ["b", "model.make_part"]；"<!--@link:x--> <!-- @link: y, x -->" → ["x", "y"]；"no link" → []；"<!-- @link: , -->" → []

### spec_complex_tokens
- 拿到：span: str
- 交出：dict（keys: "symbols", "qualified", "paths"，值皆 sorted unique list[str]）
- 要做的事：paths = spec_find_paths(span)（呼叫兄弟函式抓嵌入的檔案路徑，已是 sorted unique list）；cleaned = SPEC_PATH_RE.sub(" ", span)（先把路徑換成空白，避免 a.toml 被當成 qualified）；qualified = {q for q in SPEC_QUALIFIED_RE.findall(cleaned) if q.rsplit(".", 1)[1].lower() not in SPEC_FILE_EXTS}（mod.sym，忽略 .py/.rs/.md/.json 等副檔名結尾；這是整個函式唯一帶 if 的 comprehension）；calls = set(SPEC_CALL_RE.findall(cleaned))（method call 名稱，任何長度都收）；tokens = set(SPEC_LONG_TOKEN_RE.findall(cleaned))（SPEC_LONG_TOKEN_RE 為 [A-Za-z_][A-Za-z0-9_]{2,}，直接用正規式取代 len >= 3 的過濾）；symbols = (calls | tokens) - SPEC_TYPE_WORDS（用集合差排除 str/int/float/bool/dict/list/None/String/Vec/Option/Result/u64/f64/usize，不寫 if）；回傳 {"symbols": sorted(symbols), "qualified": sorted(qualified), "paths": paths}；不寫巢狀迴圈、不寫 if/elif。
- 例子："model.norm_hash(x)" → {"symbols": ["model", "norm_hash"], "qualified": ["model.norm_hash"], "paths": []}；"cfg.load(\"a.toml\")" → {"symbols": ["cfg", "load"], "qualified": ["cfg.load"], "paths": ["a.toml"]}；"f(x) + abc" → {"symbols": ["abc", "f"], "qualified": [], "paths": []}；"self.cfg.get_value(key)" → {"symbols": ["cfg", "get_value", "key", "self"], "qualified": ["self.cfg.get_value"], "paths": []}；"Vec<String>" → {"symbols": [], "qualified": [], "paths": []}；"x = 5" → {"symbols": [], "qualified": [], "paths": []}；"" → {"symbols": [], "qualified": [], "paths": []}

### spec_classify_span
- 拿到：span: str
- 交出：dict（keys: "symbols", "qualified", "paths"，值皆 sorted list[str]）
- 要做的事：s = span.strip()；flags = spec_flag_names(s)；若 flags 非空回傳 {"symbols": sorted(flags), "qualified": [], "paths": []}；否則若 SPEC_IDENT_RE.match(s)（裸識別字）回傳 {"symbols": [s], "qualified": [], "paths": []}；否則若 SPEC_PATH_RE.fullmatch(s)（整個 span 就是檔案路徑）回傳 {"symbols": [], "qualified": [], "paths": [s]}；否則回傳 spec_complex_tokens(s)（呼叫兄弟函式，不重寫）；用 if/return 早退鏈，最多 3 個 if。
- 例子："--dry-run" → {"symbols": ["DryRun", "dry_run"], "qualified": [], "paths": []}；"make_part" → {"symbols": ["make_part"], "qualified": [], "paths": []}；"src/model.py" → {"symbols": [], "qualified": [], "paths": ["src/model.py"]}；"model.norm_hash(x)" → {"symbols": ["model", "norm_hash"], "qualified": ["model.norm_hash"], "paths": []}；" ab " → {"symbols": ["ab"], "qualified": [], "paths": []}

### extract_spec_anchors
- 拿到：text: str（非 str 必須 raise）
- 交出：dict（keys: "symbols", "qualified", "explicit_links", "paths", "literals" 為 sorted unique list[str]；"ignored" 為 bool）
- 要做的事：若 not isinstance(text, str) 則 raise ValueError("text must be a str")；symbols, qualified, paths = set(), set(), set()；for span in spec_backtick_spans(text)（長度 2..80、不跨行）：got = spec_classify_span(span)，symbols.update(got["symbols"])、qualified.update(got["qualified"])、paths.update(got["paths"])（CLI flag → snake_case 與 CamelCase、檔案路徑、裸識別字、複雜運算式皆由 spec_classify_span 處理）；迴圈後 paths.update(spec_find_paths(text))（整段文字也掃路徑）；回傳 {"symbols": sorted(symbols), "qualified": sorted(qualified), "explicit_links": spec_find_links(text), "paths": sorted(paths), "literals": spec_find_literals(text), "ignored": bool(SPEC_IGNORE_RE.search(text))}。
- 例子："Use `--dry-run` with `make_part` and `model.norm_hash(x)` in `src/model.py`; limit 12 <!-- @link: model.make_part, b -->" → {"symbols": ["DryRun", "dry_run", "make_part", "model", "norm_hash"], "qualified": ["model.norm_hash"], "explicit_links": ["b", "model.make_part"], "paths": ["src/model.py"], "literals": ["12"], "ignored": False}；"plain <!-- @ignore -->" → {"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": True}；"" → 全部空 list 且 "ignored": False；None → raise ValueError("text must be a str")；123 → raise ValueError("text must be a str")

### spec_line_kind
- 拿到：line: str, in_fence: bool
- 交出：str（"fence" / "code" / "blank" / "heading" / "item" / "text"）
- 要做的事：依序早退判斷：若 line.lstrip().startswith("```") 回傳 "fence"；若 in_fence 回傳 "code"；若 not line.strip() 回傳 "blank"；若 SPEC_HEADING_RE.match(line)（^#{1,4}\s+\S，不可縮排，##### 不算）回傳 "heading"；若 SPEC_LIST_ITEM_RE.match(line)（行首無縮排的 "- "、"* "、"1. "）回傳 "item"；否則回傳 "text"。
- 例子：("```python", False) → "fence"；("  ```", True) → "fence"；("## x", True) → "code"；("   ", False) → "blank"；("## Config", False) → "heading"；("##### deep", False) → "text"；("- a", False) → "item"；("12. b", False) → "item"；("  - nested", False) → "text"；("hello", False) → "text"

### spec_update_stack
- 拿到：stack: list[str], heading: str
- 交出：list[str]
- 要做的事：定義 level(h) = len(h) - len(h.lstrip("#"))；lv = level(heading)；kept = [h for h in stack if level(h) < lv]；回傳 kept + [heading]（新 list，不修改輸入）。
- 例子：(["# A", "## B", "### C"], "## D") → ["# A", "## D"]；([], "# A") → ["# A"]；(["# A"], "### C") → ["# A", "### C"]；(["# A", "## B"], "# Z") → ["# Z"]

### spec_make_block
- 拿到：cur: list[list], stack: list[str]
- 交出：list[dict]
- 要做的事：若 cur 為空回傳 []；否則回傳 [{"start": cur[0][0], "end": cur[-1][0], "context_path": list(stack), "body": "\n".join(item[1] for item in cur)}]；回傳 list 是為了讓呼叫端直接 blocks.extend(...) 而不必再寫 if。
- 例子（每個例子都是兩個參數 cur, stack）：
  - spec_make_block([], ["# A"]) → []
  - spec_make_block([], []) → []
  - spec_make_block([[3, "Intro line"]], ["# Doc"]) → [{"start": 3, "end": 3, "context_path": ["# Doc"], "body": "Intro line"}]
  - spec_make_block([[6, "- a"], [7, "  more"]], []) → [{"start": 6, "end": 7, "context_path": [], "body": "- a\n  more"}]
  - spec_make_block([[1, "a"], [2, "b"], [3, "c"]], ["# A", "## B"]) → [{"start": 1, "end": 3, "context_path": ["# A", "## B"], "body": "a\nb\nc"}]

### spec_split_blocks
- 拿到：text: str
- 交出：list[dict]（每個 dict 有 "start", "end", "context_path", "body"）
- 要做的事：blocks, cur, stack, in_fence = [], [], [], False；for idx, line in enumerate(text.splitlines(), start=1)：kind = spec_line_kind(line, in_fence)；若 kind in SPEC_BREAK_KINDS（fence/heading/blank/item 都會切斷區塊）則 blocks.extend(spec_make_block(cur, stack)) 並 cur = []；若 kind == "fence" 則 in_fence = not in_fence；若 kind == "heading" 則 stack = spec_update_stack(stack, line.strip())（heading 行本身不放進 body）；若 kind in ("item", "text") 則 cur.append([idx, line])；"code"（fence 內）與 "blank" 行一律丟棄；迴圈結束後再 blocks.extend(spec_make_block(cur, stack))；回傳 blocks；用三個平行 if 而非 if/elif 長鏈。
- 例子："# Doc\n\nIntro line\n\n## Config\n- `--dry-run` flag\n- second\n```\n## not heading\n```\ntail" → [{"start": 3, "end": 3, "context_path": ["# Doc"], "body": "Intro line"}, {"start": 6, "end": 6, "context_path": ["# Doc", "## Config"], "body": "- `--dry-run` flag"}, {"start": 7, "end": 7, "context_path": ["# Doc", "## Config"], "body": "- second"}, {"start": 11, "end": 11, "context_path": ["# Doc", "## Config"], "body": "tail"}]；"a\nb" → [{"start": 1, "end": 2, "context_path": [], "body": "a\nb"}]；"" → []；"# Only" → []

### spec_breadcrumb_fqn
- 拿到：uri: str, context_path: list[str]
- 交出：str
- 要做的事：titles = [h.replace("#", "").strip() for h in context_path]；crumb = " > ".join(titles)，若 titles 為空則 crumb = "root"；回傳 f"{uri}::{crumb}".replace("#", "")（先清除標題內外 "#" 再 strip，避免 `## Config ##` 殘留尾空白；base_fqn 完全不含任何 "#"，也不含行號）。
- 例子：("a.md", []) → "a.md::root"；("a.md", ["# Doc"]) → "a.md::Doc"；("a.md", ["# Doc", "## Config"]) → "a.md::Doc > Config"；("a.md", ["# Doc", "## C# Tips"]) → "a.md::Doc > C Tips"

### spec_assign_fqns
- 拿到：base_fqns: list[str]
- 交出：list[str]（與輸入等長、同順序）
- 要做的事：items = [{"base_fqn": b} for b in base_fqns]；呼叫 `disambiguate_fqns(items)`（`model` 函式，回傳 `{"fqns": list[str], "duplicates": dict[str, int]}`；同一 base 第一次出現保留原樣，之後依出現序加 "#2"、"#3"，絕不使用行號）；直接回傳 `disambiguate_fqns(items)["fqns"]`；不自行重寫去重邏輯。
- 例子：["a.md::X", "a.md::Y", "a.md::X", "a.md::X"] → ["a.md::X", "a.md::Y", "a.md::X#2", "a.md::X#3"]；["u::[root].port"] → ["u::[root].port"]；[] → []

### spec_block_part
- 拿到：uri: str, fqn: str, block: dict
- 交出：（回傳 Part dict 含欄位 id, side, file_role, section_role, granularity, physical, logical, anchors, hash） dict
- 要做的事：body = block["body"]；ctx = block["context_path"]；s, e = block["start"], block["end"]；回傳 make_part(side="spec", uri=uri, fqn=fqn, kind="section_block", start_line=s, end_line=e, enclosing_start=s, enclosing_end=e, context_path=ctx, anchors=extract_spec_anchors(body), content_hash=norm_hash(body), section_role=classify_section(ctx), file_role="active_spec")；呼叫兄弟函式 extract_spec_anchors 與 classify_section，不重寫；fqn 原樣使用（已由呼叫端 disambiguate，可能含 "#2" 序號）。
- 例子：預期值是純 Python 運算式，需在 from model import make_part, norm_hash 之後求值，不要附加任何說明文字
  - 參數："a.md", "a.md::Doc", {"start": 3, "end": 3, "context_path": ["# Doc"], "body": "Intro line"}
  - 預期：make_part(side="spec", uri="a.md", fqn="a.md::Doc", kind="section_block", start_line=3, end_line=3, enclosing_start=3, enclosing_end=3, context_path=["# Doc"], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("Intro line"), section_role="active", file_role="active_spec")
  - 參數："a.md", "a.md::Doc > References", {"start": 4, "end": 4, "context_path": ["# Doc", "## References"], "body": "- `foo`"}
  - 預期：make_part(side="spec", uri="a.md", fqn="a.md::Doc > References", kind="section_block", start_line=4, end_line=4, enclosing_start=4, enclosing_end=4, context_path=["# Doc", "## References"], anchors={"symbols": ["foo"], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("- `foo`"), section_role="reference", file_role="active_spec")
  - 參數："a.md", "a.md::Doc > Changelog#2", {"start": 5, "end": 6, "context_path": ["# Doc", "## Changelog"], "body": "- see `cfg.toml`\n  limit 7"}
  - 預期：make_part(side="spec", uri="a.md", fqn="a.md::Doc > Changelog#2", kind="section_block", start_line=5, end_line=6, enclosing_start=5, enclosing_end=6, context_path=["# Doc", "## Changelog"], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": ["cfg.toml"], "literals": ["7"], "ignored": False}, content_hash=norm_hash("- see `cfg.toml`\n  limit 7"), section_role="snapshot", file_role="active_spec")
  - 參數："a.md", "a.md::Product References > Config", {"start": 3, "end": 3, "context_path": ["#\tProduct References", "## Config"], "body": "x"}
  - 預期：make_part(side="spec", uri="a.md", fqn="a.md::Product References > Config", kind="section_block", start_line=3, end_line=3, enclosing_start=3, enclosing_end=3, context_path=["#\tProduct References", "## Config"], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("x"), section_role="active", file_role="active_spec")

### parse_markdown
- 拿到：uri: str | None, text: str | None（uri 為 None/空/非 str、text 為 None/非 str 都要 raise）
- 交出：（回傳 Part dict 含欄位 id, side, file_role, section_role, granularity, physical, logical, anchors, hash） list[dict]
- 要做的事：若 not isinstance(uri, str) or not uri 則 raise ValueError("uri must be a non-empty str")；若 not isinstance(text, str) 則 raise ValueError("text must be a str")；blocks = spec_split_blocks(text)（追蹤 #..#### heading stack、跳過 ``` fenced code、以 heading/空行/頂層 list item 切塊、只留非空 block）；bases = [spec_breadcrumb_fqn(uri, b["context_path"]) for b in blocks]（base_fqn 不含任何 "#"，以 " > " 串接，無 heading 時為 f"{uri}::root"）；fqns = spec_assign_fqns(bases)（對整份文件跑 disambiguate_fqns，重複者加 "#2"、"#3"，不用行號）；回傳 [spec_block_part(uri, f, b) for f, b in zip(fqns, blocks)]（每個 Part 由 spec_block_part 以 classify_section、extract_spec_anchors、norm_hash 算 section_role/anchors/content_hash，kind="section_block"、file_role="active_spec"）；全部用 comprehension，無迴圈分支。
- 例子：預期值是純 Python 運算式，需在 from model import make_part, norm_hash 之後求值，不要附加任何說明文字
  - 參數："a.md", ""
  - 預期：[]
  - 參數："a.md", "hello"
  - 預期：[make_part(side="spec", uri="a.md", fqn="a.md::root", kind="section_block", start_line=1, end_line=1, enclosing_start=1, enclosing_end=1, context_path=[], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("hello"), section_role="active", file_role="active_spec")]
  - 參數："a.md", "## A\nx\n\ny"
  - 預期：[make_part(side="spec", uri="a.md", fqn="a.md::A", kind="section_block", start_line=2, end_line=2, enclosing_start=2, enclosing_end=2, context_path=["## A"], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("x"), section_role="active", file_role="active_spec"), make_part(side="spec", uri="a.md", fqn="a.md::A#2", kind="section_block", start_line=4, end_line=4, enclosing_start=4, enclosing_end=4, context_path=["## A"], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("y"), section_role="active", file_role="active_spec")]
  - 參數："a.md", "# Doc\n## References\n- `foo`"
  - 預期：[make_part(side="spec", uri="a.md", fqn="a.md::Doc > References", kind="section_block", start_line=3, end_line=3, enclosing_start=3, enclosing_end=3, context_path=["# Doc", "## References"], anchors={"symbols": ["foo"], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("- `foo`"), section_role="reference", file_role="active_spec")]
  - 參數："a.md", "#\tProduct References\nIntro"
  - 預期：[make_part(side="spec", uri="a.md", fqn="a.md::Product References", kind="section_block", start_line=2, end_line=2, enclosing_start=2, enclosing_end=2, context_path=["#\tProduct References"], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": [], "ignored": False}, content_hash=norm_hash("Intro"), section_role="active", file_role="active_spec")]
  - 參數："a.md", "# Doc\n## Changelog\n- v1 limit 3"
  - 預期：[make_part(side="spec", uri="a.md", fqn="a.md::Doc > Changelog", kind="section_block", start_line=3, end_line=3, enclosing_start=3, enclosing_end=3, context_path=["# Doc", "## Changelog"], anchors={"symbols": [], "qualified": [], "explicit_links": [], "paths": [], "literals": ["3"], "ignored": False}, content_hash=norm_hash("- v1 limit 3"), section_role="snapshot", file_role="active_spec")]
  - 參數："", "x"
  - 預期：raise ValueError("uri must be a non-empty str")
  - 參數：None, "x"
  - 預期：raise ValueError("uri must be a non-empty str")
  - 參數："a.md", None
  - 預期：raise ValueError("text must be a str")

### spec_toml_entries
- 拿到：text: str
- 交出：list[dict]（每個 dict 有 "line", "section", "key", "code_line", "numbers"）
- 要做的事：entries, section = [], "root"；for idx, line in enumerate(text.splitlines(), start=1)：code = SPEC_TOML_COMMENT_RE.sub(r"\1", line).strip()（只剝除位於單/雙引號「外」的行內 "# ..." 註解：引號內的 "#" 保留，例如 color = "#ff0000"、url = "https://x#top"；註解裡有撇號也照樣剝除，例如 "port = 8080 # don't change" → "port = 8080"；空行與整行註解因此變成空字串；不要用 line.split("#")，那樣會切壞引號內的值）；若 not code 則 continue；m = SPEC_TOML_SECTION_RE.match(code)，若符合則 section = m.group(1) 並 continue（支援 [a]、[[a]]、"[a] # note"）；k = SPEC_TOML_KEY_RE.match(code)（key 必須符合 ^[A-Za-z_][A-Za-z0-9_-]*$，group(1)=key、group(2)=value；點號 key 如 a.b = 1 與引號 key 如 "q" = 2 不符合，直接略過）；若符合則 entries.append({"line": idx, "section": section, "key": k.group(1), "code_line": code, "numbers": sorted(set(SPEC_NUMBER_RE.findall(k.group(2))))[:5]})（numbers 只從已去除註解的 value 側抽取，用字串排序、去重、最多 5 個，只在這裡截斷一次）；其他行忽略；回傳 entries；一個 for 加三個早退 if，不寫巢狀迴圈。
- 例子：
  - "# comment\n\nname = \"demo\"\n[server]\nport = 8080\ntimeout = 1.5 # 30\nbad line" → [{"line": 3, "section": "root", "key": "name", "code_line": "name = \"demo\"", "numbers": []}, {"line": 5, "section": "server", "key": "port", "code_line": "port = 8080", "numbers": ["8080"]}, {"line": 6, "section": "server", "key": "timeout", "code_line": "timeout = 1.5", "numbers": ["1.5"]}]
  - "[[bin]]\nmax-size = 6 5 4 3 2 1 1" → [{"line": 2, "section": "bin", "key": "max-size", "code_line": "max-size = 6 5 4 3 2 1 1", "numbers": ["1", "2", "3", "4", "5"]}]
  - "[s] # main\nsizes = [30, 4, 30, 100] # max 9" → [{"line": 2, "section": "s", "key": "sizes", "code_line": "sizes = [30, 4, 30, 100]", "numbers": ["100", "30", "4"]}]
  - "color = \"#ff0000\"\nurl = \"https://x#top\" # home 7\nname = 'v#1' # don't change 9" → [{"line": 1, "section": "root", "key": "color", "code_line": "color = \"#ff0000\"", "numbers": []}, {"line": 2, "section": "root", "key": "url", "code_line": "url = \"https://x#top\"", "numbers": []}, {"line": 3, "section": "root", "key": "name", "code_line": "name = 'v#1'", "numbers": ["1"]}]
  - "port = 8080 # don't use 80" → [{"line": 1, "section": "root", "key": "port", "code_line": "port = 8080", "numbers": ["8080"]}]
  - "a.b = 1\n\"q\" = 2\nok = 3" → [{"line": 3, "section": "root", "key": "ok", "code_line": "ok = 3", "numbers": ["3"]}]
  - "" → []

### spec_toml_part
- 拿到：uri: str, fqn: str, entry: dict
- 交出：（回傳 Part dict 含欄位 id, side, file_role, section_role, granularity, physical, logical, anchors, hash） dict
- 要做的事：idx = entry["line"]；anchors = {"symbols": [entry["key"]], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": list(entry["numbers"])}（numbers 已由 spec_toml_entries 做過 sorted(set(...))[:5]，這裡原樣複製，不再排序也不再截斷）；回傳 make_part(side="spec", uri=uri, fqn=fqn, kind="config_key", start_line=idx, end_line=idx, enclosing_start=idx, enclosing_end=idx, context_path=[uri, f"[{entry['section']}]"], anchors=anchors, content_hash=norm_hash(entry["code_line"]), section_role="active", file_role="config_example")（hash 用已去除行內註解的 code_line）。
- 例子：預期值是純 Python 運算式，需在 from model import make_part, norm_hash 之後求值，不要附加任何說明文字
  - 參數："c.toml.example", "c.toml.example::[root].port", {"line": 1, "section": "root", "key": "port", "code_line": "port = 80", "numbers": ["80"]}
  - 預期：make_part(side="spec", uri="c.toml.example", fqn="c.toml.example::[root].port", kind="config_key", start_line=1, end_line=1, enclosing_start=1, enclosing_end=1, context_path=["c.toml.example", "[root]"], anchors={"symbols": ["port"], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": ["80"]}, content_hash=norm_hash("port = 80"), section_role="active", file_role="config_example")
  - 參數："c.toml.example", "c.toml.example::[s].a#2", {"line": 4, "section": "s", "key": "a", "code_line": "a = 6 5 4 3 2 1", "numbers": ["1", "2", "3", "4", "5"]}
  - 預期：make_part(side="spec", uri="c.toml.example", fqn="c.toml.example::[s].a#2", kind="config_key", start_line=4, end_line=4, enclosing_start=4, enclosing_end=4, context_path=["c.toml.example", "[s]"], anchors={"symbols": ["a"], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": ["1", "2", "3", "4", "5"]}, content_hash=norm_hash("a = 6 5 4 3 2 1"), section_role="active", file_role="config_example")
  - 參數："c.toml.example", "c.toml.example::[server].sizes", {"line": 2, "section": "server", "key": "sizes", "code_line": "sizes = [30, 4, 30, 100]", "numbers": ["100", "30", "4"]}
  - 預期：make_part(side="spec", uri="c.toml.example", fqn="c.toml.example::[server].sizes", kind="config_key", start_line=2, end_line=2, enclosing_start=2, enclosing_end=2, context_path=["c.toml.example", "[server]"], anchors={"symbols": ["sizes"], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": ["100", "30", "4"]}, content_hash=norm_hash("sizes = [30, 4, 30, 100]"), section_role="active", file_role="config_example")

### parse_toml_example
- 拿到：uri: str | None, text: str | None（uri 為 None/空/非 str、text 為 None/非 str 都要 raise）
- 交出：（回傳 Part dict 含欄位 id, side, file_role, section_role, granularity, physical, logical, anchors, hash） list[dict]
- 要做的事：若 not isinstance(uri, str) or not uri 則 raise ValueError("uri must be a non-empty str")；若 not isinstance(text, str) 則 raise ValueError("text must be a str")；entries = spec_toml_entries(text)（跳過空行與整行 # 註解、先剝除行內 "# ..." 註解再抽數字與 hash、追蹤 [section] 預設 "root"、只收 key 符合 ^[A-Za-z_][A-Za-z0-9_-]*$ 的 key = value 行、numbers = sorted(set(...))[:5]）；bases = [f"{uri}::[{e['section']}].{e['key']}".replace("#", "") for e in entries]（base_fqn 不含 "#"）；fqns = spec_assign_fqns(bases)（呼叫 disambiguate_fqns，重複者加 "#2"、"#3"）；回傳 [spec_toml_part(uri, f, e) for f, e in zip(fqns, entries)]（kind="config_key"、context_path=[uri, f"[{section}]"]、section_role="active"、file_role="config_example"）；全部用 comprehension。
- 例子：預期值是純 Python 運算式，需在 from model import make_part, norm_hash 之後求值，不要附加任何說明文字
  - 參數："c.toml.example", "port = 80"
  - 預期：[make_part(side="spec", uri="c.toml.example", fqn="c.toml.example::[root].port", kind="config_key", start_line=1, end_line=1, enclosing_start=1, enclosing_end=1, context_path=["c.toml.example", "[root]"], anchors={"symbols": ["port"], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": ["80"]}, content_hash=norm_hash("port = 80"), section_role="active", file_role="config_example")]
  - 參數："c.toml.example", "[s]\na = 1\n[s]\na = 2 # was 9"
  - 預期：[make_part(side="spec", uri="c.toml.example", fqn="c.toml.example::[s].a", kind="config_key", start_line=2, end_line=2, enclosing_start=2, enclosing_end=2, context_path=["c.toml.example", "[s]"], anchors={"symbols": ["a"], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": ["1"]}, content_hash=norm_hash("a = 1"), section_role="active", file_role="config_example"), make_part(side="spec", uri="c.toml.example", fqn="c.toml.example::[s].a#2", kind="config_key", start_line=4, end_line=4, enclosing_start=4, enclosing_end=4, context_path=["c.toml.example", "[s]"], anchors={"symbols": ["a"], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": ["2"]}, content_hash=norm_hash("a = 2"), section_role="active", file_role="config_example")]
  - 參數："c.toml.example", "[server] # main\nsizes = [30, 4, 30, 100] # max 9"
  - 預期：[make_part(side="spec", uri="c.toml.example", fqn="c.toml.example::[server].sizes", kind="config_key", start_line=2, end_line=2, enclosing_start=2, enclosing_end=2, context_path=["c.toml.example", "[server]"], anchors={"symbols": ["sizes"], "qualified": [], "explicit_links": [], "ignored": False, "paths": [], "literals": ["100", "30", "4"]}, content_hash=norm_hash("sizes = [30, 4, 30, 100]"), section_role="active", file_role="config_example")]
  - 參數："c.toml.example", "# only comment\n\n"
  - 預期：[]
  - 參數："", "a = 1"
  - 預期：raise ValueError("uri must be a non-empty str")
  - 參數：None, "a = 1"
  - 預期：raise ValueError("uri must be a non-empty str")
  - 參數："c.toml.example", None
  - 預期：raise ValueError("text must be a str")

## Shared Constants (defined in import.txt)
- `SPEC_H1_RE = re.compile(r"^#\s")`
- `SPEC_H1_LINE_RE = re.compile(r"^#[^\S\n].*$", re.MULTILINE)`
- `SPEC_LONG_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{2,}")`
- `SPEC_REFERENCE_RE = re.compile(r"參考的結構|參考對象|\bReferences?\b")`
- `SPEC_SNAPSHOT_RE = re.compile(r"現在的結構|20\d{2}-\d{2}-\d{2}|舊版快照|Changelog|Migration\s+History", re.IGNORECASE)`
- `SPEC_BACKTICK_RE = re.compile(r"`([^`\n]*)`")`
- `SPEC_FLAG_RE = re.compile(r"^--([a-z][a-z0-9-]{2,})$")`
- `SPEC_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")`
- `SPEC_FILE_EXTS = ("toml.example", "example", "jsonl", "json", "yaml", "yml", "toml", "py", "rs", "tsx", "ts", "jsx", "js", "sh", "md", "cpp", "hpp", "h", "c", "go")`
- `SPEC_PATH_RE = re.compile(r"[A-Za-z0-9_./-]+\.(?:toml\.example|jsonl|json|yaml|yml|toml|py|rs|tsx|ts|jsx|js|sh|md|cpp|hpp|h|c|go)(?!\w)")`
- `SPEC_QUALIFIED_RE = re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b")`
- `SPEC_CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(")`
- `SPEC_TOKEN_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")`
- `SPEC_TYPE_WORDS = frozenset({"str", "int", "float", "bool", "dict", "list", "None", "String", "Vec", "Option", "Result", "u64", "f64", "usize"})`
- `SPEC_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")`
- `SPEC_LINK_RE = re.compile(r"<!--\s*@link:\s*(.*?)\s*-->")`
- `SPEC_IGNORE_RE = re.compile(r"<!--\s*@ignore\s*-->")`
- `SPEC_HEADING_RE = re.compile(r"^#{1,4}\s+\S")`
- `SPEC_LIST_ITEM_RE = re.compile(r"^(?:[-*] |\d+\. )")`
- `SPEC_BREAK_KINDS = ("fence", "heading", "blank", "item")`
- `SPEC_TOML_SECTION_RE = re.compile(r"^\[\[?\s*([^\[\]]+?)\s*\]\]?$")`
- `SPEC_TOML_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*=\s*(.*)$")`
- `SPEC_TOML_COMMENT_RE = re.compile(r'^((?:[^"\'#]|"(?:[^"\\]|\\.)*"|\'[^\']*\')*?)#.*$')`

## Requirement Coverage
- 1: classify_section
- 2: extract_spec_anchors, spec_backtick_spans, spec_classify_span, spec_flag_names, spec_find_paths, spec_complex_tokens, spec_find_literals, spec_find_links
- 3: parse_markdown, spec_split_blocks, spec_line_kind, spec_update_stack, spec_make_block, spec_breadcrumb_fqn, spec_assign_fqns, spec_block_part, classify_section, extract_spec_anchors
- 4: parse_toml_example, spec_toml_entries, spec_assign_fqns, spec_toml_part
