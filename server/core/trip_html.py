# -*- coding: utf-8 -*-
"""core/trip_html.py — 行程汇总页（交通 + 住宿合并）的 HTML 生成器。

分工
----
* `core/trip_summary.py` 负责**聚合**（四条并列数组 + 统计），
* 本模块负责**渲染**（8 个分区 + 地图 + 图表），
* `core/report_html.py` 提供共享骨架 `render_page` / `SHARED_CSS` / `base_app_js`。

为什么不直接套 `trainmap_html.render_html`
-----------------------------------------
行程统计使用两列卡片，交通和住宿明细各占整行，避免交通项目较多时留下空白侧栏。
`trainmap_html` 只有「图表面板 / 明细面板」两列，没有住宿内容，
且它的 `build_payload` 会把住宿票污染进 `unmatched`（见 6.1）。
因此复用**骨架与零件**（`R.render_page` / `R.money_strip` /
`TH.vehicle_icon_svg` / `TH._MODULE_CSS` / 地图与图表的既有做法），
这里自行拼装分区，并让 `include_map` 与 `include_charts` 真正互相独立。

地图使用两种行程单共用的离线组件，图表脚本按需独立嵌入。
"""
from __future__ import annotations

import json
import os

from . import report_html as R
from . import route_map
from . import trainmap_html as TH

__all__ = [
    "build_trip_payload_html", "render_trip_html", "build_trip_html",
    "TRIP_FILENAME",
]

#: 直接调用渲染器时的默认名称。工作台会传入含行程月份、票种和张数的名称。
TRIP_FILENAME = "行程汇总单.html"

_esc = R.esc
_DASH = R.DASH


# ─────────────────────────── 小工具 ───────────────────────────

def _fmt_money(v):
    try:
        return "￥{:,.2f}".format(float(v or 0.0))
    except (TypeError, ValueError):
        return "￥0.00"


def _fmt_km(v):
    if v is None:
        return _DASH                      # km None ≠ 0
    try:
        return f"{float(v):,.1f}"
    except (TypeError, ValueError):
        return _DASH


#: 打车 / 大巴在 `trainmap_html.MODE_W` 里**没有条目**（那边只有 train/air/mixed），
#: 直接用 `TH.w('taxi', ...)` 会退回火车措辞，明细里就会出现
#: 「车次 / 出发站 / 开车时间」这种和打车票对不上的字眼。
#: 所以本页自带一小张补充措辞表，键名与 `MODE_W` 保持同一套。
_MODE_W_EXTRA = {
    "taxi": {"vehicle": "出租车", "no": "订单号", "no_unknown": "订单号未知",
             "time": "用车时间", "depart": "用车", "from": "上车点", "to": "下车点",
             "seat": "座位", "cruise": "行程巡航", "title": "行程汇总单",
             "ticket": "行程单", "day": "用车日", "pax": "乘车人"},
    "bus": {"vehicle": "大巴", "no": "班次", "no_unknown": "班次未知",
            "time": "发车时间", "depart": "发车", "from": "始发站", "to": "到达站",
            "seat": "座位", "cruise": "行程巡航", "title": "行程汇总单",
            "ticket": "车票", "day": "乘车日", "pax": "乘车人"},
}


def _word(mode, key):
    """措辞：先查本页补充表（打车 / 大巴），再退回 `trainmap_html.w`。"""
    extra = _MODE_W_EXTRA.get(mode) or {}
    return extra.get(key) or TH.w(mode, key)


def _taxi_icon_svg(size=30, palette=None):
    """出租车（侧视，车头朝右）。与 `train_icon_svg` 同约定：128×64、平涂不用渐变。"""
    pal = TH._palette(palette)
    body, glass, wheel = "#F3F7FF", "#123A5E", "#1B2740"
    line = pal["accent"]
    inner = (
        '<path d="M6 40C6 35.6 9.6 32 14 32H30L44 20C47 17.6 50.6 16 54.4 16H84'
        'C88 16 91.4 17.6 94.4 20L108 32H114C118.4 32 122 35.6 122 40V42'
        'C122 44.2 120.2 46 118 46H10C7.8 46 6 44.2 6 42Z" '
        'fill="%s" stroke="%s" stroke-width="3.4"/>'
        '<path d="M48 30L58 21H80L92 30Z" fill="%s"/>'
        '<circle cx="34" cy="46" r="10" fill="%s" stroke="%s" stroke-width="3.4"/>'
        '<circle cx="92" cy="46" r="10" fill="%s" stroke="%s" stroke-width="3.4"/>'
        % (body, line, glass, wheel, line, wheel, line))
    return ('<svg class="train-ic" viewBox="0 0 128 64" width="%d" height="%d" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">%s</svg>'
            % (size * 2, size, inner))


def _bus_icon_svg(size=30, palette=None):
    """大巴 / 客运（侧视）。"""
    pal = TH._palette(palette)
    body, glass, wheel = "#F3F7FF", "#123A5E", "#1B2740"
    line = pal["accent"]
    win = '<rect x="%d" y="19" width="18" height="12" rx="2" fill="%s"/>'
    inner = (
        '<rect x="8" y="12" width="112" height="36" rx="6" '
        'fill="%s" stroke="%s" stroke-width="3.4"/>'
        % (body, line)
        + (win % (16, glass)) + (win % (40, glass))
        + (win % (64, glass)) + (win % (88, glass))
        + '<circle cx="34" cy="50" r="8" fill="%s" stroke="%s" stroke-width="3"/>' % (wheel, line)
        + '<circle cx="94" cy="50" r="8" fill="%s" stroke="%s" stroke-width="3"/>' % (wheel, line))
    return ('<svg class="train-ic" viewBox="0 0 128 64" width="%d" height="%d" '
            'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">%s</svg>'
            % (size * 2, size, inner))


def _icon(mode, size, pal):
    """逐条 mode 的图标：air→飞机，taxi→出租车，bus→大巴，其余→高铁车头。"""
    if mode == "taxi":
        return _taxi_icon_svg(size, pal)
    if mode == "bus":
        return _bus_icon_svg(size, pal)
    return TH.vehicle_icon_svg(mode, size, pal)


# ─────────────────────────── 分区 1：汇总条 ───────────────────────────

def _money_html(payload):
    t = payload["totals"]
    cells = [
        ("交通费合计", _fmt_money(t["transitAmount"]), "ok"),
        ("住宿费合计", _fmt_money(t["stayAmount"]), ""),
        ("交通票据", f'{t["linkedCount"] + t["unlinkedCount"]} 张', "dim"),
        ("住宿票据", f'{t["stayCount"]} 张', "dim"),
        ("住宿晚数", (f'{t["nights"]} 晚' if t["nights"] else _DASH), ""),
    ]
    if t["unlinkedCount"]:
        cells.append(("地点信息待补充", f'{t["unlinkedCount"]} 段', "warn"))
    if t["excludedCount"]:
        cells.append(("非发票（不计金额）", f'{t["excludedCount"]} 张', "dim"))
    return R.money_strip("行程报销汇总", "交通 + 住宿", cells,
                         "票面合计（大写）", t["upper"])


