# core_guide Design

純邏輯單元：不讀寫檔案、不跑子程序、不連網路、不用 LLM。只用 Python 標準庫（`re`、`pathlib.PurePosixPath`）。所有正規式與常數都定義在 `import.txt`，下面的函式直接使用，不要重新定義。

資料約定：
- `code_part` 是 dict，會用到這些鍵：`"fqn"`（str，必要）、`"uri"`（str，必要）、`"line"` 或 `"start_line"`（int，可省略）、`"text"`（str，可省略）、`"literals"`（list[str]，可省略）。
- 候選結果 dict 的形狀固定為 `{"score": int, "fqn": str, "uri": str, "line": int}`。
- Fix Guide item 是 dict，鍵為 `uri`、`start_line`、`end_line`、`context`（str 或 list[str]）、`reasons`（list[str]）、`text`（str）、`candidates`（list[dict] | None）。

### strip_urls
- 拿到：text: str
- 交出：str
- 要做的事：回傳 `URL_RE.sub("", text)`；只做這一步，不再處理其他東西。
- 例子：`strip_urls("see https://youtu.be/x?t=320s now")` → `"see  now"`；`strip_urls("")` → `""`

### has_normative
- 拿到：text: str
- 交出：bool
- 要做的事：先看 `CN_NORMATIVE_RE.search(text)`，有找到就回傳 True；沒有的話回傳 `any(p.search(text) for p in EN_NORMATIVE_RES)`。用 `any()` 搭配 tuple，不要寫 if/elif 鏈。
- 例子：`has_normative("輸出必須小於十行")` → `True`；`has_normative("Timeout defaults to `5.0` seconds")` → `True`；`has_normative("You must not call `close()` twice")` → `True`；`has_normative("This is forbidden")` → `True`；`has_normative("requires Python 3.9")` → `True`；`has_normative("Streaming by default.")` → `False`；`has_normative("")` → `False`

### has_numeric_limit
- 拿到：text: str
- 交出：bool
- 要做的事：回傳 `NUMERIC_LIMIT_RE.search(text) is not None`。
- 例子：`has_numeric_limit("最多 3 次重試")` → `True`；`has_numeric_limit("wait 500ms")` → `True`；`has_numeric_limit("up to 20 redirects")` → `True`；`has_numeric_limit("5 sessions")` → `False`；`has_numeric_limit("Python 3")` → `False`；`has_numeric_limit("")` → `False`

### classify_rule
- 拿到：spec_part: dict, text: str, include_all: bool = False
- 交出：list[str]
- 要做的事：這個函式只能有 4 個 if，不准用 and/or、三元運算子或 comprehension；第 1 步：如果 `not isinstance(spec_part, dict)`，就 raise `ValueError("spec_part must be dict")`；第 2 步：如果 `not isinstance(text, str)`，就 raise `ValueError("text must be str")`；第 3 步：用單一 tuple 比較 `if (spec_part.get("file_role"), bool(include_all)) == ("config_example", False): return []`，這樣不需要 `and`；第 4 步：`clean = strip_urls(text)`，呼叫 sibling，不要重寫 URL 正規式；第 5 步：不用 if，直接用 list 乘 bool 組出訊號，順序固定先 normative 再 numeric：`signals = ["normative_rule"] * has_normative(clean) + ["numeric_limit"] * has_numeric_limit(clean)`；第 6 步：`if signals: return signals`；第 7 步：最後一行用 list 乘 bool 處理 `--all` 模式：`return ["unlinked"] * bool(include_all)`，所以 include_all 為 True 時回傳 `["unlinked"]`，否則回傳 `[]`。
- 例子：`classify_rule({}, "Timeout defaults to `5.0` seconds", False)` → `["normative_rule"]`；`classify_rule({}, "最多 3 次重試", False)` → `["numeric_limit"]`；`classify_rule({}, "預設逾時 5 秒", False)` → `["normative_rule", "numeric_limit"]`；`classify_rule({}, "See https://youtu.be/x?t=320s", False)` → `[]`；`classify_rule({}, "Intro text", False)` → `[]`；`classify_rule({}, "Intro text", True)` → `["unlinked"]`；`classify_rule({"file_role": "config_example"}, "預設逾時 5 秒", False)` → `[]`；`classify_rule({"file_role": "config_example"}, "預設逾時 5 秒", True)` → `["normative_rule", "numeric_limit"]`；`classify_rule({"file_role": "config_example"}, "Intro text", True)` → `["unlinked"]`；`classify_rule(None, "x", False)` → raises `ValueError("spec_part must be dict")`；`classify_rule({}, None, False)` → raises `ValueError("text must be str")`

