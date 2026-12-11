# core_diff Design

純邏輯、零 I/O、零 LLM、只用 Python 標準庫。以 `spec_id`（logical FQN，絕不使用行號）為鍵，比對 baseline 與 current Link Map，產出 `clean` / `suspects` / `orphans` / `added`。

所有 link 都是普通 `dict`，本單元會讀到的欄位只有：
- `"spec_id"`: str
- `"status"`: str（例如 `"linked"`、`"unlinked"`）
- `"code_ids"`: list[str]
- `"spec_hash"`: str
- `"code_hashes"`: dict[str, str]

本單元不呼叫上游 `model` 的函式，也不 import 任何外部模組。

固定輸出字串（測試會用完全相等比對）：
- reason 字串：`"orphan_both"`、`"orphan_spec"`、`"orphan_code"`、`"suspect_both"`、`"suspect_spec"`、`"suspect_code"`
- `classify_link` 回傳 tuple 的第一個元素（類別標籤）：`"orphan"`、`"suspect"`、`"clean"`
- ValueError 訊息：`"baseline_links must be a list"`、`"current_links must be a list"`、`"current_code_ids must be a list"`

---

### find_missing_codes
- 拿到：code_ids: list[str], current_code_ids: list[str]
- 交出：list[str]
- 要做的事：建立 `present = set(current_code_ids)`；用一個 list comprehension 回傳 `[cid for cid in code_ids if cid not in present]`，保留 `code_ids` 原本的順序和重複項；不做任何排序；兩個輸入都是空 list 時回傳 `[]`。
- 例子：`find_missing_codes(["a.py::f", "a.py::g"], ["a.py::f"])` → `["a.py::g"]`；`find_missing_codes(["b", "a"], [])` → `["b", "a"]`；`find_missing_codes([], ["x"])` → `[]`；`find_missing_codes(["x"], ["x"])` → `[]`

### classify_orphan
- 拿到：old: dict, cur: dict | None, current_code_ids: list[str]
- 交出：dict | None
- 要做的事：呼叫 `find_missing_codes(old["code_ids"], current_code_ids)` 取得 `missing_codes`，不要自己重寫這段邏輯；用三個依序的 `if` 判斷，每個都直接 return：若 `cur is None and missing_codes`，回傳 `{"spec_id": old["spec_id"], "reason": "orphan_both", "missing_codes": missing_codes, "old_link": old}`；若 `cur is None`，回傳 `{"spec_id": old["spec_id"], "reason": "orphan_spec", "missing_codes": [], "old_link": old}`；若 `missing_codes` 非空，回傳 `{"spec_id": old["spec_id"], "reason": "orphan_code", "missing_codes": missing_codes, "old_link": old}`；其他情況回傳 `None`；`old_link` 必須是傳入的 `old` 物件本身。
- 例子：`old = {"spec_id": "s#A", "status": "linked", "code_ids": ["c1", "c2"], "spec_hash": "aaaaaaaaaaaa", "code_hashes": {"c1": "111111111111", "c2": "222222222222"}}`；`classify_orphan(old, None, ["c1"])` → `{"spec_id": "s#A", "reason": "orphan_both", "missing_codes": ["c2"], "old_link": old}`；`classify_orphan(old, None, ["c1", "c2"])` → `{"spec_id": "s#A", "reason": "orphan_spec", "missing_codes": [], "old_link": old}`；`classify_orphan(old, old, ["c2"])` → `{"spec_id": "s#A", "reason": "orphan_code", "missing_codes": ["c1"], "old_link": old}`；`classify_orphan(old, old, ["c1", "c2", "c3"])` → `None`

### changed_code_ids
- 拿到：old_hashes: dict, cur_hashes: dict
- 交出：list[str]
- 要做的事：用 `sorted()` 包一個 comprehension，回傳 `sorted([cid for cid, h in cur_hashes.items() if old_hashes.get(cid) != h])`；只走訪 `cur_hashes` 的 key，所以只存在於 `old_hashes` 的 key 會被忽略；在 `cur_hashes` 中出現、但 `old_hashes` 沒有的 key 算是有變動（因為 `.get` 回傳 `None`）；兩個都是空 dict 時回傳 `[]`。
- 例子：`changed_code_ids({"a": "1", "b": "2"}, {"a": "1", "b": "9"})` → `["b"]`；`changed_code_ids({}, {"z": "1", "y": "2"})` → `["y", "z"]`；`changed_code_ids({"a": "1"}, {})` → `[]`；`changed_code_ids({"a": "1"}, {"a": "1"})` → `[]`