# ─────────────────────────── 分区 2：交通明细 ───────────────────────────

def _trip_day(value):
    """行程日期优先；无法解析的票集中放在时间轴末尾。"""
    parts = R.date_parts(value)
    return R.short_date(value) if parts[0] else "日期未知"


def _stay_day(stay):
    for value in (stay.get("checkin"), stay.get("checkout"), stay.get("invoiceDate")):
        if R.date_parts(value)[0]:
            return _trip_day(value)
    return "日期未知"


def _transit_card(leg, palette):
    mode = leg["mode"]
    tags = []
    if leg["kind"] == "改签":
        tags.append('<span class="tag tag-mod">改签</span>')
    if leg.get("abroad"):
        tags.append('<span class="tag tag-out">港澳台/国际</span>')
    if not leg["linkable"] and not leg.get("abroad"):
        tags.append('<span class="tag tag-warn">地点待补充</span>')
    if leg.get("review"):
        tags.append('<span class="tag tag-warn">待复核</span>')
    label = {"train": "火车", "air": "飞机", "taxi": "打车", "bus": "大巴"}.get(mode, "交通")
    detail = leg.get("unlinkedReason") or leg.get("item") or ""
    air_action = ("修改行程信息" if leg["from"]["raw"] and leg["to"]["raw"]
                  and leg["passenger"] and leg["date"] else "补充行程信息")
    edit_air = (f'<button class="trip-air-edit" type="button" data-air-edit '
                f'data-from="{_esc(leg["from"]["raw"])}" '
                f'data-to="{_esc(leg["to"]["raw"])}" '
                f'data-from-airport="{_esc(leg.get("fromAirport") or "")}" '
                f'data-to-airport="{_esc(leg.get("toAirport") or "")}" '
                f'data-passenger="{_esc(leg["passenger"])}" '
                f'data-travel-date="{_esc(leg["date"])}">{air_action}</button>'
                if mode == "air" and leg.get("vaultId") else "")
    meta_label = leg["passenger"] or detail or leg["fareLabel"] or ""
    return (
        '<div class="tl-item trip-transit-item">'
        '<span class="tl-node"></span><div class="tl-body">'
        '<div class="tl-head">'
        f'{_icon(mode, 22, palette)}<span class="tl-seq">{label}</span>'
        f'<span class="tl-train">{_esc(leg["train"] or _word(mode, "no_unknown"))}</span>'
        + (f'<span class="tl-seat">{_esc(leg["seat"])}</span>' if leg["seat"] else "")
        + "".join(tags)
        + f'<span class="tl-time">{_esc(leg["time"] or "时间未知")}</span></div>'
        '<div class="tl-route">'
        f'<span>{_esc(leg["from"]["raw"] or "未知")}</span>'
        '<span class="arw">→</span>'
        f'<span>{_esc(leg["to"]["raw"] or "未知")}</span>'
        f'<span class="tl-km">{_fmt_km(leg["km"])}{" km" if leg["km"] is not None else ""}</span>'
        '</div>'
        + f'<div class="tl-meta"><span class="tl-meta-label" title="{_esc(detail)}">{_esc(meta_label)}</span>'
        + edit_air
        + f'<span class="amt">{_fmt_money(leg["amount"])}</span>'
        '</div></div></div>'
    )


def _stay_card(stay):
    checkin = stay.get("checkin") if R.date_parts(stay.get("checkin"))[0] else ""
    checkout = stay.get("checkout") if R.date_parts(stay.get("checkout"))[0] else ""
    nights = f'<span class="stay-nights">{stay["nights"]} 晚</span>' if stay.get("nights") else ''
    disabled = '' if stay.get("vaultId") else ' disabled title="请先从工作台导入这张发票"'
    return (
        '<div class="tl-item trip-stay-item">'
        '<span class="tl-node"></span><div class="tl-body">'
        '<div class="tl-head">'
        '<svg class="stay-ic" viewBox="0 0 24 24" width="22" height="22" fill="none" '
        'stroke="currentColor" stroke-width="1.7" aria-hidden="true">'
        '<path d="M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16M2 21h20M9 7h2m2 0h2M9 11h2m2 0h2M9 15h2m2 0h2M10 21v-3h4v3"/></svg>'
        '<span class="tl-seq">住宿</span>'
        f'<span class="tl-train">{_esc(stay["hotelName"])}</span>'
        f'{nights}</div>'
        '<div class="stay-date-edit">'
        f'<label>入住 <input type="text" data-stay-display="checkin" value="{_esc(checkin)}" '
        f'placeholder="待补" readonly{disabled}>'
        f'<input class="stay-picker" type="date" data-stay-date="checkin" '
        f'value="{_esc(checkin)}" tabindex="-1" aria-hidden="true"{disabled}></label>'
        '<span class="arw">→</span>'
        f'<label>退房 <input type="text" data-stay-display="checkout" value="{_esc(checkout)}" '
        f'placeholder="待补" readonly{disabled}>'
        f'<input class="stay-picker" type="date" data-stay-date="checkout" '
        f'value="{_esc(checkout)}" tabindex="-1" aria-hidden="true"{disabled}></label>'
        '</div>'
        '<div class="tl-meta">'
        '<span class="stay-save-state" aria-live="polite"></span>'
        f'<span class="amt">{_fmt_money(stay["amount"])}</span>'
        '</div></div></div>'
    )


