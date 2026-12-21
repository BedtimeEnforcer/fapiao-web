# -*- coding: utf-8 -*-
r"""routes/trip.py — POST /api/trip/run：「行程汇总单」预览生成入口。

职责边界：本层**只做 HTTP ⇄ core 的翻译**（与 `train.py` / `hotel.py` 同一套规矩）：
  * 路径规整 / 目录展开 / 默认输出目录 → 交给 `_shared`；
  * 行程判定、聚合、HTML 渲染 → 一律调 `core.trip*`，此处不复现任何算法。

名称按实际行程日期与票种生成，输出目录只在保存时创建。
"""
from __future__ import annotations

import os
import sys

# ── 让 `core` 可被导入（与 train.py 同一套规则，兼容 PyInstaller 解包目录）──
if getattr(sys, "frozen", False):
    _SERVER = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
else:
    _SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _SERVER not in sys.path:
    sys.path.insert(0, _SERVER)

from fastapi import APIRouter  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402

from core import hotel as core_hotel      # noqa: E402
from core import train as core_train      # noqa: E402
from core import trip as core_trip        # noqa: E402
from core import trip_html as core_trip_html    # noqa: E402
from core import trip_summary as core_trip_summary  # noqa: E402
from core import vault as core_vault  # noqa: E402

from . import _shared                     # noqa: E402
from . import preview                     # noqa: E402
from .pool import _scan_cache_get, changed_input
from core import output_names         # noqa: E402

router = APIRouter()

#: 预览工具条上显示的名字，同时也是 `preview.decorate(out_sub=...)` 的默认落盘子目录。
OUT_NAME = "行程单"


