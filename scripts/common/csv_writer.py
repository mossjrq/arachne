"""
CSV 写入工具
- 线程安全追加写入
- 自动创建文件和表头
- 断点续爬去重
"""
import csv
import os
import fcntl
from typing import Dict, List, Optional


def append_row(csv_path: str, data: Dict[str, str]) -> None:
    """追加一行到 CSV 文件（线程安全）。

    如果文件不存在，自动创建并写入表头（字典的 key）。
    """
    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)

    file_exists = os.path.exists(csv_path) and os.path.getsize(csv_path) > 0

    with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            writer = csv.DictWriter(f, fieldnames=data.keys())
            if not file_exists:
                writer.writeheader()
            writer.writerow(data)
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def append_rows(csv_path: str, data_list: List[Dict[str, str]]) -> None:
    """批量追加多行到 CSV 文件（线程安全）。"""
    if not data_list:
        return

    os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)

    # 收集所有字段名（合并所有 dict 的 key）
    all_keys = []
    seen = set()
    for row in data_list:
        for k in row.keys():
            if k not in seen:
                all_keys.append(k)
                seen.add(k)

    file_exists = os.path.exists(csv_path) and os.path.getsize(csv_path) > 0

    with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            writer = csv.DictWriter(f, fieldnames=all_keys, extrasaction="ignore")
            if not file_exists:
                writer.writeheader()
            writer.writerows(data_list)
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def error_csv_path(output_path: str) -> str:
    """根据输出 CSV 路径推导 errors.csv 路径。

    例: kol_detail.csv → kol_detail.errors.csv
    """
    if not output_path:
        return ""
    base, ext = os.path.splitext(output_path)
    return f"{base}.errors{ext}"


def read_existing_ids(csv_path: str, id_column: str) -> set:
    """读取 CSV 中已存在的 ID 集合，用于断点续爬去重。"""
    if not os.path.exists(csv_path):
        return set()

    ids = set()
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if id_column in row and row[id_column]:
                ids.add(row[id_column])
    return ids
