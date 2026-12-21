import pandas as pd
import numpy as np
from pathlib import Path

project_dir = Path.cwd().parent

# Load datasets
df = pd.read_excel('preprocessed.xlsx', sheet_name='preprocessed')
dict_raw = pd.read_excel('Dictionary.xlsx', sheet_name='Raw_DataDictionary')
fm = pd.read_excel('Formula_mapping.xlsx', sheet_name='Formular_mapping')

in_scope = dict_raw[dict_raw['ANALYSIS_SCOPE'] == 'IN_SCOPE'].copy()
in_scope['COL_CLEAN'] = in_scope['FIELD_NAME'].astype(str).str.strip()
df_col_map = {str(c).strip(): c for c in df.columns}
id_to_col = {r['FIELD_ID']: df_col_map[r['COL_CLEAN']] for _, r in in_scope.iterrows()}
C = lambda fid: df[id_to_col[fid]]

N = len(df)
manual = in_scope[in_scope['DATA ROLE'] == 'Manual input'].copy()
input_cols = [id_to_col[fid] for fid in manual['FIELD_ID']]

def to_serial(s):
    if pd.api.types.is_numeric_dtype(s):
        return s.astype(float)
    dt = pd.to_datetime(s, errors='coerce')
    return (dt - pd.Timestamp('1899-12-30')).dt.total_seconds() / 86400.0

start_dt = pd.to_datetime(C('F015'), unit='D', origin='1899-12-30')
f008 = pd.to_numeric(C('F008'), errors='coerce')
f011 = pd.to_numeric(C('F011'), errors='coerce')
f012 = pd.to_numeric(C('F012'), errors='coerce')
f013 = pd.to_numeric(C('F013'), errors='coerce')
sum_sales = f011.fillna(0) + f012.fillna(0) + f013.fillna(0)
dead_pigs = f008 - sum_sales

d1 = pd.to_datetime(C('F018'), errors='coerce')
d2 = pd.to_datetime(C('F019'), errors='coerce')
d3 = pd.to_datetime(C('F020'), errors='coerce')

w0 = pd.to_numeric(C('F022'), errors='coerce')
w1 = pd.to_numeric(C('F023'), errors='coerce')
w2 = pd.to_numeric(C('F024'), errors='coerce')
w3 = pd.to_numeric(C('F025'), errors='coerce')
wl = pd.to_numeric(C('F029'), errors='coerce')
tot_w_end = w1.fillna(0) + w2.fillna(0) + w3.fillna(0)

u_raw = C('F032')
u_num = pd.to_numeric(u_raw, errors='coerce')

phases = [
    (1, 'F034', 'F036', 'F037', 'F038'),
    (2, 'F045', 'F047', 'F048', 'F049'),
    (3, 'F056', 'F058', 'F059', 'F060'),
    (4, 'F067', 'F069', 'F070', 'F071'),
    (5, 'F078', 'F080', 'F081', 'F082'),
    (6, 'F093', 'F095', 'F096', 'F097'),
]

# Compute exact historical violation counts for every rule in our Catalog
rules = []

def add_rule(rid, dim, name, fields, layer, action, expr, mask, desc):
    if mask is None:
        cnt, pct = "N/A (Kiến trúc)", "N/A"
    else:
        c = int(mask.sum())
        cnt = c
        pct = f"{c/N*100:.2f}%"
    rules.append({
        'Rule_ID': rid,
        'Dimension': dim,
        'Rule_Name': name,
        'Target_Fields': fields,
        'Control_Layer': layer,
        'Enforcement': action,
        'Rule_Expression': expr,
        'Historical_Fail_Count': cnt,
        'Historical_Fail_Rate': pct,
        'Business_Rationale': desc
    })

# 1. COMPLETENESS
add_rule('DQR-CMP-01', 'Tính đầy đủ (Completeness)', 'Bắt buộc thông tin khởi tạo lứa nuôi',
         'F008, F015, F022, F032', 'Lớp 1 (UI Form)', 'Hard Block',
         'IS_NOT_NULL(F008, F015, F022, F032)',
         f008.isna() | C('F015').isna() | w0.isna() | u_raw.isna(),
         'Đảm bảo mọi lứa nuôi có đủ dữ liệu đầu kỳ để tính quy mô, thời gian và chi phí con giống.')

