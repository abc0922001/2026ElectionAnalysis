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
"""115年全台各政黨村里票倉彙整與壓縮資料產出腳本。

重用 audit_elections.py 的解析契約，讀取 22 縣市長（22 檔）與 22 縣市議員（22 檔）
共 44 個公開明細檔，對照官方 縣表11-*.xls 完成雙軌道 0 誤差對帳與 100% Excel 列號回查，
並以字典索引壓縮格式產出 docs/strongholds_data.js（支援 file:// 免 CORS 開啟）。

執行方式：
    uv run mine_strongholds.py
"""

from __future__ import annotations

import json
import random
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

import xlrd

import audit_elections as ae


DOCS_STRONGHOLDS_DATA_PATH = ae.DOCS_DIR / "strongholds_data.js"
DOCS_STRONGHOLDS_HTML_PATH = ae.DOCS_DIR / "strongholds.html"
DOCS_STRONGHOLDS_JS_PATH = ae.DOCS_DIR / "strongholds.js"

CANONICAL_COUNTY_ORDER = [
    "臺北市",
    "新北市",
    "桃園市",
    "臺中市",
    "臺南市",
    "高雄市",
    "基隆市",
    "新竹市",
    "嘉義市",
    "新竹縣",
    "苗栗縣",
    "彰化縣",
    "南投縣",
    "雲林縣",
    "嘉義縣",
    "屏東縣",
    "宜蘭縣",
    "花蓮縣",
    "臺東縣",
    "澎湖縣",
    "金門縣",
    "連江縣",
]

PRIORITY_PARTY_ORDER = [
    "中國國民黨",
    "民主進步黨",
    "台灣民眾黨",
    "無黨籍",
    "時代力量",
    "社會民主黨",
    "小民參政歐巴桑聯盟",
    "台灣基進",
    "新黨",
    "親民黨",
    "勞動黨",
    "台聯黨",
    "台灣綠黨",
]

EXTRA_FORBIDDEN_TERMS = [
    "分佈",
    "全量",
    "模板",
    "內定腳本",
    "窗口",
    "後台",
]


def normalize_party_name(party: str) -> str:
    p = ae.clean_text(party)
    if not p or p == "無":
        return "無黨籍"
    return p


def format_row_range(excel_rows: list[int]) -> str:
    uniq = sorted(set(int(x) for x in excel_rows))
    if not uniq:
        return ""
    if len(uniq) == 1:
        return f"列 {uniq[0]}"
    if uniq[-1] - uniq[0] + 1 == len(uniq):
        return f"列 {uniq[0]}–{uniq[-1]}"
    if len(uniq) <= 4:
        return "列 " + ", ".join(str(x) for x in uniq)
    return f"列 {uniq[0]}–{uniq[-1]}（共 {len(uniq)} 列）"


def load_bundles_for_strongholds() -> tuple[list[ae.CategoryBundle], list[ae.CategoryBundle]]:
    all_bundles = ae.discover_all_categories()
    mayor_bundles = [b for b in all_bundles if b.config.label in ("直轄市長", "縣市長")]
    councilor_bundles = [b for b in all_bundles if b.config.label in ("直轄市議員", "縣市議員")]
    for b in mayor_bundles + councilor_bundles:
        for f in b.main_files:
            b.datasets.extend(ae.parse_election_file(b.config, f))
    return mayor_bundles, councilor_bundles


def reconcile_with_ref11(
    bundles: list[ae.CategoryBundle],
    track_label: str,
    county_valid_totals: dict[str, int],
    county_party_totals: dict[str, dict[str, int]],
) -> None:
    """將彙整後的縣市有效票與政黨票數，逐縣市與官方 縣表11-*.xls 強制核對（0 誤差）。"""
    ref_county_total: dict[str, int] = defaultdict(int)
    ref_county_party: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for b in bundles:
        allowed = {ds.county for ds in b.datasets}
        ref11 = ae.parse_ref11_by_mode(b.ref11_file, b.config.ref11_mode, allowed)
        for county, dist_map in ref11.items():
            for _dkey, cand_map in dist_map.items():
                for _no, (_name, party, votes) in cand_map.items():
                    p_norm = normalize_party_name(party)
                    ref_county_total[county] += int(votes)
                    ref_county_party[county][p_norm] += int(votes)

    for county in CANONICAL_COUNTY_ORDER:
        got_total = county_valid_totals.get(county, 0)
        exp_total = ref_county_total.get(county, 0)
        if got_total != exp_total:
            raise AssertionError(
                f"{track_label} {county} 有效票與縣表11不符：彙整={got_total:,} vs 縣表11={exp_total:,}"
            )
        all_parties = set(county_party_totals.get(county, {}).keys()) | set(
            ref_county_party.get(county, {}).keys()
        )
        for party in all_parties:
            gp = county_party_totals.get(county, {}).get(party, 0)
            ep = ref_county_party.get(county, {}).get(party, 0)
            if gp != ep:
                raise AssertionError(
                    f"{track_label} {county} {party} 得票與縣表11不符：彙整={gp:,} vs 縣表11={ep:,}"
                )


