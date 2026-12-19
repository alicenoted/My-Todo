#!/usr/bin/env python3
"""
從政府資料開放平台下載「中華民國政府行政機關辦公日曆表」（人事行政總處），
把 2025 年（民國 114 年）以後、已公布的年份寫進 calendar.html。

用法：
    python3 scripts/update_holidays.py          # 下載並更新 calendar.html
    python3 scripts/update_holidays.py --check  # 只列出官方有哪些年份，不改檔案

資料集：https://data.gov.tw/dataset/14718
同一年份若有多個版本（例如「(1141020更新)」），取上傳日期最新、非 Google 行事曆專用的那份。
"""
import csv
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

DATASET_API = "https://data.gov.tw/api/v2/rest/dataset/14718"
FIRST_YEAR = 2025
CAL = Path(__file__).resolve().parent.parent / "calendar.html"
BEGIN, END = "/*OFFICIAL-BEGIN*/", "/*OFFICIAL-END*/"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "calendar-holiday-updater"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def latest_sources():
    """回傳 {西元年: 下載網址}，每年只取最新的一份。"""
    meta = json.loads(fetch(DATASET_API))["result"]
    best = {}
    for d in meta.get("distribution", []):
        desc = d.get("resourceDescription", "")
        url = d.get("resourceDownloadUrl", "")
        m = re.match(r"(\d+)年中華民國政府行政機關辦公日曆表", desc)
        if not m or "Google" in desc or d.get("resourceFormat", "").upper() != "CSV":
            continue
        year = int(m.group(1)) + 1911
        if year < FIRST_YEAR:
            continue
        up = re.search(r"dgpa/files/(\d{6})/", url)
        rank = (up.group(1) if up else "000000", "更新" in desc or "修正" in desc)
        if year not in best or rank > best[year][0]:
            best[year] = (rank, url)
    return {y: u for y, (_, u) in sorted(best.items())}


def parse(raw):
    """回傳 {"MMDD": [是否放假(1/0), 備註]}，只保留有備註的日子（假日、補假、補行上班）。"""
    for enc in ("utf-8-sig", "cp950"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    rows = list(csv.reader(io.StringIO(text)))
    head = [h.strip() for h in rows[0]]
    i_date, i_off, i_note = head.index("西元日期"), head.index("是否放假"), head.index("備註")
    out = {}
    for r in rows[1:]:
        if len(r) <= i_note:
            continue
        note = r[i_note].strip()
        if note:
            out[r[i_date].strip()[4:]] = [1 if r[i_off].strip() == "2" else 0, note]
    return out


def main():
    sources = latest_sources()
    print("官方已公布：", ", ".join(f"{y}（民國 {y - 1911}）" for y in sources) or "無")
    if "--check" in sys.argv:
        return

    data = {}
    for y, url in sources.items():
        days = parse(fetch(url))
        if len(days) < 10:
            sys.exit(f"{y} 年資料看起來不完整（只有 {len(days)} 筆），停止更新。")
        data[str(y)] = days

    html = CAL.read_text(encoding="utf-8")
    a, b = html.index(BEGIN) + len(BEGIN), html.index(END)
    block = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    new = html[:a] + block + html[b:]
    if new == html:
        print("calendar.html 已是最新，沒有變更。")
        return
    old_years = set(json.loads(html[a:b] or "{}"))
    CAL.write_text(new, encoding="utf-8")
    added = sorted(set(data) - old_years)
    print("已更新 calendar.html。新增年份：", ", ".join(added) if added else "無（只有內容修正）")


if __name__ == "__main__":
    main()
