"""
Module 3: kpi_computability_and_traceability.py
Vai trò: Phân tích bán kính ảnh hưởng công thức (Blast Radius), đánh giá khả năng
tính toán KPI hợp lệ (KPI Computability) và kiểm chứng truy xuất 35 công thức
từ đầu vào sang đầu ra (KPI Traceability - Mục 4.5).
"""

from typing import Dict, Tuple
import numpy as np
import pandas as pd
from config_and_loader import datetime_to_excel_serial


def compute_blast_radius(fm_df: pd.DataFrame, manual_ids: list) -> pd.DataFrame:
    """Tính bán kính ảnh hưởng (Blast Radius) trực tiếp và gián tiếp của từng biến đầu vào."""
    adj: Dict[str, set] = {}
    for _, row in fm_df.iterrows():
        out_id = str(row["Output_ID"]).strip()
        inputs = [x.strip() for x in str(row["Input_IDs"]).split(",") if x.strip()]
        for inp in inputs:
            adj.setdefault(inp, set()).add(out_id)

    def get_all_downstream(node: str) -> set:
        visited = set()
        stack = list(adj.get(node, []))
        while stack:
            curr = stack.pop()
            if curr not in visited:
                visited.add(curr)
                stack.extend(adj.get(curr, []))
        return visited

    rows = []
    for fid in manual_ids:
        direct = adj.get(fid, set())
        total = get_all_downstream(fid)
        rows.append({
            "FIELD_ID": fid,
            "Direct_Outputs": len(direct),
            "Total_Blast_Radius": len(total),
            "Impacted_KPIs": ", ".join(sorted(total)) if total else "NONE (Blast Radius = 0)",
        })
    return pd.DataFrame(rows).sort_values(by="Total_Blast_Radius", ascending=False)


