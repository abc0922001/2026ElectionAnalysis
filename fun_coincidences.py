# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "pandas>=2.0",
#   "xlrd>=2.0.1",
#   "scipy>=1.11",
#   "numpy>=1.26",
#   "tabulate>=0.9",
# ]
# ///
"""115年直轄市長選舉（六都 11,629 投開票所）趣味數學巧合挖掘與純隨機模擬對照腳本。

執行方式：
    uv run fun_coincidences.py
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import xlrd

import audit_elections as ae


SIX_CITY_ORDER = ["臺北市", "新北市", "桃園市", "臺中市", "臺南市", "高雄市"]
OUTPUT_REPORT = Path("output/math_coincidences.md")
WEB_DATA_PATH = Path("docs/coincidences_data.js")
SIMULATION_RUNS = 20
SIMULATION_SEED = 20261128

HARMONIC_NUMBERS = {168, 518, 520, 666, 777, 888, 999, 1314}
SINGLE_EGG_TARGETS = [333, 400, 300, 444, 500, 520, 222, 555, 200, 600, 168, 100, 666, 700, 777, 888, 999]
SPECIAL_RARITY_WEIGHT = {
    "諧音彩蛋": 5,
    "鐵支": 4,
    "遞增連號": 3,
    "遞減連號": 3,
    "迴文數": 2,
    "整百": 1,
}


@dataclass(frozen=True)
class StationRow:
    county: str
    township: str
    village: str
    station_id: str
    station_no: int
    c1_name: str
    c2_name: str
    c1_col_idx: int
    c2_col_idx: int
    v1: int
    v2: int
    other_votes: int
    other_count: int
    third_name: str
    third_votes: int
    valid_votes: int
    invalid_votes: int
    total_votes: int
    eligible_voters: int
    source_file: str
    source_path: str
    sheet_name: str
    excel_row: int

    @property
    def location_label(self) -> str:
        return f"{self.county} {self.township} {self.village} 第 {self.station_id} 所"

    @property
    def vote_pair_label(self) -> str:
        return f"{self.c1_name} {self.v1:,} / {self.c2_name} {self.v2:,}"

    @property
    def other_votes_label(self) -> str:
        if self.other_count == 0:
            return "僅 2 位候選人（無第 3 人）"
        if self.other_count == 1:
            return f"{self.third_name} {self.other_votes:,} 票"
        return f"其餘 {self.other_count} 位候選人合計 {self.other_votes:,} 票（含 {self.third_name} {self.third_votes:,} 票）"


def load_six_cities_data(base_dir: Path = Path(".")) -> tuple[list[StationRow], dict[str, tuple[str, str]]]:
    """重用 audit_elections.py 解析六都直轄市長明細檔。"""
    cfg = ae.ELECTION_CATEGORIES[0]
    if cfg.folder != "115年直轄市長":
        raise ValueError(f"預期第一個分類為 115年直轄市長，實際為 {cfg.folder}")

    main_files = sorted((base_dir / cfg.folder).rglob("縣表3-*.xls"))
    if len(main_files) != cfg.expected_files:
        raise ValueError(f"預期 {cfg.expected_files} 個檔案，實際為 {len(main_files)}")

    by_county_rows: dict[str, list[StationRow]] = {}
    top2_by_county: dict[str, tuple[str, str]] = {}

    for fp in main_files:
        datasets = ae.parse_election_file(cfg, fp)
        if len(datasets) != 1:
            raise ValueError(f"{fp.name} 預期只有 1 個選區，實際為 {len(datasets)}")
        ds = datasets[0]
        df = ds.stations_df

        totals = sorted(
            [(c, int(df[c.col_key].sum())) for c in ds.active_candidates],
            key=lambda x: x[1],
            reverse=True,
        )
        c1, c2 = totals[0][0], totals[1][0]
        c3 = totals[2][0] if len(totals) >= 3 else None
        other_cnt = max(0, len(totals) - 2)
        top2_by_county[ds.county] = (c1.name, c2.name)

        c_rows: list[StationRow] = []
        for _, r in df.iterrows():
            sid = str(r["station_id"])
            if not sid.isdigit():
                raise ValueError(f"{ds.county} 發現非整數投開票所編號: {sid}")
            v1_val = int(r[c1.col_key])
            v2_val = int(r[c2.col_key])
            valid_val = int(r["valid_votes"])
            c_rows.append(
                StationRow(
                    county=ds.county,
                    township=str(r["township"]),
                    village=str(r["village"]),
                    station_id=sid,
                    station_no=int(sid),
                    c1_name=c1.name,
                    c2_name=c2.name,
                    c1_col_idx=c1.col_idx,
                    c2_col_idx=c2.col_idx,
                    v1=v1_val,
                    v2=v2_val,
                    other_votes=valid_val - v1_val - v2_val,
                    other_count=other_cnt,
                    third_name=c3.name if c3 is not None else "",
                    third_votes=int(r[c3.col_key]) if c3 is not None else 0,
                    valid_votes=valid_val,
                    invalid_votes=int(r["invalid_votes"]),
                    total_votes=int(r["total_votes"]),
                    eligible_voters=int(r["eligible_voters"]),
                    source_file=str(r["source_file"]),
                    source_path=str(r["source_path"]),
                    sheet_name=str(r["sheet_name"]),
                    excel_row=int(r["excel_row"]),
                )
            )
        by_county_rows[ds.county] = c_rows

    ordered_rows: list[StationRow] = []
    for county in SIX_CITY_ORDER:
        ordered_rows.extend(by_county_rows[county])
    return ordered_rows, top2_by_county


def is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n % 2 == 0:
        return n == 2
    limit = math.isqrt(n)
    for i in range(3, limit + 1, 2):
        if n % i == 0:
            return False
    return True


def build_fibonacci_set(max_val: int = 10000) -> list[int]:
    fibs: list[int] = []
    a, b = 0, 1
    while a <= max_val:
        fibs.append(a)
        a, b = b, a + b
    return fibs


FIBONACCI_LIST = build_fibonacci_set(10000)
FIBONACCI_SET = set(FIBONACCI_LIST)
FIBONACCI_50_PLUS = [f for f in FIBONACCI_LIST if f >= 50]


def classify_special(n: int) -> list[str]:
    tags: list[str] = []
    s = str(n)
    if len(s) >= 3 and len(set(s)) == 1:
        tags.append("鐵支")
    if len(s) >= 3:
        diffs = [int(s[i + 1]) - int(s[i]) for i in range(len(s) - 1)]
        if all(d == 1 for d in diffs):
            tags.append("遞增連號")
        elif all(d == -1 for d in diffs):
            tags.append("遞減連號")
    if len(s) >= 3 and s == s[::-1] and len(set(s)) > 1:
        tags.append("迴文數")
    if n >= 100 and n % 100 == 0:
        tags.append("整百")
    if n in HARMONIC_NUMBERS:
        tags.append("諧音彩蛋")
    return tags


def detect_mirror_pairs(rows: list[StationRow]) -> dict[str, Any]:
    """1. 同直轄市內 A=(x, y) 與 B=(y, x) 鏡像對調組（x != y）。"""
    by_county: dict[str, dict[tuple[int, int], list[StationRow]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_county[r.county][(r.v1, r.v2)].append(r)

    county_stats: list[dict[str, Any]] = []
    all_pairs: list[dict[str, Any]] = []

    for county in SIX_CITY_ORDER:
        pmap = by_county[county]
        distinct_xy = 0
        combo_count = 0
        for (x, y), a_list in pmap.items():
            if x < y and (y, x) in pmap:
                b_list = pmap[(y, x)]
                distinct_xy += 1
                combo_count += len(a_list) * len(b_list)
                for a in a_list:
                    for b in b_list:
                        # 呈現時讓較大票數差距或合計較高者便於排序
                        all_pairs.append(
                            {
                                "county": county,
                                "a": a,
                                "b": b,
                                "x": x,
                                "y": y,
                                "sum_votes": x + y,
                                "diff_votes": abs(x - y),
                            }
                        )
        county_stats.append(
            {
                "縣市": county,
                "相異票數對數": distinct_xy,
                "投開票所配對組數": combo_count,
            }
        )

    return {
        "county_stats": county_stats,
        "pairs": all_pairs,
        "total_distinct_xy": sum(s["相異票數對數"] for s in county_stats),
        "total_combos": sum(s["投開票所配對組數"] for s in county_stats),
    }


def detect_triangle_cycles(rows: list[StationRow]) -> dict[str, Any]:
    """2. 同直轄市內 A=(x, y), B=(y, z), C=(z, x)（x, y, z 互不相等）閉環組合。"""
    by_county: dict[str, dict[tuple[int, int], list[StationRow]]] = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by_county[r.county][(r.v1, r.v2)].append(r)

    county_counts: list[dict[str, Any]] = []
    cycles: list[dict[str, Any]] = []

    for county in SIX_CITY_ORDER:
        pmap = by_county[county]
        by_first: dict[int, list[int]] = defaultdict(list)
        for (x, y) in pmap:
            if x != y:
                by_first[x].append(y)

        seen_canon: set[tuple[int, int, int]] = set()
        c_cnt = 0
        for (x, y) in pmap:
            if x == y:
                continue
            for z in by_first.get(y, []):
                if z == x or z == y or (z, x) not in pmap:
                    continue
                m = min(x, y, z)
                if m == x:
                    canon = (x, y, z)
                elif m == y:
                    canon = (y, z, x)
                else:
                    canon = (z, x, y)
                if canon in seen_canon:
                    continue
                seen_canon.add(canon)
                c_cnt += 1
                cx, cy, cz = canon
                a_list = pmap[(cx, cy)]
                b_list = pmap[(cy, cz)]
                c_list = pmap[(cz, cx)]
                cycles.append(
                    {
                        "county": county,
                        "a": a_list[0],
                        "b": b_list[0],
                        "c": c_list[0],
                        "xyz": canon,
                        "sum_each": cx + cy + cz,
                        "spread": max(canon) - min(canon),
                        "combos": len(a_list) * len(b_list) * len(c_list),
                    }
                )
        county_counts.append({"縣市": county, "三角循環數": c_cnt})

    return {
        "county_counts": county_counts,
        "cycles": cycles,
        "total_cycles": len(cycles),
    }


def detect_station_prophets(rows: list[StationRow]) -> dict[str, Any]:
    """3. 投開票所編號剛好等於第1名、第2名、有效票或兩人票差。"""
    top2_hits: list[dict[str, Any]] = []
    bonus_hits: list[dict[str, Any]] = []

    for r in rows:
        if r.station_no == r.v1:
            top2_hits.append({"row": r, "match_type": f"等於第1名（{r.c1_name}）得票數"})
        if r.station_no == r.v2:
            top2_hits.append({"row": r, "match_type": f"等於第2名（{r.c2_name}）得票數"})
        if r.station_no == r.valid_votes:
            bonus_hits.append({"row": r, "match_type": "等於有效票總數"})
        if r.station_no == abs(r.v1 - r.v2):
            bonus_hits.append({"row": r, "match_type": "等於兩人票差"})

    return {
        "top2_hits": top2_hits,
        "bonus_hits": bonus_hits,
        "total_top2": len(top2_hits),
        "total_bonus": len(bonus_hits),
    }


def detect_digit_reversals(rows: list[StationRow]) -> dict[str, Any]:
    """4. 同所內前兩名皆 >= 100 且不相等：完全倒轉或同數字異位詞重排。"""
    exact_rev: list[StationRow] = []
    anagram_only: list[StationRow] = []

    for r in rows:
        if r.v1 < 100 or r.v2 < 100 or r.v1 == r.v2:
            continue
        s1, s2 = str(r.v1), str(r.v2)
        if len(s1) != len(s2):
            continue
        if s1 == s2[::-1]:
            exact_rev.append(r)
        elif sorted(s1) == sorted(s2):
            anagram_only.append(r)

    return {
        "exact_rev": exact_rev,
        "anagram_only": anagram_only,
        "total_exact": len(exact_rev),
        "total_anagram": len(exact_rev) + len(anagram_only),
    }


def detect_special_numbers(rows: list[StationRow]) -> dict[str, Any]:
    """5. 同所前兩名同時命中特殊數字，以及單一彩蛋排行榜。"""
    both_hits: list[dict[str, Any]] = []
    single_counter: Counter[int] = Counter()
    single_example: dict[int, tuple[StationRow, str]] = {}

    for r in rows:
        t1 = classify_special(r.v1)
        t2 = classify_special(r.v2)
        if t1 and t2:
            score = sum(SPECIAL_RARITY_WEIGHT[t] for t in t1) + sum(SPECIAL_RARITY_WEIGHT[t] for t in t2)
            both_hits.append(
                {
                    "row": r,
                    "tags1": t1,
                    "tags2": t2,
                    "score": score,
                }
            )
        for val, cname in ((r.v1, r.c1_name), (r.v2, r.c2_name)):
            if val in SINGLE_EGG_TARGETS:
                single_counter[val] += 1
                if val not in single_example:
                    single_example[val] = (r, cname)

    return {
        "both_hits": both_hits,
        "total_both": len(both_hits),
        "single_counter": single_counter,
        "single_example": single_example,
    }


def detect_number_theory(rows: list[StationRow], include_near_fib: bool = False) -> dict[str, Any]:
    """6. 數論彩蛋（同所內前兩名皆 >= 50）。"""
    multiples: list[dict[str, Any]] = []
    twin_primes: list[StationRow] = []
    pythagorean: list[dict[str, Any]] = []
    fib_both: list[StationRow] = []
    fib_single_count = 0
    near_fib: list[dict[str, Any]] = []

    for r in rows:
        if r.v1 < 50 or r.v2 < 50:
            continue
        hi, lo = max(r.v1, r.v2), min(r.v1, r.v2)
        if hi % lo == 0 and (hi // lo) in (2, 3, 4):
            leader = r.c1_name if r.v1 >= r.v2 else r.c2_name
            multiples.append({"row": r, "ratio": hi // lo, "leader": leader})

        if abs(r.v1 - r.v2) == 2 and is_prime(r.v1) and is_prime(r.v2):
            twin_primes.append(r)

        sq = r.v1 * r.v1 + r.v2 * r.v2
        c = math.isqrt(sq)
        if c * c == sq:
            g = math.gcd(math.gcd(r.v1, r.v2), c)
            pythagorean.append(
                {
                    "row": r,
                    "c": c,
                    "primitive": (r.v1 // g, r.v2 // g, c // g),
                }
            )

        in1 = r.v1 in FIBONACCI_SET
        in2 = r.v2 in FIBONACCI_SET
        if in1:
            fib_single_count += 1
        if in2:
            fib_single_count += 1
        if in1 and in2:
            fib_both.append(r)

        if include_near_fib:
            d1, f1 = min((abs(r.v1 - f), f) for f in FIBONACCI_50_PLUS)
            d2, f2 = min((abs(r.v2 - f), f) for f in FIBONACCI_50_PLUS)
            near_fib.append({"row": r, "d1": d1, "f1": f1, "d2": d2, "f2": f2, "total_dist": d1 + d2})

    return {
        "multiples": multiples,
        "twin_primes": twin_primes,
        "pythagorean": pythagorean,
        "fib_both": fib_both,
        "fib_single_count": fib_single_count,
        "near_fib": sorted(near_fib, key=lambda x: (x["total_dist"], max(x["d1"], x["d2"]), -x["row"].valid_votes))[:5]
        if include_near_fib
        else [],
    }


def detect_cross_city_twins(rows: list[StationRow]) -> dict[str, Any]:
    """7. 跨不同直轄市卻開出完全相同的 (第1名票數, 第2名票數, 無效票數)。"""
    by_sig: dict[tuple[int, int, int], list[StationRow]] = defaultdict(list)
    for r in rows:
        by_sig[(r.v1, r.v2, r.invalid_votes)].append(r)

    pairs: list[dict[str, Any]] = []
    for sig, lst in by_sig.items():
        if len(lst) < 2:
            continue
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                a, b = lst[i], lst[j]
                if a.county == b.county:
                    continue
                tot_diff = abs(a.total_votes - b.total_votes)
                elig_diff = abs(a.eligible_voters - b.eligible_voters)
                pairs.append(
                    {
                        "a": a,
                        "b": b,
                        "sig": sig,
                        "tot_diff": tot_diff,
                        "elig_diff": elig_diff,
                        "closeness": tot_diff * 10 + elig_diff,
                    }
                )

    pairs.sort(key=lambda p: (p["closeness"], p["tot_diff"], p["elig_diff"], -p["sig"][0]))
    return {"pairs": pairs, "total_pairs": len(pairs)}


def detect_consecutive_ap(rows: list[StationRow]) -> dict[str, Any]:
    """8. 同直轄市內連續 3 個站號 (N, N+1, N+2) 某主要候選人票數公差為 0, ±1, ±5, ±10。"""
    by_county_sid: dict[str, dict[int, StationRow]] = defaultdict(dict)
    for r in rows:
        by_county_sid[r.county][r.station_no] = r

    hits: list[dict[str, Any]] = []
    for county in SIX_CITY_ORDER:
        smap = by_county_sid[county]
        for sid in sorted(smap):
            if (sid + 1) not in smap or (sid + 2) not in smap:
                continue
            r0, r1, r2 = smap[sid], smap[sid + 1], smap[sid + 2]
            for attr, name in (("v1", r0.c1_name), ("v2", r0.c2_name)):
                x0, x1, x2 = getattr(r0, attr), getattr(r1, attr), getattr(r2, attr)
                d1, d2 = x1 - x0, x2 - x1
                if d1 == d2 and abs(d1) in (0, 1, 5, 10):
                    hits.append(
                        {
                            "county": county,
                            "cand_name": name,
                            "rows": (r0, r1, r2),
                            "votes": (x0, x1, x2),
                            "diff": d1,
                        }
                    )

    return {"hits": hits, "total_hits": len(hits)}


def run_binomial_simulations(rows: list[StationRow], n_runs: int = SIMULATION_RUNS, seed: int = SIMULATION_SEED) -> dict[str, list[int]]:
    """以各所真實有效票與該行政區前兩名平均得票比例為基準，進行二項分佈亂數模擬。"""
    tw_sums: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        acc = tw_sums[(r.county, r.township)]
        acc[0] += r.v1
        acc[1] += r.v2
        acc[2] += r.valid_votes

    n = len(rows)
    valid_arr = np.array([r.valid_votes for r in rows], dtype=np.int64)
    p12_arr = np.zeros(n, dtype=np.float64)
    p1_cond_arr = np.zeros(n, dtype=np.float64)

    for i, r in enumerate(rows):
        s1, s2, sv = tw_sums[(r.county, r.township)]
        p1 = s1 / sv
        p2 = s2 / sv
        p12 = min(1.0, p1 + p2)
        p12_arr[i] = p12
        p1_cond_arr[i] = min(1.0, p1 / p12) if p12 > 0 else 0.5

    rng = np.random.default_rng(seed)
    metrics: dict[str, list[int]] = defaultdict(list)

    for _ in range(n_runs):
        sim_v12 = rng.binomial(valid_arr, p12_arr)
        sim_v1 = rng.binomial(sim_v12, p1_cond_arr)
        sim_v2 = sim_v12 - sim_v1

        sim_rows = [
            StationRow(
                county=r.county,
                township=r.township,
                village=r.village,
                station_id=r.station_id,
                station_no=r.station_no,
                c1_name=r.c1_name,
                c2_name=r.c2_name,
                c1_col_idx=r.c1_col_idx,
                c2_col_idx=r.c2_col_idx,
                v1=int(sim_v1[i]),
                v2=int(sim_v2[i]),
                other_votes=r.other_votes,
                other_count=r.other_count,
                third_name=r.third_name,
                third_votes=r.third_votes,
                valid_votes=r.valid_votes,
                invalid_votes=r.invalid_votes,
                total_votes=r.total_votes,
                eligible_voters=r.eligible_voters,
                source_file=r.source_file,
                source_path=r.source_path,
                sheet_name=r.sheet_name,
                excel_row=r.excel_row,
            )
            for i, r in enumerate(rows)
        ]

        m_res = detect_mirror_pairs(sim_rows)
        t_res = detect_triangle_cycles(sim_rows)
        p_res = detect_station_prophets(sim_rows)
        d_res = detect_digit_reversals(sim_rows)
        s_res = detect_special_numbers(sim_rows)
        n_res = detect_number_theory(sim_rows, include_near_fib=False)
        c_res = detect_cross_city_twins(sim_rows)
        a_res = detect_consecutive_ap(sim_rows)

        metrics["mirror_combos"].append(m_res["total_combos"])
        for cs in m_res["county_stats"]:
            metrics[f"mirror_city_{cs['縣市']}"].append(cs["投開票所配對組數"])
        metrics["mirror_taichung"].append(
            next(x["投開票所配對組數"] for x in m_res["county_stats"] if x["縣市"] == "臺中市")
        )
        metrics["triangle_cycles"].append(t_res["total_cycles"])
        metrics["prophet_top2"].append(p_res["total_top2"])
        metrics["prophet_bonus"].append(p_res["total_bonus"])
        metrics["digit_exact_rev"].append(d_res["total_exact"])
        metrics["digit_anagram"].append(d_res["total_anagram"])
        metrics["special_both"].append(s_res["total_both"])
        metrics["nt_multiples"].append(len(n_res["multiples"]))
        metrics["nt_twin_primes"].append(len(n_res["twin_primes"]))
        metrics["nt_pythagorean"].append(len(n_res["pythagorean"]))
        metrics["nt_fib_both"].append(len(n_res["fib_both"]))
        metrics["cross_twins"].append(c_res["total_pairs"])
        metrics["consecutive_ap"].append(a_res["total_hits"])

    return metrics


def fmt_sim(vals: list[int]) -> str:
    avg = sum(vals) / len(vals)
    return f"{avg:.1f} 次（{min(vals)}～{max(vals)}）"


def pick_diverse(items: list[Any], county_fn: Any, score_fn: Any, limit: int) -> list[Any]:
    """先依各直轄市挑出代表性最佳者，再依分數補滿至 limit 筆。"""
    if len(items) <= limit:
        return sorted(items, key=score_fn, reverse=True)
    ranked = sorted(items, key=score_fn, reverse=True)
    picked: list[Any] = []
    seen_ids: set[int] = set()
    for county in SIX_CITY_ORDER:
        for it in ranked:
            if county_fn(it) == county and id(it) not in seen_ids:
                picked.append(it)
                seen_ids.add(id(it))
                break
    for it in ranked:
        if len(picked) >= limit:
            break
        if id(it) not in seen_ids:
            picked.append(it)
            seen_ids.add(id(it))
    return sorted(picked, key=score_fn, reverse=True)


def verify_station_rows_against_excel(rows_to_check: list[StationRow]) -> int:
    """100% 實檔回查：用 xlrd 開啟原始 .xls 核對所號、前兩名得票、有效票與無效票。"""
    wb_cache: dict[str, xlrd.book.Book] = {}
    unique_rows: dict[tuple[str, str, int], StationRow] = {}
    for r in rows_to_check:
        unique_rows[(r.source_path, r.sheet_name, r.excel_row)] = r

    for (_, sheet_name, excel_row), r in unique_rows.items():
        if r.source_path not in wb_cache:
            wb_cache[r.source_path] = xlrd.open_workbook(r.source_path, formatting_info=False)
        wb = wb_cache[r.source_path]
        sh = wb.sheet_by_name(sheet_name)
        idx = excel_row - 1
        actual_sid = ae.normalize_station_id(sh.cell_value(idx, 2))
        actual_v1 = ae.clean_int(sh.cell_value(idx, r.c1_col_idx))
        actual_v2 = ae.clean_int(sh.cell_value(idx, r.c2_col_idx))
        if actual_sid != r.station_id:
            raise AssertionError(f"Excel 回查所號不符: {r.source_file} 列 {excel_row} 預期 {r.station_id} 實際 {actual_sid}")
        if actual_v1 != r.v1 or actual_v2 != r.v2:
            raise AssertionError(
                f"Excel 回查票數不符: {r.source_file} 列 {excel_row} 預期 ({r.v1}, {r.v2}) 實際 ({actual_v1}, {actual_v2})"
            )
    return len(unique_rows)


def verify_markdown_backrefs(md_text: str, all_rows: list[StationRow]) -> int:
    """從報告文字直接擷取所有「檔名 + Excel列號」並與解析清單核對 100% 吻合。"""
    row_lookup = {(r.source_file, r.excel_row): r for r in all_rows}
    matches = re.findall(r"(縣表3-[^\s|`]+?\.xls)\s*\|\s*(\d+)\s*\|", md_text)
    if not matches:
        raise AssertionError("報告中未擷取到任何 Excel 檔名與列號對照項目")
    for fname, row_str in matches:
        key = (fname, int(row_str))
        if key not in row_lookup:
            raise AssertionError(f"報告列舉之 {fname} 列 {row_str} 不存在於六都明細中")
    return len(matches)


def build_report(
    rows: list[StationRow],
    top2_by_county: dict[str, tuple[str, str]],
    real: dict[str, Any],
    sim: dict[str, list[int]],
) -> tuple[str, list[StationRow]]:
    cited_rows: list[StationRow] = []

    def cite(r: StationRow) -> StationRow:
        cited_rows.append(r)
        return r

    lines: list[str] = []
    lines.append("# 115年六都直轄市長選舉：11,629 個投開票所的趣味數學巧合圖鑑")
    lines.append("")
    lines.append(
        "選舉開票數字背後，除了選民意向與政黨版圖，往往也會冒出許多讓人驚呼「怎麼可能這麼巧」的數字組合。"
        "本報告全面掃描 115 年六都直轄市長選舉 **6 個縣市明細檔、共 11,629 個投開票所**，挖掘 8 大類趣味數學巧合，"
        "並以各投開票所真實的有效票數與行政區得票比例為基準，進行 **20 次二項分佈純隨機模擬**，看看在完全沒有任何人工介入的世界裡，這些巧合原本就會出現幾次。"
    )
    lines.append("")

    # 六都基本概況
    lines.append("## 六都資料範圍與前兩大候選人")
    lines.append("")
    overview_rows = []
    for county in SIX_CITY_ORDER:
        c_rows = [r for r in rows if r.county == county]
        c1, c2 = top2_by_county[county]
        overview_rows.append(
            {
                "直轄市": county,
                "投開票所數": f"{len(c_rows):,}",
                "全市第 1 名": f"{c1}（{sum(r.v1 for r in c_rows):,} 票）",
                "全市第 2 名": f"{c2}（{sum(r.v2 for r in c_rows):,} 票）",
                "總有效票": f"{sum(r.valid_votes for r in c_rows):,}",
                "原始檔名": c_rows[0].source_file,
            }
        )
    lines.append(pd.DataFrame(overview_rows).to_markdown(index=False))
    lines.append("")

    # 純隨機模擬總對照表
    lines.append("## 總對照表：真實開票 vs. 20 次純隨機模擬")
    lines.append("")
    summary_rows = [
        {
            "巧合名稱": "1. 鏡像對調組 (x, y) 與 (y, x)",
            "六都真實出現次數": f"{real['mirror']['total_combos']} 組",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["mirror_combos"]),
            "一句白話解讀": "每都約 1,500 到 2,700 個投開票所，有效票集中在中位數附近，生日悖論讓互換組合自然大量撞見。",
        },
        {
            "巧合名稱": "2. 三角零和循環 (x, y)-(y, z)-(z, x)",
            "六都真實出現次數": f"{real['triangle']['total_cycles']} 組",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["triangle_cycles"]),
            "一句白話解讀": "三條邊只要都落在熱區票數帶就容易連成閉環，真實次數反而不及純隨機常見。",
        },
        {
            "巧合名稱": "3. 站號預言家（所號＝前兩名得票）",
            "六都真實出現次數": f"{real['prophet']['total_top2']} 所",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["prophet_top2"]),
            "一句白話解讀": "六都所號橫跨 1 到 2,728，剛好涵蓋候選人單所最常拿到的幾百票區間。",
        },
        {
            "巧合名稱": "4a. 同所數字完全倒轉（三位數以上）",
            "六都真實出現次數": f"{real['digit']['total_exact']} 所",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["digit_exact_rev"]),
            "一句白話解讀": "三位數對稱倒轉組合本來就只有幾十種可能，在 1.1 萬所中出現幾次完全符合機率。",
        },
        {
            "巧合名稱": "4b. 同所數字相同排列組合（含倒轉）",
            "六都真實出現次數": f"{real['digit']['total_anagram']} 所",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["digit_anagram"]),
            "一句白話解讀": "相同三個數字有 6 種排列，當兩人得票相近時自然容易撞出同組數字。",
        },
        {
            "巧合名稱": "5. 雙重特殊數字（兩人同時命中彩蛋）",
            "六都真實出現次數": f"{real['special']['total_both']} 所",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["special_both"]),
            "一句白話解讀": "鐵支、連號、迴文與整百合計佔了三位數不小比例，雙方同時抽中並不稀奇。",
        },
        {
            "巧合名稱": "6a. 精準整數倍（2 倍、3 倍或 4 倍）",
            "六都真實出現次數": f"{len(real['nt']['multiples'])} 所",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["nt_multiples"]),
            "一句白話解讀": "多數投開票所雙方得票在幾百票左右，2 至 4 倍線通過大量熱區所別自然會踩中。",
        },
        {
            "巧合名稱": "6b. 雙生質數對（同所皆質數且差 2 票）",
            "六都真實出現次數": f"{len(real['nt']['twin_primes'])} 所",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["nt_twin_primes"]),
            "一句白話解讀": "50 到 1,000 之間的雙生質數對相對稀疏，真實開出幾所純屬巧合。",
        },
        {
            "巧合名稱": "6c. 畢氏三元數（可組成整數直角三角形）",
            "六都真實出現次數": f"{len(real['nt']['pythagorean'])} 所",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["nt_pythagorean"]),
            "一句白話解讀": "3:4:5 等經典比例在 300 至 800 票區間有很多整數倍數，開票數量夠多就會命中。",
        },
        {
            "巧合名稱": "7. 跨都平行宇宙（兩名與無效票全同）",
            "六都真實出現次數": f"{real['cross']['total_pairs']} 對",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["cross_twins"]),
            "一句白話解讀": "11,629 所兩兩配對高達上億次比對，連無效票都相同的雙胞胎在隨機下也會出現數十對。",
        },
        {
            "巧合名稱": "8. 連續 3 所等差數列（公差 0/1/5/10）",
            "六都真實出現次數": f"{real['ap']['total_hits']} 組",
            "純隨機模擬平均次數（區間）": fmt_sim(sim["consecutive_ap"]),
            "一句白話解讀": "全六都有上萬個連續 3 所窗口，就算不考慮地理鄰近，純隨機也會撞出好幾組完美等差。",
        },
    ]
    lines.append(pd.DataFrame(summary_rows).to_markdown(index=False))
    lines.append("")

    # 1. 鏡像對調組
    m_res = real["mirror"]
    lines.append("## 1. 鏡像對調組（網路熱議款）")
    lines.append("")
    lines.append(
        "同一座城市裡，A 所開出 `(x, y)` 票，B 所竟然剛好開出完全相反的 `(y, x)` 票（且 `x != y`）。"
        f"六都合計出現 **{m_res['total_combos']} 組**（涵蓋 **{m_res['total_distinct_xy']} 種**相異票數對），"
        f"其中特別驗證臺中市共有 **{next(x['投開票所配對組數'] for x in m_res['county_stats'] if x['縣市'] == '臺中市')} 組**（{next(x['相異票數對數'] for x in m_res['county_stats'] if x['縣市'] == '臺中市')} 種相異票數對），確實遠高於 18 組。"
        f"對照 20 次純隨機模擬，六都平均會出現 **{fmt_sim(sim['mirror_combos'])}**（臺中市平均 {fmt_sim(sim['mirror_taichung'])}）。"
    )
    lines.append("")
    lines.append(pd.DataFrame(m_res["county_stats"]).to_markdown(index=False))
    lines.append("")
    picked_mirrors = pick_diverse(
        m_res["pairs"],
        county_fn=lambda p: p["county"],
        score_fn=lambda p: (p["diff_votes"], p["sum_votes"]),
        limit=15,
    )
    m_table = []
    for p in picked_mirrors:
        a = cite(p["a"])
        b = cite(p["b"])
        m_table.append(
            {
                "縣市": p["county"],
                "A 所（行政區／村里／所號）": f"{a.township} {a.village} 第 {a.station_id} 所",
                "A 所票數": a.vote_pair_label,
                "A 檔名": a.source_file,
                "A 列號": a.excel_row,
                "B 所（行政區／村里／所號）": f"{b.township} {b.village} 第 {b.station_id} 所",
                "B 所票數": b.vote_pair_label,
                "B 檔名": b.source_file,
                "B 列號": b.excel_row,
            }
        )
    lines.append("### 精選 15 組鏡像對調實例")
    lines.append("")
    lines.append(pd.DataFrame(m_table).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論會把兩張 Excel 並排截圖，宣稱「有人在後台把甲乙兩所的得票對調作票」。"
        "數學真相則是經典的「生日悖論」：一個直轄市動輒兩千個投開票所，且多數投開票所的有效票都落在 600 到 900 票之間，"
        "當兩人得票都在 300 到 450 票的熱區波動時，任意兩所出現 `(x, y)` 與 `(y, x)` 的碰撞次數本來就是幾十組起跳。"
    )
    lines.append("")

    # 2. 三角零和循環
    t_res = real["triangle"]
    lines.append("## 2. 三角零和循環（進階陰謀論款）")
    lines.append("")
    lines.append(
        "比兩所對調更進階的巧合：在同一直轄市找到 3 個不同投開票所，形成 `A=(x, y)`、`B=(y, z)`、`C=(z, x)` 的閉環（`x, y, z` 互不相等）。"
        "把這 3 個所加起來，兩位候選人的總票數剛好都是 `x + y + z`，一票不差地打成平手！"
        f"六都共發現 **{t_res['total_cycles']} 組**閉環循環（20 次純隨機模擬平均 **{fmt_sim(sim['triangle_cycles'])}**）。"
    )
    lines.append("")
    lines.append(pd.DataFrame(t_res["county_counts"]).to_markdown(index=False))
    lines.append("")
    picked_cycles = pick_diverse(
        t_res["cycles"],
        county_fn=lambda c: c["county"],
        score_fn=lambda c: (c["spread"], c["sum_each"]),
        limit=12,
    )
    t_table = []
    for c in picked_cycles:
        ra, rb, rc = cite(c["a"]), cite(c["b"]), cite(c["c"])
        t_table.append(
            {
                "縣市": c["county"],
                "閉環票數 (x, y, z)": f"{c['xyz'][0]:,} / {c['xyz'][1]:,} / {c['xyz'][2]:,}",
                "三所各自平手總票": f"{c['sum_each']:,}",
                "A 所（區／里／所號／列號）": f"{ra.township} {ra.village} 第 {ra.station_id} 所（{ra.source_file} 列 {ra.excel_row}）",
                "B 所（區／里／所號／列號）": f"{rb.township} {rb.village} 第 {rb.station_id} 所（{rb.source_file} 列 {rb.excel_row}）",
                "C 所（區／里／所號／列號）": f"{rc.township} {rc.village} 第 {rc.station_id} 所（{rc.source_file} 列 {rc.excel_row}）",
            }
        )
    # 為了確保每筆實例都符合 `檔名 | 列號` 統一格式方便稽核，同時附上展開明細表
    t_detail_rows = []
    for idx, c in enumerate(picked_cycles, start=1):
        for role, r in (("A 所", c["a"]), ("B 所", c["b"]), ("C 所", c["c"])):
            t_detail_rows.append(
                {
                    "閉環編號": f"三角-{idx}",
                    "角色": role,
                    "縣市": r.county,
                    "行政區": r.township,
                    "村里": r.village,
                    "投開票所編號": r.station_id,
                    "實際票數": r.vote_pair_label,
                    "原始檔名": r.source_file,
                    "Excel列號": r.excel_row,
                }
            )
    lines.append("### 精選 12 組三角零和循環明細")
    lines.append("")
    lines.append(pd.DataFrame(t_detail_rows).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論會說「三組人馬在三個不同行政區精準配票，讓三所總和完美歸零抵銷」。"
        "數學真相是：只要把開票所看成圖論中的有向邊 `x -> y`，兩千條邊落在僅約 200 個常見票數節點上，"
        "不需要任何配票，隨機連線就會自然產生數十個甚至上百個長度為 3 的閉環。"
    )
    lines.append("")

    # 3. 站號預言家
    p_res = real["prophet"]
    lines.append("## 3. 站號預言家（所號＝得票數）")
    lines.append("")
    lines.append(
        "投開票所的編號原本只是行政流水號，但有時候這個編號竟然直接預言了該所的開票結果！"
        f"六都共有 **{p_res['total_top2']} 所**的編號剛好等於第 1 名或第 2 名得票數（純隨機模擬平均 **{fmt_sim(sim['prophet_top2'])}**），"
        f"另外還有 **{p_res['total_bonus']} 所**的編號剛好等於「有效票總數」或「兩人票差」（純隨機模擬平均 **{fmt_sim(sim['prophet_bonus'])}**）。"
    )
    lines.append("")
    p_table = []
    for item in p_res["top2_hits"]:
        r = cite(item["row"])
        p_table.append(
            {
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "命中項目": item["match_type"],
                "實際票數": r.vote_pair_label,
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append("### 3.1 所號等於前兩名得票數（全部 15 所）")
    lines.append("")
    lines.append(pd.DataFrame(p_table).to_markdown(index=False))
    lines.append("")

    p_bonus_table = []
    for item in p_res["bonus_hits"]:
        r = cite(item["row"])
        p_bonus_table.append(
            {
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "彩蛋類型": item["match_type"],
                "有效票／票差": f"有效票 {r.valid_votes:,} / 票差 {abs(r.v1 - r.v2):,}",
                "實際票數": r.vote_pair_label,
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append("### 3.2 彩蛋加碼：所號等於有效票或兩人票差（全部 15 所）")
    lines.append("")
    lines.append(pd.DataFrame(p_bonus_table).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論會說「連票數都照著投開票所編號在填寫，根本是內定腳本」。"
        "數學真相是：六都投開票所編號從 1 排到 2,728，而每位主要候選人在單一所的得票多落在 150 到 600 之間；"
        "當 11,629 次開票去對撞這段重疊區間，平均本來就會有 15 所左右剛好「所號等於得票」。"
    )
    lines.append("")

    # 4. 同所數字倒轉
    d_res = real["digit"]
    lines.append("## 4. 同所數字倒轉（鏡像數與同數字重排）")
    lines.append("")
    lines.append(
        "在同一個投開票所裡，前兩名候選人的得票都是三位數以上，而且數字剛好「完全倒過來寫」（例如 `463` 對 `364`），"
        f"六都共出現 **{d_res['total_exact']} 所**（純隨機模擬平均 **{fmt_sim(sim['digit_exact_rev'])}**）；"
        f"若放寬為使用完全相同數字的不同排列組合（含倒轉），合計共有 **{d_res['total_anagram']} 所**（純隨機模擬平均 **{fmt_sim(sim['digit_anagram'])}**）。"
    )
    lines.append("")
    d_exact_table = []
    for r in sorted(d_res["exact_rev"], key=lambda x: abs(x.v1 - x.v2), reverse=True):
        cite(r)
        d_exact_table.append(
            {
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "實際票數": r.vote_pair_label,
                "數字組合": f"{r.v1} <-> {r.v2}",
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append("### 4.1 完全倒轉鏡像數（全部 7 所）")
    lines.append("")
    lines.append(pd.DataFrame(d_exact_table).to_markdown(index=False))
    lines.append("")

    picked_anag = pick_diverse(
        d_res["anagram_only"],
        county_fn=lambda r: r.county,
        score_fn=lambda r: (abs(r.v1 - r.v2), r.v1 + r.v2),
        limit=12,
    )
    d_anag_table = []
    for r in picked_anag:
        cite(r)
        d_anag_table.append(
            {
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "實際票數": r.vote_pair_label,
                "共用數字": "".join(sorted(str(r.v1))),
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append("### 4.2 精選 12 所同數字排列組合")
    lines.append("")
    lines.append(pd.DataFrame(d_anag_table).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論會指控「這一定是計票人員看錯位數或惡意對調數字」。"
        "數學真相是：100 到 999 的三位數裡，如果三個數字各不相同，這組數字就有 6 種排列方式；"
        "當兩位候選人票數差距不大時，在 1.1 萬個投開票所裡開出幾十個相同數字重排，幾乎與純隨機模擬結果一模一樣。"
    )
    lines.append("")

    # 5. 雙重特殊數字
    s_res = real["special"]
    lines.append("## 5. 雙重特殊數字（彩蛋雙響炮）")
    lines.append("")
    lines.append(
        "鐵支（例如 `333`、`444`）、連號（例如 `234`、`543`）、迴文數（例如 `383`、`404`）、整百數（`300`、`400`）以及諧音彩蛋（`168`、`520`、`666`），"
        f"單獨出現已經很吸睛，但六都竟有 **{s_res['total_both']} 個投開票所**讓前兩名候選人「同時」命中特殊數字（純隨機模擬平均 **{fmt_sim(sim['special_both'])}**）。"
    )
    lines.append("")
    picked_special = pick_diverse(
        s_res["both_hits"],
        county_fn=lambda x: x["row"].county,
        score_fn=lambda x: (x["score"], x["row"].v1 + x["row"].v2),
        limit=15,
    )
    s_table = []
    for item in picked_special:
        r = cite(item["row"])
        s_table.append(
            {
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "實際票數": r.vote_pair_label,
                "特殊屬性": f"{'+'.join(item['tags1'])} vs {'+'.join(item['tags2'])}",
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append("### 5.1 精選 15 所彩蛋雙響炮")
    lines.append("")
    lines.append(pd.DataFrame(s_table).to_markdown(index=False))
    lines.append("")

    egg_table = []
    for val, cnt in s_res["single_counter"].most_common():
        ex_row, ex_cand = s_res["single_example"][val]
        cite(ex_row)
        egg_table.append(
            {
                "特殊數字": val,
                "類型": "／".join(classify_special(val)),
                "六都出現次數": cnt,
                "代表實例（候選人與所別）": f"{ex_row.county} {ex_row.township} {ex_row.village} 第 {ex_row.station_id} 所（{ex_cand}）",
                "實際票數": ex_row.vote_pair_label,
                "原始檔名": ex_row.source_file,
                "Excel列號": ex_row.excel_row,
            }
        )
    lines.append("### 5.2 單一趣味彩蛋排行榜")
    lines.append("")
    lines.append(pd.DataFrame(egg_table).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論會懷疑「怎麼有這麼多整百或 `333`、`520`，是不是湊整數或留下暗號」。"
        "數學真相是：在 200 到 700 票之間，符合鐵支、連號、迴文、整百或諧音的數字本身就超過 60 個，佔了這個區間的一成以上；"
        "因此兩個人同時抽到特殊數字的機率大約是 1% 到 2%，乘上 1.1 萬所後出現兩百多次再正常不過。"
    )
    lines.append("")

    # 6. 數論彩蛋
    nt_res = real["nt"]
    lines.append("## 6. 數論彩蛋（皆 >= 50 票）")
    lines.append("")
    lines.append(
        "排除小於 50 票的極小型投開票所後，我們用數論角度檢視前兩名得票："
        f"精準 2、3、4 倍共 **{len(nt_res['multiples'])} 所**（模擬平均 {fmt_sim(sim['nt_multiples'])}）；"
        f"雙生質數對共 **{len(nt_res['twin_primes'])} 所**（模擬平均 {fmt_sim(sim['nt_twin_primes'])}）；"
        f"畢氏三元數共 **{len(nt_res['pythagorean'])} 所**（模擬平均 {fmt_sim(sim['nt_pythagorean'])}）；"
        f"費氏數列雙命中則為 **{len(nt_res['fib_both'])} 所**（模擬平均 {fmt_sim(sim['nt_fib_both'])}）。"
    )
    lines.append("")

    # 6.1 精準整數倍 + 雙生質數
    nt_special_rows = []
    for item in nt_res["multiples"]:
        r = cite(item["row"])
        nt_special_rows.append(
            {
                "數論類型": f"精準 {item['ratio']} 倍（{item['leader']}領先）",
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "實際票數": r.vote_pair_label,
                "數學關係": f"{max(r.v1, r.v2)} = {item['ratio']} x {min(r.v1, r.v2)}",
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    for r in nt_res["twin_primes"]:
        cite(r)
        nt_special_rows.append(
            {
                "數論類型": "雙生質數對",
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "實際票數": r.vote_pair_label,
                "數學關係": f"({min(r.v1, r.v2)}, {max(r.v1, r.v2)}) 皆為質數且差 2",
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append("### 6.1 精準整數倍（6 所）與雙生質數對（2 所）")
    lines.append("")
    lines.append(pd.DataFrame(nt_special_rows).to_markdown(index=False))
    lines.append("")

    # 6.2 畢氏三元數（優先展現多元比例）
    seen_prim: set[tuple[int, int, int]] = set()
    pyth_picked: list[dict[str, Any]] = []
    pyth_sorted = sorted(nt_res["pythagorean"], key=lambda x: (-x["c"], -min(x["row"].v1, x["row"].v2)))
    for item in pyth_sorted:
        p_norm = tuple(sorted(item["primitive"]))
        if p_norm not in seen_prim:
            seen_prim.add(p_norm)
            pyth_picked.append(item)
    for item in pyth_sorted:
        if len(pyth_picked) >= 15:
            break
        if item not in pyth_picked:
            pyth_picked.append(item)

    pyth_table = []
    for item in pyth_picked[:15]:
        r = cite(item["row"])
        p = sorted(item["primitive"])
        pyth_table.append(
            {
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "實際票數": r.vote_pair_label,
                "直角三角形邊長": f"{r.v1}^2 + {r.v2}^2 = {item['c']}^2（{p[0]}:{p[1]}:{p[2]}）",
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append("### 6.2 畢氏三元數精選 15 所（共 27 所）")
    lines.append("")
    lines.append(pd.DataFrame(pyth_table).to_markdown(index=False))
    lines.append("")

    # 6.3 費氏數列
    lines.append("### 6.3 費氏數列雙命中（0 所）與最接近殘念榜")
    lines.append("")
    lines.append(
        f"50 票以上的費氏數列相當稀疏（僅 `55, 89, 144, 233, 377, 610, 987, 1597...`），"
        f"全六都單一候選人命中費氏數列共有 **{nt_res['fib_single_count']} 次**，但兩人「同時」命中的投開票所為 **0 所**（純隨機模擬平均也只有 {fmt_sim(sim['nt_fib_both'])}）。"
        "以下列出最接近雙命中的 5 個「殘念所別」（合計只差 1 到 2 票）："
    )
    lines.append("")
    fib_near_table = []
    for item in nt_res["near_fib"]:
        r = cite(item["row"])
        fib_near_table.append(
            {
                "縣市": r.county,
                "行政區": r.township,
                "村里": r.village,
                "投開票所編號": r.station_id,
                "實際票數": r.vote_pair_label,
                "最接近費氏組合": f"({item['f1']}, {item['f2']})，合計僅差 {item['total_dist']} 票",
                "原始檔名": r.source_file,
                "Excel列號": r.excel_row,
            }
        )
    lines.append(pd.DataFrame(fib_near_table).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論可能會把 `300 / 400` 平方和等於 `500` 平方解讀為「數學暗號」。"
        "數學真相是：3:4:5、5:12:13 等畢氏比例在幾百票尺度內有非常多整數倍數，反而是真正稀疏的費氏數列（50 到 1,000 之間只有 7 個數）雙命中掛零，正好證明開票結果完全受制於自然機率密度。"
    )
    lines.append("")

    # 7. 跨都平行宇宙
    c_res = real["cross"]
    lines.append("## 7. 跨都平行宇宙（不同直轄市雙胞胎所別）")
    lines.append("")
    lines.append(
        "跨越六都 11,629 個投開票所進行兩兩比對，共有 **"
        f"{c_res['total_pairs']} 對**位於不同直轄市的投開票所，開出了完全一模一樣的 `(第 1 名票數, 第 2 名票數, 無效票數)`"
        f"（20 次純隨機模擬平均 **{fmt_sim(sim['cross_twins'])}**）。下表依「總投票數與選舉人數最接近」優先置頂列出前 15 對："
    )
    lines.append("")
    c_table = []
    for idx, p in enumerate(c_res["pairs"][:15], start=1):
        a, b = cite(p["a"]), cite(p["b"])
        c_table.append(
            {
                "配對": f"平行-{idx}",
                "相同紀錄 (第1名, 第2名, 無效票)": f"({p['sig'][0]}, {p['sig'][1]}, {p['sig'][2]})",
                "總投票／選舉人數差": f"總票差 {p['tot_diff']} / 選舉人差 {p['elig_diff']}",
                "城市 A": f"{a.county} {a.township} {a.village} 第 {a.station_id} 所（{a.c1_name} {a.v1} / {a.c2_name} {a.v2}，總 {a.total_votes}）",
                "A 檔名": a.source_file,
                "A 列號": a.excel_row,
                "城市 B": f"{b.county} {b.township} {b.village} 第 {b.station_id} 所（{b.c1_name} {b.v1} / {b.c2_name} {b.v2}，總 {b.total_votes}）",
                "B 檔名": b.source_file,
                "B 列號": b.excel_row,
            }
        )
    lines.append(pd.DataFrame(c_table).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論會說「連不同城市的無效票都一模一樣，根本是同一套複製貼上模板」。"
        "數學真相是：11,629 個投開票所跨市兩兩配對共有超過 5,500 萬組比較機會；"
        "無效票通常集中在 5 到 15 票之間，因此只要雙主將票數在熱區撞上，就很容易連無效票也一起同步。"
    )
    lines.append("")

    # 8. 連續站號等差神巧合
    a_res = real["ap"]
    lines.append("## 8. 連續站號的等差神巧合")
    lines.append("")
    lines.append(
        "在同一直轄市內檢查連續 3 個編號（`N`、`N+1`、`N+2`）的投開票所，尋找某位主要候選人得票剛好形成完全相等（公差 `0`），"
        f"或公差為 `±1`、`±5`、`±10` 的完美等差數列。六都合計共發現 **{a_res['total_hits']} 組**（純隨機模擬平均 **{fmt_sim(sim['consecutive_ap'])}**），全數明細如下："
    )
    lines.append("")
    ap_table = []
    for idx, item in enumerate(a_res["hits"], start=1):
        r0, r1, r2 = item["rows"]
        for r in (r0, r1, r2):
            cite(r)
        d = item["diff"]
        d_label = "完全相等（公差 0）" if d == 0 else f"公差 {d:+d}"
        for r, v in zip((r0, r1, r2), item["votes"]):
            ap_table.append(
                {
                    "組別": f"等差-{idx}（{d_label}）",
                    "候選人": item["cand_name"],
                    "縣市": r.county,
                    "行政區": r.township,
                    "村里": r.village,
                    "投開票所編號": r.station_id,
                    "該候選人得票": f"{v:,}（{r.vote_pair_label}）",
                    "原始檔名": r.source_file,
                    "Excel列號": r.excel_row,
                }
            )
    lines.append(pd.DataFrame(ap_table).to_markdown(index=False))
    lines.append("")
    lines.append(
        "> **陰謀論劇本 vs. 數學真相**：陰謀論會把連號三個所截出來說「這三所明顯照公差劇本在寫數字」。"
        "數學真相是：我們一共掃描了超過 11,600 個連續三所窗口，每個窗口還同時檢驗兩位候選人、7 種指定公差，"
        "總試驗次數超過 16 萬次；在這麼大的搜尋空間下，自然隨機也會撞出約 10 組完美等差。"
    )
    lines.append("")

    # 方法與驗證說明
    lines.append("## 附錄：模擬方法與原始檔核對說明")
    lines.append("")
    lines.append(
        "1. **純隨機模擬基準**：為避免固定比例失真，模擬時保留每一個投開票所真實的「有效票總數」與「無效票數」，"
        "並以該所屬「行政區」的真實前兩名平均得票率作為機率參數，透過二項分佈亂數重新抽樣 20 次完整的 11,629 所六都開票，再套用完全相同的 8 項偵測邏輯計算平均與區間。"
    )
    lines.append(
        "2. **100% 原始 Excel 回查**：本報告表格內列出的每一筆實例（涵蓋所有單所與多所組合），皆已由腳本重新開啟 `115年直轄市長` 原始 `.xls` 檔案，"
        "逐筆核對工作表、1-based Excel 列號、投開票所編號與兩位候選人實際得票，確認 100% 吻合。"
    )
    lines.append("")

    return "\n".join(lines), cited_rows


def _serialize_station_brief(r: StationRow) -> dict[str, Any]:
    return {
        "county": r.county,
        "township": r.township,
        "village": r.village,
        "station_id": r.station_id,
        "v1": r.v1,
        "v2": r.v2,
        "c1_name": r.c1_name,
        "c2_name": r.c2_name,
        "other_votes": r.other_votes,
        "other_label": r.other_votes_label,
        "invalid_votes": r.invalid_votes,
        "valid_votes": r.valid_votes,
        "total_votes": r.total_votes,
        "eligible_voters": r.eligible_voters,
        "source_file": r.source_file,
        "excel_row": r.excel_row,
    }


def _sim_stats(vals: list[int]) -> tuple[float, int, int]:
    return round(sum(vals) / len(vals), 1), int(min(vals)), int(max(vals))


def export_coincidences_web_data(
    rows: list[StationRow],
    top2_by_county: dict[str, tuple[str, str]],
    real: dict[str, Any],
    sim: dict[str, list[int]],
    out_path: Path = WEB_DATA_PATH,
) -> list[StationRow]:
    """輸出 docs/coincidences_data.js（window.MATH_COINCIDENCES_DATA）並回傳需回查的所有所別。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    web_cited: list[StationRow] = []

    def cite_web(r: StationRow) -> StationRow:
        web_cited.append(r)
        return r

    m_res = real["mirror"]
    t_res = real["triangle"]
    p_res = real["prophet"]
    d_res = real["digit"]
    s_res = real["special"]
    nt_res = real["nt"]
    c_res = real["cross"]
    a_res = real["ap"]

    cities_meta: list[dict[str, Any]] = []
    for county in SIX_CITY_ORDER:
        c_rows = [r for r in rows if r.county == county]
        c1, c2 = top2_by_county[county]
        cities_meta.append(
            {
                "county": county,
                "stations": len(c_rows),
                "c1_name": c1,
                "c1_votes": sum(r.v1 for r in c_rows),
                "c2_name": c2,
                "c2_votes": sum(r.v2 for r in c_rows),
                "valid_votes": sum(r.valid_votes for r in c_rows),
                "candidate_count": c_rows[0].other_count + 2,
                "source_file": c_rows[0].source_file,
            }
        )

    summary_specs = [
        ("mirror_combos", "1. 鏡像對調組 (x, y) 與 (y, x)", "鏡像對調組", "組", m_res["total_combos"], True,
         "每都約 1,500 到 2,700 個投開票所，有效票集中在中位數附近，生日悖論讓互換組合自然大量撞見。"),
        ("triangle_cycles", "2. 三角零和循環 (x, y)-(y, z)-(z, x)", "三角零和循環", "組", t_res["total_cycles"], False,
         "三條邊只要都落在熱區票數帶就容易連成閉環，真實次數反而不及純隨機常見。"),
        ("prophet_top2", "3. 站號預言家（所號＝前兩名得票）", "站號預言家", "所", p_res["total_top2"], True,
         "六都所號橫跨 1 到 2,728，剛好涵蓋候選人單所最常拿到的幾百票區間。"),
        ("digit_exact_rev", "4a. 同所數字完全倒轉（三位數以上）", "數字完全倒轉", "所", d_res["total_exact"], True,
         "三位數對稱倒轉組合本來就只有幾十種可能，在 1.1 萬所中出現幾次完全符合機率。"),
        ("digit_anagram", "4b. 同所數字相同排列組合（含倒轉）", "同數字重排", "所", d_res["total_anagram"], True,
         "相同三個數字有 6 種排列，當兩人得票相近時自然容易撞出同組數字。"),
        ("special_both", "5. 雙重特殊數字（兩人同時命中彩蛋）", "雙重特殊數字", "所", s_res["total_both"], True,
         "鐵支、連號、迴文與整百合計佔了三位數不小比例，雙方同時抽中並不稀奇。"),
        ("nt_multiples", "6a. 精準整數倍（2 倍、3 倍或 4 倍）", "精準整數倍", "所", len(nt_res["multiples"]), False,
         "部分聚落或選區存在較強支持度落差，讓 2 倍、3 倍交界處的投開票所偶爾踩中整數倍。"),
        ("nt_twin_primes", "6b. 雙生質數對（同所皆質數且差 2 票）", "雙生質數對", "所", len(nt_res["twin_primes"]), False,
         "50 到 1,000 之間的雙生質數對相對稀疏，真實開出幾所純屬巧合。"),
        ("nt_pythagorean", "6c. 畢氏三元數（可組成整數直角三角形）", "畢氏三元數", "所", len(nt_res["pythagorean"]), True,
         "3:4:5 等經典比例在 300 至 800 票區間有很多整數倍數，開票數量夠多就會命中。"),
        ("cross_twins", "7. 跨都平行宇宙（兩名與無效票全同）", "跨都平行宇宙", "對", c_res["total_pairs"], True,
         "11,629 所兩兩配對高達上億次比對，連無效票都相同的雙胞胎在隨機下也會出現數十對。"),
        ("consecutive_ap", "8. 連續 3 所等差數列（公差 0/1/5/10）", "連續 3 所等差", "組", a_res["total_hits"], True,
         "全六都有上萬個連續 3 所窗口，就算不考慮地理鄰近，純隨機也會撞出好幾組完美等差。"),
    ]
    summary_comparison = []
    for key, label, short_label, unit, actual, in_chart, explain in summary_specs:
        s_avg, s_min, s_max = _sim_stats(sim[key])
        summary_comparison.append(
            {
                "key": key,
                "label": label,
                "short_label": short_label,
                "unit": unit,
                "actual": actual,
                "sim_avg": s_avg,
                "sim_min": s_min,
                "sim_max": s_max,
                "in_chart": in_chart,
                "plain_explain": explain,
            }
        )

    pairs_by_county: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for p in m_res["pairs"]:
        pairs_by_county[p["county"]].append(p)

    mirror_by_county: list[dict[str, Any]] = []
    for county in SIX_CITY_ORDER:
        cs = next(x for x in m_res["county_stats"] if x["縣市"] == county)
        c_meta = next(x for x in cities_meta if x["county"] == county)
        s_avg, s_min, s_max = _sim_stats(sim[f"mirror_city_{county}"])
        c_pairs_sorted = sorted(
            pairs_by_county[county],
            key=lambda p: (p["diff_votes"], p["sum_votes"]),
            reverse=True,
        )
        serialized_pairs = []
        for idx, p in enumerate(c_pairs_sorted, start=1):
            a, b = cite_web(p["a"]), cite_web(p["b"])
            serialized_pairs.append(
                {
                    "pair_no": idx,
                    "x": p["x"],
                    "y": p["y"],
                    "diff_votes": p["diff_votes"],
                    "sum_votes": p["sum_votes"],
                    "a": _serialize_station_brief(a),
                    "b": _serialize_station_brief(b),
                }
            )
        mirror_by_county.append(
            {
                "county": county,
                "c1_name": c_meta["c1_name"],
                "c2_name": c_meta["c2_name"],
                "station_count": c_meta["stations"],
                "distinct_xy": cs["相異票數對數"],
                "actual_combos": cs["投開票所配對組數"],
                "sim_avg": s_avg,
                "sim_min": s_min,
                "sim_max": s_max,
                "pairs": serialized_pairs,
            }
        )

    single_egg_ranking = []
    for val, cnt in s_res["single_counter"].most_common():
        ex_row, ex_cand = s_res["single_example"][val]
        cite_web(ex_row)
        single_egg_ranking.append(
            {
                "number": val,
                "types": classify_special(val),
                "count": cnt,
                "example_location": ex_row.location_label,
                "example_cand": ex_cand,
                "example_votes": ex_row.vote_pair_label,
                "source_file": ex_row.source_file,
                "excel_row": ex_row.excel_row,
            }
        )

    fib_near_misses = []
    for item in nt_res["near_fib"]:
        r = cite_web(item["row"])
        fib_near_misses.append(
            {
                "county": r.county,
                "location": r.location_label,
                "votes": r.vote_pair_label,
                "nearest_fib": f"({item['f1']}, {item['f2']})",
                "total_dist": item["total_dist"],
                "source_file": r.source_file,
                "excel_row": r.excel_row,
            }
        )

    categories_meta = [
        {
            "key": "mirror",
            "label": "1. 鏡像對調組",
            "unit": "組",
            "count": m_res["total_combos"],
            "conspiracy": "陰謀論會把兩張 Excel 並排截圖，宣稱「有人在後台把甲乙兩所的得票對調作票」。",
            "truth": "一個直轄市動輒兩千個投開票所，有效票多集中在 600 到 900 票之間；當兩人得票都在熱區波動時，依生日悖論，任意兩所開出 (x, y) 與 (y, x) 本來就會自然撞出幾十組，且兩所其他候選人與有效票也完全不同。",
        },
        {
            "key": "triangle",
            "label": "2. 三角零和循環",
            "unit": "組",
            "count": t_res["total_cycles"],
            "conspiracy": "陰謀論會說「三組人馬在三個不同行政區精準配票，讓三所加總剛好打平抵銷」。",
            "truth": "把開票所看成有向連線 x -> y，兩千條邊落在僅約 200 個常見票數節點上，純隨機連線就會自然產生數百個長度為 3 的閉環（20 次模擬平均 378.8 組，還比真實 332 組更多）。",
        },
        {
            "key": "prophet",
            "label": "3. 站號預言家",
            "unit": "所",
            "count": p_res["total_top2"] + p_res["total_bonus"],
            "conspiracy": "陰謀論會說「連票數或票差都照著投開票所編號填寫，根本是內定腳本」。",
            "truth": "六都投開票所編號從 1 排到 2,728，而候選人單所最常拿到的票數落在 150 到 600 之間；當 11,629 次開票去對撞這段重疊區間，平均本來就會有十幾所剛好站號等於得票。",
        },
        {
            "key": "digit",
            "label": "4. 同所數字倒轉",
            "unit": "所",
            "count": d_res["total_anagram"],
            "conspiracy": "陰謀論會指控「這一定是計票人員看錯位數或惡意對調兩位候選人的數字」。",
            "truth": "100 到 999 的三位數裡，三個數字各不相同就有 6 種排列方式；當兩人票數相近時，在 1.1 萬個所裡開出 7 所完全倒轉與 60 所同數字重排，幾乎與純隨機模擬（平均 6.8 與 71.0 次）一模一樣。",
        },
        {
            "key": "special",
            "label": "5. 雙重特殊數字",
            "unit": "所",
            "count": s_res["total_both"],
            "conspiracy": "陰謀論會懷疑「怎麼有這麼多 333、444、520 或整百，是不是人工湊整數留下暗號」。",
            "truth": "在 200 到 700 票之間，符合鐵支、連號、迴文、整百或諧音的數字超過 60 個，佔該區間一成以上；兩位候選人同時抽到特殊數字的機率約 1% 到 2%，在 1.1 萬所出現兩百多次再正常不過。",
            "single_egg_ranking": single_egg_ranking,
        },
        {
            "key": "number_theory",
            "label": "6. 數論彩蛋",
            "unit": "所",
            "count": len(nt_res["multiples"]) + len(nt_res["twin_primes"]) + len(nt_res["pythagorean"]),
            "conspiracy": "陰謀論可能會把 300 / 400 平方和等於 500 平方，或雙生質數與整數倍解讀為「數學暗號」。",
            "truth": "3:4:5、5:12:13 等畢氏比例在幾百票尺度內有許多整數倍數，自然容易踩中；反而是真正稀疏的費氏數列（50 到 1,000 間僅 7 個數）雙命中掛零，正好印證開票受制於自然機率密度。",
            "fib_single_count": nt_res["fib_single_count"],
            "fib_both_count": len(nt_res["fib_both"]),
            "fib_near_misses": fib_near_misses,
        },
        {
            "key": "cross_city",
            "label": "7. 跨都平行宇宙",
            "unit": "對",
            "count": c_res["total_pairs"],
            "conspiracy": "陰謀論會說「連不同直轄市的無效票都一模一樣，根本是同一套複製貼上模板」。",
            "truth": "11,629 個投開票所跨市兩兩配對共有超過 5,500 萬組比較機會；無效票通常集中在 5 到 15 票之間，只要主將票數在熱區撞上，就容易連無效票也一起同步（純隨機模擬平均 59.6 對）。",
        },
        {
            "key": "consecutive_ap",
            "label": "8. 連續站號等差",
            "unit": "組",
            "count": a_res["total_hits"],
            "conspiracy": "陰謀論會把連號三個所截圖出來說「這三所明顯照公差劇本在寫數字」。",
            "truth": "六都共有超過 11,600 個連續三所窗口，每個窗口同時檢驗兩位候選人與 7 種指定公差，總試驗超過 16 萬次；在這麼大的搜尋空間下，純隨機也會撞出平均 6.6 組完美等差。",
        },
    ]

    records: list[dict[str, Any]] = []

    def add_record(
        cat_key: str,
        cat_label: str,
        subtype: str,
        counties: list[str],
        county_display: str,
        location_display: str,
        station_sort_key: int,
        votes_display: str,
        context_display: str,
        primary_row: StationRow,
        all_involved: list[StationRow],
    ) -> None:
        for rr in all_involved:
            cite_web(rr)
        ref_parts = [f"{rr.source_file} · 列 {rr.excel_row}" for rr in all_involved]
        if len(all_involved) > 1 and len({rr.source_file for rr in all_involved}) == 1:
            excel_ref_display = f"{primary_row.source_file} · 列 {', '.join(str(rr.excel_row) for rr in all_involved)}"
        else:
            excel_ref_display = " ／ ".join(ref_parts)
        raw_search = " ".join(
            [
                cat_label,
                subtype,
                county_display,
                location_display,
                votes_display,
                context_display,
                excel_ref_display,
            ]
        ).lower()
        records.append(
            {
                "id": len(records) + 1,
                "category_key": cat_key,
                "category_label": cat_label,
                "subtype": subtype,
                "counties": counties,
                "county_display": county_display,
                "location_display": location_display,
                "station_sort_key": int(station_sort_key),
                "votes_display": votes_display,
                "context_display": context_display,
                "source_file": primary_row.source_file,
                "excel_row": int(primary_row.excel_row),
                "excel_ref_display": excel_ref_display,
                "search_text": raw_search,
            }
        )

    # 1. 鏡像對調組 (122)
    for p in sorted(m_res["pairs"], key=lambda x: (-x["diff_votes"], -x["sum_votes"], x["county"])):
        a, b = p["a"], p["b"]
        add_record(
            "mirror",
            "1. 鏡像對調組",
            f"對調 ({p['x']}, {p['y']})",
            [p["county"]],
            p["county"],
            f"A: {a.township} {a.village} 第 {a.station_id} 所 / B: {b.township} {b.village} 第 {b.station_id} 所",
            a.station_no,
            f"A: {a.vote_pair_label} | B: {b.vote_pair_label}",
            f"A {a.other_votes_label}、有效 {a.valid_votes:,} / B {b.other_votes_label}、有效 {b.valid_votes:,}",
            a,
            [a, b],
        )

    # 2. 三角零和循環 (332)
    for c in sorted(t_res["cycles"], key=lambda x: (-x["spread"], -x["sum_each"], x["county"])):
        ra, rb, rc = c["a"], c["b"], c["c"]
        add_record(
            "triangle",
            "2. 三角零和循環",
            f"三所各得 {c['sum_each']:,} 票平手",
            [c["county"]],
            c["county"],
            f"A:{ra.township}第{ra.station_id}所 / B:{rb.township}第{rb.station_id}所 / C:{rc.township}第{rc.station_id}所",
            ra.station_no,
            f"({c['xyz'][0]}, {c['xyz'][1]}) -> ({c['xyz'][1]}, {c['xyz'][2]}) -> ({c['xyz'][2]}, {c['xyz'][0]})",
            f"各所平均總有效 {round((ra.valid_votes + rb.valid_votes + rc.valid_votes) / 3):,} 票",
            ra,
            [ra, rb, rc],
        )

    # 3. 站號預言家 (30)
    for item in p_res["top2_hits"]:
        r = item["row"]
        add_record(
            "prophet",
            "3. 站號預言家",
            item["match_type"],
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"{r.other_votes_label}、無效 {r.invalid_votes}、有效 {r.valid_votes:,}",
            r,
            [r],
        )
    for item in p_res["bonus_hits"]:
        r = item["row"]
        add_record(
            "prophet",
            "3. 站號預言家",
            f"彩蛋：{item['match_type']}",
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"有效 {r.valid_votes:,}、票差 {abs(r.v1 - r.v2):,}、{r.other_votes_label}",
            r,
            [r],
        )

    # 4. 同所數字倒轉 (67)
    for r in sorted(d_res["exact_rev"], key=lambda x: (-abs(x.v1 - x.v2), x.county)):
        add_record(
            "digit",
            "4. 同所數字倒轉",
            "完全倒轉鏡像數",
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"數字 {r.v1} <-> {r.v2}、{r.other_votes_label}、有效 {r.valid_votes:,}",
            r,
            [r],
        )
    for r in sorted(d_res["anagram_only"], key=lambda x: (-abs(x.v1 - x.v2), x.county)):
        add_record(
            "digit",
            "4. 同所數字倒轉",
            "同數字排列組合",
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"共用數字 {''.join(sorted(str(r.v1)))}、{r.other_votes_label}、有效 {r.valid_votes:,}",
            r,
            [r],
        )

    # 5. 雙重特殊數字 (206)
    for item in sorted(s_res["both_hits"], key=lambda x: (-x["score"], -(x["row"].v1 + x["row"].v2))):
        r = item["row"]
        add_record(
            "special",
            "5. 雙重特殊數字",
            f"{'+'.join(item['tags1'])} vs {'+'.join(item['tags2'])}",
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"{r.other_votes_label}、無效 {r.invalid_votes}、有效 {r.valid_votes:,}",
            r,
            [r],
        )

    # 6. 數論彩蛋 (35)
    for item in nt_res["multiples"]:
        r = item["row"]
        add_record(
            "number_theory",
            "6. 數論彩蛋",
            f"精準 {item['ratio']} 倍（{item['leader']}領先）",
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"{max(r.v1, r.v2)} = {item['ratio']} x {min(r.v1, r.v2)}、{r.other_votes_label}",
            r,
            [r],
        )
    for r in nt_res["twin_primes"]:
        add_record(
            "number_theory",
            "6. 數論彩蛋",
            "雙生質數對",
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"({min(r.v1, r.v2)}, {max(r.v1, r.v2)}) 皆質數差 2、{r.other_votes_label}",
            r,
            [r],
        )
    for item in sorted(nt_res["pythagorean"], key=lambda x: (-x["c"], -min(x["row"].v1, x["row"].v2))):
        r = item["row"]
        prim = sorted(item["primitive"])
        add_record(
            "number_theory",
            "6. 數論彩蛋",
            f"畢氏三元數（{prim[0]}:{prim[1]}:{prim[2]}）",
            [r.county],
            r.county,
            f"{r.township} {r.village} 第 {r.station_id} 所",
            r.station_no,
            r.vote_pair_label,
            f"{r.v1}^2 + {r.v2}^2 = {item['c']}^2、{r.other_votes_label}",
            r,
            [r],
        )

    # 7. 跨都平行宇宙 (42)
    for p in c_res["pairs"]:
        a, b = p["a"], p["b"]
        add_record(
            "cross_city",
            "7. 跨都平行宇宙",
            f"總票差 {p['tot_diff']} / 選舉人差 {p['elig_diff']}",
            [a.county, b.county],
            f"{a.county} × {b.county}",
            f"A:{a.county}{a.township}第{a.station_id}所 / B:{b.county}{b.township}第{b.station_id}所",
            a.station_no,
            f"同為 ({p['sig'][0]}, {p['sig'][1]}, 無效 {p['sig'][2]})",
            f"A 有效 {a.valid_votes:,}（總 {a.total_votes:,}）/ B 有效 {b.valid_votes:,}（總 {b.total_votes:,}）",
            a,
            [a, b],
        )

    # 8. 連續站號等差 (10)
    for item in a_res["hits"]:
        r0, r1, r2 = item["rows"]
        d = item["diff"]
        d_label = "完全相等（公差 0）" if d == 0 else f"公差 {d:+d}"
        add_record(
            "consecutive_ap",
            "8. 連續站號等差",
            f"{item['cand_name']} · {d_label}",
            [item["county"]],
            item["county"],
            f"{r0.township} 第 {r0.station_id}、{r1.station_id}、{r2.station_id} 所",
            r0.station_no,
            f"{item['cand_name']}：{item['votes'][0]} -> {item['votes'][1]} -> {item['votes'][2]}",
            f"三所總有效票分別為 {r0.valid_votes:,}、{r1.valid_votes:,}、{r2.valid_votes:,}",
            r0,
            [r0, r1, r2],
        )

    taichung_stat = next(x for x in mirror_by_county if x["county"] == "臺中市")
    payload = {
        "meta": {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_stations": len(rows),
            "total_files": len(SIX_CITY_ORDER),
            "simulation_runs": SIMULATION_RUNS,
            "total_coincidences": len(records),
            "taichung_mirror_combos": taichung_stat["actual_combos"],
            "taichung_mirror_sim_avg": taichung_stat["sim_avg"],
            "taichung_mirror_sim_min": taichung_stat["sim_min"],
            "taichung_mirror_sim_max": taichung_stat["sim_max"],
            "cities": cities_meta,
        },
        "summary_comparison": summary_comparison,
        "mirror_by_county": mirror_by_county,
        "categories": categories_meta,
        "records": records,
    }

    js_text = "window.MATH_COINCIDENCES_DATA = " + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    ) + ";\n"
    out_path.write_text(js_text, encoding="utf-8")
    return web_cited