### classify_suspect
- 拿到：old: dict, cur: dict
- 交出：dict | None
- 要做的事：計算 `spec_changed = cur["spec_hash"] != old["spec_hash"]`；呼叫 `changed_code_ids(old["code_hashes"], cur["code_hashes"])` 取得 `changed_codes`，不要自己重寫；在本地定義一個查表 dict 取代 if/elif 鏈：`{(True, True): "suspect_both", (True, False): "suspect_spec", (False, True): "suspect_code"}`；用 `reasons.get((spec_changed, bool(changed_codes)))` 查出 `reason`；若 `reason is None`（兩邊都沒變），回傳 `None`；否則回傳 `{"spec_id": old["spec_id"], "reason": reason, "changed_codes": changed_codes, "link": cur}`，其中 `link` 必須是傳入的 `cur` 物件本身。
- 例子：`old = {"spec_id": "s#A", "spec_hash": "aaaaaaaaaaaa", "code_hashes": {"c1": "111111111111"}}`；`cur` 與 old 相同時 → `None`；`cur = {"spec_id": "s#A", "spec_hash": "bbbbbbbbbbbb", "code_hashes": {"c1": "111111111111"}}` → `{"spec_id": "s#A", "reason": "suspect_spec", "changed_codes": [], "link": cur}`；`cur = {"spec_id": "s#A", "spec_hash": "aaaaaaaaaaaa", "code_hashes": {"c1": "999999999999"}}` → `{"spec_id": "s#A", "reason": "suspect_code", "changed_codes": ["c1"], "link": cur}`；`cur = {"spec_id": "s#A", "spec_hash": "bbbbbbbbbbbb", "code_hashes": {"c1": "999999999999"}}` → `{"spec_id": "s#A", "reason": "suspect_both", "changed_codes": ["c1"], "link": cur}`

### classify_link
- 拿到：old: dict, cur: dict | None, current_code_ids: list[str]
- 交出：tuple[str, object]
- 要做的事：先呼叫 `classify_orphan(old, cur, current_code_ids)`（先查 orphan，確保不會默默漏掉孤兒連結）；若結果不是 `None`，回傳 `("orphan", 該 dict)`；否則呼叫 `classify_suspect(old, cur)`，到這一步時 `cur` 保證不是 `None`；若結果不是 `None`，回傳 `("suspect", 該 dict)`；否則回傳 `("clean", old["spec_id"])`。
- 例子：沿用 classify_orphan 例子中的 `old`；`classify_link(old, None, ["c1", "c2"])` → `("orphan", {"spec_id": "s#A", "reason": "orphan_spec", "missing_codes": [], "old_link": old})`；`classify_link(old, old, ["c1", "c2"])` → `("clean", "s#A")`；`cur = dict(old, spec_hash="bbbbbbbbbbbb")` 時，`classify_link(old, cur, ["c1", "c2"])` → `("suspect", {"spec_id": "s#A", "reason": "suspect_spec", "changed_codes": [], "link": cur})`

### compute_added
- 拿到：baseline_links: list[dict], current_links: list[dict]
- 交出：list[str]
- 要做的事：用 set comprehension 建立 `was_linked = {l["spec_id"] for l in baseline_links if l.get("status") == "linked"}`；再回傳 `sorted({l["spec_id"] for l in current_links if l.get("status") == "linked" and l["spec_id"] not in was_linked})`（用 set 去除重複，再排序）；baseline 中非 linked 的項目若現在變成 linked，也算 added；兩個都是空 list 時回傳 `[]`。
- 例子：`compute_added([{"spec_id": "a", "status": "linked"}], [{"spec_id": "a", "status": "linked"}, {"spec_id": "c", "status": "linked"}, {"spec_id": "b", "status": "linked"}])` → `["b", "c"]`；`compute_added([{"spec_id": "x", "status": "unlinked"}], [{"spec_id": "x", "status": "linked"}])` → `["x"]`；`compute_added([], [{"spec_id": "y", "status": "unlinked"}])` → `[]`；`compute_added([], [])` → `[]`

