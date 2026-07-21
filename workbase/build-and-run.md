# 脚本规范 & 工蜂运维

## 脚本目录结构

```
scripts/
├── common/              # 全局公共模块（所有平台可用）
│   ├── browser.py       # CDP 连接、cookie 管理
│   ├── csv_writer.py    # CSV 逐条落盘
│   ├── hive.py          # 蜂群状态管理
│   ├── logger.py        # 统一日志
│   ├── runner.py        # 通用任务执行器
│   └── templates/
│       └── automation_base.py
├── ops/                 # 运维脚本（巡检、调度、浏览器管理）
└── <platform>/
    ├── common/          # 平台通用脚本（仅该平台可用）
    │   └── login.py     # 登录、清理等通用操作
    ├── <job1>/          # 每次任务的独立脚本目录
    │   └── script.py
    ├── <job2>/
    │   └── script.py
    └── ...
```

**规则**：
1. `scripts/common/` — 全局公共模块，跨平台可用
2. `scripts/<platform>/common/` — 平台通用脚本，仅该平台可用（如登录、数据清理）
3. `scripts/<platform>/<job>/script.py` — 每次任务独立目录，新写脚本
4. **旧脚本保留在原地作为历史记录，新任务不看、不复用**

## 脚本生成原则（硬性约束）

**每次任务一套独立脚本。**

- 新任务在 `scripts/<platform>/<job>/` 下创建新目录，写新的 `script.py`
- 编写时**只参考**：
  - `platforms/<platform>/site-map.md`（页面结构、选择器、操作流程）
  - `scripts/<platform>/common/`（平台通用操作如登录）
  - `scripts/common/`（全局公共模块）
- **不看旧的脚本**：`scripts/<platform>/<other_job>/` 下的历史脚本不是参考对象
- 平台总在变化，上次能跑的脚本这次可能已失效。基于最新 site-map 从头写

**公共脚本可用性优先**：公共脚本（`scripts/common/` 和 `scripts/<platform>/common/`）是所有工蜂和任务的基础设施。一旦公共脚本执行失败，**必须优先修复公共脚本本身**，而非绕过它用手动方式或其他脚本替代。具体规则：
1. 公共脚本报错时，先诊断根因（环境、依赖、平台变更），再修复脚本代码
2. 不允许因公共脚本报错就跳过它、改用内联逻辑或写临时替代脚本
3. 修复后需验证：用导致失败的相同参数重新执行，确认通过
4. 如果是平台外部变更导致（如网站改版），修复脚本并同步更新 `platforms/<platform>/site-map.md`

## CDP 连接模式（硬性约束）

**工蜂必须通过 CDP 连接到已有浏览器实例工作，禁止自行启动新浏览器。**

原因：
- 所有操作对用户可见（通过 VNC 实时观看）
- 复用浏览器 Profile 的登录态，无需额外加载 cookie
- 节省系统资源（不重复启动 Chromium 进程）

实现方式：
```python
from common.browser import connect_cdp, disconnect_cdp, refresh_cdp_page

pw = sync_playwright().start()
browser, context, page = connect_cdp(pw, "http://localhost:9302")

# context 已拥有登录态，直接工作
page.goto("https://example.com/target")
# ...

# 用完后断开连接（不关闭浏览器）
disconnect_cdp(browser, page)
pw.stop()
```

**关键规则**：
1. `connect_cdp()` 连接到 task JSON 中指定的 `cdp_endpoint`
2. **不要** `browser.close()` 以外的方式关闭浏览器
3. 长时间运行内存膨胀时，用 `refresh_cdp_page()` 刷新页面（不是 context）
4. 脚本退出前必须调用 `disconnect_cdp()` 断开连接
5. **绝对禁止** `playwright.chromium.launch()` — 这是旧模式，不再使用

## 脚本执行方式（硬性约束）

**必须模仿人为点击，禁止调用 API 或逆向接口。**

正确方式：
```python
# 正确：导航页面 → 等待元素 → 点击/读取
page.goto("https://pgy.xiaohongshu.com/solar/pre-trade/blogger-detail/123")
page.wait_for_selector("[class*='blogger-name']")
name = page.locator("[class*='blogger-name']").text_content()

# 需要翻页时，点击翻页按钮
page.locator(".next-page-btn").click()
page.wait_for_timeout(2000)  # 等待加载
```

错误方式：
```python
# 错误：直接调用内部 API
response = requests.get(
    "https://pgy.xiaohongshu.com/api/solar/cooperator/user/blogger/123",
    headers={"x-sign": calculated_sign}  # 构造签名 = 逆向
)
data = response.json()
```

**规则**：
1. 数据只能从页面上肉眼可见的位置提取（DOM 文本、属性、表格内容）
2. 不拦截网络请求、不解析 API 响应
3. 不构造签名、不伪造请求头
4. 翻页、切换 tab、关闭弹窗等操作必须模拟真实点击
5. 操作间隔参考 `platforms/<platform>/rate-limits.md` 中的安全频率

## 脚本生成

**一个任务一套脚本。** 平台总在变化，不复用旧脚本。

**长会话设计**：CDP 连接后持续处理分配到的全部批次，不要每个 subtask 重新连接。

**逐条落盘（硬性约束）**：爬一条、写一条（`append_row`）。**绝对禁止**用 `all_rows` 之类的列表累积数据最后才批量写入。每成功获取一条数据必须立即调用 `append_row` 写入 CSV。这是不可违反的规则——违反意味着中途崩溃丢失全部数据。正确写法：