### split_identifier
- 拿到：word: str
- 交出：list[str]
- 要做的事：先用 `word.split("_")` 拆開；對每一段非空的片段跑 `CAMEL_PART_RE.findall(piece)`；把所有找到的部分轉成小寫，依出現順序收進同一個 list（這裡不過濾長度、不過濾 stopword）；用一個 list comprehension 搭配兩層 for 完成。
- 例子：`split_identifier("max_redirects")` → `["max", "redirects"]`；`split_identifier("HTTPClient")` → `["http", "client"]`；`split_identifier("_client")` → `["client"]`；`split_identifier("")` → `[]`

### tokenize
- 拿到：text: str | None
- 交出：list[str]
- 要做的事：這個函式只能有 1 個 if 和 1 個 set comprehension，不要用巢狀迴圈，也不要用 and/or；第 1 步：`if not text: return []`，None 和空字串都走這條；第 2 步：處理 ASCII，不寫迴圈，把所有 ASCII 字用底線串起來後交給 sibling 一次拆完：`pieces = split_identifier("_".join(ASCII_WORD_RE.findall(text)))`；這和逐字呼叫的結果等價，因為 `split_identifier` 本來就先依 `"_"` 拆開；數字開頭的字不會被 `ASCII_WORD_RE` 抓到，所以 `20` 不算 token；第 3 步：`words = {t for t in pieces if len(t) >= 3}`；第 4 步：處理中文 bigram，用重疊的 lookahead 正規式，不寫迴圈：`bigrams = set(CJK_BIGRAM_RE.findall(text))`；長度 1 的中文片段不會產生 bigram；第 5 步：一次排除 stopword，回傳排序後的 list：`return sorted((words | bigrams) - GUIDE_STOPWORDS)`。
- 例子：`tokenize("max_redirects defaults to 20")` → `["max", "redirects"]`；`tokenize("Client.max_redirects _client")` → `["max", "redirects"]`；`tokenize("HTTPClient timeout")` → `["http", "timeout"]`；`tokenize("重試次數")` → `["次數", "試次", "重試"]`；`tokenize("的")` → `[]`；`tokenize(None)` → `[]`；`tokenize("")` → `[]`

### prefix_stems
- 拿到：tokens: list[str] | set[str] | None
- 交出：list[str]
- 要做的事：接受 list、set 或 None；用一個 set comprehension 去除重複，再排序：`return sorted({t[:4] for t in (tokens or []) if t.isascii() and len(t) >= 4})`；非 ASCII 的 token（例如中文 bigram）和長度小於 4 的 token 都要跳過；回傳排序後的 list[str]。
- 例子：`prefix_stems(["redirects", "max", "重試"])` → `["redi"]`；`prefix_stems({"redirects", "redirect", "timeout"})` → `["redi", "time"]`；`prefix_stems([])` → `[]`；`prefix_stems(None)` → `[]`

### code_part_tokens
- 拿到：part: dict
- 交出：list[str]
- 要做的事：`fqn = part.get("fqn") or ""`；`uri = part.get("uri") or ""`；`stem = PurePosixPath(uri).stem if uri else ""`；`extra = part.get("text")`；`if not isinstance(extra, str): extra = ""`；最後回傳 `tokenize(f"{fqn} {stem} {extra}")`，呼叫 sibling `tokenize`，它已經回傳排序後的 list[str]，所以不要再做排序或轉 set。
- 例子：`code_part_tokens({"fqn": "Client.max_redirects", "uri": "httpx/_client.py"})` → `["max", "redirects"]`；`code_part_tokens({"fqn": "Timeout", "uri": "httpx/_config.py"})` → `["timeout"]`；`code_part_tokens({"fqn": "send", "uri": "a.py", "text": "retry_limit"})` → `["limit", "retry", "send"]`；`code_part_tokens({"fqn": "x", "uri": "a.py", "text": None})` → `[]`；`code_part_tokens({})` → `[]`

