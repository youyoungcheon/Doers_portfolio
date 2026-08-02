"""data/sales.csv 생성기 (결정적, seed 고정).

크리에이터별 기준 성과를 고정하고 주차별 ±8% 노이즈만 얹어,
아래 3건 외에는 이상치 규칙(±40%, 점유율 50%)에 걸리지 않게 한다.

의도적으로 심은 이상치 3건 — /report 이상치 검출 테스트용:
  1. BRAND_A 2026-W29: @a_cr01 급등 (브랜드 매출 50% 초과 + 주간 GMV +40% 이상)
  2. BRAND_B 2026-W30: 전반적 하락 (전주 대비 -40% 이상)
  3. BRAND_C 2026-W30: 노출 급증(+40% 이상) + 전환 감소 (해석 난이도 케이스)
"""
import csv
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import DATA

WEEKS = ["2026-W27", "2026-W28", "2026-W29", "2026-W30"]
BRANDS = ["BRAND_A", "BRAND_B", "BRAND_C", "BRAND_D", "BRAND_E"]
N_CREATORS = 6

rng = random.Random(42)


def main():
    rows = []
    week_mult = {b: [1.0, 1.0, 1.0, 1.0] for b in BRANDS}
    week_mult["BRAND_B"] = [1.0, 0.92, 0.85, 0.45]  # W30 전주 대비 약 -47%

    for brand in BRANDS:
        for i in range(1, N_CREATORS + 1):
            creator = f"@{brand[-1].lower()}_cr{i:02d}"
            # 크리에이터별 고정 기준값
            base_impr = rng.randint(20000, 90000)
            save_rate = rng.uniform(0.02, 0.045)
            conv_rate = rng.uniform(0.008, 0.015)
            aov = rng.randint(40, 90) * 1000
            comm_rate = rng.uniform(0.08, 0.12)
            for wi, week in enumerate(WEEKS):
                noise = rng.uniform(0.92, 1.08)
                m = week_mult[brand][wi] * noise
                impressions = int(base_impr * m)
                saves = int(impressions * save_rate)
                conversions = int(impressions * conv_rate)
                gmv = conversions * aov
                if brand == "BRAND_A" and week == "2026-W29" and creator == "@a_cr01":
                    impressions *= 13
                    saves *= 13
                    conversions *= 13
                    gmv = conversions * aov
                if brand == "BRAND_C" and week == "2026-W30":
                    impressions = int(impressions * 1.8)
                    saves = int(saves * 1.5)
                    conversions = int(conversions * 0.85)
                    gmv = conversions * aov
                rows.append({
                    "week": week, "brand_id": brand, "creator_handle": creator,
                    "impressions": impressions, "saves": saves,
                    "conversions": conversions, "gmv": gmv,
                    "commission": int(gmv * comm_rate),
                })
    rows.sort(key=lambda r: (r["week"], r["brand_id"], r["creator_handle"]))
    out = os.path.join(DATA, "sales.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {out} ({len(rows)} rows)")


if __name__ == "__main__":
    main()