add_rule('DQR-CMP-02', 'Tính đầy đủ (Completeness)', 'Bắt buộc thông tin đợt xuất bán chính (Đợt 1)',
         'F011, F018, F023', 'Lớp 1 (UI Form)', 'Hard Block',
         'IS_NOT_NULL(F011, F018, F023)',
         f011.isna() | d1.isna() | w1.isna(),
         'Khóa bắt buộc 3 trường đợt bán 1 (đang bị bỏ ngỏ trên App) để tránh chia cho 0 và ngày nuôi rỗng.')

add_rule('DQR-CMP-03', 'Tính đầy đủ (Completeness)', 'Bắt buộc thông tin giai đoạn thức ăn 1 (Phase 1)',
         'F034, F036, F037, F038', 'Lớp 1 (UI Form)', 'Hard Block',
         'IS_NOT_NULL(F034, F036, F037, F038)',
         C('F034').isna() | C('F036').isna() | C('F037').isna() | C('F038').isna(),
         'Mọi lứa nuôi đều phát sinh thức ăn giai đoạn 1; thiếu số ngày ăn (922 dòng) hoặc đơn giá làm đứt gãy theo dõi.')

add_rule('DQR-CMP-04', 'Tính đầy đủ (Completeness)', 'Bắt buộc chi phí vận hành ngoài cám (hoặc xác nhận = 0)',
         'F107, F108, F109', 'Lớp 1 (UI Form)', 'Hard Block',
         'IS_NOT_NULL(F107, F108, F109) OR Zero_Confirmed=TRUE',
         C('F107').isna() | C('F108').isna() | C('F109').isna(),
         'Ngăn bỏ trống chi phí thuốc thú y, công nhân, điện nước (1.805 dòng thiếu) làm hạ thấp giả tạo giá thành.')

add_rule('DQR-CMP-05', 'Tính đầy đủ (Completeness)', 'Bắt buộc giá bán thực tế và giá tham chiếu thị trường',
         'F119, F121', 'Lớp 1 (UI Form)', 'Hard Block',
         'IS_NOT_NULL(F119, F121)',
         C('F119').isna() | C('F121').isna(),
         'Thiếu F119 (466 dòng) kéo doanh thu về 0 tạo lỗ giả; thiếu F121 (1.164 dòng) mất cơ sở đối chuẩn giá thị trường.')

add_rule('DQR-CMP-06', 'Tính đầy đủ (Completeness)', 'Bắt buộc có điều kiện tại các đợt xuất bán phụ (Đợt 2–3)',
         'F012, F019, F024, F013, F020, F025', 'Lớp 1 (UI Form)', 'Hard Block',
         'IF F012 > 0 THEN IS_NOT_NULL(F019, F024); IF F013 > 0 THEN IS_NOT_NULL(F020, F025)',
         ((f012.fillna(0) > 0) & (d2.isna() | w2.isna())) | ((f013.fillna(0) > 0) & (d3.isna() | w3.isna())),
         'Kích hoạt ràng buộc bắt buộc ngày bán và trọng lượng ngay khi người dùng khai báo thêm đợt xuất tỉa.')

m_p_core = pd.Series(False, index=df.index)
m_p_days = pd.Series(False, index=df.index)
for _, pl, fd, pr, sd in phases[1:]:
    m_p_core |= (C(pl).notna() & (C(fd).isna() | C(pr).isna()))
    m_p_days |= (C(pl).notna() & C(sd).isna())

add_rule('DQR-CMP-07', 'Tính đầy đủ (Completeness)', 'Bắt buộc có điều kiện lượng cám & đơn giá (Phase 2–6)',
         'F045..F096', 'Lớp 1 (UI Form)', 'Hard Block',
         'IF Product_Line_k IS NOT NULL THEN IS_NOT_NULL(Total_Feed_k, Price_k)',
         m_p_core,
         'Đảm bảo khi đã chọn mã sản phẩm cám ở giai đoạn k thì phải nhập đủ sản lượng tiêu thụ và đơn giá.')