def evaluate_kpi_computability_and_traceability(
    df: pd.DataFrame,
    id_to_col: Dict[str, str],
    fm_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    1. Tái tính độc lập toàn bộ 35 công thức (FM001..FM035) từ dữ liệu đầu vào.
    2. Đối chiếu với giá trị lưu trữ để định vị sai lệch truy xuất (KPI Traceability).
    3. Đánh giá tỷ lệ bản ghi tính toán hợp lệ cho nhóm KPI cốt lõi (KPI Computability).
    """
    C = lambda fid: df[id_to_col[fid]]
    n_rows = len(df)

    f008 = pd.to_numeric(C("F008"), errors="coerce")
    f011 = pd.to_numeric(C("F011"), errors="coerce")
    f012 = pd.to_numeric(C("F012"), errors="coerce")
    f013 = pd.to_numeric(C("F013"), errors="coerce")

    s15 = datetime_to_excel_serial(C("F015"))
    s18 = datetime_to_excel_serial(C("F018"))
    s19 = datetime_to_excel_serial(C("F019"))
    s20 = datetime_to_excel_serial(C("F020"))

    f022 = pd.to_numeric(C("F022"), errors="coerce")
    f023 = pd.to_numeric(C("F023"), errors="coerce")
    f024 = pd.to_numeric(C("F024"), errors="coerce")
    f025 = pd.to_numeric(C("F025"), errors="coerce")
    f029 = pd.to_numeric(C("F029"), errors="coerce")
    f032 = pd.to_numeric(C("F032"), errors="coerce")

    f036, f037 = pd.to_numeric(C("F036"), errors="coerce"), pd.to_numeric(C("F037"), errors="coerce")
    f047, f048 = pd.to_numeric(C("F047"), errors="coerce"), pd.to_numeric(C("F048"), errors="coerce")
    f058, f059 = pd.to_numeric(C("F058"), errors="coerce"), pd.to_numeric(C("F059"), errors="coerce")
    f069, f070 = pd.to_numeric(C("F069"), errors="coerce"), pd.to_numeric(C("F070"), errors="coerce")
    f080, f081 = pd.to_numeric(C("F080"), errors="coerce"), pd.to_numeric(C("F081"), errors="coerce")
    f095, f096 = pd.to_numeric(C("F095"), errors="coerce"), pd.to_numeric(C("F096"), errors="coerce")

    f107 = pd.to_numeric(C("F107"), errors="coerce")
    f108 = pd.to_numeric(C("F108"), errors="coerce")
    f109 = pd.to_numeric(C("F109"), errors="coerce")
    f119 = pd.to_numeric(C("F119"), errors="coerce")

    # Tái tính 35 công thức theo đồ thị phụ thuộc (DAG)
    recomp: Dict[str, pd.Series] = {}
    recomp["F010"] = f011.fillna(0) + f012.fillna(0) + f013.fillna(0)
    recomp["F016"] = (
        s18.fillna(0) * f011.fillna(0)
        + s19.fillna(0) * f012.fillna(0)
        + s20.fillna(0) * f013.fillna(0)
    ) / recomp["F010"].replace(0, np.nan)
    recomp["F021"] = recomp["F016"] - s15
    recomp["F026"] = f022 / f008.replace(0, np.nan)
    recomp["F027"] = f023.fillna(0) + f024.fillna(0) + f025.fillna(0)
    recomp["F028"] = recomp["F027"] / recomp["F010"].replace(0, np.nan)
    recomp["F030"] = recomp["F027"] + f029.fillna(0) - f022
    recomp["F033"] = f008 * f032

    recomp["F035"], recomp["F039"] = f036.fillna(0) / 25.0, f036.fillna(0) * f037.fillna(0)
    recomp["F046"], recomp["F050"] = f047.fillna(0) / 25.0, f047.fillna(0) * f048.fillna(0)
    recomp["F057"], recomp["F061"] = f058.fillna(0) / 25.0, f058.fillna(0) * f059.fillna(0)
    recomp["F068"], recomp["F072"] = f069.fillna(0) / 25.0, f069.fillna(0) * f070.fillna(0)
    recomp["F079"], recomp["F083"] = f080.fillna(0) / 25.0, f080.fillna(0) * f081.fillna(0)
    recomp["F094"], recomp["F098"] = f095.fillna(0) / 25.0, f095.fillna(0) * f096.fillna(0)

    recomp["F092"] = (f008 - recomp["F010"]) / f008.replace(0, np.nan)
    recomp["F104"] = recomp["F035"] + recomp["F046"] + recomp["F057"] + recomp["F068"] + recomp["F079"] + recomp["F094"]
    recomp["F105"] = f036.fillna(0) + f047.fillna(0) + f058.fillna(0) + f069.fillna(0) + f080.fillna(0) + f095.fillna(0)
    recomp["F106"] = recomp["F039"] + recomp["F050"] + recomp["F061"] + recomp["F072"] + recomp["F083"] + recomp["F098"]
    recomp["F110"] = f107.fillna(0) + f108.fillna(0) + f109.fillna(0)
    recomp["F111"] = recomp["F033"] + recomp["F106"] + recomp["F110"]
    recomp["F112"] = recomp["F105"] / recomp["F030"].replace(0, np.nan)
    recomp["F113"] = recomp["F106"] / recomp["F030"].replace(0, np.nan)
    recomp["F114"] = recomp["F111"] / (recomp["F027"] + f029.fillna(0)).replace(0, np.nan)
    recomp["F115"] = (recomp["F028"] - recomp["F026"]) / recomp["F021"].replace(0, np.nan)
    recomp["F116"] = recomp["F105"] / recomp["F010"].replace(0, np.nan) / recomp["F021"].replace(0, np.nan)
    recomp["F117"] = 25.0 / recomp["F112"].replace(0, np.nan)
    recomp["F120"] = f119.fillna(0) * recomp["F027"]
    recomp["F123"] = recomp["F120"] - recomp["F111"]
    recomp["F122"] = recomp["F123"] / recomp["F010"].replace(0, np.nan)

    # Đối chiếu truy xuất (Traceability) từng công thức
    trace_rows = []
    for _, r in fm_df.iterrows():
        fid = str(r["Output_ID"]).strip()
        stored_raw = C(fid)
        stored_num = datetime_to_excel_serial(stored_raw) if fid == "F016" else pd.to_numeric(stored_raw, errors="coerce")
        calc_num = recomp[fid]

        only_stored_na = stored_num.isna() & calc_num.notna()
        only_calc_na = stored_num.notna() & calc_num.isna()
        both_valid = stored_num.notna() & calc_num.notna()

        diff = np.abs(stored_num[both_valid] - calc_num[both_valid])
        rel_diff = diff / np.maximum(np.abs(calc_num[both_valid]), 1e-9)
        val_mismatch = (diff > 1e-3) & (rel_diff > 1e-4)

        total_mismatch = int(val_mismatch.sum() + only_stored_na.sum() + only_calc_na.sum())
        trace_rows.append({
            "Formula_ID": r["Formula_ID"],
            "Output_ID": fid,
            "Field_Name": id_to_col[fid],
            "Expression": r["Formula_Expression"],
            "Mismatch_Rows": total_mismatch,
            "Exact_Match_Pct": round((n_rows - total_mismatch) / n_rows * 100, 2),
        })

    # Đánh giá khả năng tính toán hợp lệ của 13 KPI cốt lõi (Computability)
    core_kpis = ["F010", "F021", "F092", "F030", "F112", "F117", "F115", "F116", "F113", "F114", "F120", "F123", "F122"]
    comp_rows = []
    for fid in core_kpis:
        s = pd.to_numeric(C(fid), errors="coerce")
        comp_rows.append({
            "KPI_ID": fid,
            "KPI_Name": id_to_col[fid],
            "Null_Count": int(s.isna().sum()),
            "Zero_Count": int((s == 0).sum()),
            "Negative_Count": int((s < 0).sum()),
            "Median_Value": round(float(s.dropna().median()), 4) if s.notna().any() else np.nan,
        })

    return pd.DataFrame(trace_rows), pd.DataFrame(comp_rows)