### code_part_line
- 拿到：part: dict
- 交出：int
- 要做的事：依序看 `"line"` 和 `"start_line"` 這兩個鍵（用 for 迴圈跑 tuple `("line", "start_line")`）；回傳第一個符合 `isinstance(v, int) and not isinstance(v, bool)` 的值；兩個都沒有就回傳 `0`。
- 例子：`code_part_line({"line": 10})` → `10`；`code_part_line({"start_line": 7})` → `7`；`code_part_line({"line": None, "start_line": 3})` → `3`；`code_part_line({})` → `0`

### score_part
- 拿到：spec_tokens: set[str], ctx_tokens: set[str], ctx_prefixes: set[str], spec_literals: list[str] | None, part: dict
- 交出：int
- 要做的事：`code_tokens = code_part_tokens(part)`；`raw = part.get("literals") or []`；`code_lits = {x for x in raw if isinstance(x, str)}`；`lits = (set(spec_literals or []) & code_lits) - IGNORED_LITERALS`；回傳 `4 * len(spec_tokens & code_tokens) + 5 * len(ctx_tokens & code_tokens) + 3 * len(ctx_prefixes & prefix_stems(code_tokens)) + 2 * len(lits)`。全部用 set 交集計算，不要寫巢狀迴圈。
- 例子：`score_part({"max", "redirects"}, {"redirects"}, {"redi"}, ["20"], {"fqn": "Client.max_redirects", "uri": "httpx/_client.py", "literals": ["20"]})` → `18`；`score_part({"max"}, set(), set(), ["1"], {"fqn": "max", "uri": "a.py", "literals": ["1"]})` → `4`；`score_part(set(), set(), set(), None, {"fqn": "Timeout", "uri": "x.py"})` → `0`