add_rule('DQR-CMP-08', 'Tính đầy đủ (Completeness)', 'Bắt buộc có điều kiện số ngày cho ăn (Phase 2–6)',
         'F049, F060, F071, F082, F097', 'Lớp 1 (UI Form)', 'Hard Block',
         'IF Product_Line_k IS NOT NULL THEN IS_NOT_NULL(Feed_Days_k)',
         m_p_days,
         'Khắc phục tình trạng 903 bản ghi bỏ trống số ngày cho ăn ở giai đoạn 2–6 (và sửa lỗi metadata Phase 6).')

# 2. UNIQUENESS
add_rule('DQR-UNQ-01', 'Tính duy nhất (Uniqueness)', 'Chống trùng lặp toàn bộ bộ thông số đầu vào (43 trường)',
         'Toàn bộ 43 trường đầu vào', 'Lớp 2 (Transaction Gate)', 'Hard Block / Deduplicate',
         'UNIQUE(F008, F011..F121)',
         df.duplicated(subset=input_cols, keep='first'),
         'Loại bỏ 763 bản ghi dư thừa (18,12%) sinh ra do người dùng thao tác gửi/lưu biểu mẫu nhiều lần.')

add_rule('DQR-UNQ-02', 'Tính duy nhất (Uniqueness)', 'Khóa định danh tự nhiên lứa nuôi (Natural Composite Key)',
         'F003, F015, F008, F022', 'Lớp 2 (Transaction Gate)', 'Upsert (Cập nhật đè)',
         'UNIQUE(Customer_ID, Start_Date, Initial_Pigs, Total_Initial_Weight)',
         None,
         'Ngăn tạo bản ghi mới nếu đã tồn tại cùng trại, cùng ngày nhập chuồng, cùng số con và trọng lượng đầu vào.')

add_rule('DQR-UNQ-03', 'Tính duy nhất (Uniqueness)', 'Tính duy nhất của mã định danh phiên bản ghi (POP_ID)',
         'F001 (POP_ID)', 'Lớp 2 (Transaction Gate)', 'Auto-Generated PK',
         'PRIMARY_KEY(POP_ID) AND IS_NOT_NULL(POP_ID)',
         None,
         'Giữ lại khóa chính POP_ID từ tầng hệ thống để truy vết lịch sử chỉnh sửa và liên kết các bảng con.')

# 3. VALIDITY & FORMAT
m_pl_comma = pd.Series(False, index=df.index)
m_pl_space = pd.Series(False, index=df.index)
for _, pl, _, _, _ in phases:
    s = C(pl)
    m_pl_comma |= (s.notna() & s.astype(str).str.contains(',', regex=False))
    m_pl_space |= (s.notna() & (s.astype(str) != s.astype(str).str.strip()))

add_rule('DQR-VAL-01', 'Tính hợp lệ định dạng (Validity)', 'Ép kiểu số nguyên/thập phân nghiêm ngặt cho đơn giá giống',
         'F032', 'Lớp 1 (UI Form)', 'Hard Block',
         'REGEX_MATCH(F032, "^[0-9]+(\\.[0-9]+)?$")',
         u_raw.notna() & u_num.isna(),
         'Chặn ký tự lạ như dấu ngoặc kép (\'"200000"\') làm biến cả cột thành kiểu chuỗi và gây F033 = NaN.')

add_rule('DQR-VAL-02', 'Tính hợp lệ định dạng (Validity)', 'Chuẩn hóa định dạng ngày dương lịch ISO 8601',
         'F015, F018, F019, F020, F016', 'Lớp 1 & 3 (ETL)', 'Auto-Convert / Hard Block',
         'FORMAT(Date_Field) == "YYYY-MM-DD"',
         pd.Series(True, index=df.index), # All 4210 rows have F015 stored as int64 serial in preprocessed
         'Chuyển đổi F015 từ số serial Excel (int64) và loại bỏ chuỗi "00:00:00" ở F016 sang chuẩn DATE thống nhất.')

