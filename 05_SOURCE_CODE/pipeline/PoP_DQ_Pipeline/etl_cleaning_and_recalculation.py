"""
Module 4: etl_cleaning_and_recalculation.py
Vai trò: Đường ống làm sạch và chuẩn hóa dữ liệu tự động (Automated Data Cleaning
Pipeline) chạy trước khi nạp vào Power BI và trước khi PO/Manager xuất Excel
(Mục 4.7.4, 4.8.1 & 5.3.2).
"""

from typing import Dict, Tuple
import numpy as np
import pandas as pd
from config_and_loader import (
    PipelineConfig,
    FEED_PHASES,
    excel_serial_to_datetime,
    datetime_to_excel_serial,
)


def run_automated_etl_pipeline(
    df: pd.DataFrame,
    id_to_col: Dict[str, str],
    manual_ids: list,
    audit_df: pd.DataFrame,
    cfg: PipelineConfig = PipelineConfig(),
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Thực hiện chuẩn hóa tự động:
    1. Loại bỏ bản ghi trùng lặp tuyệt đối 43 biến đầu vào.
    2. Chuẩn hóa kiểu ngày ISO 8601 (F015, F018..F020) và ép kiểu số F032.
    3. Quy đổi tự động đơn giá sai đơn vị (giá cám bao 25kg -> VNĐ/kg, thiếu 3 số 0).
    4. Chuẩn hóa danh mục Product Line 1-6 (Trim, UPPERCASE).
    5. Tái tính đồng bộ toàn bộ 35 công thức DAG + công thức hiệu chỉnh thương phẩm.
    6. Gắn cột siêu dữ liệu kiểm soát (DQ_Status, DQ_Failed_Rules, DQ_Action_Log).
    """
    work_df = df.copy()
    work_df["DQ_Failed_Rules"] = audit_df["DQ_Failed_Rules"]
    action_logs = [[] for _ in range(len(work_df))]
    work_df["_orig_idx"] = np.arange(len(work_df))

    # Bước 1: Loại bỏ bản ghi trùng lặp (DQR-UNQ-01)
    input_cols = [id_to_col[fid] for fid in manual_ids]
    before_dedup = len(work_df)
    work_df = work_df.drop_duplicates(subset=input_cols, keep="first").copy()
    removed_dups = before_dedup - len(work_df)

    C = lambda fid: work_df[id_to_col[fid]]

    # Bước 2: Chuẩn hóa định dạng ngày tháng và ép kiểu số F032
    work_df[id_to_col["F015"]] = excel_serial_to_datetime(C("F015")).dt.strftime("%Y-%m-%d")
    for dfid in ["F018", "F019", "F020"]:
        dt_col = pd.to_datetime(C(dfid), errors="coerce")
        work_df[id_to_col[dfid]] = dt_col.dt.strftime("%Y-%m-%d")

    f032_clean = C("F032").astype(str).str.replace('"', "", regex=False).str.strip()
    f032_num = pd.to_numeric(f032_clean, errors="coerce")

    # Quy đổi đơn giá heo giống thiếu 3 chữ số 0 (ví dụ: 2200 -> 2200000)
    mask_piglet_k = (f032_num > 300) & (f032_num < 5_000)
    for idx in work_df.index[mask_piglet_k]:
        orig_i = int(work_df.loc[idx, "_orig_idx"])
        action_logs[orig_i].append(f"F032: {f032_num.loc[idx]} -> {f032_num.loc[idx]*1000} (x1000)")
    f032_num = np.where(mask_piglet_k, f032_num * 1000.0, f032_num)
    work_df[id_to_col["F032"]] = f032_num

    # Bước 3: Quy đổi tự động đơn giá thức ăn (giá bao 25kg -> VNĐ/kg, thiếu 3 số 0)
    for phase_no, pl_id, _, pr_id, _ in FEED_PHASES:
        # Chuẩn hóa Product Line
        pl_s = C(pl_id)
        work_df[id_to_col[pl_id]] = np.where(
            pl_s.notna(),
            pl_s.astype(str).str.strip().str.upper(),
            np.nan,
        )

        # Chuẩn hóa đơn giá cám
        pr_num = pd.to_numeric(C(pr_id), errors="coerce")
        mask_bag_25 = (pr_num >= 100_000) & (pr_num <= 1_000_000)
        mask_k_unit = (pr_num > 5) & (pr_num < 100)

        for idx in work_df.index[mask_bag_25]:
            orig_i = int(work_df.loc[idx, "_orig_idx"])
            action_logs[orig_i].append(f"{pr_id}: {pr_num.loc[idx]} -> {pr_num.loc[idx]/25:.0f} (chia 25kg)")
        for idx in work_df.index[mask_k_unit]:
            orig_i = int(work_df.loc[idx, "_orig_idx"])
            action_logs[orig_i].append(f"{pr_id}: {pr_num.loc[idx]} -> {pr_num.loc[idx]*1000:.0f} (x1000)")

        pr_fixed = np.where(mask_bag_25, pr_num / 25.0, pr_num)
        pr_fixed = np.where(mask_k_unit, pr_fixed * 1000.0, pr_fixed)
        work_df[id_to_col[pr_id]] = pr_fixed

    # Bước 4: Tái tính đồng bộ toàn bộ 35 công thức DAG (DQR-TRC-01)
    f008 = pd.to_numeric(C("F008"), errors="coerce")
    f011 = pd.to_numeric(C("F011"), errors="coerce").fillna(0)
    f012 = pd.to_numeric(C("F012"), errors="coerce").fillna(0)
    f013 = pd.to_numeric(C("F013"), errors="coerce").fillna(0)

    f010 = f011 + f012 + f013
    work_df[id_to_col["F010"]] = f010

    s15 = datetime_to_excel_serial(C("F015"))
    s18 = datetime_to_excel_serial(C("F018"))
    s19 = datetime_to_excel_serial(C("F019"))
    s20 = datetime_to_excel_serial(C("F020"))

    s16 = (s18.fillna(0) * f011 + s19.fillna(0) * f012 + s20.fillna(0) * f013) / f010.replace(0, np.nan)
    work_df[id_to_col["F016"]] = pd.to_datetime(s16, unit="D", origin="1899-12-30", errors="coerce").dt.strftime("%Y-%m-%d")

    f021 = s16 - s15
    work_df[id_to_col["F021"]] = f021

    f022 = pd.to_numeric(C("F022"), errors="coerce")
    f023 = pd.to_numeric(C("F023"), errors="coerce").fillna(0)
    f024 = pd.to_numeric(C("F024"), errors="coerce").fillna(0)
    f025 = pd.to_numeric(C("F025"), errors="coerce").fillna(0)
    f029 = pd.to_numeric(C("F029"), errors="coerce").fillna(0)

    f026 = f022 / f008.replace(0, np.nan)
    f027 = f023 + f024 + f025
    f028 = f027 / f010.replace(0, np.nan)
    f030_bio = f027 + f029 - f022
    f030_net = f027 - f022

    work_df[id_to_col["F026"]] = f026
    work_df[id_to_col["F027"]] = f027
    work_df[id_to_col["F028"]] = f028
    work_df[id_to_col["F030"]] = f030_bio
    work_df[id_to_col["F033"]] = f008 * pd.to_numeric(C("F032"), errors="coerce")
    work_df[id_to_col["F092"]] = (f008 - f010) / f008.replace(0, np.nan)

    # Tái tính cám từng phase & tổng hợp
    tot_bags = pd.Series(0.0, index=work_df.index)
    tot_feed_kg = pd.Series(0.0, index=work_df.index)
    tot_feed_cost = pd.Series(0.0, index=work_df.index)

    phase_out_map = {
        1: ("F035", "F039"),
        2: ("F046", "F050"),
        3: ("F057", "F061"),
        4: ("F068", "F072"),
        5: ("F079", "F083"),
        6: ("F094", "F098"),
    }
    for pno, _, fd_id, pr_id, _ in FEED_PHASES:
        bags_id, cost_id = phase_out_map[pno]
        f_kg = pd.to_numeric(C(fd_id), errors="coerce").fillna(0)
        f_pr = pd.to_numeric(C(pr_id), errors="coerce").fillna(0)
        b_val = f_kg / 25.0
        c_val = f_kg * f_pr
        work_df[id_to_col[bags_id]] = b_val
        work_df[id_to_col[cost_id]] = c_val
        tot_bags += b_val
        tot_feed_kg += f_kg
        tot_feed_cost += c_val

    work_df[id_to_col["F104"]] = tot_bags
    work_df[id_to_col["F105"]] = tot_feed_kg
    work_df[id_to_col["F106"]] = tot_feed_cost

    f110 = (
        pd.to_numeric(C("F107"), errors="coerce").fillna(0)
        + pd.to_numeric(C("F108"), errors="coerce").fillna(0)
        + pd.to_numeric(C("F109"), errors="coerce").fillna(0)
    )
    f111 = work_df[id_to_col["F033"]] + tot_feed_cost + f110
    work_df[id_to_col["F110"]] = f110
    work_df[id_to_col["F111"]] = f111

    f112 = tot_feed_kg / f030_bio.replace(0, np.nan)
    work_df[id_to_col["F112"]] = f112
    work_df[id_to_col["F113"]] = tot_feed_cost / f030_bio.replace(0, np.nan)
    work_df[id_to_col["F114"]] = f111 / (f027 + f029).replace(0, np.nan)
    work_df[id_to_col["F115"]] = (f028 - f026) / f021.replace(0, np.nan)
    work_df[id_to_col["F116"]] = tot_feed_kg / f010.replace(0, np.nan) / f021.replace(0, np.nan)
    work_df[id_to_col["F117"]] = 25.0 / f112.replace(0, np.nan)

    f119 = pd.to_numeric(C("F119"), errors="coerce")
    f121 = pd.to_numeric(C("F121"), errors="coerce")
    f120 = f119.fillna(0) * f027
    f123 = f120 - f111
    work_df[id_to_col["F120"]] = f120
    work_df[id_to_col["F123"]] = f123
    work_df[id_to_col["F122"]] = f123 / f010.replace(0, np.nan)

    # Bổ sung các chỉ số hiệu chỉnh nghiệp vụ (DQR-TRC-02)
    work_df["F030_Net_Commercial_Gain"] = f030_net
    work_df["F114_Commercial_Cost_Kg"] = f111 / f027.replace(0, np.nan)
    avg_herd = (f008 + f010) / 2.0
    work_df["F116_AvgHerd_ADFI"] = tot_feed_kg / avg_herd.replace(0, np.nan) / f021.replace(0, np.nan)
    work_df["FM036_Price_Spread_VND"] = f119 - f121

    # Bước 5: Gắn trạng thái DQ_Status và nhật ký xử lý DQ_Action_Log
    logs_series = []
    status_series = []
    for idx in work_df.index:
        orig_i = int(work_df.loc[idx, "_orig_idx"])
        log_txt = "; ".join(action_logs[orig_i]) if action_logs[orig_i] else "NONE"
        logs_series.append(log_txt)

        # Kiểm tra xem bản ghi còn thiếu giá bán F119 hoặc chi phí F107..F109 không
        missing_fin = pd.isna(f119.loc[idx]) or pd.isna(C("F107").loc[idx]) or pd.isna(C("F108").loc[idx]) or pd.isna(C("F109").loc[idx])
        if missing_fin:
            status_series.append("FLAGGED_PARTIAL")
        elif log_txt != "NONE":
            status_series.append("AUTO_CORRECTED")
        else:
            status_series.append("VALID")

    work_df["DQ_Status"] = status_series
    work_df["DQ_Action_Log"] = logs_series
    work_df.drop(columns=["_orig_idx"], inplace=True)

    flagged_df = work_df[work_df["DQ_Status"] == "FLAGGED_PARTIAL"].copy()
    print(f"[ETL] Đã loại {removed_dups} bản ghi trùng lặp. Còn lại {len(work_df)} bản ghi duy nhất.")
    print(f"[ETL] Phân bổ DQ_Status: {work_df['DQ_Status'].value_counts().to_dict()}")
    return work_df, flagged_df
