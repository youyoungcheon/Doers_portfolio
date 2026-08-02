"""Google Sheets 어댑터. mock: 로컬 CSV 로 대체."""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import OUT
from adapters import adapter_mode, fallback_warning


def read_sales(path):
    """판매 데이터 로드. real 모드면 Sheets API 자리 (현재 CSV 공통)."""
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        for k in ("impressions", "saves", "conversions", "gmv", "commission"):
            r[k] = int(r[k])
    return rows


def write_rows(name, header, rows):
    """시트 쓰기. mock: out/ 아래 CSV."""
    if adapter_mode() == "real":
        print(fallback_warning("sheets"), file=sys.stderr)
    path = os.path.join(OUT, f"{name}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return path
