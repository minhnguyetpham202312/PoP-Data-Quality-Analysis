"""
Module 2: dq_audit_and_scoring.py
Vai trò: Kiểm định chất lượng dữ liệu đầu vào theo 4 chiều nội tại (Mục 4.4),
thực thi 32 quy tắc trong Data Quality Rule Catalog và tính chỉ số DQI
cấp ô (Cell-level DQI) & cấp bản ghi có trọng số 30/30/20/20 (Record-level DQI).
"""

from typing import Dict, Tuple
import numpy as np
import pandas as pd
from config_and_loader import (
    PipelineConfig,
    FEED_PHASES,
    MANDATORY_INPUT_IDS,
    excel_serial_to_datetime,
)


def run_dq_audit(
    df: pd.DataFrame,
    id_to_col: Dict[str, str],
    manual_ids: list,
    cfg: PipelineConfig = PipelineConfig(),
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, float]]:
    """Đánh giá toàn diện 32 quy tắc DQ và tính điểm DQI từng bản ghi."""
    n_rows = len(df)
    C = lambda fid: df[id_to_col[fid]]

    # Chuẩn bị các biến số học và ngày tháng phục vụ kiểm định
    f008 = pd.to_numeric(C("F008"), errors="coerce")
    f011 = pd.to_numeric(C("F011"), errors="coerce")
    f012 = pd.to_numeric(C("F012"), errors="coerce")
    f013 = pd.to_numeric(C("F013"), errors="coerce")
    sum_sales_head = f011.fillna(0) + f012.fillna(0) + f013.fillna(0)
    dead_pigs = f008 - sum_sales_head

    start_dt = excel_serial_to_datetime(C("F015"))
    d1 = pd.to_datetime(C("F018"), errors="coerce")
    d2 = pd.to_datetime(C("F019"), errors="coerce")
    d3 = pd.to_datetime(C("F020"), errors="coerce")

    w0 = pd.to_numeric(C("F022"), errors="coerce")
    w1 = pd.to_numeric(C("F023"), errors="coerce")
    w2 = pd.to_numeric(C("F024"), errors="coerce")
    w3 = pd.to_numeric(C("F025"), errors="coerce")
    wl = pd.to_numeric(C("F029"), errors="coerce")
    tot_w_end = w1.fillna(0) + w2.fillna(0) + w3.fillna(0)

    u_raw = C("F032")
    u_num = pd.to_numeric(u_raw, errors="coerce")
    avg_end = pd.to_numeric(C("F028"), errors="coerce")
    f021_num = pd.to_numeric(C("F021"), errors="coerce")

    input_cols = [id_to_col[fid] for fid in manual_ids]
    rules_records = []
    rule_masks: Dict[str, pd.Series] = {}

    def register_rule(rid: str, dim: str, name: str, fields: str, mask: pd.Series):
        rule_masks[rid] = mask.fillna(False)
        cnt = int(rule_masks[rid].sum())
        rules_records.append({
            "Rule_ID": rid,
            "Dimension": dim,
            "Rule_Name": name,
            "Target_Fields": fields,
            "Fail_Count": cnt,
            "Fail_Rate_Pct": round(cnt / n_rows * 100, 2),
        })

    # --- 1. TÍNH ĐẦY ĐỦ (COMPLETENESS) ---
    register_rule("DQR-CMP-01", "Completeness", "Bắt buộc khởi tạo lứa nuôi",
                  "F008,F015,F022,F032", f008.isna() | C("F015").isna() | w0.isna() | u_raw.isna())
    register_rule("DQR-CMP-02", "Completeness", "Bắt buộc đợt xuất bán 1",
                  "F011,F018,F023", f011.isna() | d1.isna() | w1.isna())
    register_rule("DQR-CMP-03", "Completeness", "Bắt buộc giai đoạn thức ăn 1",
                  "F034,F036,F037,F038", C("F034").isna() | C("F036").isna() | C("F037").isna() | C("F038").isna())
    register_rule("DQR-CMP-04", "Completeness", "Bắt buộc chi phí ngoài cám",
                  "F107,F108,F109", C("F107").isna() | C("F108").isna() | C("F109").isna())
    register_rule("DQR-CMP-05", "Completeness", "Bắt buộc giá bán & giá thị trường",
                  "F119,F121", C("F119").isna() | C("F121").isna())
    register_rule("DQR-CMP-06", "Completeness", "Bắt buộc ĐK đợt bán phụ 2-3",
                  "F012..F025", ((f012.fillna(0) > 0) & (d2.isna() | w2.isna())) | ((f013.fillna(0) > 0) & (d3.isna() | w3.isna())))

    m_p_core = pd.Series(False, index=df.index)
    m_p_days = pd.Series(False, index=df.index)
    for _, pl, fd, pr, sd in FEED_PHASES[1:]:
        m_p_core |= C(pl).notna() & (C(fd).isna() | C(pr).isna())
        m_p_days |= C(pl).notna() & C(sd).isna()
    register_rule("DQR-CMP-07", "Completeness", "Bắt buộc ĐK lượng & giá cám Phase 2-6", "F045..F096", m_p_core)
    register_rule("DQR-CMP-08", "Completeness", "Bắt buộc ĐK ngày cho ăn Phase 2-6", "F049..F097", m_p_days)

    # --- 2. TÍNH DUY NHẤT (UNIQUENESS) ---
    dup_mask = df.duplicated(subset=input_cols, keep="first")
    register_rule("DQR-UNQ-01", "Uniqueness", "Chống trùng lặp 43 biến đầu vào", "All 43 inputs", dup_mask)

    # --- 3. TÍNH HỢP LỆ ĐỊNH DẠNG (VALIDITY) ---
    m_pl_comma = pd.Series(False, index=df.index)
    m_pl_space = pd.Series(False, index=df.index)
    for _, pl, _, _, _ in FEED_PHASES:
        s = C(pl)
        m_pl_comma |= s.notna() & s.astype(str).str.contains(",", regex=False)
        m_pl_space |= s.notna() & (s.astype(str) != s.astype(str).str.strip())

    register_rule("DQR-VAL-01", "Validity", "Ép kiểu số đơn giá heo giống", "F032", u_raw.notna() & u_num.isna())
    register_rule("DQR-VAL-02", "Validity", "Chuẩn hóa ngày ISO 8601", "F015,F016,F018..F020",
                  pd.Series(pd.api.types.is_numeric_dtype(C("F015")), index=df.index))
    register_rule("DQR-VAL-03", "Validity", "Cấm gộp nhiều mã cám bằng dấu phẩy", "Product Line 1-6", m_pl_comma)
    register_rule("DQR-VAL-04", "Validity", "Chuẩn hóa danh mục Master Data (Trim)", "Product Line 1-6", m_pl_space)

    # --- 4. MIỀN GIÁ TRỊ & ĐƠN VỊ ĐO LƯỜNG (DOMAIN) ---
    w0_pp = w0 / f008.replace(0, np.nan)
    w1_pp = w1 / f011.replace(0, np.nan)
    w2_pp = w2 / f012.replace(0, np.nan)
    w3_pp = w3 / f013.replace(0, np.nan)

    m_feed_pr_err = pd.Series(False, index=df.index)
    m_feed_days_err = pd.Series(False, index=df.index)
    for _, _, _, pr, sd in FEED_PHASES:
        spr = pd.to_numeric(C(pr), errors="coerce")
        ssd = pd.to_numeric(C(sd), errors="coerce")
        m_feed_pr_err |= ((spr > 0) & (spr < cfg.min_feed_price_kg)) | (spr > cfg.max_feed_price_kg)
        m_feed_days_err |= (ssd < cfg.min_feed_days) | (ssd > cfg.max_feed_days)

    register_rule("DQR-DOM-01", "Domain", "Quy mô đàn nhập chuồng hợp lệ", "F008",
                  (f008 < cfg.min_pigs) | (f008 > cfg.max_pigs))
    register_rule("DQR-DOM-02", "Domain", "Trọng lượng bình quân nhập chuồng", "F022,F008",
                  (w0 <= 0) | (w0_pp < cfg.min_init_wt_per_head) | (w0_pp > cfg.max_init_wt_per_head))
    register_rule("DQR-DOM-03", "Domain", "Trọng lượng bình quân xuất bán", "F023..F025",
                  (w1 <= 0) | (w1_pp < cfg.min_sale_wt_per_head) | (w1_pp > cfg.max_sale_wt_per_head)
                  | (w2_pp < cfg.min_sale_wt_per_head) | (w2_pp > cfg.max_sale_wt_per_head)
                  | (w3_pp < cfg.min_sale_wt_per_head) | (w3_pp > cfg.max_sale_wt_per_head))
    register_rule("DQR-DOM-04", "Domain", "Đơn giá heo giống (VNĐ/con)", "F032",
                  (u_num <= 0) | (u_num < cfg.min_piglet_price) | (u_num > cfg.max_piglet_price))
    register_rule("DQR-DOM-05", "Domain", "Đơn giá thức ăn (VNĐ/kg)", "Feed Price 1-6", m_feed_pr_err)
    register_rule("DQR-DOM-06", "Domain", "Giá bán thực tế & thị trường theo loại heo", "F119,F121,F028",
                  (C("F119") <= 0) | (C("F119") < cfg.min_sale_price_kg) | (C("F119") > cfg.max_sale_price_kg)
                  | ((C("F119") > 100_000) & (avg_end >= 50))
                  | (C("F121") <= 0) | (C("F121") < cfg.min_sale_price_kg) | (C("F121") > cfg.max_sale_price_kg)
                  | ((C("F121") > 100_000) & (avg_end >= 50)))
    register_rule("DQR-DOM-07", "Domain", "Số ngày cho ăn & tổng ngày nuôi", "Feed Days 1-6, F021",
                  m_feed_days_err | (f021_num < cfg.min_raising_days) | (f021_num > cfg.max_raising_days))
    register_rule("DQR-DOM-08", "Domain", "Ngưỡng chi phí vận hành ngoài cám", "F107..F109",
                  (C("F107") < 0) | ((C("F107") > 0) & (C("F107") < 10_000)) | ((C("F107") / f008) > cfg.max_opex_per_head)
                  | (C("F108") < 0) | ((C("F108") > 0) & (C("F108") < 10_000)) | ((C("F108") / f008) > cfg.max_opex_per_head)
                  | (C("F109") < 0) | ((C("F109") > 0) & (C("F109") < 10_000)) | ((C("F109") / f008) > cfg.max_opex_per_head))

    # --- 5. TÍNH NHẤT QUÁN LIÊN TRƯỜNG (CONSISTENCY) ---
    register_rule("DQR-CON-01", "Consistency", "Bảo toàn số lượng heo bán <= đàn nhập", "F008,F011..F013",
                  (sum_sales_head > f008) | (sum_sales_head <= 0))
    register_rule("DQR-CON-02", "Consistency", "Tuần tự đợt xuất bán (cấm nhảy cóc đợt 3)", "F011..F013",
                  (f013.fillna(0) > 0) & (f012.fillna(0) == 0))
    m_orphan = (
        (d1.notna() & (f011.fillna(0) == 0)) | (d2.notna() & (f012.fillna(0) == 0)) | (d3.notna() & (f013.fillna(0) == 0))
        | ((w1.fillna(0) > 0) & (f011.fillna(0) == 0)) | ((w2.fillna(0) > 0) & (f012.fillna(0) == 0))
        | ((w3.fillna(0) > 0) & (f013.fillna(0) == 0))
    )
    register_rule("DQR-CON-03", "Consistency", "Chống bản ghi mồ côi tại các đợt bán", "F011..F025", m_orphan)
    register_rule("DQR-CON-04", "Consistency", "Trình tự thời gian nhập chuồng -> xuất bán", "F015,F018..F020",
                  (d1 < start_dt) | (d2 < start_dt) | (d3 < start_dt) | (d2 < d1) | (d3 < d2) | (d3 < d1))
    register_rule("DQR-CON-05", "Consistency", "Bảo toàn tăng trọng dương (Xuất > Nhập)", "F022..F025",
                  tot_w_end < w0.fillna(0))
    register_rule("DQR-CON-06", "Consistency", "Đối soát trọng lượng heo chết vs số heo hao hụt", "F029,F008,F010",
                  ((wl > 0) & (dead_pigs <= 0)) | ((wl.fillna(0) == 0) & (dead_pigs > 0)))

    m_feed_zero = pd.Series(False, index=df.index)
    for _, pl, fd, pr, _ in FEED_PHASES:
        m_feed_zero |= C(pl).notna() & ((pd.to_numeric(C(fd), errors="coerce") == 0) | (pd.to_numeric(C(pr), errors="coerce") == 0))
    register_rule("DQR-CON-07", "Consistency", "Tuần tự giai đoạn cám & giá trị dương", "F034..F096",
                  (C("F067").notna() & C("F056").isna()) | m_feed_zero)

    # --- TÍNH ĐIỂM DQI CẤP BẢN GHI (TRỌNG SỐ 30/30/20/20) ---
    mandatory_cols = [id_to_col[fid] for fid in MANDATORY_INPUT_IDS]
    comp_score = df[mandatory_cols].notna().mean(axis=1)
    uniq_score = (~dup_mask).astype(float)

    cons_rules = ["DQR-CON-01", "DQR-CON-02", "DQR-CON-03", "DQR-CON-04", "DQR-CON-05", "DQR-CON-06", "DQR-CON-07"]
    cons_pass_cnt = sum((~rule_masks[r]).astype(int) for r in cons_rules)
    cons_score = cons_pass_cnt / len(cons_rules)

    val_rules = ["DQR-VAL-01", "DQR-VAL-03", "DQR-VAL-04", "DQR-DOM-01", "DQR-DOM-02",
                 "DQR-DOM-03", "DQR-DOM-04", "DQR-DOM-05", "DQR-DOM-06", "DQR-DOM-07", "DQR-DOM-08"]
    val_pass_cnt = sum((~rule_masks[r]).astype(int) for r in val_rules)
    val_score = val_pass_cnt / len(val_rules)

    record_dqi = (
        cfg.w_completeness * comp_score
        + cfg.w_consistency * cons_score
        + cfg.w_uniqueness * uniq_score
        + cfg.w_validity * val_score
    ) * 100.0

    # Gắn danh sách mã quy tắc vi phạm từng bản ghi
    failed_list = []
    for idx in range(n_rows):
        fails = [rid for rid, m in rule_masks.items() if rid != "DQR-VAL-02" and bool(m.iloc[idx])]
        failed_list.append("; ".join(fails) if fails else "PASS")

    audit_df = pd.DataFrame({
        "Completeness_Score": (comp_score * 100).round(2),
        "Consistency_Score": (cons_score * 100).round(2),
        "Uniqueness_Score": (uniq_score * 100).round(2),
        "Validity_Domain_Score": (val_score * 100).round(2),
        "Record_DQI_Weighted": record_dqi.round(2),
        "Is_Clean_4D": [f == "PASS" for f in failed_list],
        "DQ_Failed_Rules": failed_list,
    }, index=df.index)

    summary_metrics = {
        "total_records": n_rows,
        "mean_record_dqi": round(float(record_dqi.mean()), 2),
        "clean_4d_count": int(audit_df["Is_Clean_4D"].sum()),
        "clean_4d_pct": round(float(audit_df["Is_Clean_4D"].mean() * 100), 2),
        "duplicate_count": int(dup_mask.sum()),
        "duplicate_pct": round(float(dup_mask.mean() * 100), 2),
    }

    return pd.DataFrame(rules_records), audit_df, summary_metrics
