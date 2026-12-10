#!/usr/bin/env python3
"""对账小工具：比对两份 CSV 导出表的重复单号与金额差异。

零依赖，只用 Python 标准库。用法：
    python diff_check.py left.csv right.csv
    python diff_check.py left.csv right.csv --id-col 订单号 --amount-col 金额 --tolerance 0.01

退出码：0 无差异；1 有差异；2 输入有误（列数不符、缺列、必需列重复、空单号、空金额、非法金额、NaN/Infinity）。
只有真正空白的行会被忽略；由逗号组成的空记录仍照常校验列数和必填项。
"""

import argparse
import csv
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation

# Windows 控制台默认不是 UTF-8，先统一输出编码，避免中文报错。
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

AMOUNT_RE = re.compile(r"^-?\d+(\.\d+)?$")
THOUSANDS_RE = re.compile(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$")
TOLERANCE_RE = re.compile(r"^\d+(\.\d+)?$")
NONFINITE = {
    "nan", "+nan", "-nan",
    "inf", "+inf", "-inf",
    "infinity", "+infinity", "-infinity",
}


def parse_amount(text):
    """返回 (Decimal, None) 或 (None, 原因)。不把坏值原样回显。"""
    raw = (text or "").strip()
    if not raw:
        return None, "金额为空"
    body = raw
    if body[:1] in ("¥", "￥"):
        body = body[1:].strip()
    if not body:
        return None, "金额为空"
    if body.lower() in NONFINITE:
        return None, "金额不是有限数（NaN/Infinity）"
    if THOUSANDS_RE.match(body):
        cleaned = body.replace(",", "")
    elif AMOUNT_RE.match(body):
        cleaned = body
    else:
        return None, "金额格式不合法（只支持普通数字或正确的千分位）"
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        return None, "金额不是数字"
    if not value.is_finite():
        return None, "金额不是有限数（NaN/Infinity）"
    return value, None


def load(path, id_col, amount_col):
    """返回 (rows, errors, header_errors)。逐行校验列数，列数不符即报错。"""
    rows = defaultdict(list)
    errors = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        try:
            header = next(reader)
        except StopIteration:
            return rows, errors, ["文件为空"]
        header = [h.strip() for h in header]
        if id_col == amount_col:
            return rows, errors, ["单号列与金额列不能是同一列：%s" % id_col]
        missing = [c for c in (id_col, amount_col) if c not in header]
        if missing:
            return rows, errors, ["缺少必需列：%s" % "、".join(missing)]
        duplicated = [c for c in (id_col, amount_col) if header.count(c) > 1]
        if duplicated:
            detail = "；".join("%s 出现 %d 次" % (c, header.count(c)) for c in duplicated)
            return rows, errors, [
                "必需列重复：%s（表头列名必须唯一，避免读到错误的那一列）" % detail
            ]
        id_idx = header.index(id_col)
        amt_idx = header.index(amount_col)
        width = len(header)
        for line_no, row in enumerate(reader, start=2):
            if not row:
                # 只有真正的空白行才跳过；列数不足或全空的记录照常校验并报错。
                continue
            if len(row) != width:
                errors.append(
                    (line_no, "列数与表头不一致（表头 %d 列，本行 %d 列）" % (width, len(row)))
                )
                continue
            order_id = (row[id_idx] or "").strip()
            if not order_id:
                errors.append((line_no, "单号为空"))
                continue
            amount, reason = parse_amount(row[amt_idx])
            if reason:
                errors.append((line_no, reason))
                continue
            rows[order_id].append((line_no, amount))
    return rows, errors, []


def fmt(value):
    return format(value, ".2f")


def main():
    parser = argparse.ArgumentParser(description="比对两份 CSV 的重复单号与金额差异")
    parser.add_argument("left", help="左表 CSV 路径")
    parser.add_argument("right", help="右表 CSV 路径")
    parser.add_argument("--id-col", default="order_id", help="单号列名，默认 order_id")
    parser.add_argument("--amount-col", default="amount", help="金额列名，默认 amount")
    parser.add_argument(
        "--tolerance",
        default="0.01",
        help="金额容差（元），差额绝对值大于它才报，默认 0.01",
    )
    args = parser.parse_args()

    if not TOLERANCE_RE.match(args.tolerance):
        print("容差格式不合法：只支持非负数字，如 0.01", file=sys.stderr)
        return 2
    try:
        tolerance = Decimal(args.tolerance)
    except InvalidOperation:
        print("容差不是数字", file=sys.stderr)
        return 2
    if not tolerance.is_finite() or tolerance < 0:
        print("容差必须是非负有限数", file=sys.stderr)
        return 2

    left, left_errors, left_header = load(args.left, args.id_col, args.amount_col)
    right, right_errors, right_header = load(args.right, args.id_col, args.amount_col)

    if left_header or right_header:
        for name, reasons in ((args.left, left_header), (args.right, right_header)):
            for reason in reasons:
                print("%s：%s" % (name, reason), file=sys.stderr)
        print("请检查表头后再跑。", file=sys.stderr)
        return 2

    if left_errors or right_errors:
        print("输入有误，未做比对：")
        for name, errors in ((args.left, left_errors), (args.right, right_errors)):
            for line_no, reason in errors:
                print("  %s 第 %d 行：%s" % (name, line_no, reason))
        print("共 %d 处，请先修好再跑。" % (len(left_errors) + len(right_errors)))
        return 2

    left_dups = {k: v for k, v in left.items() if len(v) > 1}
    right_dups = {k: v for k, v in right.items() if len(v) > 1}
    only_left = sorted(set(left) - set(right))
    only_right = sorted(set(right) - set(left))

    diffs = []
    skipped_dups = []
    dup_ids = set(left_dups) | set(right_dups)
    for order_id in sorted(set(left) & set(right)):
        if order_id in dup_ids:
            skipped_dups.append(order_id)
            continue
        left_sum = sum((v for _, v in left[order_id]), Decimal("0"))
        right_sum = sum((v for _, v in right[order_id]), Decimal("0"))
        delta = left_sum - right_sum
        if abs(delta) > tolerance:
            diffs.append((order_id, left_sum, right_sum, delta))

    print("== 对账结果 ==")
    print("左表 %d 个单号，右表 %d 个单号" % (len(left), len(right)))
    print("重复单号：左 %d 个，右 %d 个" % (len(left_dups), len(right_dups)))
    print("只在左表：%d 个" % len(only_left))
    print("只在右表：%d 个" % len(only_right))
    print("金额不一致：%d 个（容差 %s 元）" % (len(diffs), tolerance))
    if skipped_dups:
        print("因重复单号跳过金额比对：%d 个" % len(skipped_dups))

    if left_dups:
        print("\n[左表重复单号]")
        for order_id in sorted(left_dups):
            lines = ", ".join("第%d行 %s" % (n, fmt(a)) for n, a in left_dups[order_id])
            print("  %s -> %s" % (order_id, lines))

    if right_dups:
        print("\n[右表重复单号]")
        for order_id in sorted(right_dups):
            lines = ", ".join("第%d行 %s" % (n, fmt(a)) for n, a in right_dups[order_id])
            print("  %s -> %s" % (order_id, lines))

    if only_left:
        print("\n[只在左表]")
        for order_id in only_left:
            print("  %s" % order_id)

    if only_right:
        print("\n[只在右表]")
        for order_id in only_right:
            print("  %s" % order_id)

    if diffs:
        print("\n[金额不一致]")
        for order_id, left_sum, right_sum, delta in diffs:
            print(
                "  %s  左 %s  右 %s  差 %s%s"
                % (order_id, fmt(left_sum), fmt(right_sum), "+" if delta > 0 else "", fmt(delta))
            )

    if left_dups or right_dups or only_left or only_right or diffs:
        return 1
    print("\n按当前容差，两份表没有需要报的差异。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
