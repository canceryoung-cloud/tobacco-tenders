#!/usr/bin/env python3
"""抓取政府電子採購網（經 pcc-api.openfun.app）中標題含「菸／煙」等關鍵字的標案公告，
寫入 data/tenders.json。

設計原則
- 只用 Python 標準函式庫，不需要 pip install。
- token 為選用：有設定環境變數 PCC_API_TOKEN 就帶上（GitHub Actions 會從 Secrets 帶入），沒有也能執行。
- 任何一步失敗就 exit 1，而且「不會動」原本的 data/tenders.json（舊資料原封不動保留）。
- 成功時與舊資料「合併」：舊紀錄不會因為上游暫時缺漏而消失。
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API_BASE = os.environ.get("PCC_API_BASE", "https://pcc-api.openfun.app/api").rstrip("/")
TOKEN = os.environ.get("PCC_API_TOKEN", "").strip()
OUT = os.environ.get("OUT_FILE", os.path.join(os.path.dirname(__file__), "..", "data", "tenders.json"))
MAX_PAGES = int(os.environ.get("MAX_PAGES", "200"))      # 每個關鍵字最多抓幾頁
RETRY_SLEEP = float(os.environ.get("RETRY_SLEEP", "5"))     # 重試前等待的基準秒數
SLEEP = float(os.environ.get("REQUEST_SLEEP", "0.4"))    # 每次請求之間的間隔（秒），對上游客氣一點
KEYWORDS = [k.strip() for k in os.environ.get(
    "KEYWORDS",
    "菸,煙,菸害,菸害防制,戒菸,戒煙,電子煙,電子菸,加熱菸,新式菸品,菸品,菸草,拒菸,吸菸,無菸,菸酒,菸捐,菸稅,菸葉,菸蒂,煙蒂,菸灰,二手菸,二手煙,吸菸區",
).split(",") if k.strip()]
# 這個關鍵字一定要有結果，否則視為抓取異常（避免上游出狀況時用空資料覆蓋）
MUST_HAVE_RESULTS = "菸"

TZ = timezone(timedelta(hours=8))


class FetchError(Exception):
    pass


def log(msg):
    print(msg, flush=True)


def get_json(url):
    headers = {"Accept": "application/json", "User-Agent": "tobacco-tenders-updater/1.0"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise FetchError(
                    f"API 拒絕存取（HTTP {e.code}）。可能原因：(1) GitHub Secrets 裡的 PCC_API_TOKEN 未設定、錯誤或已過期；(2) API 前面的 Cloudflare 機器人防護擋下了自動請求。")
            last = f"HTTP {e.code}"
            wait = RETRY_SLEEP * (attempt + 1)
            if e.code == 429:
                try:
                    wait = max(wait, int(e.headers.get("Retry-After", "0")))
                except ValueError:
                    pass
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            last = repr(e)
            time.sleep(RETRY_SLEEP * (attempt + 1))
    raise FetchError(f"請求失敗（已重試 5 次）：{url} → {last}")


def search_keyword(kw):
    records, total_records = [], 0
    page, total_pages = 1, 1
    while page <= total_pages and page <= MAX_PAGES:
        url = f"{API_BASE}/searchbytitle?query={urllib.parse.quote(kw)}&page={page}"
        data = get_json(url)
        if "records" not in data:
            raise FetchError(f"API 回傳格式不如預期（缺少 records）：{str(data)[:200]}")
        total_pages = int(data.get("total_pages") or 1)
        total_records = int(data.get("total_records") or 0)
        records.extend(data["records"])
        page += 1
        time.sleep(SLEEP)
    if total_pages > MAX_PAGES:
        log(f"  ⚠ 「{kw}」共 {total_pages} 頁，只取前 {MAX_PAGES} 頁")
    if total_records >= 10000:
        log(f"  ⚠ 「{kw}」API 回報 {total_records} 筆，已達 API 單一搜尋上限（約 1 萬筆），較舊的公告可能沒抓到；"
            "較細的關鍵字（如「菸害」「戒菸」）會補足，之後每天更新也會持續累積。")
    return records, total_records


def compact(r):
    b = r.get("brief") or {}
    return {
        "d": str(r.get("date", "")),
        "t": b.get("type", "") or "",
        "u": r.get("unit_name", "") or "",
        "i": str(r.get("unit_id", "") or ""),
        "j": str(r.get("job_number", "") or ""),
        "n": b.get("title", "") or "",
    }


def key_of(c):
    return "|".join((c["i"], c["j"], c["d"], c["t"], c["n"]))


def load_old():
    try:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
        return data.get("records", [])
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def main():
    if not TOKEN:
        log("未設定 PCC_API_TOKEN，以無 token 方式請求（目前 API 不需要）。")

    old = load_old()
    merged = {key_of(c): c for c in old}
    log(f"既有資料：{len(old)} 筆")

    fetched_total = 0
    for kw in KEYWORDS:
        log(f"搜尋「{kw}」…")
        recs, total = search_keyword(kw)
        log(f"  取得 {len(recs)} 筆（API 回報共 {total} 筆）")
        if kw == MUST_HAVE_RESULTS and not recs:
            raise FetchError(f"關鍵字「{kw}」沒有任何結果，疑似上游異常，不更新資料。")
        fetched_total += len(recs)
        for r in recs:
            c = compact(r)
            if c["n"]:
                merged[key_of(c)] = c

    if fetched_total == 0:
        raise FetchError("全部關鍵字都沒有結果，不更新資料。")

    records = sorted(merged.values(), key=lambda c: (c["d"], c["i"], c["j"]), reverse=True)
    out = {
        "generated_at": datetime.now(TZ).isoformat(timespec="seconds"),
        "keywords": KEYWORDS,
        "count": len(records),
        "records": records,
    }
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)  # 整個寫完才一次替換，不會留下寫到一半的檔案
    log(f"✅ 完成：共 {len(records)} 筆（新增 {len(records) - len(old)} 筆）")


if __name__ == "__main__":
    try:
        main()
    except FetchError as e:
        log(f"❌ 抓取失敗：{e}")
        log("舊資料原封不動保留。")
        sys.exit(1)
    except Exception as e:  # 任何意外也不能破壞舊資料
        log(f"❌ 非預期錯誤：{e!r}")
        log("舊資料原封不動保留。")
        sys.exit(1)