add_rule('DQR-VAL-03', 'Tính hợp lệ định dạng (Validity)', 'Cấm nhập gộp nhiều mã sản phẩm bằng dấu phẩy trong một ô',
         'F034, F045, F056, F067, F078, F093', 'Lớp 1 (UI Form)', 'Hard Block (Dropdown)',
         'NOT CONTAINS(Product_Line_k, ",")',
         m_pl_comma,
         'Chấm dứt 107 dòng gộp nhiều mã cám trong 1 ô; yêu cầu tách sang giai đoạn mới nếu dùng nhiều loại cám.')

add_rule('DQR-VAL-04', 'Tính hợp lệ định dạng (Validity)', 'Chuẩn hóa danh mục sản phẩm & giống qua Master Data',
         'F034..F093, F005, F006', 'Lớp 1 (UI Form)', 'Master Data Lookup',
         'Product_Line_k IN Master_Feed_SKU AND TRIM(UPPER(val)) == val',
         m_pl_space,
         'Thay thế nhập văn bản tự do bằng danh sách chọn chuẩn (xóa 126 dòng thừa space và 161 biến thể hoa/thường).')

# 4. DOMAIN, UNIT SCALE & RANGE (TWO-TIER)
w0_pp = w0 / f008.replace(0, np.nan)
w1_pp = w1 / f011.replace(0, np.nan)
w2_pp = w2 / f012.replace(0, np.nan)
w3_pp = w3 / f013.replace(0, np.nan)
avg_end = pd.to_numeric(C('F028'), errors='coerce')
f021_num = pd.to_numeric(C('F021'), errors='coerce')

m_feed_pr_err = pd.Series(False, index=df.index)
m_feed_days_err = pd.Series(False, index=df.index)
for _, _, _, pr, sd in phases:
    spr = pd.to_numeric(C(pr), errors='coerce')
    ssd = pd.to_numeric(C(sd), errors='coerce')
    m_feed_pr_err |= ((spr > 0) & (spr < 5000)) | (spr > 60000)
    m_feed_days_err |= (ssd <= 0) | (ssd > 180)

add_rule('DQR-DOM-01', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát quy mô đàn nhập chuồng hợp lý',
         'F008', 'Lớp 1 (UI Form)', 'Hard: <=0 hoặc >10.000 | Soft: <5 hoặc >1.000',
         '0 < F008 <= 10000 (Warn: F008 < 5 OR F008 > 1000)',
         (f008 <= 0) | (f008 > 10000),
         'Đảm bảo số lượng heo đầu kỳ dương và phản ánh đúng quy mô chuồng nuôi thực tế.')

add_rule('DQR-DOM-02', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát trọng lượng bình quân đầu con lúc nhập chuồng',
         'F022, F008', 'Lớp 1 (UI Form)', 'Hard: <=0 hoặc >60 kg/con | Soft: <4,5 hoặc >35 kg/con',
         '4.5 <= (F022 / F008) <= 60.0',
         (w0 <= 0) | (w0_pp < 4.5) | (w0_pp > 60),
         'Ngăn lỗi nhập trọng lượng 1 con thay vì tổng đàn (<4,5 kg/con) hoặc nhập nhầm số tổng (>60 kg/con).')

add_rule('DQR-DOM-03', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát trọng lượng bình quân đầu con lúc xuất bán',
         'F023..F025, F011..F013', 'Lớp 1 (UI Form)', 'Hard: <=0 hoặc >200 kg/con | Soft: <15 hoặc >150 kg/con',
         '15.0 <= (Sales_Weight_i / Sales_Head_i) <= 200.0',
         (w1 <= 0) | (w1_pp < 15) | (w1_pp > 200) | (w2_pp < 15) | (w2_pp > 200) | (w3_pp < 15) | (w3_pp > 200),
         'Bao phủ cả mô hình xuất heo cai sữa/giống (15–45 kg) lẫn heo thịt thương phẩm (70–145 kg).')