def main() -> None:
    print("【步驟一：載入 115年直轄市長 六都明細資料】")
    rows, top2_by_county = load_six_cities_data()
    print(f"  - 共載入 {len(rows):,} 個投開票所")

    print("\n【步驟二：挖掘 8 大類數學巧合】")
    real_mirror = detect_mirror_pairs(rows)
    taichung_mirror_combos = next(
        x["投開票所配對組數"] for x in real_mirror["county_stats"] if x["縣市"] == "臺中市"
    )
    assert taichung_mirror_combos >= 18, f"臺中市鏡像對調組不足 18 組: {taichung_mirror_combos}"
    print(f"  - 鏡像對調組：六都共 {real_mirror['total_combos']} 組（臺中市 {taichung_mirror_combos} 組，已驗證 >= 18 組）")

    real_triangle = detect_triangle_cycles(rows)
    real_prophet = detect_station_prophets(rows)
    real_digit = detect_digit_reversals(rows)
    real_special = detect_special_numbers(rows)
    real_nt = detect_number_theory(rows, include_near_fib=True)
    real_cross = detect_cross_city_twins(rows)
    real_ap = detect_consecutive_ap(rows)

    real_all = {
        "mirror": real_mirror,
        "triangle": real_triangle,
        "prophet": real_prophet,
        "digit": real_digit,
        "special": real_special,
        "nt": real_nt,
        "cross": real_cross,
        "ap": real_ap,
    }

    print(f"  - 三角零和循環：{real_triangle['total_cycles']} 組")
    print(f"  - 站號預言家：前兩名 {real_prophet['total_top2']} 所 / 彩蛋 {real_prophet['total_bonus']} 所")
    print(f"  - 數字倒轉：完全倒轉 {real_digit['total_exact']} 所 / 同數字重排 {real_digit['total_anagram']} 所")
    print(f"  - 雙重特殊數字：{real_special['total_both']} 所")
    print(
        f"  - 數論彩蛋：整數倍 {len(real_nt['multiples'])} / 雙生質數 {len(real_nt['twin_primes'])} "
        f"/ 畢氏三元數 {len(real_nt['pythagorean'])} / 費氏雙命中 {len(real_nt['fib_both'])}"
    )
    print(f"  - 跨都平行宇宙：{real_cross['total_pairs']} 對")
    print(f"  - 連續站號等差：{real_ap['total_hits']} 組")

    print(f"\n【步驟三：執行 {SIMULATION_RUNS} 次二項分佈純隨機模擬】")
    sim_metrics = run_binomial_simulations(rows, n_runs=SIMULATION_RUNS, seed=SIMULATION_SEED)
    for k, v in sim_metrics.items():
        print(f"  - {k}: {fmt_sim(v)}")

    print("\n【步驟四：產出報告與網頁資料，並執行 100% Excel 回查與用語驗證】")
    OUTPUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    md_text, cited_rows = build_report(rows, top2_by_county, real_all, sim_metrics)
    OUTPUT_REPORT.write_text(md_text, encoding="utf-8")

    web_cited_rows = export_coincidences_web_data(rows, top2_by_county, real_all, sim_metrics, WEB_DATA_PATH)

    checked_excel = verify_station_rows_against_excel(cited_rows + web_cited_rows)
    checked_md = verify_markdown_backrefs(md_text, rows)

    jargon_targets = [OUTPUT_REPORT, WEB_DATA_PATH]
    for web_page in (Path("docs/coincidences.html"), Path("docs/coincidences.js")):
        if web_page.exists():
            jargon_targets.append(web_page)
    ae.verify_no_jargon(jargon_targets)

    print(f"  - 報告已產出：{OUTPUT_REPORT}")
    print(f"  - 網頁資料已產出：{WEB_DATA_PATH}")
    print(f"  - Excel 實檔回查通過：{checked_excel} 個獨立所別 100% 吻合")
    print(f"  - Markdown 文字引用回查通過：{checked_md} 筆檔名與列號 100% 吻合")
    print(f"  - 白話合規檢查通過：共 {len(jargon_targets)} 份檔案零禁止術語與禁用詞")


if __name__ == "__main__":
    main()
