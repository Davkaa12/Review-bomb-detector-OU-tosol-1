"""Steam IUserReviewsService/GetAppReviews API-ийн жижиг клиент.

Түлхүүр шаардахгүй. Түлхүүргүй хүсэлтэд rate limit бага тул 429 ирвэл
экспоненциал хүлээлттэйгээр дахин оролдоно.
Баримт: https://partner.steamgames.com/doc/webapi/IUserReviewsService
"""
from __future__ import annotations

import json
import time

import requests

URL = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"

# EUserReviewsAppReviewsFilter
FILTER_RECENT = 1
# EUserReviewsPurchaseType
PURCHASE_ALL = 1

_session = requests.Session()
_session.headers["User-Agent"] = "review-bomb-detector (student research project)"

MIN_INTERVAL = 1.0  # хүсэлт хоорондын хамгийн бага зай (сек)
_last_call = 0.0


def get_reviews(appid: int, *, include_offtopic: bool, start: int | None = None,
                end: int | None = None, cursor: str = "*", num_per_page: int = 100,
                max_retries: int = 8) -> dict:
    """Нэг хуудас үнэлгээ буцаана (response объект).

    include_offtopic=True  -> Valve-ийн «off-topic» (review bomb) үнэлгээг оруулна
    include_offtopic=False -> хасна (Steam-ийн өгөгдмөл)
    start/end -> Unix timestamp (хоёулаа өгөгдсөн үед л үйлчилнэ)
    """
    global _last_call
    params = {
        "appid": appid,
        "filter": FILTER_RECENT,
        "languages": ["all"],
        "purchase_type": PURCHASE_ALL,
        "num_per_page": num_per_page,
        "cursor": cursor,
        "filter_offtopic_activity": not include_offtopic,
    }
    if start is not None and end is not None:
        params["date_range_start"] = int(start)
        params["date_range_end"] = int(end)

    delay = 5.0
    for _ in range(max_retries):
        wait = MIN_INTERVAL - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()
        try:
            r = _session.get(URL, params={"input_json": json.dumps(params)}, timeout=30)
        except requests.RequestException as e:
            print(f"  сүлжээний алдаа: {e}; {delay:.0f}с хүлээнэ")
            time.sleep(delay)
            delay = min(delay * 2, 300)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            print(f"  HTTP {r.status_code}; {delay:.0f}с хүлээнэ")
            time.sleep(delay)
            delay = min(delay * 2, 300)
            continue
        r.raise_for_status()
        return r.json().get("response", {})
    raise RuntimeError(f"appid={appid}: {max_retries} удаа оролдоод амжилтгүй")


def count_reviews(appid: int, start: int, end: int, *, include_offtopic: bool) -> int:
    """[start, end] хугацааны үнэлгээний тоо (нэг хүсэлтээр)."""
    resp = get_reviews(appid, include_offtopic=include_offtopic,
                       start=start, end=end, num_per_page=1)
    return int(resp.get("total_matching", 0))