add_rule('DQR-DOM-04', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát đơn giá heo giống (VNĐ/con)',
         'F032', 'Lớp 1 (UI Form)', 'Hard: <=0, <300k hoặc >5M | Soft: <600k hoặc >3,8M',
         '300000 <= F032 <= 5000000',
         (u_num <= 0) | (u_num < 300000) | (u_num > 5000000),
         'Chặn lỗi thiếu 3 chữ số 0 (2.200), nhập giá theo kg (25.000) hoặc nhập tổng tiền giống cả đàn (tới 2 tỷ).')

add_rule('DQR-DOM-05', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát đơn giá thức ăn (VNĐ/kg) & quy đổi bao 25kg',
         'F037, F048, F059, F070, F081, F096', 'Lớp 1 (UI Form)', 'Hard: <=0, <5k hoặc >60k | Auto-Convert bao 25kg',
         '5000 <= Feed_Price_k <= 60000 (Unit_Switch: VNĐ/kg | VNĐ/bao 25kg)',
         m_feed_pr_err,
         'Triệt tiêu lỗi nhập giá bao 25kg (300k–680k làm đội chi phí 25 lần), thiếu 3 số 0 (<5k) hoặc lỗi 28M/kg.')

add_rule('DQR-DOM-06', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát giá bán thực tế & giá thị trường theo phân loại heo',
         'F119, F121, F028', 'Lớp 1 (UI Form)', 'Hard: <=0, <30k hoặc >450k | Soft: Lệch >25% so với F121',
         'IF F028>=50 THEN [30k..100k] ELSE [100k..400k]',
         (C('F119') <= 0) | (C('F119') < 30000) | (C('F119') > 450000) | ((C('F119') > 100000) & (avg_end >= 50)) |
         (C('F121') <= 0) | (C('F121') < 30000) | (C('F121') > 450000) | ((C('F121') > 100000) & (avg_end >= 50)),
         'Phân tách ngưỡng heo thịt và heo cai sữa; chặn lỗi nhập đơn giá theo đầu con (1,25M–67M VNĐ).')

add_rule('DQR-DOM-07', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát số ngày cho ăn từng giai đoạn & tổng ngày nuôi',
         'F038..F097, F021', 'Lớp 1 (UI Form)', 'Hard: Feed_Days not in [1..180]; F021 not in [1..270]',
         '1 <= Feed_Days_k <= 180 AND 1 <= F021 <= 270',
         m_feed_days_err | (f021_num <= 0) | (f021_num > 270),
         'Chặn các giá trị phi vật lý như thời gian ăn = 0 hoặc 32.000 ngày và chu kỳ nuôi âm hoặc kéo dài > 9 tháng.')

add_rule('DQR-DOM-08', 'Miền giá trị & Đơn vị (Domain)', 'Kiểm soát ngưỡng chi phí vận hành ngoài cám',
         'F107, F108, F109, F008', 'Lớp 1 (UI Form)', 'Hard: <0 hoặc >1,5M/con | Soft: (0..10k) hoặc >600k/con',
         '0 <= OpEx_Field <= 1500000 * F008',
         (C('F107') < 0) | ((C('F107') > 0) & (C('F107') < 10000)) | ((C('F107') / f008) > 1500000) |
         (C('F108') < 0) | ((C('F108') > 0) & (C('F108') < 10000)) | ((C('F108') / f008) > 1500000) |
         (C('F109') < 0) | ((C('F109') > 0) & (C('F109') < 10000)) | ((C('F109') / f008) > 1500000),
         'Phát hiện lỗi nhập thiếu 3 chữ số 0 (<10.000 đ/lứa) hoặc nhập dư chữ số bất thường.')

# 5. CROSS-FIELD CONSISTENCY
add_rule('DQR-CON-01', 'Tính nhất quán (Consistency)', 'Bảo toàn quy mô đàn xuất bán so với đàn đầu kỳ',
         'F008, F011, F012, F013', 'Lớp 1 (UI Form)', 'Hard Block',
         '0 < (F011 + COALESCE(F012,0) + COALESCE(F013,0)) <= F008',
         (sum_sales > f008) | (sum_sales <= 0),
         'Tổng số heo xuất bán không được vượt quá đàn nhập (48 dòng vi phạm) và phải lớn hơn 0 (33 dòng = 0).')