def _timeline_html(payload):
    """按日期逐行展示，单一类别占满一行；混合时交通靠左，住宿靠右。"""
    transit = payload.get("timeline") or []
    stays = payload.get("stay") or []
    if not transit and not stays:
        return '<div class="empty">本次没有可展示的行程</div>'
    events = []
    for index, leg in enumerate(transit):
        day = _trip_day(leg.get("date"))
        # 同日退房先于交通；有明确入住日的住宿排在同日交通之后。
        events.append((day, 1, leg.get("time") or "99:99", index, "move", leg))
    for index, stay in enumerate(stays):
        day = _stay_day(stay)
        phase = 2 if R.date_parts(stay.get("checkin"))[0] else 0
        events.append((day, phase, "", index, "stay", stay))
    events.sort(key=lambda event: (
        not R.date_parts(event[0])[0], R.date_parts(event[0]),
        event[1], event[2], event[3]))
    palette = payload["palette"]
    blocks = []
    for day, phase, _time, _index, lane, item in events:
        card = _transit_card(item, palette) if lane == "move" else _stay_card(item)
        blocks.append(
            f'<div class="trip-flow-row {lane}" data-date="{_esc(day)}" '
            f'data-phase="{phase}" data-vault-id="{_esc(item.get("vaultId") or "")}" '
            f'data-invoice-date="{_esc(_trip_day(item.get("invoiceDate")) if lane == "stay" else "")}">'
            f'<div class="trip-flow-slot {lane}">'
            f'<div class="trip-flow-date">{_esc(day)}</div>{card}'
            '</div></div>'
        )
    if payload.get("timelineTruncated"):
        blocks.append(f'<div class="det-note">交通行程仅显示前 {len(transit)} 段，'
                      f'共 {payload.get("timelineTotal", len(transit))} 段</div>')
    classes = 'trip-flow' + (' has-transit' if transit else '') + (' has-stay' if stays else '')
    return f'<div class="{classes}">' + "".join(blocks) + '</div>'

def _linked_table_html(payload):
    """连线交通明细表（火车 / 解析完整的机票）。"""
    rows = payload["transit"]["linked"]
    pal = payload["palette"]
    if not rows:
        return '<div class="empty">本次没有可在地图上展示的交通行程</div>'
    body = []
    for leg in rows:
        mode = leg["mode"]
        badge = ""
        if leg["kind"] == "退票":
            badge = '<span class="kbd k-refund">退票费</span>'
        elif leg["kind"] == "改签":
            badge = '<span class="kbd k-change">改签</span>'
        elif leg.get("review"):
            badge = '<span class="kbd k-warn">待复核</span>'
        body.append(
            f'<tr class="{"refund" if leg["kind"] == "退票" else ""}'
            f'{" change" if leg["kind"] == "改签" else ""}">'
            f'<td class="seq">{leg["seq"]}</td>'
            f'<td>{_esc(leg["date"] or "—")}</td>'
            f'<td>{_esc(leg["time"] or "—")}</td>'
            f'<td class="tr">{_icon(mode, 15, pal)}{_esc(leg["train"] or "—")}{badge}</td>'
            f'<td>{_esc(leg["from"]["raw"] or "未知")}</td>'
            f'<td>{_esc(leg["to"]["raw"] or "未知")}</td>'
            f'<td class="num">{_fmt_km(leg["km"])}</td>'
            f'<td class="num">{_fmt_money(leg["amount"])}</td>'
            '</tr>')
    total = sum(x["amount"] for x in rows)
    return (
        '<table class="dt"><thead><tr>'
        '<th>序号</th><th>出发日期</th><th>时间</th><th>车次 / 航班</th>'
        '<th>出发地</th><th>到达地</th><th class="num">里程(km)</th><th class="num">金额</th>'
        '</tr></thead><tbody>'
        + "".join(body)
        + f'</tbody><tfoot><tr><td colspan="7">交通行程合计 {len(rows)} 段</td>'
          f'<td class="num">{_fmt_money(total)}</td></tr></tfoot></table>')


def _unlinked_table_html(payload):
    """不连线交通明细表 —— **必须有「为什么不连线」列**（用户口径）。"""
    rows = payload["transit"]["unlinked"]
    pal = payload["palette"]
    if not rows:
        return ""
    body = []
    for leg in rows:
        when = _esc(leg["date"] or "—")
        if leg.get("time"):
            when += f' <span class="tl-km">{_esc(leg["time"])}</span>'
        body.append(
            '<tr>'
            f'<td class="seq">{leg["seq"]}</td>'
            f'<td>{when}</td>'
            f'<td class="tr">{_icon(leg["mode"], 15, pal)}{_esc(leg["train"] or "—")}</td>'
            f'<td>{_esc(leg["from"]["raw"] or "—")}</td>'
            f'<td>{_esc(leg["to"]["raw"] or "—")}</td>'
            f'<td class="num">{_fmt_money(leg["amount"])}</td>'
            f'<td class="why">{_esc(leg.get("unlinkedReason") or "行程信息不完整")}</td>'
            '</tr>')
    total = sum(x["amount"] for x in rows)
    return (
        '<table class="dt"><thead><tr>'
        '<th>序号</th><th>日期 / 时间</th><th>车次 / 航班 / 订单号</th>'
        '<th>出发地 / 上车点</th><th>到达地 / 下车点</th>'
        '<th class="num">金额</th><th>行程说明</th>'
        '</tr></thead><tbody>'
        + "".join(body)
        + f'</tbody><tfoot><tr><td colspan="5">其他交通合计 {len(rows)} 段</td>'
          f'<td class="num">{_fmt_money(total)}</td><td></td></tr></tfoot></table>')


def _detail_note(payload):
    t = payload["totals"]
    bits = []
    if t["excludedCount"]:
        bits.append(f'另有 <b>{t["excludedCount"]}</b> 张其他材料，未计入票面金额')
    if t["nightUnknown"]:
        bits.append(f'<b>{t["nightUnknown"]}</b> 张住宿票缺少入住或退房日期，晚数暂无法计算')
    if payload.get("reviewCount"):
        bits.append(f'<b>{payload["reviewCount"]}</b> 张票面信息待核实')
    if payload.get("detailsTruncated"):
        bits.append(f'明细超过 {len(payload["details"])} 条，已截断')
    return "；".join(bits) + "。" if bits else ""


# ─────────────────────────── 分区 3：住宿明细 ───────────────────────────

def _stay_table_html(payload):
    rows = payload["stay"]
    if not rows:
        return ""
    body = []
    for s in rows:
        nights = f'{s["nights"]} 晚' if s["nights"] else _DASH
        body.append(
            '<tr>'
            f'<td class="seq">{s["seq"]}</td>'
            f'<td>{_esc(s["checkin"])}</td>'
            f'<td>{_esc(s["checkout"])}</td>'
            f'<td class="num">{nights}</td>'
            f'<td>{_esc(s["hotelName"])}'
            + (f'<span class="city-tag">{_esc(s["city"])}</span>' if s["city"] else "")
            + '</td>'
            f'<td>{_esc(s["buyer"] or "—")}</td>'
            f'<td class="num">{_fmt_money(s["amount"])}</td>'
            '</tr>')
    total = sum(x["amount"] for x in rows)
    return (
        '<table class="dt"><thead><tr>'
        '<th>序号</th><th>入住日期</th><th>退房日期</th><th class="num">晚数</th>'
        '<th>酒店名称</th><th>购买方</th><th class="num">金额</th>'
        '</tr></thead><tbody>'
        + "".join(body)
        + f'</tbody><tfoot><tr><td colspan="6">住宿合计 {len(rows)} 张</td>'
          f'<td class="num">{_fmt_money(total)}</td></tr></tfoot></table>')


