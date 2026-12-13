"""行程月份只使用实际出行、入住日期。"""
from __future__ import annotations

import re
from datetime import date

_LABELS = {"train": "火车票", "air": "机票", "hotel": "住宿",
           "taxi": "打车", "bus": "客车", "road": "公路客运", "transit": "交通"}


def _month(value: str) -> str:
    match = re.match(r"(\d{4})\s*[年./-]\s*(\d{1,2})\s*[月./-]\s*(\d{1,2})(?!\d)",
                     str(value or "").strip())
    if match:
        try:
            day = date(*map(int, match.groups()))
            return f"{day.year:04d}年{day.month:02d}月"
        except ValueError:
            pass
    return ""


def itinerary(rows: list[dict], kind: str = "", *, light: bool = False) -> str:
    """返回不含扩展名的行程单名。跨月按首末月，不能确定的月份明确标出。"""
    kinds = set()
    months = set()
    for row in rows:
        category = kind or row.get("kind")
        if category != "hotel" and row.get("mode") in ("train", "air"):
            category = row["mode"]
        kinds.add(category)
        day = (row.get("checkin_date") or row.get("checkin")) if category == "hotel" else row.get("train_date")
        months.add(_month(day))
    label = _LABELS.get(next(iter(kinds))) if len(kinds) == 1 else None
    title = f"{label}行程单" if label else "行程汇总单"
    known = sorted(months - {""})
    period = known[0] if known else "日期待补"
    if len(known) > 1:
        period += "至" + known[-1]
    if known and "" in months:
        period += "_部分日期待补"
    return f"{period}_{title}_{len(rows)}张" + ("_轻量" if light else "")


def merged(count: int, label: str = "发票") -> str:
    return f"{count}张{label}合并.pdf"


def report(title: str, count: int) -> str:
    return f"{count}张发票_{title}"