add_rule('DQR-CON-02', 'Tính nhất quán (Consistency)', 'Tuần tự đợt xuất bán (cấm nhảy cóc đợt 3 khi trống đợt 2)',
         'F011, F012, F013', 'Lớp 1 (UI Form)', 'Hard Block',
         'IF COALESCE(F013, 0) > 0 THEN COALESCE(F012, 0) > 0',
         (f013.fillna(0) > 0) & (f012.fillna(0) == 0),
         'Ngăn 64 bản ghi nhập nhảy cóc sang đợt xuất bán 3 trong khi đợt xuất bán 2 bỏ trống hoặc bằng 0.')

m_orphan = (
    (d1.notna() & (f011.fillna(0) == 0)) | (d2.notna() & (f012.fillna(0) == 0)) | (d3.notna() & (f013.fillna(0) == 0)) |
    ((w1.fillna(0) > 0) & (f011.fillna(0) == 0)) | ((w2.fillna(0) > 0) & (f012.fillna(0) == 0)) | ((w3.fillna(0) > 0) & (f013.fillna(0) == 0))
)
add_rule('DQR-CON-03', 'Tính nhất quán (Consistency)', 'Chống bản ghi mồ côi tại các đợt xuất bán',
         'F011..F013, F018..F020, F023..F025', 'Lớp 1 (UI Form)', 'Hard Block (Auto-Lock)',
         'IF COALESCE(Sales_Head_i, 0) == 0 THEN IS_NULL(Sales_Date_i) AND COALESCE(Sales_Weight_i, 0) == 0',
         m_orphan,
         'Khóa ô ngày bán và trọng lượng bán khi số heo bán của đợt bằng 0 (chặn 94 bản ghi mồ côi).')

add_rule('DQR-CON-04', 'Tính nhất quán (Consistency)', 'Trình tự thời gian hợp lệ từ nhập chuồng đến các đợt xuất bán',
         'F015, F018, F019, F020', 'Lớp 1 (UI Form)', 'Hard Block',
         'F015 < F018 AND (F019 IS NULL OR F018 <= F019) AND (F020 IS NULL OR F019 <= F020)',
         (d1 < start_dt) | (d2 < start_dt) | (d3 < start_dt) | (d2 < d1) | (d3 < d2) | (d3 < d1),
         'Chặn 9 dòng bán trước ngày nhập chuồng và 15 lượt đảo ngược thứ tự ngày giữa các đợt xuất bán.')

add_rule('DQR-CON-05', 'Tính nhất quán (Consistency)', 'Bảo toàn tăng trọng dương giữa tổng trọng lượng xuất và nhập',
         'F022, F023, F024, F025', 'Lớp 1 (UI Form)', 'Hard Block',
         '(F023 + COALESCE(F024,0) + COALESCE(F025,0)) > F022',
         tot_w_end < w0.fillna(0),
         'Loại bỏ 42 bản ghi có tổng trọng lượng xuất bán nhỏ hơn trọng lượng đầu vào gây tăng trọng và FCR âm.')

add_rule('DQR-CON-06', 'Tính nhất quán (Consistency)', 'Đối soát trọng lượng heo chết với số lượng heo hao hụt đàn',
         'F029, F008, F010', 'Lớp 1 (UI Form)', 'Hard Block (khi hao hụt = 0) | Soft Warning (khi hao hụt > 0)',
         'IF (F008 - F010) == 0 THEN COALESCE(F029, 0) == 0; IF (F008 - F010) > 0 THEN F029 > 0',
         ((wl > 0) & (dead_pigs <= 0)) | ((wl.fillna(0) == 0) & (dead_pigs > 0)),
         'Khắc phục 416 bản ghi bất nhất giữa trọng lượng hao hụt F029 và chênh lệch đầu heo (F008 - F010).')

m_feed_zero = pd.Series(False, index=df.index)
for _, pl, fd, pr, _ in phases:
    m_feed_zero |= (C(pl).notna() & ((pd.to_numeric(C(fd), errors='coerce') == 0) | (pd.to_numeric(C(pr), errors='coerce') == 0)))