@router.post("/run")
async def run(payload: dict):
    """生成《行程汇总单》HTML（交通 + 住宿一张页面）。"""
    p = payload or {}
    paths = _shared.resolve_inputs(p.get("paths") or [])
    if not paths:
        return JSONResponse({"ok": False, "error": "未选择有效发票文件"}, status_code=400)

    out_dir = (p.get("out_dir") or "").strip() or _shared.default_out_dir(OUT_NAME)
    # 注意：此处**不**预先创建 out_dir —— 行程单走浏览器预览，
    # 目录只在用户真的点「保存到本地」时才落盘。

    dedup = bool(p.get("dedup", True))
    include_map = bool(p.get("include_map", True))
    include_charts = bool(p.get("include_charts", True))

    scan_id = str(p.get("scan_id") or "")
    scan, error = _scan_cache_get(scan_id)
    if scan_id and not scan:
        return JSONResponse({"ok": False, "error": error}, status_code=410)
    if scan:
        wanted = set(p.get("paths") or [])
        if wanted != set(paths) or not wanted.issubset(scan["paths_set"]):
            return JSONResponse({"ok": False, "error": "所选文件已变动，请重新导入"}, status_code=409)
        for row in scan["rows"]:
            if row["path"] in wanted:
                reason = changed_input(row)
                if reason:
                    return JSONResponse({"ok": False, "error": reason}, status_code=409)
    parsed = {row["path"]: row["_meta"] for row in (scan or {}).get("rows", [])
              if row.get("_meta") and not row.get("discarded")}
    invoices, skipped = core_trip_summary.collect_invoices(
        paths, dedup=dedup, trip_only=True, parsed=parsed)
    if not invoices:
        return JSONResponse({"ok": False, "error": "没有可用于行程单的交通或住宿票"}, status_code=400)

    # 前端手动补全的行程（按 filepath 逐条套用；缺项静默跳过）
    trip_applied = core_trip.apply_trip_overrides(invoices, p.get("trip_overrides") or {})

    payload_data = core_trip_summary.build_trip_payload(
        invoices, include_map=include_map, include_charts=include_charts,
        skipped=skipped)

    # 编辑入口只带发票库编号进生成页；本机绝对路径不写进可保存的 HTML。
    for item in [*(payload_data.get("timeline") or []), *(payload_data.get("stay") or [])]:
        source = item.pop("sourcePath", "")
        item["vaultId"] = core_vault.item_id_for_path(source) if source else None

    totals = payload_data["totals"]
    link_n = len(payload_data["transit"]["linked"])
    if not (link_n or payload_data["transit"]["unlinked"] or payload_data["stay"]
            or payload_data["excluded"]):
        return JSONResponse({"ok": False, "error": "未选择有效发票文件"}, status_code=400)

    # 产物写进「预览目录」：浏览器新标签页直接看，点「保存到本地」才落到桌面。
    preview_dir = preview.new_run_dir("trip")
    name = output_names.itinerary(invoices)
    try:
        artifact = core_trip_html.build_trip_payload_html(
            payload_data, preview_dir,
            include_map=include_map, include_charts=include_charts,
            filename=name + ".html")
        kind = "html"
    except Exception as e:
        # 降级：单类输入退到既有 PDF 生成器（浏览器同样能直接打开）。
        # 交通 + 住宿混合输入没有现成的 PDF 版式，直接报错说明，不硬造。
        try:
            if payload_data["stay"] and not (link_n or payload_data["transit"]["unlinked"]):
                artifact = core_hotel.build_hotel_itinerary_pdf(
                    _hotel_records(payload_data["stay"]),
                    round(totals["stayAmount"], 2), preview_dir)
            elif (link_n or payload_data["transit"]["unlinked"]) and not payload_data["stay"]:
                artifact = core_train.build_train_itinerary_pdf(
                    invoices, round(totals["transitAmount"], 2), 0.0, 0.0,
                    round(totals["transitAmount"], 2), preview_dir, include_map=False,
                    output_name=name)
            else:
                raise RuntimeError("交通与住宿混合输入暂无 PDF 降级版式")
        except Exception as e2:
            return JSONResponse(
                {"ok": False, "error": f"行程汇总单生成失败：{e} / 降级 PDF 也失败：{e2}"},
                status_code=500)
        if not artifact:
            return JSONResponse({"ok": False, "error": f"行程汇总单生成失败：{e}"}, status_code=500)
        kind = "pdf"

    if kind == "html":
        # 刷新沿用同一批票和显示选项。只在服务端暂存请求，不让网页回传整份 HTML。
        request = dict(scan_id=scan_id, paths=paths, out_dir=out_dir, dedup=dedup,
                       include_map=include_map, include_charts=include_charts,
                       trip_overrides=p.get("trip_overrides") or {})
        preview.decorate(artifact, label="行程汇总单", out_sub=OUT_NAME, out_dir=out_dir,
                         trip_request=request)

    return {
        "ok": True,
        "preview_url": preview.preview_url(artifact),
        "filename": os.path.basename(artifact),
        "kind": kind,
        "count": len(invoices),
        "transit_count": link_n + len(payload_data["transit"]["unlinked"]),
        "stay_count": len(payload_data["stay"]),
        "total_amount": round(totals["grandAmount"], 2),
        "skipped": skipped,
        "review_count": payload_data.get("reviewCount", 0),
        "out_dir": out_dir,
        "trip_applied": trip_applied,
    }


@router.post("/refresh")
async def refresh(payload: dict):
    """编辑行程后重新生成完整快照，保留原预览，不覆盖已另存的报告。"""
    request = preview.report_context(str(payload.get("name") or "")).get("trip")
    if not request:
        return JSONResponse({"ok": False, "error": "行程预览已过期，请返回工作台重新生成"},
                            status_code=410)
    # 被本次编辑的票使用库中最新值，其他票保留生成时的手工补全。
    edited = str(payload.get("id") or "")
    overrides = {path: values for path, values in request["trip_overrides"].items()
                 if path in request["paths"] and str(core_vault.item_id_for_path(path)) != edited}
    return await run(dict(request, trip_overrides=overrides))


def _hotel_records(stays):
    """住宿腿 → `core.hotel.build_hotel_itinerary_pdf` 认的记录键名（仅降级路径用）。"""
    return [{
        "seq": s.get("seq"),
        "hotel_name": s.get("hotelName") or "",
        "guest_name": "",
        "checkin_date": "" if s.get("checkin") == "—" else (s.get("checkin") or ""),
        "checkout_date": "" if s.get("checkout") == "—" else (s.get("checkout") or ""),
        "amount": s.get("amount") or 0.0,
        "invoice_no": s.get("invoiceNo") or "",
        "invoice_date": s.get("invoiceDate") or "",
        "item_name": s.get("item") or "",
        "filename": s.get("filename") or "",
        "needs_review": bool(s.get("review")),
        "review_reason": "",
    } for s in (stays or [])]
