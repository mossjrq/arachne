# AI Coding 的演化：从提示词工程到智能体实战

> 2026.04.28 内部分享

---

## 开场：我们正站在一个范式转换点

2026 年，AI 编程不再是"让模型写几行代码"——它已经变成了一场**系统工程革命**。今天我想分享两条主线：

1. **AI Coding 的演化路径**：从 Prompt Engineering → Context Engineering → Harness Engineering，以及我们 Arachne 项目如何成为一个极佳的 Harness 实践
2. **做智能体的思路对比**：Arachne 的 "HTML + Claude Code + CDP" vs OpenClaw 的 "Skills + Gateway + 多通道"，以及为什么我们的路线更灵活、更强大

---

## 主线一：AI Coding 的三次范式跃迁

### 1.1 Prompt Engineering（提示词工程，2022–2024）

**核心问题：我该怎么问？**

这是 AI 编程的第一阶段。人们发现，对 LLM 说"写一个排序函数"和"写一个快速排序函数，使用 TypeScript，处理边界情况，返回新数组不修改原数组"，得到的结果天差地别。

经典技术：
- Chain-of-Thought（思维链）：引导模型逐步推理
- Few-shot：给几个例子让模型模仿
- Role-playing：设定角色约束输出风格

**局限**：这种范式在单轮任务（总结、分类、生成）上表现出色，但一旦模型需要使用工具、维护状态、跨多步骤工作，单靠优化提示词就力不从心了。

> 正如一位实践者所说："大多数人听到'提示词工程'，想到的就是在 ChatGPT 里打字。"

---

### 1.2 Context Engineering（上下文工程，2024–2025）

**核心问题：模型在决策时看到了什么信息？**

这个转折点来自两个关键人物的公开背书：

- **Andrej Karpathy**（OpenAI 联合创始人，2024 年中）："我更喜欢'上下文工程'这个词——在 Agent 轨迹的每一步，用恰好合适的信息填满上下文窗口的艺术与科学。"

- **Tobi Lütke**（Shopify CEO）："上下文工程是给 LLM 一个任务所需的所有上下文，让它有可能解决这个任务。"

**上下文工程的核心要素**：

| 要素 | 做什么 |
|------|--------|
| 检索增强（RAG） | 动态获取相关文档注入上下文 |
| 记忆管理 | 对话历史、会话状态、长期偏好 |
| 工具定义 | 哪些工具可用、如何描述它们 |
| 动态组装 | 在每个决策步骤给模型看到什么 |

**关键发现**：约 **80% 的企业 AI 失败发生在上下文层**，而非模型层。模型够聪明，但它看到的信息不完整或不相关。

这个阶段诞生了最重要的基础设施：
- **MCP（Model Context Protocol）**：Anthropic 推出的 Agent-工具标准化协议
- **AGENTS.md**：面向 Agent 的仓库说明书，2026 年已成为跨工具标准
- **向量数据库 + GraphRAG**：从关键词检索走向语义+结构检索

**局限**：上下文工程解决的是"知道什么"，但它无法阻止模型做出不该做的事。一个拥有完美上下文的 Agent 仍然可能死循环、做破坏性操作。

---

### 1.3 Harness Engineering（驾驭工程，2025–2026）

**核心问题：什么系统级约束、验证和反馈循环能让 Agent 可靠地做正确的事？**

这个术语由 **Mitchell Hashimoto**（Terraform 之父、HashiCorp 联合创始人）在 2026 年 2 月正式提出：

> "每当 Agent 犯错，不要只是在提示词里加一句'下次注意'——去改环境，写规则、加脚本，让它从结构上就没法再犯同样的错。"

**Harness 的三大支柱**（Böckeler 框架）：

