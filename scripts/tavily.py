#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tavily API 客户端：搜索 / 正文抽取 / 站点地图 / 批量抓取 / 深度调研。

凭据从 skill 目录下的 config.env 读取（TAVILY_API_KEY）。
认证: Authorization: Bearer <api_key>。静态 key，无过期/续期问题，
脚本每次调用自动读取配置。纯标准库实现（urllib），零依赖。

直接调用 Tavily REST API —— **不需要安装官方 tvly CLI**。
输出为 API 原始 JSON（ensure_ascii=False + indent=2），便于直接喂给 agent 或下游脚本。
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(SKILL_DIR, 'config.env')
BASE_URL = 'https://api.tavily.com'
TIMEOUT = 120          # crawl / research 较慢，给宽一点
POLL_INTERVAL = 5      # research 轮询间隔（秒）
POLL_TIMEOUT = 300     # research 默认最长等待（秒）


class TavilyError(Exception):
    pass


# ---------- 配置 / API ----------

def load_config():
    cfg = {}
    try:
        with open(CONFIG_FILE, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        raise TavilyError(
            f'config.env 不存在: {CONFIG_FILE}\n'
            f'请执行: cp config.env.example config.env && chmod 600 config.env'
        )
    if not cfg.get('TAVILY_API_KEY'):
        raise TavilyError('config.env 缺少 TAVILY_API_KEY（去 https://app.tavily.com 免费申请）')
    return cfg


def api(cfg, path, body=None, method='POST', timeout=None):
    base = (cfg.get('TAVILY_BASE_URL') or BASE_URL).rstrip('/')
    headers = {'Authorization': f"Bearer {cfg['TAVILY_API_KEY']}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=timeout or TIMEOUT)
        return json.loads(resp.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', 'replace')[:300]
        hint = ''
        if e.code == 401:
            hint = '  ← API key 无效/已撤销，检查 config.env'
        elif e.code in (429, 432):
            hint = '  ← 额度用尽或触发限流（用 auth 子命令查余量）'
        elif e.code == 400:
            hint = '  ← 参数不合法，检查有没有用错参数'
        raise TavilyError(f'{method} {path} HTTP {e.code}: {detail}{hint}')
    except urllib.error.URLError as e:
        raise TavilyError(f'连接失败: {e.reason}（本机可能需要走代理）')


def clean(d):
    """去掉值为 None 的字段，避免把未指定的参数发给 API。"""
    return {k: v for k, v in d.items() if v is not None}


def csv(s):
    """'a.com,b.com' -> ['a.com', 'b.com']"""
    if not s:
        return None
    return [x.strip() for x in s.split(',') if x.strip()]


def slugify(url):
    s = re.sub(r'^https?://', '', url)
    s = re.sub(r'[^A-Za-z0-9._\-/]+', '-', s)
    return s.strip('-/')[:120] or 'page'


def save_pages(results, out_dir):
    """把每页 raw_content 落成单独的 .md 文件（path 做了越界防护）。"""
    root = os.path.abspath(out_dir)
    os.makedirs(root, exist_ok=True)
    written = []
    for r in results:
        url, content = r.get('url'), r.get('raw_content')
        if not url or not content:
            continue
        path = os.path.join(root, slugify(url).replace('/', '_') + '.md')
        if not os.path.abspath(path).startswith(root + os.sep):
            continue
        with open(path, 'w', encoding='utf-8') as f:
            f.write(f'<!-- source: {url} -->\n\n{content}')
        written.append(os.path.basename(path))
    return written


# ---------- 子命令 ----------

def cmd_auth(cfg, args):
    """查 key 有效性与额度用量（GET /usage）。"""
    d = api(cfg, '/usage', method='GET', timeout=30)
    key, acc = d.get('key') or {}, d.get('account') or {}
    return {
        'ok': True,
        'plan': acc.get('current_plan'),
        'plan_usage': acc.get('plan_usage'),
        'plan_limit': acc.get('plan_limit'),
        'paygo_usage': acc.get('paygo_usage'),
        'paygo_limit': acc.get('paygo_limit'),
        'by_command': {
            n: key.get(f'{n}_usage')
            for n in ('search', 'crawl', 'extract', 'map', 'research')
        },
    }


def cmd_search(cfg, args):
    body = clean({
        'query': ' '.join(args.query),
        'search_depth': args.depth,
        'topic': args.topic,
        'max_results': args.max_results,
        'time_range': args.time_range,
        'start_date': args.start_date,
        'end_date': args.end_date,
        'include_domains': csv(args.include_domains),
        'exclude_domains': csv(args.exclude_domains),
        'include_answer': args.include_answer,
        'country': args.country,
    })
    return api(cfg, '/search', body)


def cmd_extract(cfg, args):
    body = clean({
        'urls': args.urls,
        'query': args.query,
        'extract_depth': args.depth,
        'format': args.format,
    })
    return api(cfg, '/extract', body)


def cmd_map(cfg, args):
    body = clean({
        'url': args.url,
        'max_depth': args.max_depth,
        'limit': args.limit,
        'select_paths': csv(args.select_paths),
        'instructions': args.instructions,
    })
    return api(cfg, '/map', body)


def cmd_crawl(cfg, args):
    body = clean({
        'url': args.url,
        'max_depth': args.max_depth,
        'limit': args.limit,
        'select_paths': csv(args.select_paths),
        'instructions': args.instructions,
    })
    out = api(cfg, '/crawl', body, timeout=args.timeout)
    if args.output_dir:
        out['_saved_files'] = save_pages(out.get('results') or [], args.output_dir)
    return out


def cmd_research(cfg, args):
    body = clean({'input': ' '.join(args.input), 'model': args.model})
    started = api(cfg, '/research', body, timeout=60)
    if args.no_wait or started.get('status') in ('completed', 'failed', 'error'):
        return started
    rid = started.get('request_id')
    if not rid:
        return started
    deadline = time.time() + args.timeout
    last = started
    while time.time() < deadline:
        time.sleep(POLL_INTERVAL)          # 先等一轮，别立刻空轮询
        last = api(cfg, f'/research/{rid}', method='GET', timeout=30)
        if last.get('status') in ('completed', 'failed', 'error'):
            return last
    last['status'] = 'pending'
    last['hint'] = f'等待超过 {args.timeout}s 仍未完成，用 `research-status {rid}` 继续查'
    return last


def cmd_research_status(cfg, args):
    return api(cfg, f'/research/{args.request_id}', method='GET', timeout=30)


# ---------- 入口 ----------

def main():
    p = argparse.ArgumentParser(
        prog='tavily.py',
        description='Tavily API 客户端（搜索 / 抽取 / 站点地图 / 抓取 / 深度调研）',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='示例:\n'
               '  tavily.py auth\n'
               '  tavily.py search "人工智能" --topic news --time-range week\n'
               '  tavily.py extract https://example.com\n'
               '  tavily.py crawl https://docs.example.com --limit 20 --output-dir ./docs\n',
    )
    sub = p.add_subparsers(dest='cmd', required=True)

    sub.add_parser('auth', help='校验 key 并查看额度用量')

    sp = sub.add_parser('search', help='联网搜索（推荐加 --topic news 查新闻）')
    sp.add_argument('query', nargs='+', help='查询词（写成正常短语，别堆关键词）')
    sp.add_argument('--max-results', type=int, help='结果数（默认 5）')
    sp.add_argument('--depth', choices=['ultra-fast', 'fast', 'basic', 'advanced'],
                    help='搜索深度（默认 basic）')
    sp.add_argument('--topic', choices=['general', 'news', 'finance'],
                    help='主题（默认 general；查新闻务必用 news）')
    sp.add_argument('--time-range', choices=['day', 'week', 'month', 'year'],
                    help='相对时间范围')
    sp.add_argument('--start-date', help='起始日期 YYYY-MM-DD')
    sp.add_argument('--end-date', help='截止日期 YYYY-MM-DD')
    sp.add_argument('--include-domains', help='只搜这些域名，逗号分隔')
    sp.add_argument('--exclude-domains', help='排除这些域名，逗号分隔')
    sp.add_argument('--include-answer', choices=['basic', 'advanced'], help='附带 AI 直接回答')
    sp.add_argument('--country', help='结果地区偏好（如 china）')

    sp = sub.add_parser('extract', help='抽取已知 URL 的正文')
    sp.add_argument('urls', nargs='+', help='一个或多个 URL')
    sp.add_argument('--query', help='只保留与该查询相关的片段')
    sp.add_argument('--depth', choices=['basic', 'advanced'], help='抽取深度')
    sp.add_argument('--format', choices=['markdown', 'text'], help='输出格式')

    sp = sub.add_parser('map', help='列出站点下的 URL（不抓正文）')
    sp.add_argument('url', help='站点根 URL')
    sp.add_argument('--max-depth', type=int, help='爬取深度 1-5')
    sp.add_argument('--limit', type=int, help='最多返回多少条 URL')
    sp.add_argument('--select-paths', help='只保留匹配的路径前缀/正则，逗号分隔')
    sp.add_argument('--instructions', help='自然语言指令，限定要哪些页面')

    sp = sub.add_parser('crawl', help='批量抓取一个栏目下的多个页面')
    sp.add_argument('url', help='起始 URL')
    sp.add_argument('--max-depth', type=int, help='爬取深度 1-5')
    sp.add_argument('--limit', type=int, help='最多抓多少页')
    sp.add_argument('--select-paths', help='只抓匹配的路径，逗号分隔')
    sp.add_argument('--instructions', help='自然语言指令，限定要哪些页面')
    sp.add_argument('--timeout', type=int, help=f'请求超时秒数（默认 {TIMEOUT}）')
    sp.add_argument('--output-dir', help='把每页正文另存为 .md 到该目录')

    sp = sub.add_parser('research', help='深度调研（异步，默认轮询到完成）')
    sp.add_argument('input', nargs='+', help='调研主题')
    sp.add_argument('--model', choices=['mini', 'pro', 'auto'], help='模型（默认 auto）')
    sp.add_argument('--no-wait', action='store_true', help='只提交拿 request_id，不等待')
    sp.add_argument('--timeout', type=int, default=POLL_TIMEOUT, help=f'最长等待秒数（默认 {POLL_TIMEOUT}）')

    sp = sub.add_parser('research-status', help='查已提交调研的进度/结果')
    sp.add_argument('request_id', help='research 返回的 request_id')

    args = p.parse_args()
    cfg = load_config()
    handlers = {
        'auth': cmd_auth,
        'search': cmd_search,
        'extract': cmd_extract,
        'map': cmd_map,
        'crawl': cmd_crawl,
        'research': cmd_research,
        'research-status': cmd_research_status,
    }
    try:
        out = handlers[args.cmd](cfg, args)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    except TavilyError as e:
        print(f'错误: {e}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
