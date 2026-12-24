"""v0.4.3 端到端回归。只处理自造 PDF，报告、库、输出、运行记录均隔离。"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen.canvas import Canvas

from _sandbox import ensure_server, stop_sandbox


def sample(path: Path, n: int, *, number=True, rail=False, pages=1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    pdf = Canvas(str(path))
    lines = ["电子发票（铁路电子客票）" if rail else "电子发票（普通发票）",
             f"发票号码:{90000000000000000000+n}" if number else "票号未显示",
             "开票日期:2026年08月02日"]
    if rail:
        lines += ["北京南站 G101 天津南站  ", "2026年07月03日 09:10开", "11车无座",
                  "¥123.50 票价", f"电子客票号:{9000000000000000+n}"]
    else:
        item = ["住宿服务", "餐饮服务", "办公用品"][n % 3]
        lines += ["购买方信息 名称：示例测试有限公司", "统一社会信用代码/纳税人识别号：913300000000000000",
                  f"销售方信息 名称：示例商户{n}有限公司", "统一社会信用代码/纳税人识别号：913300000000000001",
                  f"项目名称 *{item}*{item}", "价税合计（小写）￥66.00"]
    for _ in range(pages):
        pdf.setFont("STSong-Light", 14)
        for i, line in enumerate(lines):
            pdf.drawString(40, 770 - i * 24, line)
        pdf.setFont("Helvetica", 12)
        pdf.drawString(40, 80, f"SYNTHETIC-{n}")
        pdf.showPage()
    pdf.save()
    return path


def verify(root: Path) -> None:
    os.environ["APPDATA"] = str(root / "roaming")
    base, lib = ensure_server()
    out = root / "out"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(route, body=None, method=None, status=200):
        req = urllib.request.Request(base + "/api/" + route, method=method,
                                     headers={"Content-Type": "application/json"},
                                     data=json.dumps(body, default=str).encode() if body else None)
        try:
            response = opener.open(req, timeout=30)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            assert response.status == status, (route, response.status, response.read()[:300])
            return json.load(response)

    def scan(*paths):
        result = api("pool/scan", {"paths": paths})
        assert not result["errors"], result["errors"]
        return result

    def run(batch, selected=None, *, rename=False, folder=out, run_id=None, status=200):
        return api("pool/run", dict(scan_id=batch["scan_id"], out_dir=folder,
                   run_id=run_id or str(uuid.uuid4()), rename={"mode": "inplace"},
                   selected_ids=list(range(batch["count"])) if selected is None else selected,
                   actions=dict(merge=not rename, check=False, dedup=False, rename=rename)), status=status)

    def merged(result):
        assert result["ok"], result.get("error")
        return Path(result["stages"]["merge"]["merged_path"])

    a = sample(root / "first" / "a.pdf", 1)
    first = scan(a)["rows"][0]
    registered = api("vault/list")["rows"][0]
    stored = Path(registered["stored_path"])
    assert stored.is_relative_to(lib)
    protected = run(scan(stored), rename=True)
    assert not protected["ok"] and "库内副本" in protected["error"]
    assert api("rename/run", dict(items=[dict(path=stored, new_name="new.pdf")],
                                  mode="inplace"))["failed"] == 1
    assert stored.read_bytes() == a.read_bytes()
    stored.rename(stored.with_name("old.pdf"))  # 模拟旧版遗留的失配
    b = sample(root / "second" / "a.pdf", 2)
    scan(b)
    reserved = api("vault/list")["rows"]
    assert len({r["stored_path"] for r in reserved}) == 2 and not stored.exists()
    shutil.copyfile(b, stored)
    api(f"vault/file?id={first['vault_id']}", status=409)
    deletion = api("vault/items", {"ids": [first["vault_id"]]}, method="DELETE")
    assert deletion["deleted"] == 0 and deletion["failed"] == 1 and stored.read_bytes() == b.read_bytes()
    assert api("pool/scan", dict(paths=[stored]))["count"] == 0

    f = root / "merge"
    hidden = sample(f / "2张发票合并.pdf", 3)
    x = sample(f / "x.pdf", 3)
    y = sample(f / "y.pdf", 4, pages=2)
    before = hidden.read_bytes()
    batch = scan(x, hidden, y)
    assert batch["count"] == 2 and str(hidden) in batch["rows"][0]["dup_paths"]
    # 切换抬头时保留导入快照、行顺序与已归并的副本。
    def recheck(name):
        result = api("pool/recheck", dict(scan_id=batch["scan_id"], expected_name=name))
        return [item["status"] for item in result["checks"]]

    assert recheck("示例测试有限公司") == ["pass", "pass"]
    assert recheck("其他公司") == ["fail", "fail"]
    assert recheck("") == ["unknown", "unknown"]
    assert not api("pool/recheck", dict(scan_id="missing"), status=409)["ok"]
    result = run(batch, folder=f)
    dest = merged(result)
    report = api("preview/save", dict(name=result["report_url"].removeprefix("/preview/"), configured=True))
    assert Path(report["path"]).parent == f
    assert dest.name == "2张发票合并(1).pdf" and hidden.read_bytes() == before
    assert len(PdfReader(dest).pages) == 3
    outputs = []
    for index in [0, 1, 0]:
        destination = merged(run(batch, [index]))
        assert f"SYNTHETIC-{index+3}" in PdfReader(destination).pages[0].extract_text()
        outputs.append(destination)
    assert len(set(outputs)) == 3 and all(p.is_file() for p in outputs)
    uid = str(uuid.uuid4())
    r = run(batch, [1, 0], run_id=uid)
    assert "SYNTHETIC-4" in PdfReader(merged(r)).pages[0].extract_text()
    assert run(batch, [1, 0], run_id=uid)["idempotent"]
    merged(r).write_bytes(b"replaced")
    assert not run(batch, [1, 0], run_id=uid, status=409)["ok"]
    one = sample(root / "x" / "same.pdf", 6, number=False)
    two = sample(root / "y" / "same.pdf", 7, number=False)
    copy = root / "different.pdf"
    shutil.copyfile(one, copy)
    no_num = scan(one, two, copy)
    assert no_num["count"] == 2 and no_num["total_amount"] == 132
    assert len(PdfReader(merged(run(no_num))).pages) == 2
    time = x.stat().st_mtime_ns
    sample(x, 8)
    os.utime(x, ns=(time, time))
    assert "变化" in run(batch, [0])["error"]
    assert scan(x)["rows"][0]["invoice_no"].endswith("08")
    x.rename(f / "moved.pdf")
    assert "重新导入" in run(batch, [0])["error"]
    rail = sample(root / "rail.pdf", 9, rail=True)
    rail_batch = scan(rail)
    renamed = run(rail_batch, rename=True)
    assert renamed["ok"] and renamed["stages"]["rename"]["renamed"] == 1
    new = Path(renamed["rows"][0]["path"])
    assert new.exists() and not rail.exists()
    assert "SYNTHETIC-9" in PdfReader(merged(run(rail_batch))).pages[0].extract_text()
    trip = api("trip/run", dict(scan_id=rail_batch["scan_id"], paths=[new]))
    assert trip["filename"] == "2026年07月_火车票行程单_1张.html", trip
    for serial in ["", "(1)"]:
        saved = api("preview/save", dict(name=trip["preview_url"].removeprefix("/preview/"), out_dir=out))
        assert saved["filename"] == f"2026年07月_火车票行程单_1张{serial}.html"
    train = api("train/run", dict(paths=[new], merge=True, out_dir=out))
    assert train["filename"] == trip["filename"] and not train["merge_errors"]
    assert Path(train["merged_path"]).name == "1张火车票合并.pdf"
    sample(new, 10, rail=True)
    assert not api("trip/run", dict(scan_id=rail_batch["scan_id"], paths=[new]), status=409)["ok"]
    # 在行程预览中补日期后，导出的快照、文件名和输出目录都要同步。
    lodging = sample(root / "lodging.pdf", 66)
    hotels = scan(lodging)
    chosen = root / "报销材料"
    original = api("trip/run", dict(paths=[lodging], scan_id=hotels["scan_id"],
                                    out_dir=chosen, include_charts=False, include_map=False))
    assert not chosen.exists()
    item_id = hotels["rows"][0]["vault_id"]
    api("vault/journey", dict(id=item_id, updates={"checkin": "2026-07-31", "checkout": "2026-08-02"}))
    old = original["preview_url"].removeprefix("/preview/")
    current = api("trip/refresh", dict(name=old, id=item_id))
    assert current["preview_url"] != original["preview_url"]
    assert "07月" in current["filename"], current["filename"]
    assert original["review_count"] == 1 and current["review_count"] == 0
    saved = api("preview/save", dict(name=current["preview_url"].removeprefix("/preview/"), configured=True))
    report_path = Path(saved["path"])
    assert report_path.parent == chosen
    html = report_path.read_text(encoding="utf-8")
    assert 'data-stay-date="checkin" value="2026-07-31"' in html
    assert str(root) not in html and lodging.as_posix() not in html
    assert not api("trip/refresh", dict(name="missing"), status=410)["ok"]
    sample(lodging, 69)
    assert not api("trip/refresh", dict(name=old, id=item_id), status=409)["ok"]

    bad = root / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    partial = api("merge/run", dict(paths=[y, bad], out_dir=root / "partial"))
    assert partial["filename"] == "1张发票合并.pdf" and partial["page_count"] == 2
    assert not run(scan(bad))["ok"]
    many = [sample(root / "many" / f"{i}.pdf", 100 + i) for i in range(43)]
    combined = merged(run(scan(*many)))
    assert combined.name == "43张发票合并.pdf"
    pages = PdfReader(combined).pages
    assert len(pages) == 43
    assert all(f"SYNTHETIC-{100+i}" in page.extract_text() for i, page in enumerate(pages))
    assert not list(root.rglob("*.incomplete"))

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
    from core.output_names import itinerary
    assert itinerary([dict(kind="hotel", checkin="2026-12-31"),
                      dict(kind="air", train_date="2027/1/2")]) == "2026年12月至2027年01月_行程汇总单_2张"
    assert itinerary([dict(kind="train", date="2026-03-01")]) == "日期待补_火车票行程单_1张"
    assert "部分日期待补" in itinerary([dict(train_date="2026-07-01"), {}], "train")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="output_safety_") as temp:
        try:
            verify(Path(temp))
        finally:
            stop_sandbox()
    print("库内保护、同名保护、反复合并、缺号归并、内容变动、改名续跑和输出命名通过")
