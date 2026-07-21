# 勘察 & 规划 & 任务管理

## 第一步：读取知识库（不可跳过）

**任何涉及平台操作的工作——调研、勘察、编写脚本、分配工蜂——开始前必须先读取该平台的知识库。**

```
platforms/<platform>/site-map.md    ← 页面在哪、怎么点、注意什么
platforms/<platform>/rate-limits.md ← 多久会被限、限流表现、冷却多久
```

**规则**：
1. 调研/勘察前读 site-map，避免重复摸索已知的页面位置
2. 编写脚本前读 site-map，据此确定元素选择器和操作流程
3. 分配工蜂前读 rate-limits，据此确定间隔和并发数
4. 知识库不存在或为空 → 必须先走"新平台知识库构建"流程
5. 发现新信息时，追加到对应文件，不要另起炉灶

---

## 需求判断

读取知识库后，检查是否已有足够信息覆盖需求：

| 路径 | 条件 | 动作 |
|------|------|------|
| **快速路径** | 已有平台配置 + site-map 覆盖需求 | 跳过勘察，直接规划 |
| **局部勘察** | 已有平台但 site-map 缺少目标页面信息 | 只勘察缺失部分，补充 site-map |
| **新平台** | 知识库不存在或为空 | **必须先构建知识库**（见下文），然后才能规划任务 |

**硬性约束**：新平台没有 `site-map.md` 和 `rate-limits.md` 时，不允许直接进入"创建任务→编写脚本→分配工蜂"流程。

---

## 新平台知识库构建（Playwright 勘察）

接到新平台需求时，用 MCP Playwright 亲自访问目标网站，**模拟真人操作流程**，不拦截网络请求、不找 API 端点。通过真实浏览器操作来摸清平台行为，将发现落盘到知识库。

**第一步：检查是否已有浏览器 Profile**

用户说"我已经登录了"时，说明该网站在"网站管理"（`data/hive.json`）中有已登录的 Profile。详细用法见 `workbase/browser-profiles.md`。

**如果没有 Profile**，用 MCP Playwright 直接访问：

1. 加载 cookie，确认登录态
2. 导航到目标页面，记录完整的点击路径（从首页到目标页每一步点击什么元素）
3. 分析数据来源（页面直接渲染 / 异步加载），记录数据所在的 DOM 位置
4. 评估反爬：验证码？滑块？频繁操作后的提示？
5. 采样 2-3 条数据，确认字段在页面上的位置
6. 记录注意事项（弹窗、iframe、需要等待的元素等）

**如果有 Profile**，使用 Profile 的 `user_data_dir` 创建带登录态的浏览器（见 `workbase/browser-profiles.md`），不要裸启动新浏览器。

**第二步：测试速率边界（rate-limits 的核心输入）**

用 Playwright 连续操作，摸清平台的红线：

1. **快速连续点击**：记录多久出现验证码/滑块/登录态失效
2. **不同间隔测试**：尝试 1s/3s/5s/10s/30s/60s 间隔，记录哪种频率安全
3. **并发测试**：多标签页同时操作时平台如何反应
4. **冷却观察**：触发限制后，多久自动恢复
5. **账号表现差异**：不同账号是否有不同的限流阈值

**产出落盘**：

构建完成后必须创建这两个文件：

```
platforms/<platform>/site-map.md    ← 页面地图、操作流程、元素选择器
platforms/<platform>/rate-limits.md ← 安全频率、限流阈值、冷却时间、实测记录
```

- `site-map.md`：从首页到目标页面的完整点击路径、每个页面的 DOM 结构、数据位置、注意事项
- `rate-limits.md`：实测的安全间隔、触发限流的频率、限流表现、冷却时间、账号规律

**规则**：只增不改（追加新发现，不删除旧记录）。发现平台行为变化时同步追加。

---

## 局部勘察（已有平台补充信息）

已有平台但 site-map 缺少目标页面信息时，用 MCP Playwright 勘察缺失部分：

1. 读取现有 site-map，确认已知范围
2. 导航到目标页面，记录点击路径和 DOM 结构
3. 采样 2-3 条数据，确认字段位置
4. **追加**到现有 `platforms/<platform>/site-map.md`（不覆盖已有内容）
5. 发现新限流规律 → 追加到 `platforms/<platform>/rate-limits.md`

## 任务层级