def verify_excel_backrefs(checks: list[dict[str, Any]]) -> int:
    """抽樣與極端榜單 100% 實際開啟原始 .xls 以 xlrd 核對 station_id 與 valid_votes。"""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen: set[tuple[str, str, int]] = set()
    for chk in checks:
        key = (chk["source_path"], chk["sheet_name"], chk["excel_row"])
        if key in seen:
            continue
        seen.add(key)
        grouped[chk["source_path"]].append(chk)

    verified = 0
    for src_path, items in grouped.items():
        wb = xlrd.open_workbook(src_path, formatting_info=False)
        for item in items:
            sh = wb.sheet_by_name(item["sheet_name"])
            r_idx = item["excel_row"] - 1
            if r_idx < 0 or r_idx >= sh.nrows:
                raise AssertionError(
                    f"Excel 列號越界：{item['source_file']} | {item['sheet_name']} | 列 {item['excel_row']}"
                )
            _hdr_row, col_map = ae._locate_sheet_header(sh, has_admin_col=True)
            actual_sid = ae.normalize_station_id(sh.cell_value(r_idx, 2))
            actual_valid = ae.clean_int(sh.cell_value(r_idx, col_map["valid_votes"]))
            if actual_sid != item["station_id"]:
                raise AssertionError(
                    f"投開票所編號不符：{item['source_file']} {item['sheet_name']} 列 {item['excel_row']} "
                    f"預期 {item['station_id']} 實得 {actual_sid}"
                )
            if actual_valid != item["valid_votes"]:
                raise AssertionError(
                    f"有效票數不符：{item['source_file']} {item['sheet_name']} 列 {item['excel_row']} "
                    f"預期 {item['valid_votes']} 實得 {actual_valid}"
                )
            verified += 1
    return verified


def check_taiwan_terminology_and_jargon(paths: list[Path]) -> None:
    existing = [p for p in paths if p.exists()]
    if existing:
        ae.verify_no_jargon(existing)
    for p in existing:
        text = p.read_text(encoding="utf-8")
        hits = [term for term in EXTRA_FORBIDDEN_TERMS if term in text]
        if hits:
            raise ValueError(f"檔案 {p} 出現非台灣在地慣用詞或禁詞：{hits}")


