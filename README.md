# qwenpaw-tavily-skills

QwenPaw agent 的 **Tavily 联网能力** skill。实时联网搜索、抽正文、摸站点结构、批量抓栏目、出带引用的深度调研报告。

纯 Python 标准库（urllib）实现，**零第三方依赖**，输出 JSON。**不需要安装官方 tvly CLI**。

## 能力

| 子命令 | 作用 |
|---|---|
| `search` | 联网搜索（支持 `--topic news` 查新闻、时间范围、域名白黑名单、AI 摘要） |
| `extract` | 抽取已知 URL 的正文（markdown / text） |
| `map` | 列出站点下的 URL（成本低，先摸结构） |
| `crawl` | 批量抓取一个栏目，可另存每页 `.md` |
| `research` | 多来源带引用的深度调研（异步，自动轮询） |
| `auth` | 校验 key 并查看额度用量 |

## 安装

把仓库根目录复制到 QwenPaw 工作区的 `skills/` 下：

```bash
cp -r qwenpaw-tavily-skills /path/to/qwenpaw/workspaces/default/skills/tavily
```

QwenPaw 自动发现并注册（初始 disabled，在 agent 配置里启用即可）。

## 配置

```bash
cp config.env.example config.env && chmod 600 config.env
```

编辑 `config.env`（凭据已被 .gitignore 忽略，不会提交）：

```
TAVILY_API_KEY=tvly-xxxxxxxx
```

去 https://app.tavily.com 免费申请。

## 用法

```bash
python3 scripts/tavily.py <子命令> [参数]

# 校验 key + 看额度
python3 scripts/tavily.py auth

# 搜索
python3 scripts/tavily.py search "最新的 AI agent 框架" --max-results 6

# 查新闻（务必 --topic news）
python3 scripts/tavily.py search "人工智能领域重大进展" --topic news --time-range week

# 抽正文
python3 scripts/tavily.py extract https://example.com

# 摸站点结构，再批量抓，并落盘成 md
python3 scripts/tavily.py map https://docs.example.com --limit 50
python3 scripts/tavily.py crawl https://docs.example.com/guide --limit 20 --output-dir ./docs

# 深度调研（默认轮询到完成）
python3 scripts/tavily.py research "对比几款 AI coding agent"
```

完整命令参考见 `SKILL.md`。

## 已知坑（实测）

- **查新闻必须加 `--topic news`**，且查询词要写成正常短语、别堆关键词 —— 否则返回一堆 score 0.02~0.11 的无关页。**score 低于 ~0.3 基本等于没查到**。
- **`research` 慢**（20~60s），调用方要给足超时；或用 `--no-wait` + `research-status` 异步拿结果。
- **`crawl` 部分页面的 `raw_content` 会是空字符串**（单页抓取失败但 URL 仍在列表里），别当成"页面是空的"。
- 墙内直连 `api.tavily.com` 可能不通，设置 `HTTPS_PROXY` 即可（urllib 认这个环境变量）。

## License

MIT