add_rule('DQR-CON-07', 'Tính nhất quán (Consistency)', 'Tuần tự giai đoạn thức ăn & giá trị dương khi chọn mã cám',
         'F034..F096', 'Lớp 1 (UI Form)', 'Hard Block',
         'IF Product_Line_k IS NOT NULL THEN Product_Line_(k-1) IS NOT NULL AND Total_Feed_k > 0 AND Price_k > 0',
         (C('F067').notna() & C('F056').isna()) | m_feed_zero,
         'Chặn mở nhảy cóc giai đoạn cám (bỏ trống Phase 3) và chặn nhập lượng cám hoặc đơn giá bằng 0 khi đã chọn mã cám.')

# 6. CALCULATION & TRACEABILITY
add_rule('DQR-TRC-01', 'Truy xuất công thức (Traceability)', 'Tái tính đồng bộ toàn bộ đồ thị phụ thuộc (Full DAG)',
         'Toàn bộ 35 biến tính toán (FM001..FM035)', 'Lớp 3 (Calculation Engine)', 'System Auto-Recalc',
         'TOPOLOGICAL_RECALC(FM001 -> FM035) ON ANY INPUT_UPDATE',
         None,
         'Xóa bỏ hoàn toàn 11/35 biến bị lệch truy xuất (81–141 dòng) do sửa biến trung gian F026 mà không chạy lại DAG.')

add_rule('DQR-TRC-02', 'Truy xuất công thức (Traceability)', 'Chuẩn hóa công thức giá thành thương phẩm & ADFI bình quân',
         'F030, F114, F116, F119, F121', 'Lớp 3 (Calculation Engine)', 'Formula Governance',
         'F114 = F111 / F027; F116 = F105 / (((F008 + F010)/2) * F021); FM036: Price_Spread = F119 - F121',
         None,
         'Tách trọng lượng chết khỏi mẫu số giá thành thương phẩm, tính ADFI theo đàn bình quân và bổ sung chênh lệch giá.')

catalog_df = pd.DataFrame(rules)
print(f"Total Rules in Catalog: {len(catalog_df)}")
print(catalog_df[['Rule_ID', 'Dimension', 'Rule_Name', 'Target_Fields', 'Historical_Fail_Count', 'Historical_Fail_Rate']].to_string(index=False))

# Export nicely formatted Excel workbook
with pd.ExcelWriter('PoP_Data_Quality_Rule_Catalog.xlsx', engine='openpyxl') as writer:
    catalog_df.to_excel(writer, sheet_name='DQ_Rule_Catalog', index=False)
    
    # Also add Summary by Dimension sheet
    summary_dim = catalog_df.groupby('Dimension', sort=False).agg(
        So_Quy_Tac=('Rule_ID', 'count'),
        Hard_Block=('Enforcement', lambda s: s.str.contains('Hard', case=False).sum()),
        Auto_System=('Enforcement', lambda s: s.str.contains('Auto|System|Upsert|Master|Governance', case=False).sum())
    ).reset_index()
    summary_dim.to_excel(writer, sheet_name='Summary_By_Dimension', index=False)

    # Format column widths & wrap text
    from openpyxl.styles import Font, PatternFill, Alignment
    for sheetname in writer.sheets:
        ws = writer.sheets[sheetname]
        header_fill = PatternFill(start_color='1F4E78', end_color='1F4E78', fill_type='solid')
        header_font = Font(color='FFFFFF', bold=True, size=10)
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical='top', wrap_text=True)
        ws.freeze_panes = 'A2'

    ws1 = writer.sheets['DQ_Rule_Catalog']
    col_widths = {'A': 14, 'B': 26, 'C': 36, 'D': 24, 'E': 22, 'F': 24, 'G': 44, 'H': 16, 'I': 14, 'J': 48}
    for col_letter, width in col_widths.items():
        ws1.column_dimensions[col_letter].width = width

print("\nExported Excel file: PoP_Data_Quality_Rule_Catalog.xlsx")