def _stay_vendor_html(payload):
    rows = payload.get("stayVendors") or []
    if not rows:
        return '<div class="empty">没有住宿开票单位</div>'
    top = max([r["amount"] for r in rows] or [1.0]) or 1.0
    out = []
    for i, r in enumerate(rows[:12], 1):
        pct = max(2.0, min(100.0, r["amount"] / top * 100.0))
        out.append(
            '<div class="rank-row">'
            f'<span class="rk">{i}</span>'
            f'<span class="nm">{_esc(r["name"])}</span>'
            f'<span class="bar"><span data-w="{pct:.1f}%"></span></span>'
            f'<span class="vl">{_fmt_money(r["amount"])}</span>'
            f'<span class="ct">{r["count"]} 张</span>'
            '</div>')
    return '<div class="rank">' + "".join(out) + '</div>'


# ─────────────────────────── 分区 4：未匹配 / 港澳台国际段 ───────────────────────────

def _unmatched_html(payload):
    unmatched = payload.get("unmatched") or []
    abroad = payload.get("abroad") or []
    excluded = payload.get("excluded") or []
    if not (unmatched or abroad or excluded):
        return ""
    parts = ['<section class="panel no-print" style="margin-top:18px">'
             '<div class="panel-head"><h2>需要留意的行程与票据</h2></div>']
    if unmatched:
        rows = []
        for x in unmatched:
            rows.append(
                '<div class="note warn"><b>'
                f'{_esc(x["from"])} → {_esc(x["to"])}</b>'
                f'（{_esc(TH.w(x["mode"], "vehicle"))}'
                + (f' · {_esc(x["train"])}' if x["train"] else "")
                + f' · {_esc(x["date"] or "日期未知")}'
                + f'）<br><span class="why">{_esc(x["reason"])}</span></div>')
        parts.append('<div class="notes">' + "".join(rows) + '</div>')
    if abroad:
        rows = []
        for x in abroad:
            rows.append(
                '<div class="note info"><b>'
                f'{_esc(x["from"]["raw"] or "未知")} → {_esc(x["to"]["raw"] or "未知")}</b>'
                f'（{_esc(TH.w(x["mode"], "vehicle"))}'
                + (f' · {_esc(x["date"])}' if x["date"] else "")
                + f' · {_fmt_money(x["amount"])}）'
                '<br><span class="why">当前地图未展示港澳台或境外行程</span></div>')
        parts.append('<div class="notes">' + "".join(rows) + '</div>')
    if excluded:
        rows = []
        for x in excluded:
            rows.append(
                '<div class="note"><b>'
                f'{_esc(x["filename"])}</b>（{_esc(x["type"] or "未知票种")} · 金额不计入合计）'
                f'<br><span class="why">{_esc(x["reason"])}</span></div>')
        parts.append('<div class="notes">' + "".join(rows) + '</div>')
    parts.append('</section>')
    return "".join(parts)


# ─────────────────────────── 页面主体 ───────────────────────────

