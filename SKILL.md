---
name: tavily
description: 'Use this skill when you need live web data: real-time web search, clean content extraction from known URLs, site URL discovery (map), bulk page extraction from a site section (crawl), or a cited multi-source deep research report. Triggers include 联网搜索、实时搜索、搜最新资料、抓取网页正文、爬站点栏目、深度调研、带引用的调研报告.'
---

# tavily — 实时搜索 / 正文抽取 / 站点爬取 / 深度调研

通过 Tavily API 获取实时联网信息。**纯 Python 标准库实现，零第三方依赖**，输出 JSON。

## 五条命令，按场景选

| 场景 | 子命令 | 免费额度内 |
|---|---|---|
| 不知道去哪找 → 先搜 | `search` | ✅ |
| 已经知道 URL → 抽正文 | `extract` | ✅ |
| 知道站点、不知道具体是哪一页 | `map` | ✅ |
| 要某栏目下的一批页面正文 | `crawl` | ✅ |
| 要多来源带引用的综述报告 | `research` | ✅（按量计费较贵） |

默认升级路径：`search` → `extract` → `map` → `crawl` → `research`。**拿到结果先看 `score`**，低于 ~0.3 基本等于没查到。

## 安装

复制到宿主的 skills 目录，目录名用 `tavily`：

```bash
git clone https://github.com/BUGJI/qwenpaw-tavily-skills
cp -r qwenpaw-tavily-skills ~/skills/tavily
```

任何支持 Agent Skills 约定（`skills/<name>/SKILL.md`）的宿主都能发现它；宿主若要求
显式启用，在它的技能配置里打开。也可以直接 `python3 scripts/tavily.py` 当普通 CLI 用。

## 配置

```bash
cp config.env.example config.env && chmod 600 config.env
```

```
TAVILY_API_KEY=tvly-xxxxxxxx
```

去 https://app.tavily.com 免费申请。凭据已被 `.gitignore` 忽略，不会被提交。校验：

```bash
python3 scripts/tavily.py auth     # 顺带看额度用量
```

## 命令参考

```bash
python3 scripts/tavily.py <子命令> [参数]
```

### search — 联网搜索

```bash
# 普通搜索
tavily.py search "最新的 AI agent 框架"

# 查新闻：**务必加 --topic news**（默认 general 会返回一堆无关页）
tavily.py search "人工智能领域重大进展" --topic news --time-range week --max-results 6

# 其他常用参数
tavily.py search "GPT-6" --start-date 2026-09-01 --end-date 2026-09-21
tavily.py search "vLLM" --include-domains github.com,arxiv.org
tavily.py search "某主题" --include-answer advanced      # 附带 AI 直接回答
tavily.py search "某主题" --depth advanced --max-results 10
```

| 参数 | 说明 |
|---|---|
| `--max-results N` | 结果条数（默认 5） |
| `--depth` | `ultra-fast` / `fast` / `basic` / `advanced` |
| `--topic` | `general` / `news` / `finance` |
| `--time-range` | `day` / `week` / `month` / `year` |
| `--start-date` / `--end-date` | 绝对日期 `YYYY-MM-DD` |
| `--include-domains` / `--exclude-domains` | 域名白/黑名单，逗号分隔 |
| `--include-answer` | `basic` / `advanced`，返回 AI 摘要 |
| `--country` | 地区偏好，如 `china` |

### extract — 抽取已知 URL 的正文

```bash
tavily.py extract https://example.com/a https://example.com/b
tavily.py extract https://example.com/a --query "价格"     # 只保留相关片段
tavily.py extract https://example.com/a --depth advanced --format text
```

返回 `results[].raw_content`；抓失败的 URL 落在 `failed_results[]` 里，不会静默丢弃。

### map — 列出站点下的 URL（不抓正文）

```bash
tavily.py map https://docs.example.com --max-depth 1 --limit 50
tavily.py map https://docs.example.com --select-paths /guide,/api
```

成本低，适合先摸清站点结构，再用 `extract` 精确取需要的页。

### crawl — 批量抓一个栏目

```bash
tavily.py crawl https://docs.example.com/guide --limit 20
tavily.py crawl https://docs.example.com/guide --limit 20 --output-dir ./docs   # 每页另存 .md
tavily.py crawl https://docs.example.com/guide --instructions "只要 API 参考页"
```

### research — 深度调研（异步）

```bash
# 默认自动轮询到完成（约 20~60s，最长等 300s）
tavily.py research "对比几款 AI coding agent"

# 不想阻塞：先提交拿 id，事后再查
tavily.py research "某主题" --model mini --no-wait
tavily.py research-status <request_id>
```

返回带 `content`（长文）与 `sources[]`（引用来源）。`--model` 可选 `mini` / `pro` / `auto`。

## 坑（实测踩过的）

- **查新闻不加 `--topic news` + 查询词堆成关键词汤 = 全是垃圾**。实测：`search "AI agent 领域 最近 重要进展"`（默认 `general`）返回 score **0.02~0.11** 的无关页；改成 `search "人工智能领域重大进展" --topic news --time-range week` 立刻全是相关新闻，score **0.42~0.79**。**看 `score`，低于 ~0.3 基本等于没查到** —— 别硬读，换措辞或加 `--topic` 重搜。
- **`research` 很慢**（20~60s，最长见过 120s）。脚本默认会轮询等待，但**调用方要给足超时时间**（shell 默认 60s 会把进程杀掉）；不确定就用 `--no-wait` + `research-status`。
- **`crawl` 结果里 `raw_content` 可能是空字符串**（那一页抓取失败，但 URL 仍留在 `results` 里）。别据此判断"页面是空的"。
- **别信网上搜到的 Tavily CLI/API 文档**，包括 Tavily 自己 `research` 生成的：实测它会一本正经地编出不存在的子命令。以官方 API 文档和本客户端源码为准。
- `crawl` / `research` 消耗额度最贵，`search` 也有额度；用 `auth` 子命令随时查余量。
- 本机若在墙内，直连 `api.tavily.com` 可能不通，需要配代理（`HTTPS_PROXY` 环境变量即可，urllib 认这个）。

## 与官方 tvly CLI 的关系

Tavily 官方有个 `tvly` CLI（`pip install tavily-cli`，功能更全但不支持 keyless 之外的高级用法时也够用）。

**本 skill 不依赖它** —— 直接调 REST API，纯标准库、零安装、跨机器可复制。若你本机已经装了 `tvly` 且偏好官方 CLI，两者可以并存，本 skill 的坑（尤其 `--topic news` 和 `score` 阈值）同样适用。

## License

MIT