```
┌─────────────────────────────────────────────────┐
│               Harness Engineering                │
├───────────────────┬─────────────────────────────┤
│ Context Engineering│ Architectural Constraints   │
│ (Agent 知道什么)    │ (Agent 不能做什么)           │
│                   │                             │
│ · AGENTS.md       │ · 确定性 Linter + LLM 审计    │
│ · 渐进式文档披露    │ · 权限沙箱                    │
│ · 运行时观测数据    │ · 分层架构强制                 │
│ · Skill 按需加载   │ · Hook 生命周期拦截            │
├───────────────────┴─────────────────────────────┤
│          Entropy Management（熵管理）              │
│ · 上下文压缩与重置   · 文档漂移清理                  │
│ · 垃圾回收 Agent   · 规则腐化检测                   │
└─────────────────────────────────────────────────┘
```

**行业验证数据**：

- **LangChain 实验**：同一模型，只优化 Harness 不改模型，TerminalBench 2.0 从 **52.8% → 66.5%**，排名从第 30 跃升至第 5
- **OpenAI Codex 实验**（3-7 名工程师，5 个月，零手写代码）：产出 100 万+ 行生产代码，~1,500 个 PR，工程师的工作完全是**设计 Harness**：AGENTS.md、自定义 Linter、垃圾回收 Agent、观测性接入
- **Stripe Minions**：每周合并 1,300+ AI 写的 PR，核心是 Harness 设计：隔离 devbox + 集中式 MCP Server（500 工具）+ 蓝图模式
- **Anthropic C Compiler**：16 个并行 Claude Agent，产出 10 万行 C 编译器，核心是 Harness 的 task locking + specialized roles

**核心公式**：

```
Agent = Model + Harness

Model 是商品（OpenAI / Anthropic / Google 差距在缩小）
Harness 是护城河（这才是你要投入工程精力的地方）
```

---

### 1.4 Arachne：一个极致的 Harness 实践

我们的 Arachne 项目就是一个教科书级的 Harness Engineering 案例。让我们拆解它的每一层：

#### 第一层：Context Engineering（上下文管理）

```
workbase/          ← 工作流程知识（按需读取，不一次性全加载）
  scout-and-plan.md   → 勘察规划时读
  build-and-run.md    → 写脚本部署时读
  modes-and-knowledge.md → 确认模式时读
  proxy.md            → 代理配置时读
  browser-profiles.md → 浏览器登录态时读

platforms/<平台>/   ← 平台知识库（跨会话积累）
  site-map.md         → 页面在哪、怎么点
  rate-limits.md      → 频率红线、冷却时间

CLAUDE.md           ← 总纲（200 行以内，@ 导入子模块）
```

**设计原则**：
- **渐进式披露**：不把全部知识塞给模型，而是按需读取
- **知识只增不改**：site-map 和 rate-limits 追加新发现，不覆盖旧记录
- **跨会话持久化**：每跑一次任务，知识就沉淀一层

#### 第二层：Architectural Constraints（架构约束）

这是 Arachne 最精彩的部分——**硬性约束不是写在提示词里的建议，而是结构化的、不可违反的规则**：

| 约束 | 形式 | 为什么不用提示词 |
|------|------|------------------|
| 所有任务必须用工蜂+脚本执行 | 架构规则 | LLM 在"自己动手"和"派工蜂"之间会走捷径 |
| 必须模仿人为点击 | 脚本规范 | LLM 会想直接调 API，这被规则禁止 |
| 禁止调用 API 或逆向接口 | 硬性约束 | 提示词"尽量从页面提取"没用，必须写死 |
| 逐条落盘（append_row） | 代码规范 | "批量写入更高效"是 LLM 的自然倾向，必须反向约束 |
| CDP 连接，禁止启动新浏览器 | 代码规范 | LLM 会倾向 `launch()` 因为这是 Playwright 的默认用法 |
| 操作间隔参考 rate-limits | 运行时参数 | 不让 LLM "凭感觉"决定频率 |

**关键洞察**：这些约束如果只是提示词，Agent 会在复杂任务中"灵活绕过"。只有刻在架构里，才真正可靠。