_TRIP_CSS = r"""
/* ---------- 分区标题与自适应统计卡片 ---------- */
.trip-chart-grid{margin-top:18px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.trip-chart-grid > .panel{min-width:0}
.trip-chart-grid > .panel:last-child:nth-child(odd){grid-column:1/-1}
.trip-stay-card h2::before{background:var(--station)}
.trip-chart-grid .rank-row{grid-template-columns:20px minmax(80px,1.2fr) minmax(35px,1fr) auto auto;
  gap:8px;font-size:12px}
.trip-chart-grid .rank-row .rk{color:var(--text-faint)}
.trip-chart-grid .rank-row .bar{margin-top:0}
.trip-chart-grid .rank-row .vl,.trip-chart-grid .rank-row .ct{white-space:nowrap;
  font-variant-numeric:tabular-nums}
.trip-chart-grid .rank-row .ct{color:var(--text-dim)}
.trip-journey-panel{min-width:0}
.trip-journey-panel .panel-head{flex-wrap:wrap}
.trip-journey-panel .tl{max-height:none;overflow:visible;padding:0}
.trip-flow-row{display:grid;grid-template-columns:minmax(0,1fr);break-inside:avoid}
.trip-flow.has-transit.has-stay .trip-flow-row{grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.trip-flow.has-transit.has-stay .trip-flow-row.stay .trip-flow-slot{grid-column:2}
.trip-flow-row + .trip-flow-row{margin-top:10px}
.trip-flow.has-transit.has-stay .trip-flow-row.move + .trip-flow-row.stay,
.trip-flow.has-transit.has-stay .trip-flow-row.stay + .trip-flow-row.move{margin-top:-48px}
.trip-flow-slot{min-width:0}
.trip-flow-date{margin:0 0 6px 26px;color:var(--accent-soft);font-size:12px;font-weight:700;
  font-variant-numeric:tabular-nums}
.trip-flow-row.stay .trip-flow-date{color:var(--station)}
.trip-flow-slot .tl-item{padding-bottom:0}
.trip-flow-slot .tl-item::before{display:none}
.trip-flow-slot .tl-body{min-width:0}
.trip-flow-slot .tl-body{min-height:108px}
.trip-flow-slot .tl-route{flex-wrap:wrap;word-break:break-word}
.trip-flow-row.stay .tl-node{background:var(--station);box-shadow:0 0 0 3px rgba(255,194,77,.16)}
.trip-flow-row.stay .stay-ic{color:var(--station)}
.trip-flow-row.stay .tl-body{background:rgba(255,194,77,.035)}
.trip-flow-row.stay .tl-item:hover .tl-body{border-color:var(--station)}
.trip-stay-item .stay-nights{margin-left:auto;color:var(--text-dim);font-size:11px;white-space:nowrap}
.trip-stay-item .stay-date-edit{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin-top:9px}
.trip-stay-item .stay-date-edit label{display:flex;align-items:center;gap:5px;
  color:var(--text-dim);font-size:11px;white-space:nowrap;position:relative}
.trip-stay-item .stay-date-edit input[data-stay-display]{width:112px;min-width:0;padding:3px 5px;
  color:var(--text);background:var(--panel);border:1px solid var(--panel-border);
  border-radius:5px;font:inherit;font-variant-numeric:tabular-nums;cursor:pointer}
.trip-stay-item .stay-date-edit input[data-stay-display]:focus{outline:1px solid var(--accent-soft)}
.trip-stay-item .stay-date-edit input:disabled{opacity:.7;cursor:not-allowed}
.trip-stay-item .stay-date-edit input.stay-picker{position:absolute;right:0;bottom:0;
  width:1px;height:1px;opacity:0;pointer-events:none}
.trip-stay-item .tl-meta{margin-top:6px}
.stay-save-state{font-size:11px;color:var(--accent-soft)}
.stay-save-state.error{color:#ef6f6f}
.trip-flow-slot .tl-meta-label{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.trip-air-edit{flex:none;border:0;background:none;color:var(--accent-soft);font:inherit;font-size:11px;cursor:pointer;padding:0;text-decoration:underline}
.trip-air-modal{position:fixed;inset:0;z-index:2000;background:rgba(0,0,0,.72);display:grid;place-items:center;padding:16px}
.trip-air-panel{width:min(520px,100%);max-height:90vh;overflow:auto;padding:20px;border:1px solid var(--panel-border);border-radius:12px;background:var(--panel);color:var(--text)}
.trip-air-panel h3{margin:0 0 12px;font-size:16px}.trip-air-panel label{display:block;margin:10px 0 4px;color:var(--text-dim);font-size:12px}
.trip-air-panel select,.trip-air-panel input{width:100%;box-sizing:border-box;padding:8px;margin-top:4px;color:var(--text);background:var(--panel);border:1px solid var(--panel-border);border-radius:6px;font:inherit}
.trip-air-panel .airport-picks{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}.trip-air-panel .airport-picks select{min-width:0}
.trip-air-panel .trip-date-box{position:relative}.trip-air-panel .trip-date-box [type=date]{position:absolute;bottom:0;right:0;width:1px;height:1px;opacity:0;pointer-events:none}
.trip-air-panel .air-actions{display:flex;gap:8px;justify-content:flex-end;margin-top:16px}.trip-air-panel button{padding:7px 14px;border:1px solid var(--panel-border);border-radius:6px;color:var(--text);background:var(--panel);cursor:pointer}
.trip-air-panel button[data-air-save]{background:var(--accent);color:#06111c}.trip-air-panel .air-error{color:#ef6f6f;font-size:12px}
.trip-table-view .sub-h{margin:18px 0 10px}
.trip-table-view .sub-h:first-child{margin-top:0}
@media (max-width:760px){
  .trip-flow.has-transit.has-stay .trip-flow-row{grid-template-columns:minmax(0,1fr)}
  .trip-flow.has-transit.has-stay .trip-flow-row.stay .trip-flow-slot{grid-column:1}
  .trip-flow.has-transit.has-stay .trip-flow-row.move + .trip-flow-row.stay,
  .trip-flow.has-transit.has-stay .trip-flow-row.stay + .trip-flow-row.move{margin-top:10px}
  .trip-flow-slot .tl-route{font-size:13px}
}
.trip-busy :is(.stay-date-edit,[data-air-edit]){pointer-events:none}
body:has(.trip-air-modal) #__wb_bar{visibility:hidden}
@media print{
  #timeline{display:block!important}
  #detailTable{display:none!important}
  .trip-stay-item .stay-date-edit input{color-scheme:light;background:#fff}
  .stay-save-state{display:none}
}
@media (max-width:900px){
  .trip-chart-grid{grid-template-columns:minmax(0,1fr)}
  .trip-chart-grid > .panel:last-child:nth-child(odd){grid-column:auto}
}

/* 明细表里的「为什么不连线」列 */
.dt td.why{color:var(--text-faint);font-size:11.5px;max-width:280px;white-space:normal;line-height:1.5}
.city-tag{margin-left:7px;padding:1px 7px;border-radius:999px;font-size:11px;
  color:var(--text-dim);border:1px solid var(--panel-border)}

/* 住宿分区整体（只有住宿时铺满整行） */
.col > .panel + .panel{margin-top:18px}

.hero.title-only{justify-content:center;text-align:center}
.hero.title-only h1{letter-spacing:2px}
#kpis.kpis{
  grid-template-columns:minmax(100px,.88fr) minmax(170px,1.52fr) minmax(118px,1fr)
    minmax(94px,.85fr) minmax(82px,.72fr) repeat(2,minmax(170px,1.52fr));
  overflow-x:auto;scrollbar-width:thin;scrollbar-color:var(--panel-border) transparent
}
#kpis.kpis .kpi{padding:16px clamp(11px,1.1vw,18px)}
#kpis.kpis .val{font-size:clamp(19px,1.83vw,25px);line-height:1.18}
#kpis.kpis .sub{line-height:1.55;color:var(--text-dim);font-size:12px;text-wrap:balance}
#kpis.kpis .sub:empty{display:none}
#kpis.kpis .trip-money:last-child .val{color:var(--accent-soft)}
@media print{
  #kpis.kpis{grid-template-columns:1fr 1.6fr 1.2fr 1fr .8fr 1.6fr 1.6fr;overflow:visible;gap:2px}
  #kpis.kpis .kpi{padding:8px 4px;min-width:0;break-inside:avoid}
  #kpis.kpis .lab,#kpis.kpis .sub,#kpis.kpis .unit{font-size:9px;letter-spacing:0}
  #kpis.kpis .val{font-size:13px}
  .hero.title-only h1{font-size:23px;color:#111827;-webkit-text-fill-color:currentColor}
}

/* 共享骨架在 1280px 就把 .grid 塌成单列，而用户要求「≤1180px 才堆叠」。
   用同优先级 + 后置声明把 1181~1280px 这段顶回双列（.grid.solo 有两个类，
   特异性更高，仍保持单列不受影响）。列宽沿用骨架的 minmax()，不写死。 */
@media (min-width:1181px) and (max-width:1280px){
  .grid{grid-template-columns:minmax(0,1.62fr) minmax(0,1fr)}
}
"""


def _mix_html(payload):
    """「交通构成」条形（纯 CSS，不占 ECharts）。

    设计 6.7 把它列为新增图表 5。这里刻意用共享骨架的 `.rank` 条形而不是
    ECharts：它只有 3~4 个分类，用 ECharts 要多付一整块图表的初始化与
    1003KB 的内联运行库（见 `_body_charts` 的体积说明），而观感与既有
    「开单单位」条形完全一致。
    """
    all_legs = payload["transit"]["linked"] + payload["transit"]["unlinked"]
    # 一行的「段数」与「金额」必须用**同一个**分桶谓词。原先段数按
    # `mode not in ('taxi','bus')`、金额按 `_mode_bucket(x)==mode` 各算一遍，
    # 于是「其他不连线」会显示成「4 段 ￥0.00」——那 4 段其实是备注栏
    # 解析不全的机票，钱被算进了「飞机」行。统一走 `_mode_bucket`。
    mix = []
    for bucket, name in (("train", "火车 / 高铁"), ("air", "飞机"),
                         ("taxi", "打车 / 网约车"), ("bus", "大巴 / 客运"),
                         ("", "其他不可归类")):
        legs = [x for x in all_legs if _mode_bucket(x) == bucket]
        if legs:
            mix.append((name, len(legs), round(sum(x["amount"] for x in legs), 2)))
    if not mix:
        return '<div class="empty">本次没有交通票据</div>'
    top = max(m[1] for m in mix)
    out = []
    for i, (name, n, amt) in enumerate(mix, 1):
        pct = max(3.0, min(100.0, n / top * 100.0))
        out.append(
            '<div class="rank-row">'
            f'<span class="rk">{i}</span>'
            f'<span class="nm">{_esc(name)}</span>'
            f'<span class="bar"><span data-w="{pct:.1f}%"></span></span>'
            f'<span class="vl">{n} 段</span>'
            f'<span class="ct">{_fmt_money(amt)}</span>'
            '</div>')
    return '<div class="rank">' + "".join(out) + '</div>'


