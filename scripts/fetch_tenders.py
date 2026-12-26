#!/usr/bin/env python3
"""抓取政府電子採購網（經 pcc-api.openfun.app）中標題含「菸／煙」等關鍵字的標案公告，
寫入 data/tenders.json。

設計原則
- 只用 Python 標準函式庫，不需要 pip install。
- token 為選用：有設定環境變數 PCC_API_TOKEN 就帶上，沒有也能執行（目前 API 不需要）。
- 上游 API 會對連續請求限速（HTTP 429）。因此採「分次慢慢補」：
    * 補歷史資料階段：每次執行最多送 REQUEST_BUDGET 個請求，進度（做完哪些關鍵字、做到第幾頁）
      存在 data/tenders.json 的 progress 欄位，下次執行接著做。
    * 遇到持續 429 就乾淨地停下來（exit 0），不浪費時間硬撐。
    * 歷史資料補齊後，每天只抓每個關鍵字的第 1 頁（最新 100 筆）合併新公告。
- 資料只會「新增、合併」，不會刪除，所以任何時候存檔都安全。
- 沒有新資料、也沒有進度變化時不會寫檔（不會產生多餘的 git 提交）。
- 401/403 或回傳格式異常 → exit 1。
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
REQUEST_BUDGET = int(os.environ.get("REQUEST_BUDGET", "120"))   # 每次執行最多送幾個請求
SLEEP = float(os.environ.get("REQUEST_SLEEP", "2.0"))           # 請求之間的間隔（秒）
RATE_WAIT = float(os.environ.get("RATE_WAIT", "30"))            # 遇到 429 時等待的基準秒數
RATE_RETRIES = int(os.environ.get("RATE_RETRIES", "3"))         # 429 最多嘗試幾次（含第一次）
RETRY_SLEEP = float(os.environ.get("RETRY_SLEEP", "5"))         # 其他錯誤重試前等待的基準秒數
DAILY_INTERVAL_H = float(os.environ.get("DAILY_INTERVAL_H", "20"))  # 補齊後，每日更新的最短間隔（小時）
DEFAULT_MAX_PAGES = int(os.environ.get("MAX_PAGES", "100"))     # API 單一搜尋上限約 100 頁

# 關鍵字:最多頁數（沒寫頁數就用預設）。「煙」太泛（煙火、煙囪…），歷史資料只取最新 3 頁。
DEFAULT_KEYWORDS = (
    "菸,煙:3,菸害,菸害防制,戒菸,戒煙,電子煙,電子菸,加熱菸,新式菸品,菸品,菸草,拒菸,吸菸,無菸,"
    "菸酒,菸捐,菸稅,菸葉,菸蒂,煙蒂,菸灰,二手菸,二手煙,吸菸區,煙害,煙品,吸煙,拒煙,無煙,煙草,香煙"
)
KEYWORDS = []   # [(kw, max_pages)]
for item in os.environ.get("KEYWORDS", DEFAULT_KEYWORDS).split(","):
    item = item.strip()
    if not item:
        continue
    if ":" in item:
        k, n = item.rsplit(":", 1)
        KEYWORDS.append((k.strip(), int(n)))
    else:
        KEYWORDS.append((item, DEFAULT_MAX_PAGES))
MUST_HAVE_RESULTS = "菸"
TZ = timezone(timedelta(hours=8))


class FetchError(Exception):
    pass


class AuthError(FetchError):
    """401/403：重試也沒用，直接中止。"""


class RateLimited(FetchError):
    """持續 429：本次執行停止，進度留給下次。"""


class Budget:
    def __init__(self, n):
        self.left = n

    def spend(self):
        if self.left <= 0:
            raise StopIteration
        self.left -= 1


def log(msg):
    print(msg, flush=True)


def get_json(url):
    headers = {"Accept": "application/json", "User-Agent": "tobacco-tenders-updater/2.0"}
    if TOKEN:
        headers["Authorization"] = "Bearer " + TOKEN
    last = None
    n429 = 0
    for attempt in range(1, 6):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise AuthError(
                    f"API 拒絕存取（HTTP {e.code}）。可能原因：(1) GitHub Secrets 裡的 PCC_API_TOKEN 未設定、錯誤或已過期；"
                    "(2) API 前面的 Cloudflare 機器人防護擋下了自動請求。")
            last = f"HTTP {e.code}"
            if e.code == 429:
                n429 += 1
                if n429 >= RATE_RETRIES:
                    raise RateLimited("來源 API 持續回應 429（限速），本次先停止，進度已保留，下次執行會接著做。")
                wait = RATE_WAIT * n429
                try:
                    wait = max(wait, int(e.headers.get("Retry-After", "0")))
                except ValueError:
                    pass
                log(f"  … 被限速（429），等待 {wait:.0f} 秒後重試（第 {n429} 次）")
            else:
                wait = RETRY_SLEEP * attempt
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ConnectionError) as e:
            last = repr(e)
            time.sleep(RETRY_SLEEP * attempt)
    raise FetchError(f"請求失敗（已重試多次）：{url} → {last}")


def fetch_page(kw, page, budget):
    budget.spend()
    data = get_json(f"{API_BASE}/searchbytitle?query={urllib.parse.quote(kw)}&page={page}")
    if "records" not in data:
        raise FetchError(f"API 回傳格式不如預期（缺少 records）：{str(data)[:200]}")
    time.sleep(SLEEP)
    return data


def compact(r):
    b = r.get("brief") or {}
    c = {
        "d": str(r.get("date", "")),
        "t": b.get("type", "") or "",
        "u": r.get("unit_name", "") or "",
        "i": str(r.get("unit_id", "") or ""),
        "j": str(r.get("job_number", "") or ""),
        "n": b.get("title", "") or "",
    }
    return c


def key_of(c):
    return "|".join((c["i"], c["j"], c["d"], c["t"], c["n"]))


def load_old():
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def now_iso():
    return datetime.now(TZ).isoformat(timespec="seconds")


def save(merged, progress, generated_at):
    records = sorted(merged.values(), key=lambda c: (c["d"], c["i"], c["j"]), reverse=True)
    out = {
        "generated_at": generated_at,
        "keywords": [k for k, _ in KEYWORDS],
        "progress": progress,
        "count": len(records),
        "records": records,
    }
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, OUT)  # 整個寫完才一次替換，不會留下寫到一半的檔案
    return len(records)


def main():
    old = load_old()
    records_old = old.get("records", [])
    merged = {key_of(c): c for c in records_old}
    progress = old.get("progress")
    if not isinstance(progress, dict):
        progress = {"done": [], "cursor": None, "backfill_complete": False, "last_daily": None}
        # 一次性遷移：舊版（無 progress）若已經抓到大量資料，視為「菸」「菸害」已補完，避免重抓
        if len(records_old) > 15000:
            progress["done"] = ["菸", "煙", "菸害"]
            log("偵測到舊版資料，已將「菸」「煙」「菸害」視為補完。")
    done = set(progress.get("done", []))
    last_gen = old.get("generated_at")
    log(f"既有資料：{len(records_old)} 筆；已補完關鍵字 {len([k for k, _ in KEYWORDS if k in done])}/{len(KEYWORDS)}")

    budget = Budget(REQUEST_BUDGET)
    changed = False
    new_gen = last_gen

    def absorb(recs):
        nonlocal changed
        added = 0
        for r in recs:
            c = compact(r)
            if c["n"]:
                k = key_of(c)
                if k not in merged:
                    added += 1
                merged[k] = c
        if added:
            changed = True
        return added

    pending = [(k, m) for k, m in KEYWORDS if k not in done]
    stopped_reason = None
    try:
        if pending:
            log(f"補歷史資料模式：還有 {len(pending)} 個關鍵字，本次最多送 {REQUEST_BUDGET} 個請求。")
            for kw, max_pages in pending:
                cur = progress.get("cursor")
                page = cur["page"] if cur and cur.get("kw") == kw else 1
                log(f"搜尋「{kw}」從第 {page} 頁開始…")
                total_pages, total = None, 0   # 第一次請求之前不知道總頁數
                while page <= max_pages and (total_pages is None or page <= total_pages):
                    try:
                        data = fetch_page(kw, page, budget)
                    except (StopIteration, RateLimited):
                        progress["cursor"] = {"kw": kw, "page": page}
                        raise
                    total_pages = int(data.get("total_pages") or 1)
                    total = int(data.get("total_records") or 0)
                    if kw == MUST_HAVE_RESULTS and page == 1 and not data["records"]:
                        raise FetchError(f"關鍵字「{kw}」沒有任何結果，疑似上游異常，不更新資料。")
                    absorb(data["records"])
                    new_gen = now_iso()
                    page += 1
                    if page % 10 == 0:
                        progress["cursor"] = {"kw": kw, "page": page}
                        save(merged, progress, new_gen)  # 中途存檔
                log(f"  「{kw}」完成（API 回報共 {total} 筆，{min(total_pages or 1, max_pages)} 頁）")
                if total >= 10000:
                    log("  ⚠ 已達 API 單一搜尋上限（約 1 萬筆），較舊的公告可能沒抓到；較細的關鍵字會補足。")
                done.add(kw)
                progress["done"] = [k for k, _ in KEYWORDS if k in done]
                progress["cursor"] = None
                changed = True
                save(merged, progress, new_gen)  # 每個關鍵字做完就存檔
            progress["backfill_complete"] = True
            progress["last_daily"] = now_iso()
            changed = True
            log("✅ 歷史資料補齊完成，之後改為每日更新。")
        else:
            last = progress.get("last_daily")
            if last:
                age_h = (datetime.now(TZ) - datetime.fromisoformat(last)).total_seconds() / 3600
                if age_h < DAILY_INTERVAL_H:
                    log(f"歷史資料已補齊，距離上次每日更新僅 {age_h:.1f} 小時，本次不需更新。")
                    return 0
            log("每日更新模式：每個關鍵字抓第 1 頁。")
            for kw, _ in KEYWORDS:
                data = fetch_page(kw, 1, budget)
                if kw == MUST_HAVE_RESULTS and not data["records"]:
                    raise FetchError(f"關鍵字「{kw}」沒有任何結果，疑似上游異常，不更新資料。")
                n = absorb(data["records"])
                log(f"  「{kw}」新增 {n} 筆")
            progress["last_daily"] = now_iso()
            new_gen = now_iso()
            changed = True
    except StopIteration:
        stopped_reason = f"本次請求額度（{REQUEST_BUDGET}）用完，進度已保留，下次執行接著做。"
    except RateLimited as e:
        stopped_reason = str(e)

    if stopped_reason:
        log(f"⏸ {stopped_reason}")
        print(f"::warning::{stopped_reason}", flush=True)
        changed = True  # 進度（cursor）有變，要存

    if changed:
        n = save(merged, progress, new_gen)
        log(f"💾 已存檔：共 {n} 筆（本次新增 {n - len(records_old)} 筆）；"
            f"補完 {len(progress['done'])}/{len(KEYWORDS)} 個關鍵字")
    else:
        log("沒有變動，不寫檔。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FetchError as e:
        log(f"❌ 抓取失敗：{e}")
        log("已存的資料原封不動保留。")
        sys.exit(1)
    except Exception as e:  # 任何意外也不能破壞舊資料
        log(f"❌ 非預期錯誤：{e!r}")
        log("已存的資料原封不動保留。")
        sys.exit(1)