#### 第三层：Entropy Management（熵管理）

```
去重三层防护：
  Layer 1: Task JSON subtask.status → completed 的跳过（结构化状态）
  Layer 2: --skip-existing → 脚本读 CSV 已有 ID（幂等启动）
  Layer 3: CSV append → 幂等追加（写入层保障）

异常退出码体系：
  0 → 成功
  1 → 登录过期 → 切换账号重启
  2 → 参数错误 → 标记 failed
  3 → 限流 → 等待冷却重启
  4 → 状态不一致 → 永不自动恢复，标记 [NEEDS_HUMAN]

中止态（Hold）：
  user:  → 只有用户能解除
  ratelimit: → 冷却后自动解除
```

**每个退出码都是一个结构化的 Harness 决策点**，不是"出错就重试"的粗粒度处理。

#### 第四层：Feedback Loops（反馈循环）

```
scheduler.py（常驻后台，独立于 Claude Code 对话）
  ├── 巡检（每 10 分钟）→ 检查工蜂状态、处理异常、推进阶段
  └── 自省（每天 00:10）→ 回顾问题、沉淀经验到知识库

阶段推进规则：
  当前阶段所有工蜂 completed → 自动规划下一阶段
  有工蜂 failed 且重启耗尽 → 通知用户
  所有阶段完成 → 报告任务结束
```

这不是"让 LLM 记得检查"，而是**一个独立进程定时触发**——Harness 在模型外面运转。

---

## 主线二：做智能体的两种思路

### 2.1 OpenClaw 路线：全能 AI 操作系统

OpenClaw 是 2026 年最火的开源 Agent 框架（25.7 万+ GitHub Stars），由 Peter Steinberger 创建。

**核心架构**：

```
Channel Layer（渠道层）
  Slack / Telegram / Discord / WhatsApp
        ↓
Gateway（网关控制平面）
  会话管理 | 路由 | 鉴权 | 队列
        ↓
Agent Runtime（Pi Agent 引擎）
  ReAct Loop: Think → Act → Observe → Repeat
        ↓
Skill System（技能系统）
  6 级加载源 | 惰性加载 | 按需 read
        ↓
Memory（四层记忆）
  Session → Daily Log → MEMORY.md → Vector Search
```

**OpenClaw 的优势**：
- 多通道接入（WhatsApp/Telegram/Slack 随时对话）
- 模型无关（200+ 后端，Claude/GPT/DeepSeek/本地 Ollama 随便换）
- 技能市场（ClawHub 5,700+ 社区技能）
- 7x24 守护进程，Always On

**OpenClaw 的局限**（与本项目对比）：

| 维度 | OpenClaw | Arachne |
|------|----------|---------|
| **浏览器自动化** | 有，但"效果尚不理想"（中文技术社区的普遍反馈）。基于 HTTP 请求 + 缓存，无 JS 渲染，CAPTCHA 基本无解 | CDP 直连真实浏览器，Playwright 全能力，模拟真实点击，所见即所得 |
| **大规模数据采集** | 不是设计目标。适合一两个页面的信息提取 | 核心设计目标。百万级分阶段管道，多账号并发，断点续爬 |
| **操作可见性** | Headless 为主，可选 VNC | VNC 实时可见所有操作（用户能看到每一步点击） |
| **平台适应性** | 通用技能，不区分平台 | 每个平台独立知识库（site-map + rate-limits），越跑越懂 |
| **反爬对抗** | 基本没有。遇到验证码就停了 | 速率控制、账号轮换、冷却恢复、登录态管理，全套对抗 |
| **成本** | 免费自托管 | Claude Code API + 工蜂进程，按量付费 |
| **部署形态** | Agent OS（更像"数字员工"） | 蜂群系统（更像"无人机集群"） |

### 2.2 Arachne 路线：HTML + Claude Code + CDP

我们的路线不是"做一个通用 Agent 框架"，而是**用最简单的技术栈解决最复杂的问题**：