def _mode_bucket(leg):
    """构成图的分桶键（火车 / 飞机 / 打车 / 大巴 / 其他）。"""
    m = leg.get("mode") or ""
    return m if m in ("train", "air", "taxi", "bus") else ""


def _body_charts(payload, include_map, include_charts):
    """地图可独立显示；线路与城市排行使用可连线的交通记录。"""
    linked = payload["transit"]["linked"]
    has_move = bool(linked)
    has_stay = bool(payload.get("stay"))
    cards = []

    if include_charts and has_move:
        cards.extend([
            '<div class="panel no-print">'
              '<div class="panel-head"><h2>高频线路</h2></div>'
              '<div id="chartRoute" class="chart"></div></div>',
            '<div class="panel no-print">'
              '<div class="panel-head"><h2>城市到访</h2></div>'
              '<div id="chartCity" class="chart"></div></div>',
            '<div class="panel">'
              '<div class="panel-head"><h2>交通费构成</h2></div>'
            + _mix_html(payload) + '</div>',
        ])

    if has_stay:
        cards.append(
            '<div class="panel trip-stay-card">'
              '<div class="panel-head"><h2>住宿酒店金额</h2></div>'
              + _stay_vendor_html(payload) + '</div>')

    out = ""
    if include_map and payload.get("includeMap"):
        out += TH.map_panel(payload)
    if cards:
        out += '<section class="trip-chart-grid">' + "".join(cards) + '</section>'
    return out


def _body_detail(payload):
    """按日期排列交通与住宿，同时支持表格视图。"""
    linked = payload["transit"]["linked"]
    unlinked = payload["transit"]["unlinked"]
    stays = payload.get("stay") or []
    if not (linked or unlinked or stays):
        return ""
    move_n = len(linked) + len(unlinked)
    move_table = ""
    if move_n:
        move_table = ('<div class="sub-h">交通票据明细</div>'
                      + _linked_table_html(payload)
                      + ('<div class="sub-h">其他交通行程</div>' + _unlinked_table_html(payload)
                         if unlinked else ""))
    stay_table = ('<div class="sub-h">住宿票据明细</div>' + _stay_table_html(payload)
                  if stays else "")
    return (
        '<section class="trip-journeys" style="margin-top:24px">'
        + '<div class="panel trip-journey-panel">'
          '<div class="panel-head"><h2>交通与住宿行程</h2>'
          '<div class="tools">'
          '<button class="btn on" id="btn-view-tl">日期视图</button>'
          '<button class="btn" id="btn-view-tb">票据明细表</button>'
          '<button class="btn" id="btn-print">打印 / 存 PDF</button>'
          '</div></div>'
        + f'<div class="tl" id="timeline">{_timeline_html(payload)}</div>'
        + f'<div class="trip-table-view dt-wrap" id="detailTable" hidden>{move_table}{stay_table}</div>'
        + (f'<div class="det-note">{_detail_note(payload)}</div>'
           if _detail_note(payload) else "")
        + '</div></section>'
    )

def _upper_of(v):
    from . import parse as _parse
    return _parse.amount_upper(v)


# ─────────────────────────── 图表脚本 ───────────────────────────

_TOOLTIP = ("backgroundColor: 'rgba(10,16,30,.94)', borderColor: pal.panel_border, "
            "textStyle: {color: pal.text, fontSize: 12}")

_CHART_JS = r"""
function _hbar(id, items, color, unit){
  const el = $(id);
  if (!el) return;
  if (!items.length) { el.innerHTML = '<div class="empty">暂无数据</div>'; return; }
  const d = items.slice().reverse();
  echarts.init(el).setOption({
    backgroundColor: 'transparent',
    grid: {left: 6, right: 52, top: 8, bottom: 4, containLabel: true},
    animationDuration: 1000, animationDelay: i => i * 70,
    tooltip: {trigger: 'axis', axisPointer: {type: 'shadow'}, __TOOLTIP__,
      formatter: p => '<b>' + p[0].name + '</b><br>' + p[0].value + ' ' + unit},
    xAxis: {type: 'value', show: false, max: v => v.max * 1.18},
    yAxis: {type: 'category', data: d.map(x => x.name),
      axisLine: {show: false}, axisTick: {show: false},
      axisLabel: {color: pal.text_dim, fontSize: 12}},
    series: [{
      type: 'bar', data: d.map(x => x.value), barWidth: 13,
      itemStyle: {borderRadius: [0, 7, 7, 0],
        color: new echarts.graphic.LinearGradient(0, 0, 1, 0,
          [{offset: 0, color: 'rgba(56,189,248,.32)'}, {offset: 1, color: color}])},
      label: {show: true, position: 'right', color: pal.text_dim, fontSize: 11.5,
              formatter: p => fmt(p.value) + ' ' + unit},
      emphasis: {itemStyle: {color: pal.accent_soft}}
    }]
  });
}

_hbar('#chartRoute',
      P.topRoutes.map(x => ({name: x.a + ' → ' + x.b, value: x.count})),
      pal.accent, '次');
_hbar('#chartCity',
      P.cityRank.slice(0, 8).map(x => ({name: x.name, value: x.count})),
      pal.accent2, '次');

"""

