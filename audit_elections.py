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
"""115年9大類選舉（100檔）投開票所資料查核與白話報告產出腳本。

執行方式：
    uv run audit_elections.py
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import xlrd
from scipy import stats


SMALL_SAMPLE_THRESHOLD = 50
MIN_TIE_VOTES = 10
OUTPUT_DIR = Path("output")
REPORTS_DIR = OUTPUT_DIR / "reports"
DOCS_DIR = Path("docs")

RISK_ORDER = {
    "明確錯誤": 0,
    "高度可疑": 1,
    "可留意（跨選舉落差）": 2,
    "跨選舉缺漏（可能因停辦或重選）": 3,
    "可留意（可能是巧合）": 4,
}

PROVINCIAL_CITIES = {"基隆市", "新竹市", "嘉義市"}
SIX_CITIES = {"臺北市", "新北市", "桃園市", "臺中市", "臺南市", "高雄市"}
MOUNTAIN_INDIGENOUS_DISTRICTS = {
    ("新北市", "烏來區"),
    ("桃園市", "復興區"),
    ("臺中市", "和平區"),
    ("高雄市", "桃源區"),
    ("高雄市", "那瑪夏區"),
    ("高雄市", "茂林區"),
}

FORBIDDEN_REPORT_TERMS = [
    "Modified Z-score",
    "ModZ",
    "L1偏差",
    "Chi2",
    "Mann-Whitney",
    "p-value",
    "p_value",
    "DUP_EXACT",
    "ACCT_",
    "CAND_",
    "TURNOUT_",
    "INVALID_RATE_",
    "TIME_",
    "DIGIT_",
    "is_small_sample",
    "數據",
    "視頻",
    "軟件",
    "硬件",
    "信息",
    "服務器",
    "算法",
    "屏幕",
    "打印",
    "網絡",
    "操作系統",
    "內存",
    "人工智能",
]


@dataclass(frozen=True)
class CategoryConfig:
    folder: str
    label: str
    expected_files: int
    layout: str  # single_sheet_county | sheet_per_district | multi_block_sheet
    has_admin_col: bool
    ref11_mode: str  # county | district | township_district
    is_large_election: bool


ELECTION_CATEGORIES: list[CategoryConfig] = [
    CategoryConfig("115年直轄市長", "直轄市長", 6, "single_sheet_county", True, "county", True),
    CategoryConfig("115年縣市長", "縣市長", 16, "single_sheet_county", True, "county", True),
    CategoryConfig("115年直轄市議員", "直轄市議員", 6, "sheet_per_district", True, "district", True),
    CategoryConfig("115年縣市議員", "縣市議員", 16, "sheet_per_district", True, "district", True),
    CategoryConfig("115年鄉鎮市長", "鄉鎮市長", 13, "sheet_per_district", True, "district", True),
    CategoryConfig("115年直轄市山地原住民區長", "直轄市山地原住民區長", 4, "sheet_per_district", True, "district", False),
    CategoryConfig("115年鄉鎮市民代表", "鄉鎮市民代表", 13, "multi_block_sheet", True, "township_district", False),
    CategoryConfig("115年直轄市山地原住民區民代表", "直轄市山地原住民區民代表", 4, "multi_block_sheet", True, "township_district", False),
    CategoryConfig("115年村里長", "村里長", 22, "multi_block_sheet", False, "township_district", False),
]


@dataclass
class CandidateInfo:
    no: int
    name: str
    party: str
    col_idx: int
    is_vacant: bool = False

    @property
    def col_key(self) -> str:
        return f"cand_{self.no}"


@dataclass
class DistrictDataset:
    category: str
    county: str
    township_scope: str
    district: str
    district_key: str
    source_file: str
    source_path: str
    sheet_name: str
    candidates: list[CandidateInfo]
    is_uncontested: bool
    stations_df: pd.DataFrame
    subtotals: dict[str, dict[str, int]] = field(default_factory=dict)

    @property
    def active_candidates(self) -> list[CandidateInfo]:
        return [c for c in self.candidates if not c.is_vacant]


@dataclass
class CategoryBundle:
    config: CategoryConfig
    main_files: list[Path]
    ref11_file: Path
    ref22_file: Path
    ignored_files: list[str]
    datasets: list[DistrictDataset] = field(default_factory=list)
    recon_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    recon_issues: list[str] = field(default_factory=list)
    recon_issue_records: list[dict[str, Any]] = field(default_factory=list)


def clean_text(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).replace("\u3000", " ").strip()
    return re.sub(r"\s+", " ", s)


def clean_int(val: Any) -> int | None:
    if val is None:
        return None
    if isinstance(val, (int, np.integer)):
        return int(val)
    if isinstance(val, float):
        if math.isnan(val):
            return None
        return int(round(val))
    s = str(val).replace("\u3000", "").replace(",", "").strip()
    if not s:
        return None
    return int(round(float(s)))


def normalize_station_id(val: Any) -> str:
    s = clean_text(val)
    if not s:
        return ""
    if re.fullmatch(r"\d+(\.0+)?", s):
        return str(int(float(s)))
    return s.lstrip("0") or "0"


def normalize_district_name(val: Any) -> str:
    s = clean_text(val)
    return re.sub(r"第\s*0*(\d+)\s*選舉區", r"第\1選舉區", s)


def extract_county_from_filename(fname: str) -> str:
    m = re.search(r"\(([^)]+)\)", fname)
    if not m:
        raise ValueError(f"無法從檔名提取縣市名稱: {fname}")
    return clean_text(m.group(1))


def parse_candidate_cell(raw: Any, col_idx: int) -> CandidateInfo | None:
    if raw is None:
        return None
    raw_str = str(raw).replace("\r\n", "\n")
    if not raw_str.strip():
        return None
    parts = [clean_text(p) for p in raw_str.split("\n") if clean_text(p)]
    if not parts:
        return None
    if not re.fullmatch(r"\d+(\.0+)?", parts[0]):
        raise ValueError(f"候選人表頭格式異常: {raw!r}")
    no = int(float(parts[0]))
    if len(parts) == 1:
        return CandidateInfo(no=no, name=f"(空號{no}號)", party="", col_idx=col_idx, is_vacant=True)
    if len(parts) == 2:
        return CandidateInfo(no=no, name=parts[1], party="無", col_idx=col_idx, is_vacant=False)
    return CandidateInfo(
        no=no,
        name="".join(parts[1:-1]),
        party=parts[-1],
        col_idx=col_idx,
        is_vacant=False,
    )


def discover_all_categories(base_dir: Path = Path(".")) -> list[CategoryBundle]:
    bundles: list[CategoryBundle] = []
    total_main = 0
    for cfg in ELECTION_CATEGORIES:
        cat_dir = base_dir / cfg.folder
        if not cat_dir.is_dir():
            raise FileNotFoundError(f"找不到選舉類別資料夾: {cat_dir}")

        main_files = sorted(cat_dir.rglob("縣表3-*.xls"))
        if len(main_files) != cfg.expected_files:
            raise ValueError(
                f"{cfg.folder} 預期 {cfg.expected_files} 個 縣表3-*.xls，實際掃到 {len(main_files)} 個"
            )
        total_main += len(main_files)

        ref11_list = sorted(cat_dir.glob("縣表11-*.xls"))
        ref22_list = sorted(cat_dir.glob("中表2-*.xls"))
        if not ref11_list:
            raise FileNotFoundError(f"{cfg.folder} 找不到 縣表11-*.xls")
        if not ref22_list:
            raise FileNotFoundError(f"{cfg.folder} 找不到 中表2-*.xls")

        ignored = sorted(
            p.name
            for p in cat_dir.glob("*.xls")
            if p.name.startswith(("中表5-", "中表6-", "中表8-"))
        )
        bundles.append(
            CategoryBundle(
                config=cfg,
                main_files=main_files,
                ref11_file=ref11_list[0],
                ref22_file=ref22_list[0],
                ignored_files=ignored,
            )
        )

    if total_main != 100:
        raise ValueError(f"預期掃描 100 個 縣表3-*.xls，實際共 {total_main} 個")
    return bundles


def _locate_sheet_header(sh: xlrd.sheet.Sheet, has_admin_col: bool) -> tuple[int, dict[str, int]]:
    header_row = None
    for r in range(min(10, sh.nrows)):
        c0 = clean_text(sh.cell_value(r, 0))
        c1 = clean_text(sh.cell_value(r, 1)) if sh.ncols > 1 else ""
        c2 = clean_text(sh.cell_value(r, 2)) if sh.ncols > 2 else ""
        if has_admin_col:
            if "行政區" in c0 and "村里" in c1 and "投開票所" in c2:
                header_row = r
                break
        else:
            if "村里" in c0 and "投開票所" in c1:
                header_row = r
                break
    if header_row is None:
        raise ValueError(f"工作表 {sh.name} 找不到標準表頭列")

    col_map: dict[str, int] = {}
    for c in range(sh.ncols):
        txt = clean_text(sh.cell_value(header_row, c))
        if txt.startswith("A") or "有效票" in txt:
            col_map["valid_votes"] = c
        elif txt.startswith("B") or "無效票" in txt:
            col_map["invalid_votes"] = c
        elif txt.startswith("C") or ("投票數" in txt and "未投" not in txt):
            col_map["total_votes"] = c
        elif txt.startswith("D") or "已領未投" in txt:
            col_map["issued_not_cast"] = c
        elif txt.startswith("E") or "發出票" in txt:
            col_map["issued_votes"] = c
        elif txt.startswith("F") or "用餘票" in txt:
            col_map["unused_votes"] = c
        elif txt.startswith("G") or "選舉人數" in txt:
            col_map["eligible_voters"] = c

    required = [
        "valid_votes",
        "invalid_votes",
        "total_votes",
        "issued_not_cast",
        "issued_votes",
        "unused_votes",
        "eligible_voters",
    ]
    missing = [k for k in required if k not in col_map]
    if missing:
        raise ValueError(f"工作表 {sh.name} 缺少欄位 {missing}")
    return header_row, col_map


def _is_candidate_header_row(
    sh: xlrd.sheet.Sheet, r: int, cand_start_col: int, valid_col: int, has_admin_col: bool
) -> bool:
    id_cols = range(3 if has_admin_col else 2)
    if any(clean_text(sh.cell_value(r, c)) for c in id_cols):
        return False
    for c in range(cand_start_col, valid_col):
        raw = str(sh.cell_value(r, c))
        if "\n" in raw and raw.strip():
            return True
    return False


def parse_election_file(cfg: CategoryConfig, file_path: Path) -> list[DistrictDataset]:
    wb = xlrd.open_workbook(str(file_path), formatting_info=False)
    county = extract_county_from_filename(file_path.name)
    datasets: list[DistrictDataset] = []
    has_admin = cfg.has_admin_col
    cand_start_col = 3 if has_admin else 2

    for sh in wb.sheets():
        header_row, col_map = _locate_sheet_header(sh, has_admin)
        valid_col = col_map["valid_votes"]
        sheet_name = clean_text(sh.name)

        current_cands: list[CandidateInfo] = []
        current_records: list[dict[str, Any]] = []
        current_subtotals: dict[str, dict[str, int]] = {}
        current_district_name = ""
        current_township = "" if (has_admin and cfg.layout != "multi_block_sheet") else sheet_name
        current_village = ""

        def flush_block() -> None:
            nonlocal current_cands, current_records, current_subtotals, current_district_name
            if not current_cands:
                return
            if not current_records and not current_subtotals:
                current_cands = []
                return

            if cfg.layout == "single_sheet_county":
                tw_scope = ""
                dist_name = county
                dist_key = county
            elif cfg.layout == "sheet_per_district":
                tw_scope = ""
                dist_name = normalize_district_name(sheet_name)
                dist_key = dist_name
            else:
                tw_scope = sheet_name
                dist_name = current_district_name or next(iter(current_subtotals.keys()), sheet_name)
                dist_key = f"{tw_scope}::{dist_name}"

            df = pd.DataFrame(current_records)
            if not df.empty:
                df["is_small_sample"] = df["total_votes"] < SMALL_SAMPLE_THRESHOLD

            active_cands = [c for c in current_cands if not c.is_vacant]
            datasets.append(
                DistrictDataset(
                    category=cfg.label,
                    county=county,
                    township_scope=tw_scope,
                    district=dist_name,
                    district_key=dist_key,
                    source_file=file_path.name,
                    source_path=str(file_path),
                    sheet_name=sh.name,
                    candidates=current_cands,
                    is_uncontested=len(active_cands) <= 1,
                    stations_df=df,
                    subtotals=current_subtotals,
                )
            )
            current_cands = []
            current_records = []
            current_subtotals = {}
            current_district_name = ""

        for r in range(header_row + 1, sh.nrows):
            if _is_candidate_header_row(sh, r, cand_start_col, valid_col, has_admin):
                flush_block()
                parsed_cands: list[CandidateInfo] = []
                for c in range(cand_start_col, valid_col):
                    ci_obj = parse_candidate_cell(sh.cell_value(r, c), c)
                    if ci_obj is not None:
                        parsed_cands.append(ci_obj)
                current_cands = parsed_cands
                continue

            if not current_cands:
                continue

            c0 = clean_text(sh.cell_value(r, 0))
            c1 = clean_text(sh.cell_value(r, 1)) if sh.ncols > 1 else ""
            c2 = clean_text(sh.cell_value(r, 2)) if (has_admin and sh.ncols > 2) else ""
            v_valid = clean_int(sh.cell_value(r, col_map["valid_votes"]))

            id_vals = (c0, c1, c2) if has_admin else (c0, c1)
            if not any(id_vals) and v_valid is None:
                continue
            if any(kw in txt for txt in id_vals for kw in ("總計", "合計", "小計")):
                continue

            # 小計列（鄉鎮 / 選區 / 村里）
            is_subtotal = (bool(c0) and not c2) if has_admin else (bool(c0) and not c1)
            if is_subtotal:
                if has_admin:
                    if cfg.layout == "multi_block_sheet":
                        current_district_name = normalize_district_name(c0)
                        sub_key = current_district_name
                    else:
                        current_township = c0
                        current_village = ""
                        sub_key = c0
                else:
                    current_district_name = c0
                    current_village = c0
                    sub_key = c0

                if v_valid is not None:
                    sub = {
                        "valid_votes": v_valid,
                        "invalid_votes": clean_int(sh.cell_value(r, col_map["invalid_votes"])) or 0,
                        "total_votes": clean_int(sh.cell_value(r, col_map["total_votes"])) or 0,
                        "eligible_voters": clean_int(sh.cell_value(r, col_map["eligible_voters"])) or 0,
                    }
                    for cand in current_cands:
                        sub[cand.col_key] = clean_int(sh.cell_value(r, cand.col_idx)) or 0
                    current_subtotals[sub_key] = sub
                continue

            # 多村里換行續列（例如連江縣合併投開票所）
            if has_admin and not c0 and not c2 and c1 and v_valid is None:
                if current_records:
                    current_records[-1]["village"] = f"{current_records[-1]['village']}{c1}"
                    current_village = current_records[-1]["village"]
                continue

            sid_raw = c2 if has_admin else c1
            if sid_raw and v_valid is not None:
                if has_admin:
                    if c0 and cfg.layout != "multi_block_sheet":
                        current_township = c0
                    if c1:
                        current_village = c1
                else:
                    if c0:
                        current_village = c0

                sid = normalize_station_id(sid_raw)
                row_dict: dict[str, Any] = {
                    "county": county,
                    "township": current_township,
                    "village": current_village,
                    "station_id": sid,
                    "source_file": file_path.name,
                    "source_path": str(file_path),
                    "sheet_name": sh.name,
                    "excel_row": r + 1,
                    "valid_votes": v_valid,
                    "invalid_votes": clean_int(sh.cell_value(r, col_map["invalid_votes"])) or 0,
                    "total_votes": clean_int(sh.cell_value(r, col_map["total_votes"])) or 0,
                    "issued_not_cast": clean_int(sh.cell_value(r, col_map["issued_not_cast"])) or 0,
                    "issued_votes": clean_int(sh.cell_value(r, col_map["issued_votes"])) or 0,
                    "unused_votes": clean_int(sh.cell_value(r, col_map["unused_votes"])) or 0,
                    "eligible_voters": clean_int(sh.cell_value(r, col_map["eligible_voters"])) or 0,
                }
                for cand in current_cands:
                    row_dict[cand.col_key] = clean_int(sh.cell_value(r, cand.col_idx)) or 0
                current_records.append(row_dict)

        flush_block()

    return datasets


def parse_ref11_by_mode(
    ref11_path: Path, ref11_mode: str, allowed_counties: set[str]
) -> dict[str, dict[str, dict[int, tuple[str, str, int]]]]:
    """依模式解析 縣表11-*.xls，回傳 {county: {district_key: {no: (name, party, votes)}}}。"""
    wb = xlrd.open_workbook(str(ref11_path), formatting_info=False)
    ref: dict[str, dict[str, dict[int, tuple[str, str, int]]]] = {}

    for sh in wb.sheets():
        county = clean_text(sh.name)
        if county not in allowed_counties:
            continue

        hdr = [clean_text(sh.cell_value(1, c)) for c in range(sh.ncols)]
        no_col = hdr.index("號次")
        name_col = hdr.index("候選人姓名")
        party_col = hdr.index("推薦之政黨")
        votes_col = hdr.index("得票數")

        dist_map: dict[str, dict[int, tuple[str, str, int]]] = {}
        for r in range(2, sh.nrows):
            no_val = clean_int(sh.cell_value(r, no_col))
            if no_val is None:
                continue
            if ref11_mode == "county":
                d_key = county
            elif ref11_mode == "district":
                d_key = normalize_district_name(sh.cell_value(r, 0))
            else:
                tw = clean_text(sh.cell_value(r, 0))
                sub = normalize_district_name(sh.cell_value(r, 1))
                d_key = f"{tw}::{sub}"

            name = clean_text(sh.cell_value(r, name_col))
            party = clean_text(sh.cell_value(r, party_col))
            votes = clean_int(sh.cell_value(r, votes_col)) or 0
            dist_map.setdefault(d_key, {})[no_val] = (name, party, votes)

        ref[county] = dist_map
    return ref


def parse_ref22(ref22_path: Path, allowed_counties: set[str]) -> dict[str, dict[str, int]]:
    wb = xlrd.open_workbook(str(ref22_path), formatting_info=False)
    sh = wb.sheet_by_index(0)
    party_cols: dict[str, int] = {}
    for c in range(2, sh.ncols, 2):
        p = clean_text(sh.cell_value(1, c))
        if p:
            party_cols[p] = c

    ref: dict[str, dict[str, int]] = {}
    for r in range(3, sh.nrows):
        region = clean_text(sh.cell_value(r, 0))
        if not region or region not in allowed_counties:
            continue
        total_valid = clean_int(sh.cell_value(r, 1)) or 0
        party_votes: dict[str, int] = {"_total_valid": total_valid}
        for party, c_idx in party_cols.items():
            v = clean_int(sh.cell_value(r, c_idx))
            if v is not None:
                party_votes[party] = v
        ref[region] = party_votes
    return ref


def reconcile_category(bundle: CategoryBundle) -> None:
    datasets = bundle.datasets
    allowed_counties = {ds.county for ds in datasets}
    ref11 = parse_ref11_by_mode(bundle.ref11_file, bundle.config.ref11_mode, allowed_counties)
    ref22 = parse_ref22(bundle.ref22_file, allowed_counties)

    issues: list[str] = []
    issue_records: list[dict[str, Any]] = []
    county_rows: list[dict[str, Any]] = []

    by_county: dict[str, list[DistrictDataset]] = {}
    for ds in datasets:
        by_county.setdefault(ds.county, []).append(ds)

    for county, ds_list in by_county.items():
        county_stations = 0
        county_valid = 0
        county_official_valid = 0
        county_max_cand_diff = 0
        county_party_sums: dict[str, int] = {}

        ref11_county = ref11.get(county, {})
        if not ref11_county:
            issues.append(f"{bundle.config.label} - {county} 不存在於 {bundle.ref11_file.name}")

        seen_district_keys: set[str] = set()
        for ds in ds_list:
            seen_district_keys.add(ds.district_key)
            df = ds.stations_df
            county_stations += len(df)
            ds_valid = int(df["valid_votes"].sum()) if not df.empty else 0
            ds_invalid = int(df["invalid_votes"].sum()) if not df.empty else 0
            ds_total = int(df["total_votes"].sum()) if not df.empty else 0
            county_valid += ds_valid

            # 1. 內部小計比對
            if ds.subtotals:
                sub_valid = sum(s["valid_votes"] for s in ds.subtotals.values())
                sub_invalid = sum(s["invalid_votes"] for s in ds.subtotals.values())
                sub_total = sum(s["total_votes"] for s in ds.subtotals.values())
                if ds_valid != sub_valid or ds_invalid != sub_invalid or ds_total != sub_total:
                    issues.append(
                        f"{ds.source_file} [{ds.sheet_name} / {ds.district}] 明細加總與工作表小計不符 "
                        f"(有效票差 {ds_valid - sub_valid}, 無效票差 {ds_invalid - sub_invalid})"
                    )
                for cand in ds.candidates:
                    parsed_c = int(df[cand.col_key].sum()) if not df.empty else 0
                    sub_c = sum(s.get(cand.col_key, 0) for s in ds.subtotals.values())
                    if parsed_c != sub_c:
                        issues.append(
                            f"{ds.source_file} [{ds.sheet_name} / {ds.district}] 候選人 {cand.name} 與小計不符 (差 {parsed_c - sub_c})"
                        )

            # 2. 縣表11比對
            official_cands = ref11_county.get(ds.district_key)
            if official_cands is None:
                issues.append(
                    f"{ds.source_file} [{ds.sheet_name} / {ds.district}] 找不到對應之 {bundle.ref11_file.name} 選區"
                )
                continue

            for cand in ds.candidates:
                parsed_v = int(df[cand.col_key].sum()) if not df.empty else 0
                if cand.no not in official_cands:
                    issues.append(
                        f"{ds.source_file} [{ds.sheet_name} / {ds.district}] 號次 {cand.no} ({cand.name}) 缺失於 {bundle.ref11_file.name}"
                    )
                    continue
                off_name, _, off_v = official_cands[cand.no]
                county_official_valid += off_v
                diff = parsed_v - off_v
                county_max_cand_diff = max(county_max_cand_diff, abs(diff))
                if diff != 0:
                    msg = f"{ds.source_file} [{ds.sheet_name} / {ds.district}] {cand.name} 解析={parsed_v} vs 官方={off_v} (差={diff:+d})"
                    issues.append(msg)
                    issue_records.append(
                        {
                            "category": bundle.config.label,
                            "county": county,
                            "district": f"{ds.sheet_name} / {ds.district}" if ds.sheet_name != ds.district else ds.district,
                            "candidate_or_item": cand.name,
                            "parsed_votes": parsed_v,
                            "official_votes": off_v,
                            "diff": diff,
                            "ref_source": bundle.ref11_file.name,
                            "source_file": ds.source_file,
                            "sheet_name": ds.sheet_name,
                            "level": "candidate",
                            "summary": msg,
                        }
                    )
                if not cand.is_vacant:
                    p_key = "無黨籍及未經政黨推薦" if cand.party == "無" else cand.party
                    county_party_sums[p_key] = county_party_sums.get(p_key, 0) + parsed_v

        # 檢查縣表11是否有漏掉的選區
        for d_key, c_map in ref11_county.items():
            if d_key not in seen_district_keys:
                off_sum = sum(v[2] for v in c_map.values())
                if off_sum > 0:
                    issues.append(f"{bundle.config.label} {county} 選區 {d_key} 存在於清冊但未在縣表3解析到")

        # 3. 中表2政黨得票比對
        ref22_status = "0 誤差"
        if county in ref22:
            r22 = ref22[county]
            if county_valid != r22["_total_valid"]:
                diff22 = county_valid - r22["_total_valid"]
                msg22 = f"{bundle.config.label} {county} 總有效票={county_valid} vs {bundle.ref22_file.name}={r22['_total_valid']} (差={diff22:+d})"
                issues.append(msg22)
                issue_records.append(
                    {
                        "category": bundle.config.label,
                        "county": county,
                        "district": "全縣市總計",
                        "candidate_or_item": "總有效票",
                        "parsed_votes": county_valid,
                        "official_votes": r22["_total_valid"],
                        "diff": diff22,
                        "ref_source": bundle.ref22_file.name,
                        "source_file": bundle.ref22_file.name,
                        "sheet_name": "中央",
                        "level": "county_total",
                        "summary": msg22,
                    }
                )
                ref22_status = f"差 {diff22:+d}"
            for p_key, p_v in county_party_sums.items():
                off_pv = r22.get(p_key, 0)
                if p_v != off_pv:
                    msg_p = f"{bundle.config.label} {county} 政黨 {p_key} 解析={p_v} vs {bundle.ref22_file.name}={off_pv} (差={p_v - off_pv:+d})"
                    issues.append(msg_p)
                    issue_records.append(
                        {
                            "category": bundle.config.label,
                            "county": county,
                            "district": "全縣市總計",
                            "candidate_or_item": f"政黨：{p_key}",
                            "parsed_votes": p_v,
                            "official_votes": off_pv,
                            "diff": p_v - off_pv,
                            "ref_source": bundle.ref22_file.name,
                            "source_file": bundle.ref22_file.name,
                            "sheet_name": "中央",
                            "level": "county_total",
                            "summary": msg_p,
                        }
                    )
                    ref22_status = "政黨票數有差異"
        else:
            ref22_status = "清冊無此縣市"

        county_rows.append(
            {
                "縣市": county,
                "選區數": len(ds_list),
                "投開票所數": county_stations,
                "解析有效票": county_valid,
                "官方清冊有效票": county_official_valid,
                "誤差": county_valid - county_official_valid,
                "候選人最大誤差": county_max_cand_diff,
                "政黨得票對帳": ref22_status,
            }
        )

    bundle.recon_df = pd.DataFrame(county_rows)
    bundle.recon_issues = issues
    bundle.recon_issue_records = issue_records


def _make_anomaly(
    category: str,
    county: str,
    township: str,
    village: str,
    district: str,
    station_id: str,
    risk_level: str,
    anom_type: str,
    is_small_sample: bool,
    source_file: str,
    sheet_name: str,
    excel_row: int | None,
    actual_val: str,
    baseline_val: str,
    plain_desc: str,
    priority_score: float = 0.0,
) -> dict[str, Any]:
    return {
        "選舉類別": category,
        "縣市": county,
        "鄉鎮市區": township,
        "村里別": village,
        "選區": district,
        "投開票所編號": station_id,
        "風險等級": risk_level,
        "異常類型": anom_type,
        "是否極小型所別": bool(is_small_sample),
        "原始檔名": source_file,
        "工作表名": sheet_name,
        "Excel列號": "" if excel_row is None else int(excel_row),
        "實際情況": actual_val,
        "參考基準": baseline_val,
        "白話說明": plain_desc,
        "_priority_score": float(priority_score),
    }


def _estimate_expected_ties(diffs: np.ndarray) -> tuple[float, str]:
    """依選區實際兩人票差估算自然巧合預期平手所數，並回傳純白話判讀。"""
    n = len(diffs)
    if n == 0:
        return 0.0, "樣本過少"
    raw_diffs = diffs.astype(float)
    if n < 2 or np.std(raw_diffs) < 1e-6:
        prob_zero = float(np.mean(raw_diffs == 0))
    else:
        kde = stats.gaussian_kde(raw_diffs)
        # 在 [-0.5, 0.5] 區間積分的近似值等於 0 點核密度 * 1
        prob_kde = float(kde.evaluate([0.0])[0])
        near_zero_emp = float(np.mean(np.abs(raw_diffs) <= 5.0)) / 11.0
        prob_zero = max(prob_kde, near_zero_emp * 0.5)
    expected = n * prob_zero
    return round(expected, 2), ""


def _plain_tie_verdict(actual: int, expected: float) -> str:
    if actual == 0:
        return "無平手"
    lam = max(expected, 0.05)
    tail_prob = float(stats.poisson.sf(actual - 1, lam))
    if tail_prob < 0.01 and actual >= 2:
        return "明顯偏多，建議留意"
    if tail_prob < 0.05 and actual >= 2:
        return "略偏高，可留意"
    return "符合正常巧合"


def _build_neighbor_index(
    norm_rows: list[dict[str, Any]],
) -> tuple[dict[tuple[str, str], list[dict[str, Any]]], dict[str, list[dict[str, Any]]], dict[tuple[str, int], list[dict[str, Any]]]]:
    by_tv: dict[tuple[str, str], list[dict[str, Any]]] = {}
    by_tw: dict[str, list[dict[str, Any]]] = {}
    by_tw_num: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for r in norm_rows:
        tw = str(r["township"])
        vl = str(r["village"])
        sid = str(r["station_id"])
        snum = int(sid) if sid.isdigit() else None
        r["_snum"] = snum
        by_tv.setdefault((tw, vl), []).append(r)
        by_tw.setdefault(tw, []).append(r)
        if snum is not None:
            by_tw_num.setdefault((tw, snum), []).append(r)
    return by_tv, by_tw, by_tw_num


def _get_local_neighbors_fast(
    row: dict[str, Any],
    by_tv: dict[tuple[str, str], list[dict[str, Any]]],
    by_tw: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    tw = str(row["township"])
    vl = str(row["village"])
    rid = id(row)
    same_vl = [r for r in by_tv.get((tw, vl), []) if id(r) != rid]
    if len(same_vl) >= 2:
        return same_vl

    same_tw = [r for r in by_tw.get(tw, []) if id(r) != rid]
    if not same_tw:
        return same_tw
    t_num = row.get("_snum")
    if t_num is not None:
        near = [
            (abs(r["_snum"] - t_num), r)
            for r in same_tw
            if r.get("_snum") is not None and abs(r["_snum"] - t_num) <= 10
        ]
        if len(near) >= 2:
            near.sort(key=lambda x: x[0])
            return [x[1] for x in near[:4]]
    return same_tw


def _adjacent_stations_fast(
    row: dict[str, Any],
    by_tw_num: dict[tuple[str, int], list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    t_num = row.get("_snum")
    if t_num is None:
        return []
    tw = str(row["township"])
    rid = id(row)
    res: list[dict[str, Any]] = []
    for n_id in (t_num - 1, t_num + 1):
        for r in by_tw_num.get((tw, n_id), []):
            if id(r) != rid:
                res.append(r)
    return res


def detect_category_anomalies(
    bundle: CategoryBundle,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """針對單一選舉類別執行前 4 類檢查，回傳 (異常列表, 平手統計摘要列表)。"""
    cfg = bundle.config
    anomalies: list[dict[str, Any]] = []
    tie_summaries: list[dict[str, Any]] = []

    for ds in bundle.datasets:
        df = ds.stations_df
        if df.empty:
            continue
        df = df.copy()
        all_cands = ds.candidates
        act_cands = ds.active_candidates
        all_cand_cols = [c.col_key for c in all_cands]
        act_cand_cols = [c.col_key for c in act_cands]

        # ------------------------------------------------------------------
        # 1. 帳目算錯（所有選區皆查，含同額競選與空號）
        # ------------------------------------------------------------------
        dup_ids = set(df[df.duplicated(subset=["station_id"], keep=False)]["station_id"])
        for row in df.to_dict("records"):
            sid = str(row["station_id"])
            tw = str(row["township"])
            vl = str(row["village"])
            sf = str(row["source_file"])
            sn = str(row["sheet_name"])
            er = int(row["excel_row"])
            small = bool(row["is_small_sample"])

            cand_sum = sum(int(row[ck]) for ck in all_cand_cols)
            v_valid = int(row["valid_votes"])
            v_invalid = int(row["invalid_votes"])
            v_total = int(row["total_votes"])
            v_not_cast = int(row["issued_not_cast"])
            v_issued = int(row["issued_votes"])
            v_unused = int(row["unused_votes"])
            v_elig = int(row["eligible_voters"])

            if cand_sum != v_valid:
                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "明確錯誤", "帳目算錯（候選人加總不符）", small, sf, sn, er,
                        f"各候選人加總 {cand_sum:,} 票", f"有效票 {v_valid:,} 票",
                        f"各候選人得票相加為 {cand_sum:,} 票，與表列有效票 {v_valid:,} 票相差 {cand_sum - v_valid:+d} 票。",
                        1000.0 + abs(cand_sum - v_valid),
                    )
                )

            if v_valid + v_invalid != v_total:
                calc_tot = v_valid + v_invalid
                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "明確錯誤", "帳目算錯（有效加無效不符）", small, sf, sn, er,
                        f"有效+無效 {calc_tot:,} 票", f"總投票數 {v_total:,} 票",
                        f"有效票加無效票共 {calc_tot:,} 票，與總投票數 {v_total:,} 票不符。",
                        1000.0 + abs(calc_tot - v_total),
                    )
                )

            if v_total > v_elig:
                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "明確錯誤", "帳目算錯（投票數大於選舉人數）", small, sf, sn, er,
                        f"投票數 {v_total:,} 票", f"選舉人數 {v_elig:,} 人",
                        f"總投票數 {v_total:,} 票竟高於選舉人數 {v_elig:,} 人（投票率超過 100%）。",
                        1100.0 + (v_total - v_elig),
                    )
                )

            if (v_total + v_not_cast != v_issued) or (v_issued + v_unused != v_elig):
                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "明確錯誤", "帳目算錯（選票領發結算不符）", small, sf, sn, er,
                        f"投票+已領未投={v_total + v_not_cast:,}、發出+用餘={v_issued + v_unused:,}",
                        f"發出票={v_issued:,}、選舉人數={v_elig:,}",
                        "選票領發結算兜不起來（投票數＋已領未投不等於發出票數，或發出＋用餘不等於選舉人數）。",
                        950.0,
                    )
                )

            neg_fields = [
                k for k in all_cand_cols + ["valid_votes", "invalid_votes", "total_votes", "issued_not_cast", "issued_votes", "unused_votes", "eligible_voters"]
                if int(row[k]) < 0
            ]
            if neg_fields:
                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "明確錯誤", "帳目算錯（出現負數）", small, sf, sn, er,
                        f"負數欄位 {len(neg_fields)} 個", "應為 0 以上",
                        "報表欄位出現負數票數，屬明顯登錄錯誤。",
                        1200.0,
                    )
                )

            for vc in all_cands:
                if vc.is_vacant and int(row[vc.col_key]) > 0:
                    anomalies.append(
                        _make_anomaly(
                            cfg.label, ds.county, tw, vl, ds.district, sid,
                            "明確錯誤", "帳目算錯（空號候選人得票）", small, sf, sn, er,
                            f"{vc.name} 得 {int(row[vc.col_key])} 票", "應為 0 票",
                            f"無候選人之空號欄位（{vc.no}號）出現 {int(row[vc.col_key])} 票。",
                            1050.0,
                        )
                    )

            if sid in dup_ids:
                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "明確錯誤", "帳目算錯（投開票所編號重複）", small, sf, sn, er,
                        f"編號 {sid} 重複出現", "每所應唯一",
                        f"同一選區內投開票所編號 {sid} 重複出現，可能誤植或重複列帳。",
                        980.0,
                    )
                )

        # 同額競選只做帳目核對，不納入後續比較
        if ds.is_uncontested or len(act_cands) < 2:
            continue

        df_norm = df[~df["is_small_sample"]].copy()
        if df_norm.empty:
            continue

        dist_valid_total = int(df["valid_votes"].sum())
        cand_totals = {c.col_key: int(df[c.col_key].sum()) for c in act_cands}
        sorted_cands = sorted(act_cands, key=lambda c: cand_totals[c.col_key], reverse=True)
        top1, top2 = sorted_cands[0], sorted_cands[1]

        # ------------------------------------------------------------------
        # 2. 同所「前兩大候選人平手」
        # ------------------------------------------------------------------
        diffs = (df_norm[top1.col_key] - df_norm[top2.col_key]).to_numpy()
        tie_mask = (
            (df_norm[top1.col_key] == df_norm[top2.col_key])
            & (df_norm[top1.col_key] >= MIN_TIE_VOTES)
            & (df_norm[top2.col_key] >= MIN_TIE_VOTES)
        )
        tie_df = df_norm[tie_mask].copy()
        n_norm = len(df_norm)
        tie_count = len(tie_df)

        is_big_scope = cfg.is_large_election or n_norm >= 20
        exp_ties, _ = _estimate_expected_ties(diffs) if is_big_scope else (0.0, "")
        verdict = _plain_tie_verdict(tie_count, exp_ties) if is_big_scope else ("有平手個案" if tie_count > 0 else "無平手")

        if tie_count > 0 or cfg.label in ("直轄市長", "縣市長"):
            tie_summaries.append(
                {
                    "選舉類別": cfg.label,
                    "縣市": ds.county,
                    "選區": ds.district,
                    "一般所數": n_norm,
                    "平手所數": tie_count,
                    "平手佔比": f"{(tie_count / n_norm * 100):.2f}%" if n_norm else "0.00%",
                    "自然預期平手數": round(exp_ties, 1) if is_big_scope else "-",
                    "白話判讀": verdict,
                    "前兩大候選人": f"{top1.name} vs {top2.name}",
                }
            )

        if not tie_df.empty:
            tie_sids_num = {int(s) for s in tie_df["station_id"] if str(s).isdigit()}
            tw_counts = df_norm.groupby("township").size().to_dict()
            tie_tw_counts = tie_df.groupby("township").size().to_dict()
            overall_tie_rate = tie_count / n_norm if n_norm > 0 else 0.0

            if len(tw_counts) > 1:
                concentrated_tws = {
                    tw_k
                    for tw_k, t_cnt in tie_tw_counts.items()
                    if (t_cnt >= 3 and overall_tie_rate > 0 and (t_cnt / tw_counts[tw_k]) > 2.0 * overall_tie_rate)
                    or t_cnt >= 4
                }
            else:
                concentrated_tws = set()

            for _, trow in tie_df.iterrows():
                sid = str(trow["station_id"])
                tw = str(trow["township"])
                vl = str(trow["village"])
                v_tie = int(trow[top1.col_key])
                adj_tie = sid.isdigit() and ((int(sid) - 1) in tie_sids_num or (int(sid) + 1) in tie_sids_num)
                in_conc = tw in concentrated_tws

                tags = []
                if adj_tie:
                    tags.append("編號相鄰連環平手")
                if in_conc:
                    tags.append(f"{tw}集中出現 {tie_tw_counts[tw]} 所平手")

                tag_txt = f"（{'、'.join(tags)}）" if tags else ""
                risk = "高度可疑" if (adj_tie or in_conc or verdict == "明顯偏多，建議留意") else "可留意（可能是巧合）"
                prio = 220.0 + (80.0 if adj_tie else 0.0) + (60.0 if in_conc else 0.0) + min(v_tie / 50.0, 40.0)

                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        risk, "同所前兩大候選人平手", False,
                        str(trow["source_file"]), str(trow["sheet_name"]), int(trow["excel_row"]),
                        f"{top1.name} {v_tie} 票 vs {top2.name} {v_tie} 票",
                        f"自然機率預期約 {exp_ties:.1f} 所（{verdict}）" if is_big_scope else "兩位主要候選人同票",
                        f"同一投開票所內，{top1.name} 與 {top2.name} 剛好同為 {v_tie} 票{tag_txt}。",
                        prio,
                    )
                )

        # ------------------------------------------------------------------
        # 3. 不同投開票所「全體候選人票數一模一樣」
        # ------------------------------------------------------------------
        valid_norm = df_norm[df_norm["valid_votes"] > 0].copy()
        if not valid_norm.empty:
            valid_norm["_tup"] = valid_norm[act_cand_cols].apply(lambda r: tuple(int(x) for x in r), axis=1)
            n_act = len(act_cands)
            for tup, grp in valid_norm.groupby("_tup"):
                if len(grp) < 2:
                    continue
                grp_rows = grp.to_dict("records")
                is_three_plus = n_act >= 3
                anom_label = "3人以上全體撞票" if is_three_plus else "2人全體撞票"
                risk_lvl = "高度可疑" if is_three_plus else "可留意（可能是巧合）"

                for r_item in grp_rows:
                    sid = str(r_item["station_id"])
                    peers = [p for p in grp_rows if str(p["station_id"]) != sid]
                    if not peers:
                        continue
                    peer_txt = "、".join(
                        f"{p['township']}第{p['station_id']}所(列{int(p['excel_row'])})" for p in peers[:4]
                    )
                    same_tw = any(p["township"] == r_item["township"] for p in peers)
                    adj_p = any(
                        sid.isdigit() and str(p["station_id"]).isdigit() and abs(int(sid) - int(p["station_id"])) == 1
                        for p in peers
                    )
                    extra = ""
                    if same_tw or adj_p:
                        notes = [x for x, flag in (("同鄉鎮市區", same_tw), ("編號相鄰", adj_p)) if flag]
                        extra = f"（{'且'.join(notes)}）"

                    vote_pair_txt = "、".join(f"{c.name}{v}票" for c, v in zip(act_cands, tup))
                    prio = (500.0 + n_act * 20.0 + int(r_item["valid_votes"]) / 20.0) if is_three_plus else (120.0 + (40.0 if adj_p else 0.0))

                    anomalies.append(
                        _make_anomaly(
                            cfg.label, ds.county, str(r_item["township"]), str(r_item["village"]), ds.district, sid,
                            risk_lvl, anom_label, False,
                            str(r_item["source_file"]), str(r_item["sheet_name"]), int(r_item["excel_row"]),
                            vote_pair_txt, f"另有 {len(peers)} 所完全相同",
                            f"本所與 {peer_txt} 的 {n_act} 位候選人得票數一模一樣{extra}。",
                            prio,
                        )
                    )

        # ------------------------------------------------------------------
        # 4. 熱門候選人異常 0 票，或「單獨一所」離奇暴跌／疑似填反
        # ------------------------------------------------------------------
        major_cands = [
            c for c in act_cands
            if dist_valid_total > 0 and (cand_totals[c.col_key] / dist_valid_total) >= 0.15
        ]
        for c in act_cands:
            df_norm[f"_sh_{c.col_key}"] = np.where(
                df_norm["valid_votes"] > 0, df_norm[c.col_key] / df_norm["valid_votes"], np.nan
            )

        norm_rows = df_norm.to_dict("records")
        by_tv, by_tw, by_tw_num = _build_neighbor_index(norm_rows)

        for mc in major_cands:
            mc_share_pct = cand_totals[mc.col_key] / dist_valid_total
            sc = f"_sh_{mc.col_key}"
            for row in norm_rows:
                if int(row["valid_votes"]) <= 0:
                    continue
                v_mc = int(row[mc.col_key])
                if v_mc == 0:
                    sid = str(row["station_id"])
                    tw = str(row["township"])
                    vl = str(row["village"])
                    nbrs = _get_local_neighbors_fast(row, by_tv, by_tw)
                    nbr_vals = [float(r[sc]) for r in nbrs if pd.notna(r[sc])]
                    nbr_med = float(np.median(nbr_vals)) if nbr_vals else mc_share_pct
                    anomalies.append(
                        _make_anomaly(
                            cfg.label, ds.county, tw, vl, ds.district, sid,
                            "高度可疑", "熱門候選人異常 0 票", False,
                            str(row["source_file"]), str(row["sheet_name"]), int(row["excel_row"]),
                            f"{mc.name} 得 0 票", f"全選區平均 {mc_share_pct:.1%}（鄰近所別中位數 {nbr_med:.1%}）",
                            f"本選區平均得票率達 {mc_share_pct:.1%} 的主要候選人 {mc.name}，在本所竟得 0 票（周遭所別約 {nbr_med:.1%}）。",
                            650.0 + mc_share_pct * 100.0 + min(int(row["valid_votes"]) / 50.0, 50.0),
                        )
                    )

        # 單獨一所疑似票數填反（過濾正常聚落）
        sc1, sc2 = f"_sh_{top1.col_key}", f"_sh_{top2.col_key}"
        swapped_ids: set[int] = set()
        for row in norm_rows:
            if int(row["valid_votes"]) <= 0:
                continue
            sid = str(row["station_id"])
            tw = str(row["township"])
            vl = str(row["village"])
            s1, s2 = float(row[sc1]), float(row[sc2])

            nbrs = _get_local_neighbors_fast(row, by_tv, by_tw)
            if len(nbrs) < 2:
                continue
            mu1 = float(np.median([float(r[sc1]) for r in nbrs]))
            mu2 = float(np.median([float(r[sc2]) for r in nbrs]))
            if abs(mu1 - mu2) < 0.12:
                continue
            if (s1 - s2) * (mu1 - mu2) >= 0:
                continue

            adj_rows = _adjacent_stations_fast(row, by_tw_num)
            if any(((float(ar[sc1]) - float(ar[sc2])) * (mu1 - mu2)) < 0 for ar in adj_rows):
                continue

            d_orig = abs(s1 - mu1) + abs(s2 - mu2)
            d_swap = abs(s2 - mu1) + abs(s1 - mu2)
            if d_orig >= 0.30 and d_swap <= 0.12 and d_swap < 0.35 * d_orig:
                swapped_ids.add(id(row))
                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "高度可疑", "單獨一所疑似票數填反", False,
                        str(row["source_file"]), str(row["sheet_name"]), int(row["excel_row"]),
                        f"{top1.name} {int(row[top1.col_key])}票({s1:.1%}) / {top2.name} {int(row[top2.col_key])}票({s2:.1%})",
                        f"鄰近所別平均 {top1.name} {mu1:.1%} / {top2.name} {mu2:.1%}",
                        f"同一村里或相鄰所別多由 {top1.name if mu1 > mu2 else top2.name} 領先，唯獨本所兩人得票數剛好顛倒，若對調則與周遭趨勢幾乎一致。",
                        750.0 + d_orig * 100.0,
                    )
                )

        # 單獨一所離奇暴跌（非 0 票、非疑似填反、且過濾連續多所同步偏離）
        for mc in major_cands:
            sc = f"_sh_{mc.col_key}"
            for row in norm_rows:
                if id(row) in swapped_ids or int(row["valid_votes"]) <= 0 or int(row[mc.col_key]) == 0:
                    continue
                sid = str(row["station_id"])
                tw = str(row["township"])
                vl = str(row["village"])
                s_val = float(row[sc])

                nbrs = _get_local_neighbors_fast(row, by_tv, by_tw)
                if len(nbrs) < 3:
                    continue
                nbr_vals = [float(r[sc]) for r in nbrs]
                nbr_min = min(nbr_vals)
                nbr_max = max(nbr_vals)
                nbr_med = float(np.median(nbr_vals))
                if nbr_min < 0.20:
                    continue
                drop_from_min = nbr_min - s_val
                drop_from_med = nbr_med - s_val
                if drop_from_min < 0.20 or drop_from_med < 0.25:
                    continue

                adj_rows = _adjacent_stations_fast(row, by_tw_num)
                if any((nbr_med - float(ar[sc])) >= 0.15 for ar in adj_rows):
                    continue

                anomalies.append(
                    _make_anomaly(
                        cfg.label, ds.county, tw, vl, ds.district, sid,
                        "高度可疑", "單獨一所離奇暴跌", False,
                        str(row["source_file"]), str(row["sheet_name"]), int(row["excel_row"]),
                        f"{mc.name} {int(row[mc.col_key])}票 ({s_val:.1%})",
                        f"周遭所別 {nbr_min:.1%}～{nbr_max:.1%}（中位數 {nbr_med:.1%}）",
                        f"同村里或鄰近所別對 {mc.name} 得票率至少都有 {nbr_min:.1%}，唯獨本所單獨驟降至 {s_val:.1%}（比周遭中位數少了 {drop_from_med:.1%}）。",
                        550.0 + drop_from_med * 100.0,
                    )
                )

    return anomalies, tie_summaries


def detect_cross_election_anomalies(bundles_by_label: dict[str, CategoryBundle]) -> list[dict[str, Any]]:
    """5. 同一投開票所跨選舉投票數落差（全套 22 縣市交叉核對）。"""
    # 彙總每個 (category, county, station_id) 的總投票數（先加總同所多選區）
    # station_meta[(county, station_id)] -> {category: (total_votes, township, village, source_file, sheet_name, excel_row)}
    station_data: dict[tuple[str, str], dict[str, tuple[int, str, str, str, str, int]]] = {}
    all_counties: set[str] = set()

    for label, bundle in bundles_by_label.items():
        for ds in bundle.datasets:
            all_counties.add(ds.county)
            df = ds.stations_df
            if df.empty:
                continue
            for sid_v, v_tot_v, tw_v, vl_v, sf_v, sn_v, er_v in zip(
                df["station_id"], df["total_votes"], df["township"], df["village"],
                df["source_file"], df["sheet_name"], df["excel_row"]
            ):
                sid = str(sid_v)
                key = (ds.county, sid)
                entry = station_data.setdefault(key, {})
                v_tot = int(v_tot_v)
                tw = str(tw_v)
                vl = str(vl_v)
                sf = str(sf_v)
                sn = str(sn_v)
                er = int(er_v)
                if label in entry:
                    prev_tot, p_tw, p_vl, p_sf, p_sn, p_er = entry[label]
                    entry[label] = (prev_tot + v_tot, p_tw or tw, p_vl or vl, p_sf, p_sn, p_er)
                else:
                    entry[label] = (v_tot, tw, vl, sf, sn, er)

    anomalies: list[dict[str, Any]] = []
    for (county, sid), cat_map in sorted(station_data.items()):
        # 取任一個主選舉取得行政區名
        tw = next((v[1] for v in cat_map.values() if v[1]), "")
        vl = next((v[2] for v in cat_map.values() if v[2]), "")

        if county in SIX_CITIES:
            expected_cats = ["直轄市長", "直轄市議員", "村里長"]
            if (county, tw) in MOUNTAIN_INDIGENOUS_DISTRICTS:
                expected_cats.extend(["直轄市山地原住民區長", "直轄市山地原住民區民代表"])
            primary_cat = "直轄市長"
        elif county in PROVINCIAL_CITIES:
            expected_cats = ["縣市長", "縣市議員", "村里長"]
            primary_cat = "縣市長"
        else:
            expected_cats = ["縣市長", "縣市議員", "鄉鎮市長", "鄉鎮市民代表", "村里長"]
            primary_cat = "縣市長"

        present_vals = {c: cat_map[c][0] for c in expected_cats if c in cat_map}
        if not present_vals:
            continue
        max_v = max(present_vals.values())
        min_v = min(present_vals.values())
        is_small = max_v < SMALL_SAMPLE_THRESHOLD

        missing_cats = [c for c in expected_cats if c not in cat_map]
        ref_cat = primary_cat if primary_cat in cat_map else next(iter(present_vals.keys()))
        _, _, _, ref_sf, ref_sn, ref_er = cat_map[ref_cat]

        if missing_cats:
            if missing_cats == ["村里長"]:
                anomalies.append(
                    _make_anomaly(
                        "跨選舉核對", county, tw, vl, "跨選舉比對", sid,
                        "跨選舉缺漏（可能因停辦或重選）", "跨選舉缺漏（可能因停辦或重選）", is_small,
                        ref_sf, ref_sn, ref_er,
                        "缺少：村里長",
                        f"{ref_cat} 投票數 {cat_map[ref_cat][0]:,} 票",
                        f"第 {sid} 號投開票所在 {ref_cat} 有紀錄（{cat_map[ref_cat][0]:,} 票），但村里長清冊無此所別（可能因該村里停辦、延期或另行補選，建議核對公告）。",
                        180.0 + cat_map[ref_cat][0] / 100.0,
                    )
                )
            else:
                anomalies.append(
                    _make_anomaly(
                        "跨選舉核對", county, tw, vl, "跨選舉比對", sid,
                        "明確錯誤", "跨選舉缺漏該投開票所", is_small,
                        ref_sf, ref_sn, ref_er,
                        f"缺少：{'、'.join(missing_cats)}",
                        f"{ref_cat} 投票數 {cat_map[ref_cat][0]:,} 票",
                        f"同日同時舉辦的選舉中，第 {sid} 號投開票所在 {ref_cat} 有紀錄（{cat_map[ref_cat][0]:,} 票），但在 {'、'.join(missing_cats)} 卻找不到該所。",
                        800.0 + cat_map[ref_cat][0] / 10.0,
                    )
                )
            continue

        diff = max_v - min_v
        diff_pct = diff / max_v if max_v > 0 else 0.0
        if diff > 100 and diff_pct > 0.15:
            max_cat = max(present_vals, key=lambda k: present_vals[k])
            min_cat = min(present_vals, key=lambda k: present_vals[k])
            detail_txt = "、".join(f"{c} {present_vals[c]:,}票" for c in expected_cats)
            anomalies.append(
                _make_anomaly(
                    "跨選舉核對", county, tw, vl, "跨選舉比對", sid,
                    "可留意（跨選舉落差）", "跨選舉投票數落差過大", is_small,
                    cat_map[min_cat][3], cat_map[min_cat][4], cat_map[min_cat][5],
                    f"{min_cat} {min_v:,} 票 vs {max_cat} {max_v:,} 票",
                    f"差距 {diff:,} 票（{diff_pct:.1%}）",
                    f"同一投開票所同日不同選舉的總投票數差距達 {diff:,} 票（落差 {diff_pct:.1%}）：{detail_txt}。建議確認是否有漏登、錯行或特殊選民結構（如大量僅領特定選舉票）。",
                    300.0 + diff / 10.0,
                )
            )

    return anomalies


def run_synthetic_tests() -> None:
    """合成假資料單元測試：確認 5 類異常皆 100% 檢出，且正常聚落與極小型所別處理正確。"""
    cands = [
        CandidateInfo(no=1, name="甲候選人", party="政黨A", col_idx=3),
        CandidateInfo(no=2, name="乙候選人", party="政黨B", col_idx=4),
        CandidateInfo(no=3, name="丙候選人", party="無", col_idx=5),
    ]
    rows: list[dict[str, Any]] = []
    # 基準 10 所（甲約 65%、乙約 30%、丙約 5%）
    for i in range(1, 11):
        v1, v2, v3 = 390 + i, 180 + (i % 4), 30
        valid = v1 + v2 + v3
        tot = valid + 10
        rows.append(
            {
                "county": "測試縣", "township": "測試鄉", "village": "測試村",
                "station_id": str(i), "source_file": "syn.xls", "sheet_name": "測試縣", "excel_row": 5 + i,
                "valid_votes": valid, "invalid_votes": 10, "total_votes": tot,
                "issued_not_cast": 0, "issued_votes": tot, "unused_votes": 1000 - tot, "eligible_voters": 1000,
                "cand_1": v1, "cand_2": v2, "cand_3": v3, "is_small_sample": False,
            }
        )

    # 1. 帳目算錯（所 15）
    rows.append({**rows[0], "station_id": "15", "excel_row": 16, "valid_votes": 500})
    # 2. 同所平手（所 21 與 22 相鄰平手）
    rows.append({**rows[0], "station_id": "21", "excel_row": 17, "cand_1": 295, "cand_2": 295, "cand_3": 10, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    rows.append({**rows[0], "station_id": "22", "excel_row": 18, "cand_1": 290, "cand_2": 290, "cand_3": 20, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    # 3. 3人以上撞票（所 31 與 32）
    rows.append({**rows[0], "station_id": "31", "excel_row": 19, "cand_1": 401, "cand_2": 185, "cand_3": 14, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    rows.append({**rows[0], "station_id": "32", "excel_row": 20, "cand_1": 401, "cand_2": 185, "cand_3": 14, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    # 4a. 熱門候選人 0 票（所 41）
    rows.append({**rows[0], "station_id": "41", "excel_row": 21, "cand_1": 0, "cand_2": 580, "cand_3": 20, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    # 4b. 單獨一所疑似填反（所 51）
    rows.append({**rows[0], "station_id": "51", "excel_row": 22, "cand_1": 182, "cand_2": 395, "cand_3": 30, "valid_votes": 607, "total_votes": 617, "issued_votes": 617, "unused_votes": 383})
    # 4c. 單獨一所離奇暴跌（暴跌村：所 61 單獨暴跌，62-64 正常）
    for sid_n, er_n in (("62", 23), ("63", 24), ("64", 25)):
        rows.append({**rows[0], "village": "暴跌村", "station_id": sid_n, "excel_row": er_n})
    rows.append({**rows[0], "village": "暴跌村", "station_id": "61", "excel_row": 26, "cand_1": 180, "cand_2": 300, "cand_3": 120, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    # 4d. 正常聚落連續兩所（聚落村 所 70, 71 同步乙高甲低）應被過濾不報填反/暴跌
    rows.append({**rows[0], "village": "聚落村", "station_id": "70", "excel_row": 24, "cand_1": 180, "cand_2": 390, "cand_3": 30, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    rows.append({**rows[0], "village": "聚落村", "station_id": "71", "excel_row": 25, "cand_1": 185, "cand_2": 385, "cand_3": 30, "valid_votes": 600, "total_votes": 610, "issued_votes": 610, "unused_votes": 390})
    # 極小型所別（所 99, total_votes=30 < 50）
    rows.append({**rows[0], "station_id": "99", "excel_row": 26, "cand_1": 0, "cand_2": 29, "cand_3": 0, "valid_votes": 29, "invalid_votes": 1, "total_votes": 30, "issued_votes": 30, "unused_votes": 20, "eligible_voters": 50, "is_small_sample": True})

    syn_cfg = CategoryConfig("test", "縣市長", 1, "single_sheet_county", True, "county", True)
    syn_ds = DistrictDataset("縣市長", "測試縣", "", "測試縣", "測試縣", "syn.xls", "syn.xls", "測試縣", cands, False, pd.DataFrame(rows))
    syn_bundle = CategoryBundle(syn_cfg, [], Path("."), Path("."), [], [syn_ds])
    anom_list, _ = detect_category_anomalies(syn_bundle)
    adf = pd.DataFrame(anom_list)

    def has(sid: str, kw: str) -> bool:
        sub = adf[(adf["投開票所編號"] == sid) & (adf["異常類型"].str.contains(kw)) & (~adf["是否極小型所別"])]
        return not sub.empty

    assert has("15", "帳目算錯"), "自測失敗：未檢出帳目算錯"
    assert has("21", "平手") and has("22", "平手"), "自測失敗：未檢出同所平手"
    assert has("31", "3人以上全體撞票") and has("32", "3人以上全體撞票"), "自測失敗：未檢出3人以上撞票"
    assert has("41", "熱門候選人異常 0 票"), "自測失敗：未檢出熱門 0 票"
    assert has("51", "填反"), "自測失敗：未檢出單獨一所疑似填反"
    assert has("61", "暴跌"), "自測失敗：未檢出單獨一所離奇暴跌"
    assert adf[adf["投開票所編號"].isin(["70", "71"]) & adf["異常類型"].str.contains("填反|暴跌")].empty, "自測失敗：正常聚落未過濾"
    assert adf[adf["投開票所編號"] == "99"].empty, "自測失敗：極小型所別混入一般異常"

    # 5. 跨選舉投票數落差測試（含多選區加總不誤報、單選落差 >15% 且 >100 票必抓）
    def make_cross_bundle(label: str, recs: list[dict[str, Any]]) -> CategoryBundle:
        c = CategoryConfig(label, label, 1, "single_sheet_county", True, "county", True)
        ds = DistrictDataset(label, "測試縣", "", label, label, f"{label}.xls", f"{label}.xls", "測試縣", cands, False, pd.DataFrame(recs))
        return CategoryBundle(c, [], Path("."), Path("."), [], [ds])

    b_may = make_cross_bundle("縣市長", [
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "1", "source_file": "m.xls", "sheet_name": "測試縣", "excel_row": 6, "total_votes": 600},
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "2", "source_file": "m.xls", "sheet_name": "測試縣", "excel_row": 7, "total_votes": 600},
    ])
    # 議員所 1 分兩選區 500 + 100 = 600（不應誤報）；所 2 僅 400 票（差 200 票 = 33.3%，應抓出）
    b_counc = make_cross_bundle("縣市議員", [
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "1", "source_file": "c.xls", "sheet_name": "第1選舉區", "excel_row": 6, "total_votes": 500},
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "1", "source_file": "c.xls", "sheet_name": "第2選舉區", "excel_row": 6, "total_votes": 100},
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "2", "source_file": "c.xls", "sheet_name": "第1選舉區", "excel_row": 7, "total_votes": 400},
    ])
    b_twm = make_cross_bundle("鄉鎮市長", [
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "1", "source_file": "t.xls", "sheet_name": "測試鄉", "excel_row": 6, "total_votes": 600},
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "2", "source_file": "t.xls", "sheet_name": "測試鄉", "excel_row": 7, "total_votes": 600},
    ])
    b_rep = make_cross_bundle("鄉鎮市民代表", [
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "1", "source_file": "r.xls", "sheet_name": "測試鄉", "excel_row": 6, "total_votes": 600},
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "2", "source_file": "r.xls", "sheet_name": "測試鄉", "excel_row": 7, "total_votes": 600},
    ])
    b_vil = make_cross_bundle("村里長", [
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "1", "source_file": "v.xls", "sheet_name": "測試鄉", "excel_row": 6, "total_votes": 600},
        {"county": "測試縣", "township": "測試鄉", "village": "測試村", "station_id": "2", "source_file": "v.xls", "sheet_name": "測試鄉", "excel_row": 7, "total_votes": 600},
    ])
    cross_res = detect_cross_election_anomalies({
        "縣市長": b_may, "縣市議員": b_counc, "鄉鎮市長": b_twm, "鄉鎮市民代表": b_rep, "村里長": b_vil
    })
    cross_sids = {r["投開票所編號"] for r in cross_res}
    assert "1" not in cross_sids, "自測失敗：多選區加總後仍誤報跨選舉落差"
    assert "2" in cross_sids, "自測失敗：未檢出跨選舉投票數落差"
    print("[合成測試通過] 5 大類異常 100% 檢出，正常聚落與極小型所別隔離正確。")


def verify_excel_backrefs(
    bundles: list[CategoryBundle], rows_to_check: list[dict[str, Any]]
) -> int:
    """回查指定異常列的原始 .xls 檔名、工作表名與 1-based Excel 列號。"""
    file_lookup: dict[str, Path] = {}
    has_admin_lookup: dict[str, bool] = {}
    for b in bundles:
        for fp in b.main_files:
            file_lookup[fp.name] = fp
            has_admin_lookup[fp.name] = b.config.has_admin_col

    wb_cache: dict[str, xlrd.book.Book] = {}
    checked = 0
    for row in rows_to_check:
        sf = str(row.get("原始檔名", ""))
        sn = str(row.get("工作表名", ""))
        er = row.get("Excel列號", "")
        sid = str(row.get("投開票所編號", ""))
        if not sf or er == "" or not sid:
            continue
        fp = file_lookup.get(sf)
        if fp is None:
            raise AssertionError(f"找不到原始檔名: {sf}")
        if sf not in wb_cache:
            wb_cache[sf] = xlrd.open_workbook(str(fp), formatting_info=False)
        wb = wb_cache[sf]
        sh = wb.sheet_by_name(sn)
        sid_col = 2 if has_admin_lookup[sf] else 1
        actual_sid = normalize_station_id(sh.cell_value(int(er) - 1, sid_col))
        if actual_sid != sid:
            raise AssertionError(
                f"Excel 回查不一致: {sf} [{sn}] 列 {er} 預期所號={sid}, 實際={actual_sid}"
            )
        checked += 1
    return checked


def verify_no_jargon(report_paths: list[Path]) -> None:
    """確保所有白話報告不含任何統計術語或英文異常代碼。"""
    for p in report_paths:
        txt = p.read_text(encoding="utf-8")
        for term in FORBIDDEN_REPORT_TERMS:
            if term in txt:
                raise AssertionError(f"報告 {p} 出現禁止的術語或代碼: {term}")


def _category_health_badge(acct_cnt: int, zero_cnt: int, dup3_cnt: int, high_cnt: int) -> str:
    if acct_cnt > 0:
        return "🔴 發現明確錯誤"
    if zero_cnt > 0 or dup3_cnt > 0 or high_cnt > 0:
        return "🟡 有零星個案需抽查"
    return "🟢 正常"


def generate_all_reports(
    bundles: list[CategoryBundle],
    anom_df: pd.DataFrame,
    tie_df: pd.DataFrame,
    cross_anomalies: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """產出 summary_report.md、9 份獨立類別報告與 all_anomalies.csv，並回傳主報告重點列供回查。"""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    normal_anom = anom_df[~anom_df["是否極小型所別"]].copy()
    small_anom = anom_df[anom_df["是否極小型所別"]].copy()

    # 1. 產出 9 大類選舉健康度總表
    health_rows: list[dict[str, Any]] = []
    for b in bundles:
        lbl = b.config.label
        total_st = sum(len(ds.stations_df) for ds in b.datasets)
        cat_norm = normal_anom[normal_anom["選舉類別"] == lbl]
        acct_cnt = int(cat_norm["異常類型"].str.startswith("帳目算錯").sum())
        zero_cnt = int((cat_norm["異常類型"] == "熱門候選人異常 0 票").sum())
        dup3_cnt = int((cat_norm["異常類型"] == "3人以上全體撞票").sum())
        tie_cnt = int((cat_norm["異常類型"] == "同所前兩大候選人平手").sum())
        high_cnt = int(cat_norm["風險等級"].isin(["明確錯誤", "高度可疑"]).sum())
        recon_ok = "0 誤差" if not b.recon_issues else f"有 {len(b.recon_issues)} 項差異"

        health_rows.append(
            {
                "選舉類別": lbl,
                "檔案數": len(b.main_files),
                "總投票所數": f"{total_st:,}",
                "對帳是否 0 誤差": recon_ok,
                "帳目錯誤數": acct_cnt,
                "熱門 0 票數": zero_cnt,
                "3人以上撞票數": dup3_cnt,
                "同所平手所數": tie_cnt,
                "白話總評": _category_health_badge(acct_cnt, zero_cnt, dup3_cnt, high_cnt),
            }
        )

    # 2. 六都直轄市長 + 16 縣市長 同所平手專區
    mayor_ties_summary = tie_df[tie_df["選舉類別"].isin(["直轄市長", "縣市長"])].copy()
    mayor_tie_details = normal_anom[
        (normal_anom["選舉類別"].isin(["直轄市長", "縣市長"]))
        & (normal_anom["異常類型"] == "同所前兩大候選人平手")
    ].copy()
    six_city_tie_rows = mayor_tie_details[mayor_tie_details["選舉類別"] == "直轄市長"].to_dict("records")

    # 3. 精選全台灣最值得打開 Excel 抽查的前 15 個異常個案（不含跨選舉，或可混排但優先明確錯誤與高度可疑）
    top15_candidates = normal_anom[normal_anom["風險等級"].isin(["明確錯誤", "高度可疑"])].copy()
    if len(top15_candidates) < 15:
        top15_candidates = normal_anom.copy()
    top15_candidates = top15_candidates.sort_values(by=["_priority_score"], ascending=False).head(15)
    top15_rows = top15_candidates.to_dict("records")

    # 4. 撰寫主報告 output/summary_report.md
    total_files = sum(len(b.main_files) for b in bundles)
    total_all_stations = sum(len(ds.stations_df) for b in bundles for ds in b.datasets)
    total_small_stations = sum(int(ds.stations_df["is_small_sample"].sum()) for b in bundles for ds in b.datasets if not ds.stations_df.empty)
    all_recon_issues = [iss for b in bundles for iss in b.recon_issues]

    s_lines: list[str] = []
    s_lines.append("# 115年全國九合一選舉投開票所資料查核總報告")
    s_lines.append("")
    s_lines.append(
        f"本報告全面掃描並核對全國 **{total_files} 個縣市明細檔**（涵蓋 9 大類選舉、共 **{total_all_stations:,} 所次**開票紀錄），"
        f"已先剔除總投票數未滿 50 票的極小型投開票所（共 {total_small_stations:,} 所次，避免少數選票波動造成誤判），"
        "僅彙整一般投開票所最值得人工開檔抽查的異常項目。"
    )
    s_lines.append("")
    s_lines.append("## 一、9 大類選舉健康度總表")
    s_lines.append("")
    s_lines.append(pd.DataFrame(health_rows).to_markdown(index=False))
    s_lines.append("")
    if all_recon_issues:
        s_lines.append("> **官方清冊對帳差異註記**：以下項目經確認為官方原始檔案本身數字差異，並非解析漏列：")
        for iss in all_recon_issues[:20]:
            s_lines.append(f"> - {iss}")
        s_lines.append("")
    else:
        s_lines.append("> **對帳結果**：9 大類選舉共 100 個縣市明細檔與中選會官方選舉結果清冊、政黨得票表逐一比對，**全數 0 誤差**。")
        s_lines.append("")

    s_lines.append("## 二、六都直轄市長＋16 縣市長「同所前兩大候選人平手」專區")
    s_lines.append("")
    s_lines.append("針對全國 22 縣市長選舉，下表列出各縣市前兩大候選人在同一個投開票所「票數完全一樣」的實際所數，並依各縣市實際得票差距分佈推算自然巧合預期數量：")
    s_lines.append("")
    if not mayor_ties_summary.empty:
        s_lines.append(
            mayor_ties_summary[
                ["選舉類別", "縣市", "一般所數", "平手所數", "平手佔比", "自然預期平手數", "白話判讀", "前兩大候選人"]
            ].to_markdown(index=False)
        )
        s_lines.append("")

    s_lines.append("### 2.1 六都直轄市長同所平手完整明細")
    s_lines.append("")
    six_df = mayor_tie_details[mayor_tie_details["選舉類別"] == "直轄市長"]
    if six_df.empty:
        s_lines.append("六都直轄市長無同所平手個案。")
    else:
        s_lines.append(
            six_df[["縣市", "鄉鎮市區", "村里別", "投開票所編號", "實際情況", "原始檔名", "工作表名", "Excel列號", "白話說明"]].to_markdown(index=False)
        )
    s_lines.append("")

    s_lines.append("### 2.2 16 縣市長同所平手完整明細")
    s_lines.append("")
    c16_df = mayor_tie_details[mayor_tie_details["選舉類別"] == "縣市長"]
    if c16_df.empty:
        s_lines.append("16 縣市長無同所平手個案。")
    else:
        s_lines.append(
            c16_df[["縣市", "鄉鎮市區", "村里別", "投開票所編號", "實際情況", "原始檔名", "工作表名", "Excel列號", "白話說明"]].to_markdown(index=False)
        )
    s_lines.append("")

    s_lines.append("## 三、全台灣最值得打開 Excel 抽查的前 15 個異常個案")
    s_lines.append("")
    if not top15_candidates.empty:
        top15_view = top15_candidates[
            ["選舉類別", "縣市", "鄉鎮市區", "村里別", "投開票所編號", "原始檔名", "工作表名", "Excel列號", "白話說明"]
        ]
        s_lines.append(top15_view.to_markdown(index=False))
    else:
        s_lines.append("未發現明確錯誤或高度可疑之異常個案。")
    s_lines.append("")

    s_lines.append("## 四、同一投開票所「跨選舉投票數落差」重點整理")
    s_lines.append("")
    cross_norm = [c for c in cross_anomalies if not c["是否極小型所別"]]
    cross_err = [c for c in cross_norm if c["風險等級"] == "明確錯誤"]
    cross_missing_vill = [c for c in cross_norm if c["風險等級"] == "跨選舉缺漏（可能因停辦或重選）"]
    cross_gap = [c for c in cross_norm if c["風險等級"] == "可留意（跨選舉落差）"]
    s_lines.append(
        f"全台灣 22 縣市同投開票所編號跨層級核對結果：共發現 **{len(cross_err)}** 筆非村里長缺漏所別、**{len(cross_gap)}** 筆總投票數落差超過 15% 且超過 100 票的個案，以及 **{len(cross_missing_vill)}** 筆村里長清冊缺漏（可能因停辦、延期或另行補選）。"
    )
    s_lines.append("")
    if cross_err or cross_gap:
        cross_focus_df = pd.DataFrame(cross_err + cross_gap).sort_values(by=["_priority_score"], ascending=False).head(15)
        s_lines.append(
            cross_focus_df[["縣市", "鄉鎮市區", "村里別", "投開票所編號", "實際情況", "參考基準", "原始檔名", "Excel列號", "白話說明"]].to_markdown(index=False)
        )
        s_lines.append("")
    if cross_missing_vill:
        s_lines.append("### 4.1 村里長清冊缺漏清單（可能因停辦或重選）")
        s_lines.append("")
        miss_df = pd.DataFrame(cross_missing_vill).sort_values(by=["_priority_score"], ascending=False)
        s_lines.append(
            miss_df[["縣市", "鄉鎮市區", "村里別", "投開票所編號", "實際情況", "參考基準", "原始檔名", "Excel列號", "白話說明"]].to_markdown(index=False)
        )
        s_lines.append("")

    s_lines.append("## 五、各選舉類別獨立明細報告與檔案導覽")
    s_lines.append("")
    s_lines.append(f"- 完整異常總表（可用 Excel 直接開啟）：`output/all_anomalies.csv`（一般所別 {len(normal_anom):,} 筆；極小型所別 {len(small_anom):,} 筆）")
    for b in bundles:
        s_lines.append(f"- **{b.config.label}**：`output/reports/{b.config.label}.md`")
    s_lines.append("")

    (OUTPUT_DIR / "summary_report.md").write_text("\n".join(s_lines), encoding="utf-8")

    # 5. 產出 9 份獨立類別報告 output/reports/<類別>.md
    for b in bundles:
        lbl = b.config.label
        cat_norm = normal_anom[normal_anom["選舉類別"] == lbl]
        cat_small = small_anom[small_anom["選舉類別"] == lbl]
        cat_ties = tie_df[tie_df["選舉類別"] == lbl]

        r_lines: list[str] = []
        r_lines.append(f"# 115年{lbl}選舉投開票所查核明細報告")
        r_lines.append("")
        r_lines.append("## 1. 檔案涵蓋與官方對帳結果")
        r_lines.append(f"- **明細檔案數**：{len(b.main_files)} 個")
        r_lines.append(f"- **選區數**：{len(b.datasets)} 個（其中同額競選選區 {sum(1 for d in b.datasets if d.is_uncontested)} 個）")
        r_lines.append(f"- **已依規則略過資歷與性別統計表**：{', '.join(b.ignored_files) if b.ignored_files else '無'}")
        r_lines.append("")
        r_lines.append(b.recon_df.to_markdown(index=False))
        r_lines.append("")
        if b.recon_issues:
            r_lines.append("### 對帳差異說明")
            for iss in b.recon_issues:
                r_lines.append(f"- {iss}")
            r_lines.append("")

        r_lines.append("## 2. 重點異常摘要")
        if cat_norm.empty:
            r_lines.append("本類別一般投開票所（總投票數 50 票以上）未發現異常。")
        else:
            cnt_tbl = (
                cat_norm.groupby(["風險等級", "異常類型"])
                .size()
                .reset_index(name="筆數")
                .sort_values(by="筆數", ascending=False)
            )
            r_lines.append(cnt_tbl.to_markdown(index=False))
        r_lines.append("")

        if not cat_ties.empty:
            r_lines.append("## 3. 同所前兩大候選人平手統計")
            r_lines.append(cat_ties.sort_values(by="平手所數", ascending=False).head(30).to_markdown(index=False))
            r_lines.append("")

        r_lines.append("## 4. 異常明細清單（一般投開票所）")
        if cat_norm.empty:
            r_lines.append("無。")
        else:
            show_cols = ["縣市", "鄉鎮市區", "村里別", "選區", "投開票所編號", "風險等級", "異常類型", "實際情況", "原始檔名", "工作表名", "Excel列號", "白話說明"]
            top_cat = cat_norm.sort_values(by="_priority_score", ascending=False).head(150)
            if len(cat_norm) > 150:
                r_lines.append(f"共 {len(cat_norm)} 筆異常，下表依嚴重程度列出前 150 筆（完整清單請見 `output/all_anomalies.csv`）：")
                r_lines.append("")
            r_lines.append(top_cat[show_cols].to_markdown(index=False))
        r_lines.append("")

        r_lines.append("## 5. 極小型投開票所清單（總投票數未滿 50 票）")
        if cat_small.empty:
            r_lines.append("極小型投開票所未檢出帳目錯誤。")
        else:
            r_lines.append(
                cat_small[["縣市", "鄉鎮市區", "村里別", "投開票所編號", "異常類型", "原始檔名", "工作表名", "Excel列號", "白話說明"]].to_markdown(index=False)
            )
        r_lines.append("")

        (REPORTS_DIR / f"{lbl}.md").write_text("\n".join(r_lines), encoding="utf-8")

    # 6. 產出完整異常總表 output/all_anomalies.csv
    csv_cols = [
        "選舉類別", "縣市", "鄉鎮市區", "村里別", "選區", "投開票所編號",
        "風險等級", "異常類型", "是否極小型所別",
        "原始檔名", "工作表名", "Excel列號",
        "實際情況", "參考基準", "白話說明",
    ]
    out_df = anom_df[csv_cols].copy() if not anom_df.empty else pd.DataFrame(columns=csv_cols)
    out_df.to_csv(OUTPUT_DIR / "all_anomalies.csv", index=False, encoding="utf-8-sig")

    return top15_rows, six_city_tie_rows


def _clean_row_for_web(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "category": str(row.get("選舉類別", "")),
        "county": str(row.get("縣市", "")),
        "township": str(row.get("鄉鎮市區", "")),
        "village": str(row.get("村里別", "")),
        "district": str(row.get("選區", "")),
        "station_id": str(row.get("投開票所編號", "")),
        "risk_level": str(row.get("風險等級", "")),
        "anomaly_type": str(row.get("異常類型", "")),
        "source_file": str(row.get("原始檔名", "")),
        "sheet_name": str(row.get("工作表名", "")),
        "excel_row": "" if row.get("Excel列號", "") == "" else int(row["Excel列號"]),
        "actual_val": str(row.get("實際情況", "")),
        "baseline_val": str(row.get("參考基準", "")),
        "plain_desc": str(row.get("白話說明", "")),
    }


def export_web_data(
    bundles: list[CategoryBundle],
    anom_df: pd.DataFrame,
    tie_df: pd.DataFrame,
    cross_anomalies: list[dict[str, Any]],
    top15_rows: list[dict[str, Any]],
    out_path: Path = DOCS_DIR / "report_data.js",
) -> None:
    """匯出純靜態網站資料 docs/report_data.js（window.ELECTION_REPORT_DATA）。"""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    normal_anom = anom_df[~anom_df["是否極小型所別"]].copy()
    small_anom = anom_df[anom_df["是否極小型所別"]].copy()

    total_files = sum(len(b.main_files) for b in bundles)
    total_all_stations = sum(len(ds.stations_df) for b in bundles for ds in b.datasets)
    total_small_stations = sum(
        int(ds.stations_df["is_small_sample"].sum())
        for b in bundles
        for ds in b.datasets
        if not ds.stations_df.empty
    )

    health_summary: list[dict[str, Any]] = []
    recon_discrepancies: list[dict[str, Any]] = []
    for b in bundles:
        lbl = b.config.label
        total_st = sum(len(ds.stations_df) for ds in b.datasets)
        cat_norm = normal_anom[normal_anom["選舉類別"] == lbl]
        acct_cnt = int(cat_norm["異常類型"].str.startswith("帳目算錯").sum())
        zero_cnt = int((cat_norm["異常類型"] == "熱門候選人異常 0 票").sum())
        dup3_cnt = int((cat_norm["異常類型"] == "3人以上全體撞票").sum())
        tie_cnt = int((cat_norm["異常類型"] == "同所前兩大候選人平手").sum())
        high_cnt = int(cat_norm["風險等級"].isin(["明確錯誤", "高度可疑"]).sum())
        verdict = _category_health_badge(acct_cnt, zero_cnt, dup3_cnt, high_cnt)
        verdict_level = "error" if acct_cnt > 0 else ("warn" if high_cnt > 0 else "ok")
        recon_status = "0 誤差" if not b.recon_issues else f"有 {len(b.recon_issues)} 項差異"

        health_summary.append(
            {
                "category": lbl,
                "files": len(b.main_files),
                "stations": total_st,
                "recon_status": recon_status,
                "recon_issue_count": len(b.recon_issues),
                "accounting_errors": acct_cnt,
                "major_zero_votes": zero_cnt,
                "dup3_count": dup3_cnt,
                "tie_count": tie_cnt,
                "verdict": verdict,
                "verdict_level": verdict_level,
            }
        )
        recon_discrepancies.extend(b.recon_issue_records)

    cand_diff_places = {(r["category"], r["county"], r["district"]) for r in recon_discrepancies if r.get("level") == "candidate"}
    recon_diff_district_count = len(cand_diff_places) if cand_diff_places else len(
        {(r["category"], r["county"], r["district"]) for r in recon_discrepancies}
    )

    mayor_ties_df = tie_df[tie_df["選舉類別"].isin(["直轄市長", "縣市長"])].copy()
    mayor_ties_summary: list[dict[str, Any]] = []
    for _, row in mayor_ties_df.iterrows():
        exp_val = row["自然預期平手數"]
        mayor_ties_summary.append(
            {
                "category": str(row["選舉類別"]),
                "county": str(row["縣市"]),
                "stations": int(row["一般所數"]),
                "actual_ties": int(row["平手所數"]),
                "tie_rate_pct": str(row["平手佔比"]),
                "expected_ties": 0.0 if exp_val == "-" else float(exp_val),
                "verdict": str(row["白話判讀"]),
                "candidates": str(row["前兩大候選人"]),
            }
        )

    mayor_tie_details_df = normal_anom[
        (normal_anom["選舉類別"].isin(["直轄市長", "縣市長"]))
        & (normal_anom["異常類型"] == "同所前兩大候選人平手")
    ].copy()
    mayor_ties_details = [_clean_row_for_web(r) for r in mayor_tie_details_df.to_dict("records")]

    cross_norm = [c for c in cross_anomalies if not c["是否極小型所別"]]
    cross_gaps = [
        _clean_row_for_web(c)
        for c in sorted(
            [x for x in cross_norm if x["風險等級"] == "可留意（跨選舉落差）"],
            key=lambda x: x["_priority_score"],
            reverse=True,
        )
    ]
    cross_missing = [
        _clean_row_for_web(c)
        for c in sorted(
            [x for x in cross_norm if x["風險等級"] in ("明確錯誤", "跨選舉缺漏（可能因停辦或重選）")],
            key=lambda x: x["_priority_score"],
            reverse=True,
        )
    ]

    all_anomalies_web = [_clean_row_for_web(r) for r in normal_anom.to_dict("records")]
    top15_web = [_clean_row_for_web(r) for r in top15_rows]

    categories_opt = [b.config.label for b in bundles] + ["跨選舉核對"]
    counties_opt = sorted({r["county"] for r in all_anomalies_web if r["county"]})
    risk_opt = [r for r in RISK_ORDER if any(a["risk_level"] == r for a in all_anomalies_web)]
    type_opt = sorted({r["anomaly_type"] for r in all_anomalies_web if r["anomaly_type"]})

    payload = {
        "meta": {
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_files": total_files,
            "total_categories": len(bundles),
            "total_station_records": total_all_stations,
            "small_sample_records": total_small_stations,
            "normal_anomaly_count": int(len(normal_anom)),
            "small_anomaly_count": int(len(small_anom)),
            "accounting_error_count": int(normal_anom["異常類型"].str.startswith("帳目算錯").sum()),
            "recon_diff_district_count": recon_diff_district_count,
            "recon_diff_item_count": len(recon_discrepancies),
            "mayor_tie_total": int(mayor_ties_df["平手所數"].sum()) if not mayor_ties_df.empty else 0,
            "cross_gap_count": len(cross_gaps),
            "cross_missing_count": len(cross_missing),
        },
        "health_summary": health_summary,
        "mayor_ties_summary": mayor_ties_summary,
        "mayor_ties_details": mayor_ties_details,
        "recon_discrepancies": recon_discrepancies,
        "cross_election_gaps": cross_gaps,
        "cross_election_missing": cross_missing,
        "top15": top15_web,
        "all_anomalies": all_anomalies_web,
        "filter_options": {
            "categories": categories_opt,
            "counties": counties_opt,
            "risk_levels": risk_opt,
            "anomaly_types": type_opt,
        },
    }

    js_content = "window.ELECTION_REPORT_DATA = " + json.dumps(
        payload, ensure_ascii=False, separators=(",", ":")
    ) + ";\n"
    out_path.write_text(js_content, encoding="utf-8")


def main() -> None:
    print("【階段一：掃描 9 大類選舉檔案（共 100 檔）】")
    bundles = discover_all_categories()
    bundles_by_label = {b.config.label: b for b in bundles}

    for b in bundles:
        for fp in b.main_files:
            b.datasets.extend(parse_election_file(b.config, fp))
        reconcile_category(b)
        st_cnt = sum(len(ds.stations_df) for ds in b.datasets)
        status = "0 誤差" if not b.recon_issues else f"{len(b.recon_issues)} 項差異"
        print(
            f"  - {b.config.label}: {len(b.main_files)} 檔 / {len(b.datasets)} 選區 / {st_cnt:,} 所次 | 對帳: {status}"
        )
        for iss in b.recon_issues[:5]:
            print(f"      [對帳差異] {iss}")

    print("\n【階段二：合成假資料單元測試】")
    run_synthetic_tests()

    print("\n【階段三：執行真實資料 5 大類異常偵測】")
    all_anoms: list[dict[str, Any]] = []
    all_ties: list[dict[str, Any]] = []
    for b in bundles:
        anoms, ties = detect_category_anomalies(b)
        all_anoms.extend(anoms)
        all_ties.extend(ties)

    cross_anoms = detect_cross_election_anomalies(bundles_by_label)
    all_anoms.extend(cross_anoms)

    anom_df = pd.DataFrame(all_anoms)
    if not anom_df.empty:
        anom_df["_risk_ord"] = anom_df["風險等級"].map(RISK_ORDER).fillna(99)
        anom_df = (
            anom_df.sort_values(
                by=["是否極小型所別", "_risk_ord", "_priority_score"],
                ascending=[True, True, False],
            )
            .drop(columns=["_risk_ord"])
            .reset_index(drop=True)
        )
    else:
        anom_df = pd.DataFrame(
            columns=[
                "選舉類別", "縣市", "鄉鎮市區", "村里別", "選區", "投開票所編號",
                "風險等級", "異常類型", "是否極小型所別", "原始檔名", "工作表名", "Excel列號",
                "實際情況", "參考基準", "白話說明", "_priority_score",
            ]
        )

    tie_df = pd.DataFrame(all_ties)
    top15_rows, six_city_tie_rows = generate_all_reports(bundles, anom_df, tie_df, cross_anoms)
    web_data_path = DOCS_DIR / "report_data.js"
    export_web_data(bundles, anom_df, tie_df, cross_anoms, top15_rows, web_data_path)

    print("\n【階段四：回查原始 Excel 與白話報告合規檢查】")
    high_risk_rows = anom_df[
        (~anom_df["是否極小型所別"]) & (anom_df["風險等級"].isin(["明確錯誤", "高度可疑"]))
    ].to_dict("records")
    checked = verify_excel_backrefs(bundles, top15_rows + six_city_tie_rows + high_risk_rows)
    print(f"  - Excel 原始列號回查通過：{checked} 筆 100% 吻合")

    report_files = [OUTPUT_DIR / "summary_report.md", web_data_path] + sorted(REPORTS_DIR.glob("*.md"))
    for extra_doc in (DOCS_DIR / "index.html", DOCS_DIR / "app.js"):
        if extra_doc.exists():
            report_files.append(extra_doc)
    verify_no_jargon(report_files)
    print(f"  - 白話合規檢查通過：共 {len(report_files)} 份報告與網頁資料零術語、零英文代碼")
    print(f"\n完成！主報告：{OUTPUT_DIR / 'summary_report.md'}，明細總表：{OUTPUT_DIR / 'all_anomalies.csv'}，網頁資料：{web_data_path}")


if __name__ == "__main__":
    main()
