#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
国家社科基金项目数据库 - 关键词搜索爬虫
目标页: https://fz.people.com.cn/skygb/sk/index.php/index/seach

功能：
1) 使用站内查询参数（如 xmname）做初筛
2) 对抓取到的表格在本地按多个关键词做 ANY/ALL 逻辑过滤（多同义词“/”写法）
3) 支持全量翻页、稳健解析 span[title] 文本、导出 CSV

用法示例：
python3 sk_search.py --logic any
python3 sk_search.py --logic all --year 2023 --xmtype 一般项目
python3 sk_search.py --keywords "人工智能/AI, 战略性新兴产业"

作者：你快乐就好
"""

import argparse
import random
import time
from urllib.parse import urlencode, urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup

# ---- 基本设置 ----
BASE_HOSTS = ["https://fz.people.com.cn", "http://bp.people.com.cn"]
LIST_PATH = "/skygb/sk/index.php/index/seach"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0 Safari/537.36"
}
REQUEST_TIMEOUT = 15
RETRY = 3
SLEEP_RANGE = (0.6, 1.3)

# ---- 站内查询参数映射（可按需扩展）----
# 页面支持的 GET 参数（部分）:
# pznum, xmtype, xktype, xmname, lxtime, xmleader, zyzw, gzdw, dwtype, szdq, ssxt
# 右侧成果相关：cgname, cgxs, cglevel, jxdata, jxnum, cbs, cbdate, zz, hj
ALLOWED_QUERY_KEYS = {
    "pznum", "xmtype", "xktype", "xmname", "lxtime", "xmleader",
    "zyzw", "gzdw", "dwtype", "szdq", "ssxt",
    "cgname", "cgxs", "cglevel", "jxdata", "jxnum", "cbs", "cbdate", "zz", "hj"
}

# ---- 默认关键词组（逗号分隔为多组；组内用 / 表示同义词）----
DEFAULT_KEYWORDS = [
    "关键核心技术",
    "人工智能/AI",
    "战略性新兴产业",
    "中国式现代化",
    "创新生态",
]

def u(text):
    return text.strip() if isinstance(text, str) else text

def fetch(session, url):
    for i in range(RETRY):
        try:
            r = session.get(url, timeout=REQUEST_TIMEOUT)
            r.encoding = r.apparent_encoding or "utf-8"
            if r.status_code == 200:
                return r.text
            print(f"[Warn] HTTP {r.status_code}: {url}")
        except Exception as e:
            print(f"[Warn] Fetch error ({i+1}/{RETRY}) {url}: {e}")
        time.sleep(0.8 + i)
    raise RuntimeError(f"Failed to fetch {url}")

def build_page_url(host, page_num=None, params=None):
    """
    构造分页 URL，保留查询参数（如 ?xmname=...）
    page_num: None/1 -> /seach
              2..N    -> /seach/{page}
    """
    base = urljoin(host, LIST_PATH if not page_num or page_num == 1 else f"{LIST_PATH}/{page_num}")
    if params:
        q = {k: v for k, v in params.items() if v and k in ALLOWED_QUERY_KEYS}
        if q:
            qs = urlencode(q, doseq=True)
            return f"{base}?{qs}"
    return base

def parse_table(html):
    """
    解析主表格，返回 (rows, has_next, next_page_num)
    rows: list of dict
    """
    soup = BeautifulSoup(html, "html.parser")

    # 定位主数据区 table（中间那块有 thead 包含列名）
    data_table = None
    for t in soup.find_all("table"):
        thead = t.find("thead")
        if thead and thead.find(string=lambda s: s and "项目批准号" in s):
            data_table = t
            break

    rows_out = []
    headers = []
    if data_table:
        # 头
        ths = data_table.find("thead").find_all("th")
        headers = [u(th.get_text()) for th in ths]

        # 行
        for tr in data_table.find_all("tr"):
            tds = tr.find_all("td")
            if not tds or len(tds) < 4:
                continue
            vals = []
            for td in tds:
                # 优先取 span.title（避免截断）
                sp = td.find("span")
                if sp and sp.has_attr("title"):
                    vals.append(u(sp["title"]))
                else:
                    vals.append(u(td.get_text(" ")))
            # 对齐列数
            if len(vals) < len(headers):
                vals += [""] * (len(headers) - len(vals))
            row = dict(zip(headers, vals[:len(headers)]))
            rows_out.append(row)

    # 翻页信息
    pager = soup.find("div", class_="page")
    next_num = None
    has_next = False
    if pager:
        a_next = pager.find("a", string=lambda s: s and "下一页" in s)
        if a_next and a_next.has_attr("href"):
            has_next = True
            # 从 href 中提取页码（形如 .../seach/2?xmname=...）
            href = a_next["href"]
            try:
                # 处理URL格式：.../seach/2?xmname=...
                if "/seach/" in href:
                    page_part = href.split("/seach/")[1]
                    if "?" in page_part:
                        page_num = page_part.split("?")[0]
                    else:
                        page_num = page_part
                    next_num = int(page_num)
                else:
                    next_num = None
            except:
                next_num = None

    return rows_out, has_next, next_num

def normalize_rows(rows):
    return [{k.strip(): u(v) for k, v in r.items()} for r in rows]

def compile_keyword_groups(keywords_csv):
    """
    输入：逗号分组，组内用 / 表示同义词
    返回：list[list[str]]，每组是同义词列表，均小写
    """
    groups = []
    for part in keywords_csv.split(","):
        part = part.strip()
        if not part:
            continue
        syns = [s.strip().lower() for s in part.split("/") if s.strip()]
        if syns:
            groups.append(syns)
    return groups

def row_text_for_match(row):
    """
    将一行的所有列合并为一个可检索文本（小写）
    可按需限制列集合（比如只在“项目名称、学科分类、成果名称”中搜）
    """
    # 推荐主要列：项目名称、学科分类、项目类别、成果名称、所在省区市、作者、工作单位
    PREFERRED = ["项目名称", "学科分类", "项目类别", "成果名称", "所在省区市", "作者", "工作单位"]
    buf = []
    for k, v in row.items():
        if k in PREFERRED:
            buf.append(str(v))
    if not buf:  # 兜底：全部列
        buf = [str(v) for v in row.values()]
    return " ".join(buf).lower()

def match_row(row, groups, logic="any"):
    """
    groups: [[人工智能, ai], [关键核心技术], ...]
    logic:
      - "any": 任意一组命中即可
      - "all": 每组至少命中一个同义词
    """
    t = row_text_for_match(row)
    if logic == "all":
        return all(any(s in t for s in syns) for syns in groups)
    else:
        return any(any(s in t for s in syns) for syns in groups)

def search_and_scrape(
    keywords_groups,
    logic="any",
    xmname_hint=None,
    max_pages=None,
    extra_params=None
):
    """
    keywords_groups: 同义词分组后的列表
    xmname_hint: 用于站内初筛的关键词（字符串，建议用最泛化/命中率高的词，如“人工智能”）
    extra_params: 其他站内筛选，如 {"lxtime":"2023", "xmtype":"一般项目"}
    """
    session = requests.Session()
    session.headers.update(HEADERS)

    params = dict(extra_params or {})
    if xmname_hint:
        params["xmname"] = xmname_hint

    all_rows = []
    seen = set()  # 去重键：批准号+项目名称

    page = 1
    host_idx = 0

    while True:
        host = BASE_HOSTS[host_idx % len(BASE_HOSTS)]
        url = build_page_url(host, page_num=page, params=params)
        print(f"[Fetch] page={page} -> {url}")
        html = fetch(session, url)

        rows, has_next, next_page_num = parse_table(html)
        rows = normalize_rows(rows)

        # 本地关键词过滤
        for r in rows:
            if match_row(r, keywords_groups, logic=logic):
                key = (r.get("项目批准号", ""), r.get("项目名称", ""))
                if key not in seen:
                    seen.add(key)
                    all_rows.append(r)

        print(f"[Info] page {page}: scraped={len(rows)}, matched_total={len(all_rows)}")

        # 终止条件
        if max_pages and page >= max_pages:
            break
        if not has_next or not next_page_num:
            break

        # 下一页
        page = next_page_num
        # 轻微随机延时
        time.sleep(random.uniform(*SLEEP_RANGE))

        # 若某个 host 偶发断链，可尝试切换 host（fz/bp）
        host_idx += 1

    return all_rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keywords", type=str,
                    default=", ".join(DEFAULT_KEYWORDS),
                    help="逗号分组，组内用 / 表示同义词。如：'人工智能/AI, 战略性新兴产业'")
    ap.add_argument("--logic", choices=["any", "all"], default="any",
                    help="ANY: 任意一组命中即保留；ALL: 每组至少命中一个同义词")
    ap.add_argument("--xmname_hint", type=str, default="",
                    help="用于站内初筛的项目名称关键词（建议：人工智能、现代化、创新、产业等）")
    ap.add_argument("--year", dest="lxtime", type=str, default="",
                    help="立项时间（年份），如 2023；留空=全部")
    ap.add_argument("--xmtype", type=str, default="", help="项目类别，如 '一般项目'、'重大项目'")
    ap.add_argument("--xktype", type=str, default="", help="学科分类，如 '法学'、'社会学'")
    ap.add_argument("--max_pages", type=int, default=0, help="最多抓取的分页数，0=不限制")
    ap.add_argument("--out", type=str, default="sk_results.csv", help="输出 CSV 文件名")
    args = ap.parse_args()

    # 解析关键词组
    groups = compile_keyword_groups(args.keywords)
    if not groups:
        print("[Error] 无有效关键词组。")
        return

    # 站内额外参数
    extra = {}
    if args.lxtime:
        extra["lxtime"] = args.lxtime
    if args.xmtype:
        extra["xmtype"] = args.xmtype
    if args.xktype:
        extra["xktype"] = args.xktype

    rows = search_and_scrape(
        keywords_groups=groups,
        logic=args.logic,
        xmname_hint=args.xmname_hint or None,
        max_pages=(args.max_pages or None),
        extra_params=extra
    )

    if not rows:
        print("[Info] 没有匹配结果。")
        return

    df = pd.DataFrame(rows)
    # 统一列顺序（若存在）
    cols_order = ["项目批准号", "项目类别", "学科分类", "项目名称", "立项时间",
                  "项目负责人", "专业职务", "工作单位", "单位类别", "所在省区市", "所属系统",
                  "成果名称", "成果形式", "成果等级", "结项时间", "结项证书号",
                  "出版社", "出版时间", "作者", "获奖情况"]
    ordered = [c for c in cols_order if c in df.columns]
    df = df[ordered + [c for c in df.columns if c not in ordered]]

    df.to_csv(args.out, index=False, encoding="utf-8-sig")
    print(f"[Done] {len(df)} 行结果已保存到 {args.out}")

if __name__ == "__main__":
    main()