### rank_candidates
- 拿到：spec_text: str, spec_context: str, spec_uri: str, spec_literals: list[str] | None, code_parts: list | None, top_k: int = 5
- 交出：list[dict]
- 要做的事：這個函式只能有 2 個 if 敘述和 1 個 list comprehension（裡面 1 個 for、1 個 if、1 個 and）；除此之外不准再用 or、三元運算子、for 迴圈或第二個 comprehension。分數過濾改用內建 `filter()` 搭配 lambda，不要用 comprehension。第 1 步：`if top_k < 1: raise ValueError("top_k must be >= 1")`。第 2 步：`if not isinstance(code_parts, list): raise ValueError("code_parts must be list")`，None 也走這條。第 3 步：`spec_tokens = set(tokenize(spec_text))`，呼叫 sibling `tokenize`，不要重寫斷詞。第 4 步：`stem = PurePosixPath(str(spec_uri)).stem`，不用 `if spec_uri` 或 `or`，因為 `PurePosixPath("").stem` 本來就是 `""`。第 5 步：`ctx_tokens = set(tokenize(f"{spec_context} {stem}"))`。第 6 步：`ctx_prefixes = set(prefix_stems(ctx_tokens))`，呼叫 sibling `prefix_stems`。第 7 步：用一個 list comprehension 一次完成「跳過無效項目、計分、組 dict」：`cands = [{"score": score_part(spec_tokens, ctx_tokens, ctx_prefixes, spec_literals, p), "fqn": p["fqn"], "uri": str(p.get("uri", "")), "line": code_part_line(p)} for p in code_parts if isinstance(p, dict) and isinstance(p.get("fqn"), str)]`；不是 dict 或 `fqn` 不是 str 的項目會被跳過；`score_part` 和 `code_part_line` 都是 sibling，直接呼叫。第 8 步：`kept = filter(lambda c: c["score"] > 0, cands)`，只保留分數大於 0 的候選。第 9 步：`return sorted(kept, key=lambda c: (-c["score"], c["fqn"]))[:top_k]`。排序規則是分數高的在前，分數相同時依 `fqn` 字母序。回傳的每個 dict 形狀固定為 `{"score": int, "fqn": str, "uri": str, "line": int}`。
- 例子：`rank_candidates("max_redirects defaults to 20", "Redirects", "docs/redirects.md", ["20"], [{"fqn": "Client.max_redirects", "uri": "httpx/_client.py", "line": 10, "literals": ["20"]}, {"fqn": "Timeout", "uri": "httpx/_config.py", "line": 5}], 5)` → `[{"score": 18, "fqn": "Client.max_redirects", "uri": "httpx/_client.py", "line": 10}]`；`rank_candidates("max", "", "", None, [{"fqn": "b.max", "uri": "b.py", "line": 2}, {"fqn": "a.max", "uri": "a.py", "line": 1}], 1)` → `[{"score": 4, "fqn": "a.max", "uri": "a.py", "line": 1}]`；`rank_candidates("max", "", "", None, [{"fqn": "b.max", "uri": "b.py", "line": 2}, {"fqn": "a.max", "uri": "a.py", "line": 1}], 5)` → `[{"score": 4, "fqn": "a.max", "uri": "a.py", "line": 1}, {"score": 4, "fqn": "b.max", "uri": "b.py", "line": 2}]`；`rank_candidates("max", "", "", None, ["bad", {"uri": "c.py"}, {"fqn": "max", "uri": "m.py", "start_line": 7}], 5)` → `[{"score": 4, "fqn": "max", "uri": "m.py", "line": 7}]`；`rank_candidates("max", "", "", None, [{"fqn": "max"}], 5)` → `[{"score": 4, "fqn": "max", "uri": "", "line": 0}]`；`rank_candidates("x", "", "", [], [], 5)` → `[]`；`rank_candidates("x", "", "", [], [], 0)` → raises `ValueError("top_k must be >= 1")`；`rank_candidates("x", "", "", [], None, 5)` → raises `ValueError("code_parts must be list")`

### preview_text
- 拿到：text: str | None
- 交出：str
- 要做的事：`flat = " ".join((text or "").split())`，把所有空白和換行壓成單一空格，變成單行；如果 `len(flat) > PREVIEW_LIMIT`（160），就回傳 `flat[:160] + "..."`；否則回傳 `flat`。
- 例子：`preview_text("a\n  b")` → `"a b"`；`preview_text("x" * 161)` → `"x" * 160 + "..."`；`preview_text("x" * 160)` → `"x" * 160`；`preview_text(None)` → `""`

### render_candidates
- 拿到：candidates: list | None
- 交出：list[str]
- 要做的事：如果 `candidates` 是空的或 None，就回傳 `[NONE_CANDIDATES_LINE]`；否則用 list comprehension 回傳每個候選的格式化字串 `` f"- `{c['fqn']}` — `{c['uri']}:L{c['line']}` (score {c['score']})" ``。
- 例子：`render_candidates([{"score": 18, "fqn": "Client.max_redirects", "uri": "httpx/_client.py", "line": 10}])` → ``["- `Client.max_redirects` — `httpx/_client.py:L10` (score 18)"]``；`render_candidates([])` → ``["*(none — likely policy/doc-only -> consider `<!-- @ignore -->`)*"]``；`render_candidates(None)` → 結果和空 list 相同

### render_item
- 拿到：index: int, item: dict
- 交出：list[str]
- 要做的事：`ctx = item.get("context")`；如果 `ctx` 是 list，就改成 `" > ".join(str(x) for x in ctx)`；如果是 None，就改成 `""`；其他情況用 `str(ctx)`；`reasons = ", ".join(item.get("reasons") or [])`；回傳的 list 依序為：`` f"### {index}. `{item.get('uri', '')}:L{item.get('start_line', 0)}-L{item.get('end_line', 0)}` — {ctx}" ``、`f"Reasons: {reasons}"`、`f"> {preview_text(item.get('text'))}"`、`"Candidates:"`，最後接上 `render_candidates(item.get("candidates"))` 的所有行。
- 例子：`render_item(1, {"uri": "docs/a.md", "start_line": 3, "end_line": 5, "context": ["## Config", "### Timeouts"], "reasons": ["normative_rule"], "text": "Timeout defaults\n to 5s", "candidates": []})` → ``["### 1. `docs/a.md:L3-L5` — ## Config > ### Timeouts", "Reasons: normative_rule", "> Timeout defaults to 5s", "Candidates:", "*(none — likely policy/doc-only -> consider `<!-- @ignore -->`)*"]``；`context` 為 None 時，標題結尾是 `" — "`