### diff_link_maps
- 拿到：baseline_links: list[dict], current_links: list[dict], current_code_ids: list[str]
- 交出：dict
- 要做的事：用一個 for 迴圈依序檢查 `(("baseline_links", baseline_links), ("current_links", current_links), ("current_code_ids", current_code_ids))`，若 `not isinstance(value, list)`，就 `raise ValueError(f"{name} must be a list")`（第一個不合法的參數先報錯）；用 dict comprehension 建立 `cur_by_id = {l["spec_id"]: l for l in current_links}`，包含任何 status，若 spec_id 重複則後出現者覆蓋前者；建立 `buckets = {"clean": [], "suspect": [], "orphan": []}`；對每個 `old in baseline_links` 且 `old.get("status") == "linked"`：呼叫 `classify_link(old, cur_by_id.get(old["spec_id"]), current_code_ids)` 得到 `(kind, item)`，再執行 `buckets[kind].append(item)`；呼叫 `compute_added(baseline_links, current_links)` 取得 added；回傳 `{"clean": sorted(buckets["clean"]), "suspects": sorted(buckets["suspect"], key=lambda d: d["spec_id"]), "orphans": sorted(buckets["orphan"], key=lambda d: d["spec_id"]), "added": added}`；以 spec_id 為鍵比對，從不使用行號。
- 例子：`diff_link_maps([], [], [])` → `{"clean": [], "suspects": [], "orphans": [], "added": []}`；`diff_link_maps(None, [], [])` → raises `ValueError("baseline_links must be a list")`；`diff_link_maps([], "x", [])` → raises `ValueError("current_links must be a list")`；`diff_link_maps([], [], None)` → raises `ValueError("current_code_ids must be a list")`；完整例子：`A = {"spec_id": "s#A", "status": "linked", "code_ids": ["c1"], "spec_hash": "aaaaaaaaaaaa", "code_hashes": {"c1": "111111111111"}}`，`B = {"spec_id": "s#B", "status": "linked", "code_ids": ["c2"], "spec_hash": "bbbbbbbbbbbb", "code_hashes": {"c2": "222222222222"}}`，`U = {"spec_id": "s#U", "status": "unlinked", "code_ids": [], "spec_hash": "cccccccccccc", "code_hashes": {}}`，`B2 = dict(B, spec_hash="dddddddddddd")`，`N = {"spec_id": "s#N", "status": "linked", "code_ids": ["c1"], "spec_hash": "eeeeeeeeeeee", "code_hashes": {"c1": "111111111111"}}`；`diff_link_maps([A, B, U], [B2, N], ["c1", "c2"])` → `{"clean": [], "suspects": [{"spec_id": "s#B", "reason": "suspect_spec", "changed_codes": [], "link": B2}], "orphans": [{"spec_id": "s#A", "reason": "orphan_spec", "missing_codes": [], "old_link": A}], "added": ["s#N"]}`（U 不是 linked，所以略過）；`diff_link_maps([A], [A], ["c1"])` → `{"clean": ["s#A"], "suspects": [], "orphans": [], "added": []}`

---

## Dry-run（端到端）
輸入 `baseline=[A, B, U]`、`current=[B2, N]`、`code_ids=["c1", "c2"]`：
1. 三個參數都是 list，驗證通過。`cur_by_id = {"s#B": B2, "s#N": N}`。
2. A 是 linked：`classify_link(A, None, ...)` → `find_missing_codes(["c1"], ["c1", "c2"])` 得到 `[]`；`cur is None` 且沒有缺少的 code → `orphan_spec` → 放進 `buckets["orphan"]`。
3. B 是 linked：`classify_link(B, B2, ...)` → 沒有缺少的 code → 不是 orphan → `classify_suspect`：`spec_changed=True`、`changed_code_ids` 得到 `[]` → 查表 `(True, False)` 得到 `"suspect_spec"` → 放進 `buckets["suspect"]`。
4. U 不是 linked，略過。
5. `compute_added`：`was_linked={"s#A", "s#B"}`；current 中 linked 的是 `s#B`、`s#N` → 結果 `["s#N"]`。
6. 輸出與 diff_link_maps 的完整例子一致。所有 ID 都直接使用原字串，格式不做任何轉換。

## Requirement Coverage
- 1: classify_orphan, find_missing_codes
- 2: classify_suspect, changed_code_ids
- 3: diff_link_maps, classify_link, compute_added