_DATE_EDIT_JS = r"""
// 用新快照同步日期、地图、明细、统计和文件名，另存时始终取正在查看的版本。
const stayFlow = document.querySelector('#timeline .trip-flow');
const liveTrip = location.pathname.startsWith('/preview/') && /^https?:$/.test(location.protocol);
if (!liveTrip) {
  document.querySelectorAll('[data-air-edit]').forEach(button => button.remove());
  document.querySelectorAll('.stay-date-edit input').forEach(input => { input.disabled = true; });
}
const anchor = /^#trip-(\d+)$/.exec(location.hash);
if (anchor) {
  const target = document.querySelector('.trip-flow-row[data-vault-id="' + anchor[1] + '"]');
  if (target) requestAnimationFrame(() => target.scrollIntoView({block:'center'}));
}
function notifyJourney(message) {
  if (typeof BroadcastChannel !== 'function') return;
  const channel = new BroadcastChannel('fapiao-journey-updates');
  channel.postMessage(message);
  channel.close();
}
async function saveTripEdit(id, updates) {
  const bar = document.getElementById('__wb_bar');
  document.body.classList.add('trip-busy');
  if (bar) bar.inert = true;
  let row;
  try {
    const response = await fetch('/api/vault/journey', {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify({id, updates})});
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || '保存失败');
    row = data.row;
  } catch (error) {
    document.body.classList.remove('trip-busy');
    if (bar) bar.inert = false;
    throw error;
  }
  try {
    notifyJourney({row});
    const previous = decodeURIComponent(location.pathname);
    const response = await fetch('/api/trip/refresh', {method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({name:previous.slice('/preview/'.length), id})});
    const data = await response.json();
    if (!response.ok || !data.ok || data.kind !== 'html') throw new Error(data.error || '更新预览失败');
    notifyJourney({report:{previous, url:data.preview_url, title:data.filename}});
    location.replace(data.preview_url + '#trip-' + id);
  } catch (error) {
    // 库已更新，禁止继续导出旧快照。
    const msg = '已同步发票库，预览未更新。请返回工作台重新生成行程单。';
    if (bar) {
      bar.inert = false;
      bar.textContent = msg;
      bar.setAttribute('role', 'alert');
      bar.title = error.message;
    } else alert(msg);
  }
}
if (liveTrip && stayFlow) {
  stayFlow.addEventListener('click', (event) => {
    const display = event.target.closest('input[data-stay-display]');
    if (!display || display.disabled || document.body.classList.contains('trip-busy')) return;
    const picker = display.parentElement.querySelector('input[data-stay-date]');
    if (picker && picker.showPicker) picker.showPicker();
    else if (picker) picker.click();
  });
  stayFlow.addEventListener('change', async (event) => {
    const field = event.target.closest('input[data-stay-date]');
    if (!field || document.body.classList.contains('trip-busy')) return;
    const row = field.closest('.trip-flow-row.stay');
    const id = Number(row && row.dataset.vaultId);
    if (!row || !Number.isInteger(id) || id <= 0) return;
    const checkin = row.querySelector('input[data-stay-date="checkin"]');
    const checkout = row.querySelector('input[data-stay-date="checkout"]');
    const checkinDisplay = row.querySelector('input[data-stay-display="checkin"]');
    const checkoutDisplay = row.querySelector('input[data-stay-display="checkout"]');
    const state = row.querySelector('.stay-save-state');
    const before = [checkin.defaultValue, checkout.defaultValue];
    checkin.disabled = checkout.disabled = true;
    checkinDisplay.disabled = checkoutDisplay.disabled = true;
    state.classList.remove('error');
    state.textContent = '正在同步…';
    try {
      await saveTripEdit(id, {checkin:checkin.value, checkout:checkout.value});
    } catch (error) {
      checkin.value = before[0];
      checkout.value = before[1];
      checkinDisplay.value = before[0];
      checkoutDisplay.value = before[1];
      state.classList.add('error');
      state.textContent = '保存失败：' + error.message;
      checkin.disabled = checkout.disabled = false;
      checkinDisplay.disabled = checkoutDisplay.disabled = false;
    }
  });
}
"""

_AIR_EDIT_JS = r"""
/* 机票地点采用省份→城市→机场；机场可留空，地图按城市定位。 */
const airEsc = (value) => String(value ?? '').replace(/[&<>"']/g, (char) =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
document.addEventListener('click', async (event) => {
  const edit = event.target.closest('[data-air-edit]');
  if (!liveTrip || !edit || document.body.classList.contains('trip-busy')) return;
  const row = edit.closest('.trip-flow-row');
  const id = Number(row?.dataset.vaultId);
  if (!id) return;
  const modal = document.createElement('div');
  modal.className = 'trip-air-modal';
  modal.innerHTML = `<div class="trip-air-panel" role="dialog" aria-modal="true" aria-label="补充机票行程信息">
    <h3>补充机票行程信息</h3>
    <label>出发地</label><div class="airport-picks" data-endpoint="from_"><select data-province></select><select data-city></select><select data-airport></select></div>
    <label>目的地</label><div class="airport-picks" data-endpoint="to_"><select data-province></select><select data-city></select><select data-airport></select></div>
    <label>行程日期</label><div class="trip-date-box"><input data-date-display type="text" readonly placeholder="YYYY-MM-DD"><input data-date-picker type="date" tabindex="-1" aria-hidden="true"></div>
    <label>乘客姓名<input data-passenger type="text" autocomplete="off"></label>
    <p class="air-error" aria-live="polite"></p><div class="air-actions"><button type="button" data-air-cancel>取消</button><button type="button" data-air-save>保存</button></div>
  </div>`;
  document.body.appendChild(modal);
  modal.addEventListener('click', (click) => {
    if (!document.body.classList.contains('trip-busy') &&
        (click.target === modal || click.target.closest('[data-air-cancel]'))) modal.remove();
  });
  const picker = modal.querySelector('[data-date-picker]');
  const display = modal.querySelector('[data-date-display]');
  picker.value = /^\d{4}-\d{2}-\d{2}$/.test(edit.dataset.travelDate || '') ? edit.dataset.travelDate : '';
  display.value = picker.value;
  display.addEventListener('click', () => picker.showPicker ? picker.showPicker() : picker.click());
  picker.addEventListener('change', () => { display.value = picker.value; });
  modal.querySelector('[data-passenger]').value = edit.dataset.passenger || '';
  let catalog;
  try {
    const response = await fetch('/api/pool/airports');
    if (!response.ok) throw new Error('机场目录读取失败');
    catalog = (await response.json()).provinces;
  } catch (error) {
    modal.querySelector('.air-error').textContent = error.message;
    modal.querySelector('[data-air-save]').disabled = true;
    return;
  }
  const optionHtml = (values, label) => `<option value="">${label}</option>`
    + values.map((value) => `<option value="${airEsc(value)}">${airEsc(value)}</option>`).join('');
  for (const box of modal.querySelectorAll('.airport-picks')) {
    const province = box.querySelector('[data-province]');
    const city = box.querySelector('[data-city]');
    const airport = box.querySelector('[data-airport]');
    const key = box.dataset.endpoint === 'from_' ? 'from' : 'to';
    const old = edit.dataset[key];
    const oldAirport = edit.dataset[key + 'Airport'];
    province.innerHTML = optionHtml(Object.keys(catalog), '选择省份');
    province.addEventListener('change', () => {
      city.innerHTML = optionHtml(Object.keys(catalog[province.value] || {}), '选择城市');
      airport.innerHTML = optionHtml([], '机场可选');
    });
    city.addEventListener('change', () => {
      airport.innerHTML = optionHtml(catalog[province.value]?.[city.value] || [], '机场可选');
    });
    const match = Object.entries(catalog).find(([, cities]) => Object.hasOwn(cities, old));
    if (match) { province.value = match[0]; province.dispatchEvent(new Event('change'));
      city.value = old; city.dispatchEvent(new Event('change')); }
    else {
      province.dispatchEvent(new Event('change'));
      if (old) city.add(new Option(old, old, true, true));
    }
    if (oldAirport) {
      if (![...airport.options].some(item => item.value === oldAirport)) {
        airport.add(new Option(oldAirport, oldAirport));
      }
      airport.value = oldAirport;
    }
  }
  modal.querySelector('[data-air-save]').addEventListener('click', async (click) => {
    const button = click.currentTarget;
    const from = modal.querySelector('[data-endpoint="from_"]');
    const to = modal.querySelector('[data-endpoint="to_"]');
    const city = (box) => box.querySelector('[data-city]').value;
    const airport = (box) => box.querySelector('[data-airport]').value;
    const updates = {from_:city(from), to_:city(to), from_airport:airport(from),
      to_airport:airport(to), travel_date:picker.value,
      passenger:modal.querySelector('[data-passenger]').value.trim()};
    if (!updates.from_ || !updates.to_) {
      modal.querySelector('.air-error').textContent = '请选择出发城市和目的城市'; return;
    }
    button.disabled = true;
    try {
      await saveTripEdit(id, updates);
      modal.remove();
    } catch (error) {
      modal.querySelector('.air-error').textContent = '保存失败：' + error.message;
    } finally { button.disabled = false; }
  });
});
"""

