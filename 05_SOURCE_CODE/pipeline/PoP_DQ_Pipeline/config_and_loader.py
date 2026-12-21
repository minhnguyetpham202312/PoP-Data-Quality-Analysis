"""
Module 1: config_and_loader.py
Vai trò: Cấu hình tham số nghiệp vụ/thống kê, nạp dữ liệu (preprocessed.xlsx,
Dictionary.xlsx, Formula_mapping.xlsx, Raw.xlsx) và ánh xạ FIELD_ID -> tên cột.
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple, Optional
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class PipelineConfig:
    preprocessed_path: str = "preprocessed.xlsx"
    preprocessed_sheet: str = "preprocessed"
    dictionary_path: str = "Dictionary.xlsx"
    dictionary_sheet: str = "Raw_DataDictionary"
    formula_path: str = "Formula_mapping.xlsx"
    formula_sheet: str = "Formular_mapping"
    raw_path: str = "Raw.xlsx"
    raw_sheet: str = "RAW"

    # Trọng số chỉ số chất lượng dữ liệu cấp bản ghi (Record-level DQI)
    w_completeness: float = 0.30
    w_consistency: float = 0.30
    w_uniqueness: float = 0.20
    w_validity: float = 0.20

    # Ngưỡng chặn cứng (Hard Block) theo quy chuẩn Chương 4 (Mục 4.7.2)
    min_pigs: int = 1
    max_pigs: int = 10_000
    min_init_wt_per_head: float = 4.5
    max_init_wt_per_head: float = 60.0
    min_sale_wt_per_head: float = 15.0
    max_sale_wt_per_head: float = 200.0
    min_raising_days: int = 1
    max_raising_days: int = 270
    min_feed_days: int = 1
    max_feed_days: int = 180
    min_piglet_price: float = 300_000.0
    max_piglet_price: float = 5_000_000.0
    min_feed_price_kg: float = 5_000.0
    max_feed_price_kg: float = 60_000.0
    min_sale_price_kg: float = 30_000.0
    max_sale_price_kg: float = 450_000.0
    max_opex_per_head: float = 1_500_000.0


# Bộ 6 giai đoạn thức ăn: (phase_idx, product_line_id, feed_kg_id, price_kg_id, feed_days_id)
FEED_PHASES: List[Tuple[int, str, str, str, str]] = [
    (1, "F034", "F036", "F037", "F038"),
    (2, "F045", "F047", "F048", "F049"),
    (3, "F056", "F058", "F059", "F060"),
    (4, "F067", "F069", "F070", "F071"),
    (5, "F078", "F080", "F081", "F082"),
    (6, "F093", "F095", "F096", "F097"),
]

# Danh sách 16 trường bắt buộc nghiệp vụ (4 trường đã khóa + 12 trường cần khóa bổ sung)
MANDATORY_INPUT_IDS: List[str] = [
    "F008", "F015", "F022", "F032",          # Cụm khởi tạo lứa nuôi (4 trường)
    "F011", "F018", "F023",                  # Đợt xuất bán chính - Đợt 1 (3 trường)
    "F034", "F036", "F037", "F038",          # Giai đoạn thức ăn 1 (4 trường)
    "F107", "F108", "F109",                  # Chi phí vận hành ngoài cám (3 trường)
    "F119", "F121",                          # Giá bán thực tế & giá thị trường (2 trường)
]


def excel_serial_to_datetime(series: pd.Series) -> pd.Series:
    """Chuyển đổi cột ngày dạng số serial Excel (int64/float) hoặc chuỗi về datetime64."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    if pd.api.types.is_numeric_dtype(series):
        return pd.to_datetime(series, unit="D", origin="1899-12-30", errors="coerce")
    num_try = pd.to_numeric(series, errors="coerce")
    dt_from_num = pd.to_datetime(num_try, unit="D", origin="1899-12-30", errors="coerce")
    dt_from_str = pd.to_datetime(series, errors="coerce")
    return dt_from_num.fillna(dt_from_str)


def datetime_to_excel_serial(series: pd.Series) -> pd.Series:
    """Chuyển đổi cột datetime64 về số ngày serial Excel để đối chiếu công thức."""
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    dt = pd.to_datetime(series, errors="coerce")
    return (dt - pd.Timestamp("1899-12-30")).dt.total_seconds() / 86400.0


def load_pop_workspace(cfg: PipelineConfig = PipelineConfig()) -> Dict[str, object]:
    """Nạp toàn bộ tệp dữ liệu và tạo từ điển ánh xạ FIELD_ID -> tên cột thực tế."""
    df = pd.read_excel(cfg.preprocessed_path, sheet_name=cfg.preprocessed_sheet)
    dict_df = pd.read_excel(cfg.dictionary_path, sheet_name=cfg.dictionary_sheet)
    fm_df = pd.read_excel(cfg.formula_path, sheet_name=cfg.formula_sheet)

    in_scope = dict_df[dict_df["ANALYSIS_SCOPE"] == "IN_SCOPE"].copy()
    in_scope["COL_CLEAN"] = in_scope["FIELD_NAME"].astype(str).str.strip()

    df_col_map = {str(c).strip(): c for c in df.columns}
    id_to_col: Dict[str, str] = {}
    for _, row in in_scope.iterrows():
        fid = str(row["FIELD_ID"]).strip()
        cname = row["COL_CLEAN"]
        if cname in df_col_map:
            id_to_col[fid] = df_col_map[cname]

    manual_ids = in_scope[in_scope["DATA ROLE"] == "Manual input"]["FIELD_ID"].astype(str).str.strip().tolist()
    calc_ids = in_scope[in_scope["DATA ROLE"] == "Calculated"]["FIELD_ID"].astype(str).str.strip().tolist()

    return {
        "df": df,
        "dict_df": dict_df,
        "fm_df": fm_df,
        "in_scope": in_scope,
        "id_to_col": id_to_col,
        "manual_ids": manual_ids,
        "calc_ids": calc_ids,
    }
