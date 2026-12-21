"""
Module 6: main_pipeline.py
Vai trò: Tệp điều phối chính (Entry Point) kết nối toàn bộ quy trình xử lý
sau tiền xử lý dữ liệu:
  Bước 1 -> Nạp dữ liệu & ánh xạ từ điển (config_and_loader.py)
  Bước 2 -> Kiểm định chất lượng dữ liệu & tính DQI (dq_audit_and_scoring.py)
  Bước 3 -> Phân tích Blast Radius, KPI Computability & Traceability (kpi_computability_and_traceability.py)
  Bước 4 -> Chạy đường ống làm sạch tự động & xuất Excel cho PO/Manager (etl_cleaning_and_recalculation.py)
  Bước 5 -> Xuất mô hình hình sao 4 bảng & bảng đối chuẩn đa trại cho Power BI (bi_star_schema_export.py)
"""

import pandas as pd
from config_and_loader import PipelineConfig, load_pop_workspace
from dq_audit_and_scoring import run_dq_audit
from kpi_computability_and_traceability import (
    compute_blast_radius,
    evaluate_kpi_computability_and_traceability,
)
from etl_cleaning_and_recalculation import run_automated_etl_pipeline
from bi_star_schema_export import build_bi_star_schema


def main():
    cfg = PipelineConfig()
    print("=== BƯỚC 1: NẠP DỮ LIỆU & ÁNH XẠ TỪ ĐIỂN ===")
    ws = load_pop_workspace(cfg)
    df = ws["df"]
    id_to_col = ws["id_to_col"]
    manual_ids = ws["manual_ids"]
    fm_df = ws["fm_df"]
    print(f"Đã nạp {len(df)} bản ghi, {len(manual_ids)} biến đầu vào, {len(fm_df)} công thức.")

    print("\n=== BƯỚC 2: KIỂM ĐỊNH CHẤT LƯỢNG DỮ LIỆU & TÍNH ĐIỂM DQI ===")
    rule_catalog_df, audit_df, dqi_summary = run_dq_audit(df, id_to_col, manual_ids, cfg)
    print("Tổng hợp DQI:", dqi_summary)

    print("\n=== BƯỚC 3: ĐÁNH GIÁ KHẢ NĂNG TÍNH TOÁN & TRUY XUẤT KPI ===")
    blast_df = compute_blast_radius(fm_df, manual_ids)
    trace_df, comp_df = evaluate_kpi_computability_and_traceability(df, id_to_col, fm_df)
    mismatch_vars = int((trace_df["Mismatch_Rows"] > 0).sum())
    print(f"Số biến tính toán bị lệch truy xuất: {mismatch_vars} / {len(trace_df)}")

    print("\n=== BƯỚC 4: ĐƯỜNG ỐNG LÀM SẠCH TỰ ĐỘNG & XUẤT EXCEL CHO PO/MANAGER ===")
    cleaned_df, flagged_df = run_automated_etl_pipeline(df, id_to_col, manual_ids, audit_df, cfg)
    with pd.ExcelWriter("PoP_Cleaned_For_Manager_Export.xlsx", engine="openpyxl") as writer:
        cleaned_df.to_excel(writer, sheet_name="Cleaned_Data", index=False)
        flagged_df.to_excel(writer, sheet_name="Flagged_Anomalies", index=False)
        rule_catalog_df.to_excel(writer, sheet_name="DQ_Rule_Summary", index=False)
        trace_df.to_excel(writer, sheet_name="KPI_Traceability", index=False)
        comp_df.to_excel(writer, sheet_name="KPI_Computability", index=False)
        blast_df.to_excel(writer, sheet_name="Blast_Radius", index=False)

    print("\n=== BƯỚC 5: XUẤT MÔ HÌNH HÌNH SAO 4 BẢNG & ĐỐI CHUẨN ĐA TRẠI POWER BI ===")
    bi_tables = build_bi_star_schema(cleaned_df, id_to_col, cfg)
    with pd.ExcelWriter("PoP_PowerBI_StarSchema_Model.xlsx", engine="openpyxl") as writer:
        for table_name, table_df in bi_tables.items():
            table_df.to_excel(writer, sheet_name=table_name, index=False)

    print("\nHoàn tất toàn bộ quy trình! Đã xuất:")
    print("1. PoP_Cleaned_For_Manager_Export.xlsx (Dữ liệu sạch + Sheet bản ghi gắn cờ lỗi cho PO/Manager)")
    print("2. PoP_PowerBI_StarSchema_Model.xlsx (Mô hình 4 bảng quan hệ + Đối chuẩn đa trại cho Power BI)")


if __name__ == "__main__":
    main()