```
Claude Code（蜂王 — 决策大脑）
    │
    │ 规划任务、分配工蜂、生成脚本
    │
    ├── 工蜂 1（runner 进程）── CDP ── 浏览器实例 1（VNC 可见）
    ├── 工蜂 2（runner 进程）── CDP ── 浏览器实例 2（VNC 可见）
    └── 工蜂 N（runner 进程）── CDP ── 浏览器实例 N（VNC 可见）
```

**为什么 HTML + CDP 比 API/技能路线更强？**

1. **任何网站都能爬**
   - API 路线：依赖网站提供接口 → 大多数不提供
   - 技能路线：每个网站需要定制技能 → 不现实
   - HTML 路线：只要浏览器能看到，就能提取。这是**最大公约数**

2. **反爬天然抗性**
   - CDP 连接真实 Chromium → 指纹与真人无异
   - 模拟点击、滚动、等待 → 行为模式与真人一致
   - 不拦截网络请求 → 不会被检测为自动化工具

3. **登录态天然复用**
   - 不是"导出 cookie → 注入到新浏览器"
   - 而是直接连接到用户已登录的浏览器实例
   - Cookie 不过手，更安全，不会被风控检测到 cookie 迁移

4. **操作实时可见**
   - 每个工蜂的操作通过 VNC 实时展示
   - 出问题立刻能看到是哪一步
   - 这不仅是调试工具，更是**信任机制**

**为什么 Claude Code 比自定义 Agent Loop 更强？**

OpenClaw 自己实现了一个 ReAct Loop（推理-行动循环），这本质上是在**重新发明轮子**：

```javascript
// OpenClaw 的核心循环（简化）
while (iteration < MAX_RUN_LOOP_ITERATIONS) {
    response = await llm.call(context);
    if (response.isToolCall()) {
        result = await executeTool(response.toolName, response.params);
        context.addMessage("tool_result", result);
    }
}
```

Claude Code 的 Agent Loop 经过了 Anthropic 的全职团队优化：
- **5 层上下文压缩管线**（Snip → Micro → Collapse → Auto）
- **7 个 continue 点的错误恢复**（不是简单的 try-catch）
- **Sub-agent 隔离**（worktree 级别，不是 session 级别）
- **ML-based 权限分类器**（不是静态规则）
- **26 个生命周期 Hook 事件 × 4 种类型**

**我们没有重新发明 Agent Loop，我们只是在 Claude Code 之上做了最适配的 Harness。**

### 2.3 核心差异：通用 OS vs 专用工具

| | OpenClaw | Arachne |
|---|---|---|
| **哲学** | 做一个能替代人的 AI 操作系统 | 做一个让人能指挥蜂群的指挥系统 |
| **目标用户** | 任何人（通过聊天 App） | 你自己（通过 Claude Code CLI） |
| **核心循环** | 自己实现的 ReAct Loop | 复用 Claude Code 的 Agent Loop |
| **工具生态** | 技能市场（5,700+ 社区技能） | 公共脚本库（common/）+ 平台知识库 |
| **浏览器** | 内置 browser tool（HTTP 请求为主） | CDP 连接真实浏览器（Playwright 全能力） |
| **成功标准** | 回答正确、任务完成 | 数据采集完整、零封号、可恢复 |
| **记忆系统** | 四层记忆（Vector + MEMORY.md + Daily Log + Session） | 平台知识库（site-map + rate-limits）+ 任务交接（handoff.md） |

---

## 主线三（补充）：Arachne 做对了什么——给 AI 智能体设计的启发

### 3.1 "蜂群"隐喻背后的 Agent 团队模式

Arachne 的架构实际上实现了 Anthropic 在 C Compiler 实验中总结的多种 Agent 团队模式：