### render_fix_guide
- 拿到：repo_name: str, total_unlinked: int, items: list, max_items: int = 10
- 交出：str
- 要做的事：如果 `max_items` 不是 int 或 `max_items < 1`，就 raise `ValueError("max_items must be >= 1")`；如果 `items` 不是 list，就 raise `ValueError("items must be list")`；`n = len(items)`；`shown = min(n, max_items)`；`lines = ["# Fix Guide — `" + repo_name + "`", "", f"Unlinked: {total_unlinked} | High-value: {n} | Shown: {shown}", "", "- Link: add `<!-- @link: file::symbol -->` above the rule", "- Ignore: add `<!-- @ignore -->` if it is policy/doc-only"]`；用 `for i, item in enumerate(items[:shown], start=1)` 迴圈，每圈先 `lines.append("")` 再 `lines.extend(render_item(i, item))`；回傳 `"\n".join(lines) + "\n"`。
- 例子：`render_fix_guide("httpx", 42, [], 10)` → ``"# Fix Guide — `httpx`\n\nUnlinked: 42 | High-value: 0 | Shown: 0\n\n- Link: add `<!-- @link: file::symbol -->` above the rule\n- Ignore: add `<!-- @ignore -->` if it is policy/doc-only\n"``；`render_fix_guide("r", 5, [{"uri": "a.md", "start_line": 1, "end_line": 2, "context": "Limits", "reasons": ["numeric_limit"], "text": "max 3 次", "candidates": [{"score": 4, "fqn": "f", "uri": "a.py", "line": 9}]}], 10)` → ``"# Fix Guide — `r`\n\nUnlinked: 5 | High-value: 1 | Shown: 1\n\n- Link: add `<!-- @link: file::symbol -->` above the rule\n- Ignore: add `<!-- @ignore -->` if it is policy/doc-only\n\n### 1. `a.md:L1-L2` — Limits\nReasons: numeric_limit\n> max 3 次\nCandidates:\n- `f` — `a.py:L9` (score 4)\n"``；`render_fix_guide("r", 0, [], 0)` → raises `ValueError("max_items must be >= 1")`；`render_fix_guide("r", 0, None, 10)` → raises `ValueError("items must be list")`

## 端到端試跑（dry run）
輸入 `rank_candidates("max_redirects defaults to 20", "Redirects", "docs/redirects.md", ["20"], [part1, part2], 5)`：
- `tokenize` 處理 spec 後得到 `{"max", "redirects"}`（`defaults` 是 stopword，`to` 太短，`20` 不算 token）。
- 上下文 `"Redirects redirects"` 得到 `{"redirects"}`，其前綴為 `{"redi"}`。
- part1 的 tokens 是 `{"max", "redirects"}`（`client` 是 stopword）。分數 = 4×2 + 5×1 + 3×1 + 2×1（`"20"`）= 18。
- part2 的 tokens 是 `{"timeout"}`，分數 0，所以被丟掉。

接著把 `[{"score": 18, ...}]` 當成 `candidates` 交給 `render_fix_guide` → `render_item` → `render_candidates`，輸出 ``- `Client.max_redirects` — `httpx/_client.py:L10` (score 18)``。行號一律以 `L<int>` 顯示，只在 `render_candidates` 和 `render_item` 中轉換。

## Requirement Coverage
- 1: classify_rule, strip_urls, has_normative, has_numeric_limit
- 2: rank_candidates, tokenize, split_identifier, prefix_stems, code_part_tokens, code_part_line, score_part
- 3: render_fix_guide, render_item, render_candidates, preview_text