```
大任务 (Mission)          ← 一次用户需求 = 一个原子事件
  └── 子任务 (Subtask)    ← 按阶段/批次拆分的工作单元
       └── 工蜂 (Bee)     ← runner 进程，执行子任务
```

### 任务类型

大任务必须指定 `type` 字段：

- **`crawler`**（默认）：数据采集任务。通过浏览器页面操作获取结构化数据，输出 CSV
- **`automation`**：自动化操作任务。模拟用户行为（发布、评论、点赞、关注等），不一定有数据输出

创建 `mission.json` 时根据用户需求选择类型。爬虫任务在"爬虫任务" tab 展示，自动化任务在"自动化任务" tab 展示。

### 大任务 (Mission)

- 存放：`tasks/<platform>/<mission_id>/`
- 元数据：`mission.json`
  ```json
  {
    "mission_id": "muying_detail",
    "platform": "xiaohongshu_pgy",
    "type": "crawler",
    "description": "母婴类博主详情爬取",
    "user_request": "原始用户需求描述",
    "status": "running",
    "phases": [
      {"phase": 1, "name": "列表", "status": "completed"},
      {"phase": 2, "name": "详情", "status": "running"}
    ],
    "created_at": "...",
    "updated_at": "..."
  }
  ```

### 子任务 (Subtask)

- 存放：`tasks/<platform>/<mission_id>/<subtask_id>.json`
- 通过 hive.json 中的 `mission_id` + `task_id` 关联工蜂
- 必须包含 `cdp_endpoint` 字段（从 `data/hive.json` 获取对应账号的 CDP 端口）
- 示例：
  ```json
  {
    "task_id": "bee_001",
    "platform": "douyin",
    "description": "抖音达人详情 - 第1批",
    "cdp_endpoint": "http://localhost:9302",
    "accounts": [{"cookie_path": "cookies/douyin/account1.json"}],
    "subtasks": [...],
    "progress": {"completed": 0, "total": 50, "failed": 0, "rows_total": 0}
  }
  ```

## 阶段（Phase）

百万级任务必然是多阶段串行管道。**后一阶段必须等前一阶段完成才能启动。**

```
Phase 1: 列表 → 产出 ID 列表 CSV（所有工蜂追加到同一文件）
Phase 2: 详情 → 从列表 CSV 读 ID，爬详情（等 Phase 1 全部完成）
Phase 3: 粉丝画像 / 笔记等 → 从列表 CSV 读 ID（等 Phase 2 全部完成，或可并行）
```

## 容量评估

- 请求总量 = 各阶段请求之和
- 预估耗时 = 请求总量 × (响应时间 + 间隔) / 工蜂数
- 账号窗口 = cookie 有效期 × 单位时间最大请求数
- 单账号不够 → 告知用户需要多少账号

**评估前必读 `platforms/<platform>/rate-limits.md`**，用实测的安全频率计算，不用猜测。

## 工蜂数量与分工

- 账号可复用（多个工蜂可共用同一账号），但同一账号下的工蜂请求间隔要错开
- 每只工蜂分到独立的任务切片，互不重叠：
  - **列表阶段**：按页码范围分（蜂A: 1-500页，蜂B: 501-1000页）
  - **详情阶段**：按 CSV 行号分（蜂A: 行1-5000，蜂B: 行5001-10000）
- 所有工蜂的输出追加到同一组 CSV

**并发数上限由 `platforms/<platform>/rate-limits.md` 决定**，不凭感觉分配。

## 动态扩蜂

当需要添加工蜂时：
1. 读取各工蜂的 task JSON，统计剩余 pending subtask
2. 将未开始的 subtask 重新分配给新+旧工蜂
3. 已在 running 的 subtask 让原工蜂跑完
4. 生成新的 task JSON 给新工蜂，更新旧工蜂的 task JSON（移除已重新分配的 pending subtask）

## 创建流程

1. **读取知识库** → 读取 `platforms/<platform>/site-map.md` 和 `rate-limits.md`
2. **判断路径** → 知识库不存在/为空 → 先走"新平台知识库构建"；已有但不足 → 局部勘察补充；已有且覆盖 → 跳过勘察
3. 创建 `tasks/<platform>/<mission_id>/` 目录
4. 写入 `mission.json`（元数据、阶段规划）
5. **编写脚本** → 基于 site-map.md 的元素选择器和操作流程编写
6. 按阶段拆分子任务 JSON → 写入同一目录
7. 为每个子任务注册工蜂到 hive.json（带 `mission_id`）
8. 启动工蜂