_STAY_JS = r"""
/* 已停用：住宿侧「酒店金额 Top」改成共享 CSS 的 `.rank` 条形（`_stay_vendor_html`），
   不再载入 ECharts —— 只有住宿输入时整页必须退化成 `hotel_html` 那种
   零 ECharts 的轻量静态页，不能再为此内联 1003KB 运行库。
   这段保留在此仅作对照，**没有任何代码路径引用它**。 */
"""


# ─────────────────────────── 渲染入口 ───────────────────────────

def _js_json(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

#: 内联进页面的 `P` **只保留 JS 真正读到的键**（`route_map.JS` / `_CHART_JS` /
#: `report_html.BASE_APP_JS`）。明细表与时间轴都是 Python 侧渲染好的静态 HTML，
#: `bindDetailView()` 只切 `hidden`，**不会**重新渲染；`transit.linked` 之类的
#: 判定也全在服务端做完。全量 payload 有 180 条腿的原始数据，实测多出约 500KB
#: 纯为死重（`include_map=False` 的轻量版也只有它撑着，630KB → 100KB 出头）。
_P_KEYS = ("palette", "mode", "markers", "trainMarker", "kpiCards", "kpi",
           "stations", "routes", "journey", "topRoutes", "cityRank",
           )


def _slim_payload(payload):
    """payload → 仅含前端所需键的浅拷贝（用于 `__PAYLOAD__` 内联）。"""
    return {k: payload[k] for k in _P_KEYS if k in payload}


def render_trip_html(payload, geojson, echarts_js, *,
                     include_map=True, include_charts=True,
                     footer_left="", footer_right=""):
    """把 payload 拼成完整单文件 HTML 文档（返回字符串）。"""
    pal = payload["palette"]
    mode = payload.get("mode") or "train"
    draw_map = bool(include_map and payload.get("includeMap"))
    # 没有可连线段时，线路与城市排行的容器
    # 不存在（见 `_body_charts`），住宿侧图表全是 CSS 条形 ⇒ 不必载入运行库。
    draw_charts = bool(include_charts and payload["transit"]["linked"])

    body = _body_charts(payload, draw_map, draw_charts)
    body += _body_detail(payload)
    body += _unmatched_html(payload)

    base_js = ("renderKpis(P.kpiCards);\n"
               "initReveal();\n"
               "bindDetailView();\n")
    app_js = base_js + _DATE_EDIT_JS + _AIR_EDIT_JS
    if draw_map:
        app_js += TH.map_script(geojson, mode)
    if draw_charts:
        app_js += _CHART_JS.replace("__TOOLTIP__", _TOOLTIP)

    doc = R.render_page(
        head_title=payload.get("title") or "行程汇总单",
        palette=pal,
        module_css=TH._MODULE_CSS + _TRIP_CSS + (route_map.CSS if draw_map else ""),
        hero_icon=None,
        title=payload.get("title") or "行程汇总单",
        subtitle="",
        map_credit=TH._COMPLIANCE if draw_map else "",
        body=body,
        footer_left=footer_left,
        footer_right=footer_right,
        app_js=app_js,
        echarts_js=(echarts_js if (draw_map or draw_charts) else None),
        payload_json=_js_json(_slim_payload(payload)),
    )
    return doc


def build_trip_payload_html(payload, output_folder, *,
                            include_map=True, include_charts=True,
                            filename=None, footer_left="", footer_right=""):
    """生成单文件 HTML。调用方为每次生成分配独立预览目录，另存时处理重名。"""
    draw_map = bool(include_map and payload.get("includeMap"))
    draw_charts = bool(include_charts and payload["transit"]["linked"])
    geojson = TH.build_geojson() if draw_map else None
    echarts_js = TH._read_vendor() if (draw_map or draw_charts) else None

    doc = render_trip_html(        payload, geojson, echarts_js,
        include_map=draw_map, include_charts=draw_charts,
        footer_left=footer_left,
        footer_right=footer_right,
    )
    os.makedirs(output_folder, exist_ok=True)
    path = os.path.join(output_folder, filename or TRIP_FILENAME)
    with open(path, "w", encoding="utf-8") as f:
        f.write(doc)
    return path


def build_trip_html(invoices, output_folder, *, include_map=True, include_charts=True,
                    mode_default="train", title="行程汇总单", subtitle=None,
                    palette=None, filename=None, footer_left="", footer_right=""):
    """一步到位：发票记录列表 → 落盘的 HTML 路径。"""
    from . import trip_summary as TS
    payload = TS.build_trip_payload(
        invoices, include_map=include_map, include_charts=include_charts,
        mode_default=mode_default, title=title, subtitle=subtitle, palette=palette)
    return build_trip_payload_html(payload, output_folder,
                                   include_map=include_map,
                                   include_charts=include_charts,
                                   filename=filename,
                                   footer_left=footer_left,
                                   footer_right=footer_right)