```python
# 正确：逐条落盘
for uid in user_ids:
    try:
        row = fetch_detail(page, uid)
        append_row(output_path, row)   # 立即写入
    except Exception as e:
        append_row(errors_path, {"user_id": uid, "error": str(e)})

# 错误：累积后批量写入
all_rows = []
for uid in user_ids:
    row = fetch_detail(page, uid)
    all_rows.append(row)
append_rows(output_path, all_rows)  # 危险！崩溃则全丢
```

重启后 `--skip-existing` 加载已有 ID 从断点继续。

**容错**：单条数据失败不阻塞整个脚本。失败条目记录到 `<output>.errors.csv`（同一目录），包含 ID 和失败原因，然后继续下一条。

## 任务类型区分

### 爬虫任务（crawler，默认）

产出：**CSV 数据文件**。通过浏览器页面操作获取结构化数据，逐条落盘。

脚本目录：`scripts/<platform>/<job>/script.py`

接口：
```bash
python scripts/<platform>/<job>/script.py \
  --cdp-endpoint <url> --output <csv> [--skip-existing] [其他参数]
```

### 自动化任务（automation）

产出：**JSONL 操作日志**。记录每一次操作的详情（做什么、结果如何），不是数据文件。

脚本目录：`scripts/<platform>/<job>/script.py`

接口：
```bash
python scripts/<platform>/<job>/script.py \
  --cdp-endpoint <url> --output <jsonl> [--completed-ops <json_array>] [其他参数]
```

操作日志格式（JSONL，每行一条）：
```json
{"at":"2026-04-27T10:00:01","op":"navigate","target":"https://...","result":"success","before":null,"after":"page_loaded","error":null}
{"at":"2026-04-27T10:00:03","op":"click","target":"button.like[data-id='xxx']","result":"success","before":"not_liked","after":"liked","error":null}
{"at":"2026-04-27T10:00:04","op":"click","target":"button.like[data-id='yyy']","result":"failed","before":"not_liked","after":null,"error":"按钮不可点击"}
```

字段说明：
- `at`: 操作时间
- `op`: 操作类型（navigate/click/type/scroll/wait）
- `target`: 操作目标（URL、选择器）
- `result`: success / failed / skipped
- `before`: 操作前的状态
- `after`: 操作后的状态
- `error`: 失败原因（result=failed 时必填）

**幂等约束**：自动化脚本必须支持 `--completed-ops` 参数，跳过已成功的操作，防止重启后重复执行。

**状态不一致（退出码 4）**：当页面状态与预期严重不符时（如目标已被删除、功能已关闭），脚本应退出码 4，巡检将停止自动恢复，标记 `[NEEDS_HUMAN]` 等待人工介入。

## 退出码

| 退出码 | 含义 | 触发条件 | 巡检行为 |
|--------|------|----------|----------|
| 0 | 成功 | 任务正常完成 | 标记 completed |
| 1 | 登录过期 | 需要重新登录 | 切换账号重启 |
| 2 | 参数错误 | 脚本参数有误 | 标记 failed |
| 3 | 限流 | 触发平台频率限制 | 等待冷却后重启 |
| 4 | 状态不一致 | 页面状态与预期严重不符 | **永不自动恢复**，标记 [NEEDS_HUMAN] |

## 派遣工蜂

1. 查询 `data/hive.json`，找到该平台/账号对应的 `cdp_port`（必须 browser_status=running）
2. 读取 `platforms/<platform>/rate-limits.md`，确认当前安全间隔和最大并发数
3. 为每只工蜂生成 task JSON → `tasks/<platform>/<mission_id>/<bee_id>.json`，包含 `cdp_endpoint` 字段
4. 注册到 hive.json（带 `mission_id`）
5. 启动：
   ```bash
   python scripts/common/runner.py tasks/<platform>/<mission_id>/<bee_id>.json
   ```

## 监控 & 异常处理

**定时巡检**：由 `scripts/ops/scheduler.py` 每10分钟自动触发（详见 `prompts/inspect.md`）。

**日志轮转**：工蜂日志按大小轮转，单个日志超过 50MB 切割，保留最近 5 个文件。

**阶段推进规则**：每次巡检后判断：
1. 当前阶段所有工蜂 status=completed → 规划下一阶段，生成 task JSON，派遣工蜂
2. 当前阶段有工蜂 failed 且自动恢复耗尽（重启次数达上限）→ 找用户
3. 所有阶段完成 → 报告用户任务结束

**异常处理**：能自己解决的不找用户。问题记录在 recovery_log。

| 场景 | 处理 |
|------|------|
| 进程死掉 | 自动重启 |
| 登录过期 | 自动切换下一个账号 |
| 所有账号过期 | 先查浏览器 Profile 有无可用登录态（见 `workbase/browser-profiles.md`），再尝试重新登录 |
| 重新登录也失败 | **这时才找用户** |
| 限流 | 等待冷却后自动恢复。冷却时间参考 `platforms/<platform>/rate-limits.md` |

## 去重机制

```
Layer 1: Task JSON subtask.status → completed 的跳过
Layer 2: --skip-existing → 脚本读 CSV 已有 ID，跳过
Layer 3: CSV append → 幂等追加，不覆盖
```

## 数据输出

- CSV，UTF-8 with BOM
- 文件名：`<action>_<scope>.csv`
- 追加写入，支持断点续爬