```
Pipeline（串行管道）:
  Phase 1: 列表采集 → Phase 2: 详情采集 → Phase 3: 粉丝画像
  后一阶段等前一阶段全部完成

Fan-out/Fan-in（并行分散-汇总）:
  工蜂 A: 行 1-5000
  工蜂 B: 行 5001-10000
  工蜂 C: 行 10001-15000
  所有输出追加到同一 CSV

Supervisor（监督者模式）:
  蜂王（Claude Code）→ 规划 & 分配 → 巡检 & 恢复 → 阶段推进
  工蜂（runner）→ 执行脚本、上报状态、等待指令

Hierarchical Delegation（层级委托）:
  Mission → Phase → Subtask → Bee
```

这比 OpenClaw 的 "spawn subagent + steer" 模式更适合生产级的批量任务。

### 3.2 知识积累：越跑越聪明

```
第一次跑某平台：
  勘察（Playwright 模拟点击）
  → 产出 site-map.md（页面选择器、操作流程）
  → 测试速率边界 → 产出 rate-limits.md（安全频率）
  → 编写脚本 → 派遣工蜂 → 巡检

第二次跑同平台：
  读取 site-map.md → 跳过勘察
  读取 rate-limits.md → 确定间隔和并发
  直接规划 → 写脚本 → 派遣工蜂

第 N 次跑：
  知识库越来越厚
  限流规律越来越清楚
  账号表现差异有记录
  → 一个越来越省心的系统
```

**这是 OpenClaw 的技能系统做不到的**：技能是"怎么做某类事的通用指南"，但 site-map 是"这个特定网站的这一页具体怎么点"。前者是 SOP，后者是实地侦查报告。

### 3.3 硬性约束的优先级——为什么提示词靠不住

Arachne 里最精彩的设计决策可能是**把最重要的规则写成"硬性约束"而非提示词**：

```
❌ 提示词方式："请尽量逐条写入 CSV，避免累积后批量写入"
   → Agent 会在数据量小时累积，在数据量大时才逐条
   → 不可预测

✅ 硬性约束："逐条落盘（append_row），禁止用 all_rows 累积。此规则不可违反"
   → 脚本不得不遵守（代码规范强制）
   → 可预测、可验证
```

**启示**：如果你的约束只是"对 Agent 说的"，那它只是一个建议。如果能刻在架构里，它才是一个真正的约束。

### 3.4 速率红线——血的教训变成系统知识

> 每账号间隔必须 ≥180s，1s×7 并发导致 7 号被封损失 4200 元

这个教训被编码进了 `rate-limits.md`，从此每次分配工蜂前都必须读取。这不是"让 Agent 注意频率"的提示词，而是一个**结构化的、不可跳过的检查步骤**。

这就是 Harness Engineering 的精髓：**把事故变成护栏**。

### 3.5 退出码体系——每个数字都是决策

```
0 → 成功 → 标记 completed
1 → 登录过期 → 切换账号重启
2 → 参数错误 → 标记 failed
3 → 限流 → 等待冷却后重启
4 → 状态不一致 → 永不自动恢复，标记 [NEEDS_HUMAN]
```

退出码 4 是这个体系里最深刻的设计。它不是"出错"的笼统分类，而是精确识别了**人类必须介入的场景**：

- 目标被删除了 → 重启没用
- 功能已关闭 → 切换账号没用
- 页面结构大改 → 脚本失效，不能自动重试

**一个 Harness 的成熟度，看它区分"能自动恢复的错误"和"必须人类介入的错误"的精度。**

---

## 总结：三条线索汇聚成一个观点

```
2023-2024: 我们学习怎么和 AI 说话（Prompt Engineering）
2024-2025: 我们学习怎么给 AI 准备信息（Context Engineering）
2025-2026: 我们学习怎么给 AI 设计运行环境（Harness Engineering）

而 Arachne 做的事情，就是把这三层都落地了：
  · Context:  workbase/ + platforms/ + CLAUDE.md（按需加载的知识体系）
  · Constraint: 硬性约束（逐条落盘、CDP 连接、禁调 API、速率红线）
  · Feedback:  定时巡检 + 退出码体系 + 阶段推进 + 自省沉淀
```