def build_strongholds_data() -> dict[str, Any]:
    mayor_bundles, councilor_bundles = load_bundles_for_strongholds()
    county_rank = {c: i for i, c in enumerate(CANONICAL_COUNTY_ORDER)}

    # 1. Track A (市長) 解析並建立 18,248 所 -> 7,770 標準村里主表
    station_to_village: dict[tuple[str, str], tuple[str, str]] = {}
    mayor_agg: dict[tuple[str, str, str], dict[str, Any]] = {}
    mayor_county_valid: dict[str, int] = defaultdict(int)
    mayor_county_party_votes: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    mayor_county_party_cands: dict[str, dict[str, list[tuple[str, int]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    party_global_votes: dict[str, int] = defaultdict(int)
    mayor_sample_pool: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)

    for b in mayor_bundles:
        for ds in b.datasets:
            df = ds.stations_df
            county = ds.county
            for c in ds.active_candidates:
                p_norm = normalize_party_name(c.party)
                cand_votes = int(df[c.col_key].sum())
                mayor_county_party_cands[county][p_norm].append((c.name, cand_votes))

            for row in df.to_dict(orient="records"):
                sid = str(row["station_id"])
                tw = str(row["township"])
                vil = str(row["village"])
                vkey = (county, tw, vil)
                station_to_village[(county, sid)] = (tw, vil)

                valid_v = int(row["valid_votes"])
                mayor_county_valid[county] += valid_v

                if vkey not in mayor_agg:
                    mayor_agg[vkey] = {
                        "valid": 0,
                        "stations": 0,
                        "file": ds.source_file,
                        "path": ds.source_path,
                        "sheet": ds.sheet_name,
                        "rows": [],
                        "party_votes": defaultdict(int),
                    }
                rec = mayor_agg[vkey]
                rec["valid"] += valid_v
                rec["stations"] += 1
                rec["rows"].append(int(row["excel_row"]))

                mayor_sample_pool[vkey].append(
                    {
                        "source_file": ds.source_file,
                        "source_path": ds.source_path,
                        "sheet_name": ds.sheet_name,
                        "excel_row": int(row["excel_row"]),
                        "station_id": sid,
                        "valid_votes": valid_v,
                    }
                )

                for c in ds.active_candidates:
                    p_norm = normalize_party_name(c.party)
                    cv = int(row[c.col_key])
                    if cv > 0:
                        rec["party_votes"][p_norm] += cv
                        mayor_county_party_votes[county][p_norm] += cv
                        party_global_votes[p_norm] += cv

    if len(station_to_village) != 18248:
        raise AssertionError(f"預期 18,248 個投開票所，實際 {len(station_to_village)}")
    if len(mayor_agg) != 7770:
        raise AssertionError(f"預期 7,770 個標準村里，實際 {len(mayor_agg)}")

    reconcile_with_ref11(mayor_bundles, "軌道A(縣市長)", mayor_county_valid, mayor_county_party_votes)

    # 2. Track B (議員政黨加總) 透過 (county, station_id) 歸併至標準 7,770 村里
    councilor_agg: dict[tuple[str, str, str], dict[str, Any]] = {
        vkey: {
            "valid": 0,
            "file": mayor_agg[vkey]["file"].replace("直轄市長", "直轄市議員").replace("縣市長", "縣市議員"),
            "sheet_rows": defaultdict(list),
            "sheet_valid": defaultdict(int),
            "party_votes": defaultdict(int),
        }
        for vkey in mayor_agg
    }
    councilor_county_valid: dict[str, int] = defaultdict(int)
    councilor_county_party_votes: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    councilor_sample_pool: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)

    for b in councilor_bundles:
        for ds in b.datasets:
            df = ds.stations_df
            county = ds.county
            for row in df.to_dict(orient="records"):
                sid = str(row["station_id"])
                mapped = station_to_village.get((county, sid))
                if mapped is None:
                    raise AssertionError(f"議員檔投開票所無法對應主表：{county} {sid}")
                tw, vil = mapped
                vkey = (county, tw, vil)

                valid_v = int(row["valid_votes"])
                councilor_county_valid[county] += valid_v

                rec = councilor_agg[vkey]
                rec["valid"] += valid_v
                rec["file"] = ds.source_file
                if valid_v > 0:
                    rec["sheet_rows"][ds.sheet_name].append(int(row["excel_row"]))
                    rec["sheet_valid"][ds.sheet_name] += valid_v

                councilor_sample_pool[vkey].append(
                    {
                        "source_file": ds.source_file,
                        "source_path": ds.source_path,
                        "sheet_name": ds.sheet_name,
                        "excel_row": int(row["excel_row"]),
                        "station_id": sid,
                        "valid_votes": valid_v,
                    }
                )

                for c in ds.active_candidates:
                    p_norm = normalize_party_name(c.party)
                    cv = int(row[c.col_key])
                    if cv > 0:
                        rec["party_votes"][p_norm] += cv
                        councilor_county_party_votes[county][p_norm] += cv
                        party_global_votes[p_norm] += cv

    reconcile_with_ref11(
        councilor_bundles, "軌道B(縣市議員)", councilor_county_valid, councilor_county_party_votes
    )

    # 3. 建立字典索引
    canonical_vkeys = sorted(
        mayor_agg.keys(),
        key=lambda k: (county_rank.get(k[0], 99), k[1], k[2]),
    )

    counties = list(CANONICAL_COUNTY_ORDER)
    county_to_idx = {c: i for i, c in enumerate(counties)}

    townships: list[str] = []
    township_to_idx: dict[str, int] = {}
    for _c, tw, _v in canonical_vkeys:
        if tw not in township_to_idx:
            township_to_idx[tw] = len(townships)
            townships.append(tw)

    priority_rank = {p: i for i, p in enumerate(PRIORITY_PARTY_ORDER)}
    all_parties = sorted(
        party_global_votes.keys(),
        key=lambda p: (priority_rank.get(p, 999), -party_global_votes[p], p),
    )
    party_to_idx = {p: i for i, p in enumerate(all_parties)}

    files: list[str] = []
    file_to_idx: dict[str, int] = {}
    sheets: list[str] = []
    sheet_to_idx: dict[str, int] = {}

    def intern_file(fname: str) -> int:
        if fname not in file_to_idx:
            file_to_idx[fname] = len(files)
            files.append(fname)
        return file_to_idx[fname]

    def intern_sheet(sname: str) -> int:
        if sname not in sheet_to_idx:
            sheet_to_idx[sname] = len(sheets)
            sheets.append(sname)
        return sheet_to_idx[sname]

    villages_compact: list[list[Any]] = []
    mayor_rows: list[list[Any]] = []
    councilor_rows: list[list[Any]] = []

    for vkey in canonical_vkeys:
        county, tw, vil = vkey
        mrec = mayor_agg[vkey]
        crec = councilor_agg[vkey]

        villages_compact.append(
            [county_to_idx[county], township_to_idx[tw], vil, int(mrec["stations"])]
        )

        # Mayor row: [validVotes, fileIdx, sheetIdx, rowRangeStr, [pIdx, votes, ...]]
        m_pflat: list[int] = []
        for p_name, pv in sorted(
            mrec["party_votes"].items(), key=lambda kv: (-kv[1], party_to_idx[kv[0]])
        ):
            m_pflat.extend([party_to_idx[p_name], int(pv)])
        mayor_rows.append(
            [
                int(mrec["valid"]),
                intern_file(mrec["file"]),
                intern_sheet(mrec["sheet"]),
                format_row_range(mrec["rows"]),
                m_pflat,
            ]
        )

        # Councilor row: [validVotes, fileIdx, [[sheetIdx, rowRangeStr], ...], [pIdx, votes, ...]]
        sorted_sheets = sorted(
            crec["sheet_rows"].items(),
            key=lambda kv: (-crec["sheet_valid"][kv[0]], kv[0]),
        )
        c_sheets = [
            [intern_sheet(sname), format_row_range(rlist)] for sname, rlist in sorted_sheets
        ]
        c_pflat: list[int] = []
        for p_name, pv in sorted(
            crec["party_votes"].items(), key=lambda kv: (-kv[1], party_to_idx[kv[0]])
        ):
            c_pflat.extend([party_to_idx[p_name], int(pv)])
        councilor_rows.append(
            [
                int(crec["valid"]),
                intern_file(crec["file"]),
                c_sheets,
                c_pflat,
            ]
        )

    # 4. 建立軌道層級縣市彙總與主要政黨清單
    def build_track_meta(
        label: str,
        county_valid: dict[str, int],
        county_party_votes: dict[str, dict[str, int]],
        major_names: list[str],
        rows: list[list[Any]],
        include_cands: bool,
    ) -> dict[str, Any]:
        c_valid_arr = [int(county_valid.get(c, 0)) for c in counties]
        cpv_dict: dict[str, list[list[int]]] = {}
        p_total_votes: dict[int, int] = defaultdict(int)
        p_county_count: dict[int, int] = defaultdict(int)

        for ci, c in enumerate(counties):
            items: list[list[int]] = []
            for p_name, pv in sorted(
                county_party_votes.get(c, {}).items(),
                key=lambda kv: (-kv[1], party_to_idx[kv[0]]),
            ):
                if pv <= 0:
                    continue
                pi = party_to_idx[p_name]
                items.append([pi, int(pv)])
                p_total_votes[pi] += int(pv)
                p_county_count[pi] += 1
            cpv_dict[str(ci)] = items

        party_totals = [
            [pi, int(tv), int(p_county_count[pi])]
            for pi, tv in sorted(p_total_votes.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        present_pids = {pi for pi, _tv, _cc in party_totals}
        major_pids = [party_to_idx[p] for p in major_names if p in party_to_idx and party_to_idx[p] in present_pids]

        meta_obj: dict[str, Any] = {
            "label": label,
            "county_valid": c_valid_arr,
            "county_party_votes": cpv_dict,
            "party_totals": party_totals,
            "major_parties": major_pids,
            "rows": rows,
        }
        if include_cands:
            cands_dict: dict[str, dict[str, list[str]]] = {}
            for ci, c in enumerate(counties):
                pmap: dict[str, list[str]] = {}
                for p_name, clist in mayor_county_party_cands.get(c, {}).items():
                    pi = party_to_idx[p_name]
                    sorted_names = [
                        name for name, _v in sorted(clist, key=lambda x: (-x[1], x[0]))
                    ]
                    pmap[str(pi)] = sorted_names
                cands_dict[str(ci)] = pmap
            meta_obj["county_party_cands"] = cands_dict
        return meta_obj

    mayor_track = build_track_meta(
        label="22 縣市長",
        county_valid=mayor_county_valid,
        county_party_votes=mayor_county_party_votes,
        major_names=["中國國民黨", "民主進步黨", "台灣民眾黨", "無黨籍"],
        rows=mayor_rows,
        include_cands=True,
    )
    councilor_track = build_track_meta(
        label="縣市議員（政黨加總）",
        county_valid=councilor_county_valid,
        county_party_votes=councilor_county_party_votes,
        major_names=[
            "中國國民黨",
            "民主進步黨",
            "台灣民眾黨",
            "無黨籍",
            "時代力量",
            "社會民主黨",
            "小民參政歐巴桑聯盟",
            "台灣基進",
        ],
        rows=councilor_rows,
        include_cands=False,
    )

    # 5. 收集 >= 500 筆原始 Excel 列號回查（含各模式 Top 紀錄 + 22 縣市分層抽樣）
    checks: list[dict[str, Any]] = []
    rng = random.Random(11505)

    for vkey in canonical_vkeys:
        mrec = mayor_agg[vkey]
        valid_v = mrec["valid"]
        if valid_v >= 200:
            # 檢查是否有高得票率或高淨勝票候選
            sorted_pv = sorted(mrec["party_votes"].values(), reverse=True)
            top1 = sorted_pv[0] if sorted_pv else 0
            top2 = sorted_pv[1] if len(sorted_pv) > 1 else 0
            if valid_v > 0 and (top1 / valid_v >= 0.72 or (top1 - top2) >= 1200):
                checks.extend(mayor_sample_pool[vkey])

    # 22 縣市雙軌道分層隨機抽樣（每縣市至少抽 10 個村里）
    by_county_vkeys: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for vkey in canonical_vkeys:
        by_county_vkeys[vkey[0]].append(vkey)

    for county in counties:
        pool = by_county_vkeys[county]
        chosen = rng.sample(pool, min(10, len(pool)))
        for vkey in chosen:
            checks.extend(mayor_sample_pool[vkey])
            checks.extend(councilor_sample_pool[vkey][:2])

    verified_rows = verify_excel_backrefs(checks)
    if verified_rows < 500:
        raise AssertionError(f"Excel 列號回查筆數不足 500 筆：僅 {verified_rows}")

    return {
        "meta": {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "village_count": len(villages_compact),
            "station_count": len(station_to_village),
            "file_count": len(files),
            "verified_rows": verified_rows,
        },
        "counties": counties,
        "townships": townships,
        "parties": all_parties,
        "files": files,
        "sheets": sheets,
        "villages": villages_compact,
        "tracks": {
            "mayor": mayor_track,
            "councilor": councilor_track,
        },
    }


def main() -> None:
    payload = build_strongholds_data()
    js_content = (
        "// 115年全台各政黨村里票倉圖鑑資料（由 mine_strongholds.py 自動產出，支援 file:// 本機開啟）\n"
        "window.ELECTION_STRONGHOLDS_DATA = "
        + json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        + ";\n"
    )
    DOCS_STRONGHOLDS_DATA_PATH.write_text(js_content, encoding="utf-8", newline="\n")

    size_bytes = DOCS_STRONGHOLDS_DATA_PATH.stat().st_size
    size_mb = size_bytes / (1024 * 1024)
    if size_bytes >= 2 * 1024 * 1024:
        raise AssertionError(f"docs/strongholds_data.js 超過 2 MB 上限：{size_mb:.2f} MB")

    check_taiwan_terminology_and_jargon(
        [
            DOCS_STRONGHOLDS_DATA_PATH,
            DOCS_STRONGHOLDS_HTML_PATH,
            DOCS_STRONGHOLDS_JS_PATH,
        ]
    )

    print(
        f"產出成功：{DOCS_STRONGHOLDS_DATA_PATH}（{size_mb:.2f} MB，"
        f"{payload['meta']['village_count']:,} 村里 / {payload['meta']['station_count']:,} 所 / "
        f"{payload['meta']['file_count']} 檔），"
        f"縣表11 雙軌道 22 縣市 0 誤差，"
        f"xlrd 列號回查 {payload['meta']['verified_rows']:,} 筆 100% 吻合。"
    )


if __name__ == "__main__":
    main()
