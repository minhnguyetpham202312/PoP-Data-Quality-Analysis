"""
Module 5: bi_star_schema_export.py
Vai trò: Tái cấu trúc bảng phẳng sang mô hình dữ liệu quan hệ hình sao 4 bảng
chuẩn hóa (DIM_FARM_CUSTOMER, FACT_BATCH, FACT_FEED_PHASE, FACT_SALES_BATCH)
và tính bảng đối chuẩn đa trại (Cross-Farm Benchmarking) phục vụ Power BI.
"""

import os
from typing import Dict
import numpy as np
import pandas as pd
from config_and_loader import PipelineConfig, FEED_PHASES


def build_bi_star_schema(
    cleaned_df: pd.DataFrame,
    id_to_col: Dict[str, str],
    cfg: PipelineConfig = PipelineConfig(),
) -> Dict[str, pd.DataFrame]:
    """Chuyển đổi tập dữ liệu sạch sang mô hình quan hệ 4 bảng chuẩn hóa cho Power BI."""
    work = cleaned_df.copy().reset_index(drop=True)
    C = lambda fid: work[id_to_col[fid]]

    # Nạp thông tin định danh từ Raw.xlsx nếu tệp tồn tại trong thư mục làm việc
    if os.path.exists(cfg.raw_path):
        raw_df = pd.read_excel(cfg.raw_path, sheet_name=cfg.raw_sheet)
        raw_dedup = raw_df.iloc[: len(raw_df)].drop_duplicates().reset_index(drop=True)
        # Ghép theo vị trí hoặc khóa tự nhiên nếu khớp số dòng
        if "POP ID" in raw_df.columns and "Customer Name" in raw_df.columns:
            raw_clean = raw_df.drop_duplicates(subset=[col for col in raw_df.columns if col in work.columns], keep="first")
            if len(raw_clean) == len(work):
                work["POP_ID"] = raw_clean["POP ID"].values
                work["Customer_Name"] = raw_clean["Customer Name"].astype(str).str.strip().values
                work["SR_Email"] = raw_clean["SR Email"].astype(str).str.strip().str.lower().values
                work["Breed"] = raw_clean["Breed"].astype(str).str.strip().values
                work["Boar_Line"] = raw_clean["Boar line"].astype(str).str.strip().values

    if "POP_ID" not in work.columns:
        work["POP_ID"] = [f"POP_{i+1:05d}" for i in range(len(work))]
    if "Customer_Name" not in work.columns:
        work["Customer_Name"] = "UNKNOWN_FARM"
    if "SR_Email" not in work.columns:
        work["SR_Email"] = "unassigned@company.com"
    if "Breed" not in work.columns:
        work["Breed"] = "UNSPECIFIED"
    if "Boar_Line" not in work.columns:
        work["Boar_Line"] = "UNSPECIFIED"

    # Phân loại quy mô đàn nhập chuồng phục vụ đối chuẩn đồng đẳng (Peer Benchmarking)
    init_pigs = pd.to_numeric(C("F008"), errors="coerce")
    work["Farm_Scale_Segment"] = pd.cut(
        init_pigs,
        bins=[0, 50, 200, 1_000_000],
        labels=["Nhỏ (<=50 con)", "Vừa (51-200 con)", "Lớn (>200 con)"],
    ).astype(str)

    # 1. Bảng chiều DIM_FARM_CUSTOMER
    dim_farm = (
        work[["Customer_Name", "SR_Email", "Farm_Scale_Segment"]]
        .drop_duplicates(subset=["Customer_Name"])
        .reset_index(drop=True)
    )
    dim_farm["Customer_ID"] = [f"CUST_{i+1:04d}" for i in range(len(dim_farm))]
    work = work.merge(dim_farm[["Customer_Name", "Customer_ID"]], on="Customer_Name", how="left")

    # 2. Bảng sự kiện trung tâm FACT_BATCH
    fact_batch = pd.DataFrame({
        "POP_ID": work["POP_ID"],
        "Customer_ID": work["Customer_ID"],
        "SR_Email": work["SR_Email"],
        "Breed": work["Breed"],
        "Boar_Line": work["Boar_Line"],
        "Start_Date": C("F015"),
        "Day_End": C("F016"),
        "Total_Raising_Days": C("F021"),
        "Initial_Pigs": C("F008"),
        "Number_of_Pigs_End": C("F010"),
        "Culling_Rate_Pct": C("F092"),
        "Total_Initial_Weight_Kg": C("F022"),
        "Total_End_Weight_Kg": C("F027"),
        "Total_Weight_Lost_Kg": C("F029"),
        "Total_Gain_Bio_Kg": C("F030"),
        "Total_Gain_Net_Kg": work["F030_Net_Commercial_Gain"],
        "Total_Feed_Kg": C("F105"),
        "Piglet_Total_Cost_VND": C("F033"),
        "Feed_Total_Cost_VND": C("F106"),
        "OpEx_Total_Cost_VND": C("F110"),
        "Grand_Total_Cost_VND": C("F111"),
        "FCR": C("F112"),
        "ADG_Kg_Day": C("F115"),
        "ADFI_AvgHerd_Kg_Day": work["F116_AvgHerd_ADFI"],
        "Commercial_Cost_Per_Kg": work["F114_Commercial_Cost_Kg"],
        "Actual_Sale_Price_Kg": C("F119"),
        "Market_Ref_Price_Kg": C("F121"),
        "Price_Spread_VND": work["FM036_Price_Spread_VND"],
        "Total_Revenue_VND": C("F120"),
        "Total_Profit_VND": C("F123"),
        "Profit_Per_Head_VND": C("F122"),
        "DQ_Status": work["DQ_Status"],
        "Is_Valid_For_Benchmark": work["DQ_Status"].isin(["VALID", "AUTO_CORRECTED"]),
    })

    # 3. Bảng sự kiện chi tiết giai đoạn thức ăn FACT_FEED_PHASE (Unpivot 6 phases)
    phase_frames = []
    for pno, pl_id, fd_id, pr_id, sd_id in FEED_PHASES:
        f_kg = pd.to_numeric(C(fd_id), errors="coerce").fillna(0)
        mask_active = C(pl_id).notna() | (f_kg > 0)
        sub = pd.DataFrame({
            "POP_ID": work.loc[mask_active, "POP_ID"],
            "Phase_Seq": pno,
            "Product_SKU": C(pl_id).loc[mask_active],
            "Feed_Kg": f_kg.loc[mask_active],
            "Feed_Price_VND_Kg": pd.to_numeric(C(pr_id), errors="coerce").loc[mask_active],
            "Feed_Days": pd.to_numeric(C(sd_id), errors="coerce").loc[mask_active],
        })
        sub["Phase_Feed_Cost_VND"] = sub["Feed_Kg"] * sub["Feed_Price_VND_Kg"].fillna(0)
        phase_frames.append(sub)
    fact_feed_phase = pd.concat(phase_frames, ignore_index=True)

    # 4. Bảng sự kiện chi tiết đợt xuất bán FACT_SALES_BATCH (Unpivot 3 sales batches)
    sales_specs = [
        (1, "F011", "F018", "F023"),
        (2, "F012", "F019", "F024"),
        (3, "F013", "F020", "F025"),
    ]
    sales_frames = []
    for bno, h_id, d_id, w_id in sales_specs:
        heads = pd.to_numeric(C(h_id), errors="coerce").fillna(0)
        mask_s = heads > 0
        sub_s = pd.DataFrame({
            "POP_ID": work.loc[mask_s, "POP_ID"],
            "Sales_Batch_Seq": bno,
            "Sales_Date": C(d_id).loc[mask_s],
            "Sales_Head": heads.loc[mask_s],
            "Sales_Weight_Kg": pd.to_numeric(C(w_id), errors="coerce").loc[mask_s],
        })
        sub_s["Avg_Sale_Weight_Kg"] = sub_s["Sales_Weight_Kg"] / sub_s["Sales_Head"].replace(0, np.nan)
        sales_frames.append(sub_s)
    fact_sales_batch = pd.concat(sales_frames, ignore_index=True)

    # 5. Bảng tổng hợp đối chuẩn đa trại có trọng số (Cross-Farm Benchmark Summary)
    bench_valid = fact_batch[fact_batch["Is_Valid_For_Benchmark"]].copy()
    bench_valid["Pig_Days"] = bench_valid["Number_of_Pigs_End"] * bench_valid["Total_Raising_Days"]
    farm_benchmark = (
        bench_valid.groupby(["Customer_ID"], as_index=False)
        .agg(
            So_Lua_Hop_Le=("POP_ID", "count"),
            Tong_Heo_Xuat=("Number_of_Pigs_End", "sum"),
            Tong_San_Luong_Kg=("Total_End_Weight_Kg", "sum"),
            Tong_Cam_Kg=("Total_Feed_Kg", "sum"),
            Tong_Tang_Trong_Thuan_Kg=("Total_Gain_Net_Kg", "sum"),
            Tong_Ngay_Con=("Pig_Days", "sum"),
            Tong_Chi_Phi_VND=("Grand_Total_Cost_VND", "sum"),
            Tong_Loi_Nhuan_VND=("Total_Profit_VND", "sum"),
        )
        .merge(dim_farm, on="Customer_ID", how="left")
    )
    farm_benchmark["Weighted_FCR"] = (farm_benchmark["Tong_Cam_Kg"] / farm_benchmark["Tong_Tang_Trong_Thuan_Kg"].replace(0, np.nan)).round(3)
    farm_benchmark["Weighted_ADG"] = (farm_benchmark["Tong_Tang_Trong_Thuan_Kg"] / farm_benchmark["Tong_Ngay_Con"].replace(0, np.nan)).round(3)
    farm_benchmark["Weighted_Cost_Per_Kg"] = (farm_benchmark["Tong_Chi_Phi_VND"] / farm_benchmark["Tong_San_Luong_Kg"].replace(0, np.nan)).round(0)
    farm_benchmark["Weighted_Profit_Per_Head"] = (farm_benchmark["Tong_Loi_Nhuan_VND"] / farm_benchmark["Tong_Heo_Xuat"].replace(0, np.nan)).round(0)

    return {
        "DIM_FARM_CUSTOMER": dim_farm,
        "FACT_BATCH": fact_batch,
        "FACT_FEED_PHASE": fact_feed_phase,
        "FACT_SALES_BATCH": fact_sales_batch,
        "CROSS_FARM_BENCHMARK": farm_benchmark,
    }
