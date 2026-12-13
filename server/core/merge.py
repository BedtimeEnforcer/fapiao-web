# -*- coding: utf-8 -*-
"""core/merge.py — 发票 PDF 合并模块。依赖 pypdf。"""
import os

from .pdf_merge import merge_into
from .parse import extract_pdf_texts, invoice_exclusion, validate_output_folder


def merge_invoices(file_paths, output_folder, progress_cb=None):
    if not file_paths:
        return None, "未选择文件"
    output_folder, output_error = validate_output_folder(output_folder)
    if output_error:
        return None, output_error
    accepted, skipped = [], []
    for fp in file_paths:
        text, error = extract_pdf_texts(fp)
        reason = error or invoice_exclusion(text, fp)
        if reason:
            skipped.append({"filename": os.path.basename(fp), "reason": reason})
        else:
            accepted.append(fp)
    if not accepted:
        return None, "没有可合并的发票，请检查文件类型和票面文字"
    result, error = merge_into(accepted, output_folder, progress_cb)
    if result:
        result["failed_files"].extend(skipped)
    return result, error


def detect_special(text):
    if '退票' in text: return '退票'
    if '改签' in text or '始发改签' in text: return '改签'
    return None
