# 平台知识库

每个平台有自己的目录 `platforms/<platform>/`，下有两个文件：

| 文件 | 用途 | 何时读 | 何时写 |
|------|------|--------|--------|
| `site-map.md` | 网站地图、页面位置、元素选择器、操作流程 | 勘察前、写脚本前 | 勘察后、发现页面变化时 |
| `rate-limits.md` | 速率限制、限流规律、冷却时间、安全频率 | 分配工蜂前、调整并发时 | 每次限流事件后 |

## 已有平台

- `xiaohongshu_pgy/` — 小红书蒲公英

## 历史文件（不再维护）

旧格式的平台知识库存放在根目录，已归档到对应平台的 `knowledge.md.bak.*` 中：
- `xiaohongshu_pgy_knowledge.md` → `xiaohongshu_pgy/knowledge.md.bak.20260425`
