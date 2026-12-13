# -*- coding: utf-8 -*-
"""先在目标目录完成合并，再以实际票数命名并安全发布。"""
from __future__ import annotations

import os
import tempfile

from pypdf import PdfWriter

from . import output_names


def _publish(temp: str, destination: str, protected: set[str]) -> str:
    """Windows 的 rename 在目标已存在时失败。遇到冲突则顺延序号。"""
    stem, ext = os.path.splitext(destination)
    index = 0
    while True:
        candidate = destination if not index else f"{stem}({index}){ext}"
        index += 1
        if os.path.normcase(os.path.abspath(candidate)) in protected or os.path.lexists(candidate):
            continue
        try:
            if os.name == "nt":
                os.rename(temp, candidate)
            else:
                os.link(temp, candidate)
            return candidate
        except FileExistsError:
            continue


def merge_into(file_paths, directory: str, progress_cb=None, *,
               label: str = "发票", protected: set[str] | None = None):
    """一份成功追加的 PDF 算一张发票，页数另计。"""
    if not file_paths:
        return None, "未选择文件"

    writer = PdfWriter()
    failed_files = []
    for i, fp in enumerate(file_paths):
        if progress_cb:
            progress_cb(i + 1, len(file_paths), f"合并: {os.path.basename(fp)[:30]}...")
        try:
            before = len(writer.pages)
            writer.append(fp)
            if len(writer.pages) == before:
                raise ValueError("PDF 没有页面")
        except Exception as e:                       # 单个坏文件不拖垮整批
            while len(writer.pages) > before:
                del writer.pages[-1]
            failed_files.append({"filename": os.path.basename(fp), "reason": str(e)})

    if len(writer.pages) == 0:
        return None, "无法读取任何发票文件"

    count = len(file_paths) - len(failed_files)
    os.makedirs(directory, exist_ok=True)
    dest = os.path.join(directory, output_names.merged(count, label))
    temp = tempfile.NamedTemporaryFile(dir=directory, suffix=".incomplete", delete=False)
    try:
        with temp:
            writer.write(temp)
        out_file = _publish(temp.name, dest, protected or set())
    finally:
        if os.path.exists(temp.name):
            os.unlink(temp.name)

    return {
        "merged_path": out_file,
        "page_count": len(writer.pages),
        "merged_files": count,
        "failed_files": failed_files,
    }, None