**如果说 OpenClaw 是"做一个更聪明的 AI"，那 Arachne 就是"做一个让 AI 不得不聪明的系统"。**

后者更难，但也更可靠。

---

## 讨论：还有什么可以深挖？

以下几个方向如果有兴趣可以展开：

1. **Agent 安全的两个流派**：Prompt-based safety（OpenClaw 做法——在提示词里说"不要做 X"）vs Architecture-based safety（Arachne 做法——让 X 在结构上不可能）。前者灵活但脆弱，后者笨重但可靠。

2. **环境工程 vs 驾驭工程**：最新的前沿讨论——"我们不应该给 Agent 套上越来越复杂的 Harness，而应该改造数字环境本身，让它对 Agent 更友好。"（Weilun Chen, 2026）这和 Arachne 的"通过 CDP 操作真实浏览器"不谋而合。

3. **Agent-Native Repository 的兴起**：AGENTS.md 正在成为新的项目标配，README.md 给人看，AGENTS.md 给 Agent 看。2026 年 2 月的学术研究扫描了 2,923 个 GitHub 仓库，发现 Context Files 正在成为跨工具标准。

4. **从"写代码"到"设计系统"的角色转变**：OpenAI Codex 实验中最深的洞察——工程师不再写代码了，他们在设计 Harness、写 Linter、做 Code Review。这是 AI 时代工程师的新角色。

---

## 参考来源

- [Mitchell Hashimoto - Engineer the Harness](https://36kr.com/p/3760269328466694)
- [Harness Engineering: What It Is and Why It's Replacing Prompt Engineering](https://datasciencedojo.com/blog/harness-engineering/)
- [Harness Engineering with Nothing but Markdown](https://dev.to/aws-builders/harness-engineering-with-nothing-but-markdown-g6b)
- [Anthropic - Harness Design for Long-Running Apps](https://www.anthropic.com/engineering/harness-design-long-running-apps)
- [Anthropic - Building a C Compiler with Parallel Claudes](https://www.anthropic.com/engineering/building-c-compiler)
- [Prompt、Context、Harness：AI Agent 工程的三层架构解析](https://developer.aliyun.com/article/1725017)
- [深度解析 Claude Code 在 Prompt / Context / Harness 的设计与实践](https://developer.aliyun.com/article/1730264)
- [OpenClaw vs Claude Code: Best Choice for You](https://www.octoparse.com/blog/openclaw-vs-claude-code)
- [OpenClaw vs Claude Code: Two AI Agents, Two Very Different Roles](https://flypix.ai/openclaw-vs-claude-code/)
- [Dive into Claude Code: The Design Space of Today's and Future AI Agent Systems](https://arxiv.org/abs/2604.14228)
- [OpenClaw 架构详解](https://developer.jdcloud.com/article/4475)
- [OpenClaw 技术落地实战](https://developer.aliyun.com/article/1717848)
- [从零开始理解 Agent：OpenClaw / Claude Code 的底层原理](https://bbs.huaweicloud.com/blogs/476265)
- [State of AI Agents 2026](https://www.prosus.com/news-insights/2026/state-of-ai-agents-2026-autonomy-is-here)
- [Google Cloud - Build Better AI Agents: 5 Developer Tips](https://developers.googleblog.com/build-better-ai-agents-5-developer-tips-from-the-agent-bake-off/)
- [Context Engineering vs Prompt Engineering](https://neo4j.com/blog/agentic-ai/context-engineering-vs-prompt-engineering/)
- [The Agent-Native Repo: Why AGENTS.md is the New Standard](https://www.harness.io/blog/the-agent-native-repo-why-agents-md-is-the-new-standard)
- [从 Harness 到 Environment? 这波 Agent 创业还有护城河吗？](https://hub.baai.ac.cn/view/53656)
