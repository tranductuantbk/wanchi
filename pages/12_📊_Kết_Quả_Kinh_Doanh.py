import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta, timezone
import time
from db_utils import get_connection, check_password

VN_TZ = timezone(timedelta(hours=7))
def lay_gio_vn():
    return datetime.now(VN_TZ)

st.set_page_config(page_title="Kết Quả Kinh Doanh", page_icon="📊", layout="wide")

# ==========================================
# Ổ KHÓA BẢO VỆ 2 LỚP - PHÂN QUYỀN
# ==========================================
role = check_password()
if not role: st.stop()
if role == "employee":
    st.error("🛑 BẠN KHÔNG CÓ QUYỀN TRUY CẬP: Trang Báo Cáo Kinh Doanh là dữ liệu mật, chỉ dành cho Quản lý.")
    st.stop()

# ==========================================
# 🔑 KHÓA BẢO VỆ CẤP GIÁM ĐỐC
# ==========================================
MAT_KHAU_GIAM_DOC = "tbk1102"

if 'bao_cao_unlocked' not in st.session_state:
    st.session_state.bao_cao_unlocked = False

st.header("📊 Báo Cáo Kết Quả Kinh Doanh")

if not st.session_state.bao_cao_unlocked:
    st.markdown("<br>", unsafe_allow_html=True)
    col_khoa1, col_khoa2, col_khoa3 = st.columns([1, 2, 1])
    with col_khoa2:
        st.warning("🔒 **BẢO MẬT CẤP CAO:** Vui lòng nhập Mã PIN Giám Đốc để xem Báo Cáo Tài Chính.")
        with st.form("form_mat_khau_baocao"):
            pin_input = st.text_input("Mã PIN / Mật khẩu:", type="password")
            if st.form_submit_button("🔓 Mở Khóa Báo Cáo", type="primary", use_container_width=True):
                if pin_input == MAT_KHAU_GIAM_DOC:
                    st.session_state.bao_cao_unlocked = True
                    st.rerun()
                else: 
                    st.error("❌ Mã PIN không chính xác!")
    st.stop()

# Nút khóa lại
if st.button("🔒 Khóa Lại Báo Cáo", key="lock_baocao"):
    st.session_state.bao_cao_unlocked = False
    st.rerun()

conn = get_connection()
if conn.closed != 0:
    st.cache_resource.clear()
    conn = get_connection()
c = conn.cursor()

# ==========================================
# KHỞI TẠO & NÂNG CẤP BẢNG THU CHI PHÁT SINH
# ==========================================
try:
    c.execute('''CREATE TABLE IF NOT EXISTS chi_phi_khac (
                    id SERIAL PRIMARY KEY,
                    ngay TEXT,
                    dien_giai TEXT,
                    so_tien DOUBLE PRECISION,
                    tru_tk_hkd BOOLEAN DEFAULT FALSE,
                    loai_gd TEXT
                )''')
    conn.commit()
except Exception:
    conn.rollback()

# Tự động nâng cấp cột tru_tk_hkd, loai_gd và kiểu dữ liệu so_tien (giữ nguyên toàn bộ dữ liệu cũ)
for alter_sql in [
    "ALTER TABLE chi_phi_khac ADD COLUMN IF NOT EXISTS tru_tk_hkd BOOLEAN DEFAULT FALSE",
    "ALTER TABLE chi_phi_khac ADD COLUMN IF NOT EXISTS loai_gd TEXT",
]:
    try:
        c.execute(alter_sql)
        conn.commit()
    except Exception:
        conn.rollback()

try:
    c.execute("""SELECT data_type FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'chi_phi_khac' AND column_name = 'so_tien'""")
    col_info = c.fetchone()
    if col_info and str(col_info[0]).lower() == 'real':
        c.execute("ALTER TABLE public.chi_phi_khac ALTER COLUMN so_tien TYPE DOUBLE PRECISION")
        conn.commit()
except Exception:
    conn.rollback()

# ==========================================
# GIAO DIỆN CHỌN THÁNG (ĐỊNH DẠNG THÁNG/NĂM)
# ==========================================
today = lay_gio_vn().date()
list_months_display = []

# Tạo danh sách 12 tháng (Tháng hiện tại và 11 tháng trước đó)
for i in range(12):
    m = today.month - i
    y = today.year
    while m <= 0:
        m += 12
        y -= 1
    list_months_display.append(f"{m:02d}/{y}")

st.markdown("### 🗓️ Chọn Kỳ Báo Cáo")
thang_chon_display = st.selectbox("Lọc dữ liệu theo tháng/năm:", list_months_display, index=0)

m_str, y_str = thang_chon_display.split('/')

# BỘ LỌC ĐỒNG BỘ: Chuẩn ngày tháng trong bảng lịch sử kho là DD/MM/YYYY
pattern_thang_vn = f"%/{m_str}/{y_str}%"
# Bộ lọc ISO cho bảng chi phí tự nhập là YYYY-MM-DD
pattern_thang_iso = f"{y_str}-{m_str}-%"

# ==========================================
# TRÍCH XUẤT DỮ LIỆU TỪ HỆ THỐNG MỚI NHẤT
# ==========================================
doanh_so = 0.0
thuc_thu = 0.0
gia_von = 0.0
thanh_toan_ncc = 0.0
chi_phi_tu_nhap = 0.0
chi_phi_tu_nhap_hkd = 0.0
nap_tk_hkd = 0.0

# 1. DOANH SỐ (CHỈ LẤY ĐƠN ĐÃ XUẤT KHO VÀ ĐÃ THANH TOÁN)
try:
    c.execute("SELECT SUM(thanh_tien), SUM(tien_da_thu) FROM public.ls_nhap_xuat_kho WHERE loai_thao_tac = 'Xuất Bán' AND trang_thai_tt = 'Đã thanh toán' AND ngay_thao_tac LIKE %s", (pattern_thang_vn,))
    res = c.fetchone()
    doanh_so = float(res[0]) if res and res[0] else 0.0
except Exception as e:
    pass

# 2. GIÁ VỐN HÀNG BÁN (Ánh xạ từ danh mục sản phẩm chuẩn - chỉ lấy của các đơn Đã xuất kho VÀ Đã thanh toán)
try:
    df_sp = pd.read_sql("SELECT ten_sp, gia_von FROM dm_san_pham", conn)
    dict_gia_von = dict(zip(df_sp['ten_sp'], df_sp['gia_von']))
    
    try:
        df_ome = pd.read_sql("SELECT ten_sp, gia_von FROM dm_san_pham_ome", conn)
        dict_gia_von.update(dict(zip(df_ome['ten_sp'], df_ome['gia_von'])))
    except:
        pass
    
    # Quét bảng lịch sử để tính giá vốn những mặt hàng đã xuất bán VÀ Đã thanh toán
    c.execute("SELECT ten_nl, so_luong FROM public.ls_nhap_xuat_kho WHERE loai_thao_tac = 'Xuất Bán' AND trang_thai_tt = 'Đã thanh toán' AND ngay_thao_tac LIKE %s", (pattern_thang_vn,))
    cac_mat_hang = c.fetchall()
    
    for row in cac_mat_hang:
        ten_san_pham = row[0]
        so_luong_xuat = abs(float(row[1])) # Lấy trị tuyệt đối vì xuất kho lưu số âm
        gia_von_1_sp = dict_gia_von.get(ten_san_pham, 0)
        gia_von += (gia_von_1_sp * so_luong_xuat)
except Exception as e:
    pass

# 3. THANH TOÁN CÔNG NỢ NCC (Lấy từ bảng ls_nhap_xuat_kho với loại 'Nhập NVL' và trạng thái 'Đã thanh toán')
try:
    c.execute("SELECT SUM(thanh_tien) FROM public.ls_nhap_xuat_kho WHERE loai_thao_tac = 'Nhập NVL' AND trang_thai_tt = 'Đã thanh toán' AND ngay_thao_tac LIKE %s", (pattern_thang_vn,))
    res_ncc = c.fetchone()[0]
    thanh_toan_ncc = float(res_ncc) if res_ncc else 0.0
except Exception as e:
    pass

# 4. THU CHI PHÁT SINH (Tương thích ngược với toàn bộ dữ liệu cũ)
# Quy ước phân loại chuẩn:
# - 'Nạp TK HKD'        : Cộng trực tiếp vào TK HKD hiện có (không tính vào Doanh số / Lợi nhuận)
# - 'Chi TK HKD'        : Trừ trực tiếp vào TK HKD hiện có (không tính vào Chi phí phát sinh / Lợi nhuận)
# - 'Chi phí phát sinh' : Ghi nhận vào Chi phí phát sinh & trừ vào Lợi nhuận tháng
df_tc_thang = pd.DataFrame(columns=['id', 'ngay', 'dien_giai', 'so_tien', 'phan_loai'])
try:
    df_tc_thang = pd.read_sql(
        """SELECT id, ngay, dien_giai, so_tien,
                  CASE
                      WHEN COALESCE(loai_gd, '') = 'Nạp TK HKD' THEN 'Nạp TK HKD'
                      WHEN COALESCE(loai_gd, '') = 'Chi TK HKD' OR COALESCE(tru_tk_hkd, FALSE) = TRUE THEN 'Chi TK HKD'
                      ELSE 'Chi phí phát sinh'
                  END AS phan_loai
           FROM public.chi_phi_khac
           WHERE ngay LIKE %s
           ORDER BY ngay DESC, id DESC""",
        conn,
        params=(pattern_thang_iso,)
    )
    if not df_tc_thang.empty:
        df_tc_thang['so_tien'] = pd.to_numeric(df_tc_thang['so_tien'], errors='coerce').fillna(0.0)
        chi_phi_tu_nhap = float(df_tc_thang[df_tc_thang['phan_loai'] == 'Chi phí phát sinh']['so_tien'].sum())
        chi_phi_tu_nhap_hkd = float(df_tc_thang[df_tc_thang['phan_loai'] == 'Chi TK HKD']['so_tien'].sum())
        nap_tk_hkd = float(df_tc_thang[df_tc_thang['phan_loai'] == 'Nạp TK HKD']['so_tien'].sum())
except Exception:
    pass

# ==========================================
# TÍNH TOÁN CÔNG THỨC KINH DOANH
# ==========================================
# BÁO CÁO LỢI NHUẬN KINH DOANH (P&L)
loi_nhuan_gop = doanh_so - gia_von
loi_nhuan_thang = loi_nhuan_gop - thanh_toan_ncc - chi_phi_tu_nhap

# TÍNH TK HKD HIỆN CÓ (Doanh số + Nạp thêm vào TK HKD - Thanh toán NCC - Chi từ TK HKD)
tk_hkd_hien_co = doanh_so + nap_tk_hkd - thanh_toan_ncc - chi_phi_tu_nhap_hkd

# ==========================================
# HIỂN THỊ METRICS KẾT QUẢ KINH DOANH
# ==========================================
st.markdown("---")
st.markdown(f"### 📈 BÁO CÁO LỢI NHUẬN KINH DOANH - {thang_chon_display}")
st.caption("*(Đánh giá hiệu quả kinh doanh dựa trên Tổng lượng hàng đã xuất, không tính công nợ)*")

# Hiển thị 5 cột chỉ tiêu chính
col_dt1, col_dt2, col_dt3, col_dt4, col_dt5 = st.columns(5)
col_dt1.metric("Tổng Doanh Số (Đã XB & TT)", f"{doanh_so:,.0f} VNĐ")
col_dt2.metric("Tổng Giá Vốn", f"{gia_von:,.0f} VNĐ")
col_dt3.metric("Chi Phí Phát Sinh (Tự Nhập)", f"{chi_phi_tu_nhap:,.0f} VNĐ")
col_dt4.metric("Chi Phí Thanh Toán NVL, NCC", f"{thanh_toan_ncc:,.0f} VNĐ")
col_dt5.metric(
    "TK HKD hiện có",
    f"{tk_hkd_hien_co:,.0f} VNĐ",
    delta=f"+{nap_tk_hkd:,.0f} Nạp HKD" if nap_tk_hkd > 0 else None
)

# Thanh đối chiếu công thức TK HKD rõ ràng
st.markdown(
    f"""
    <div style="background: rgba(28, 131, 225, 0.08); border-left: 4px solid #1c83e1; padding: 10px 14px; border-radius: 6px; margin-top: 8px; font-size: 0.92rem;">
        💳 <b>Đối chiếu TK HKD hiện có ({thang_chon_display}):</b>
        Doanh số <b>{doanh_so:,.0f}</b>
        + Nạp thêm TK HKD <b style="color:#00a854;">{nap_tk_hkd:,.0f}</b>
        − Thanh toán NCC <b style="color:#d9363e;">{thanh_toan_ncc:,.0f}</b>
        − Chi từ TK HKD <b style="color:#d9363e;">{chi_phi_tu_nhap_hkd:,.0f}</b>
        = <b>{tk_hkd_hien_co:,.0f} VNĐ</b>
    </div>
    """,
    unsafe_allow_html=True
)

st.markdown("<br>", unsafe_allow_html=True)
color_ln = "#00a854" if loi_nhuan_thang >= 0 else "#d9363e"
bg_ln = "rgba(0, 168, 84, 0.08)" if loi_nhuan_thang >= 0 else "rgba(217, 54, 62, 0.08)"
st.markdown(
    f"""
    <div style="background: {bg_ln}; border: 1px solid {color_ln}; border-radius: 10px; padding: 14px 18px; text-align: center;">
        <div style="font-size: 0.9rem; opacity: 0.8; letter-spacing: 0.5px;">KẾT QUẢ KINH DOANH THÁNG {thang_chon_display}</div>
        <h2 style="margin: 4px 0 0 0; color: {color_ln};">LỢI NHUẬN THÁNG: {loi_nhuan_thang:,.0f} VNĐ</h2>
    </div>
    """,
    unsafe_allow_html=True
)

# ==========================================
# KHU VỰC QUẢN LÝ THU CHI PHÁT SINH
# ==========================================
st.markdown("---")
st.subheader("📝 Quản Lý Thu Chi Phát Sinh")

ngay_mac_dinh_nhap = today if thang_chon_display == f"{today.month:02d}/{today.year}" else date(int(y_str), int(m_str), 1)
col_form, col_table = st.columns([1.05, 1.95], gap="large")

# Cột trái: 2 tab nhập liệu tách biệt rõ ràng (Chi / Nạp tiền vào TK HKD)
with col_form:
    tab_chi, tab_nap_hkd = st.tabs(["📤 Ghi Nhận Chi", "📥 Nạp Tiền TK HKD"])

    with tab_chi:
        with st.form("form_nhap_chi_phi", clear_on_submit=True):
            cp_ngay = st.date_input("Ngày phát sinh", ngay_mac_dinh_nhap, format="DD/MM/YYYY", key=f"ngay_chi_{thang_chon_display}")
            cp_loai = st.radio(
                "Phân loại khoản chi:",
                ["🧾 Chi phí phát sinh", "💳 Chi từ TK HKD"],
                index=0,
                help="• Chi phí phát sinh: tính vào Chi phí phát sinh & trừ Lợi nhuận tháng.\n• Chi từ TK HKD: trừ trực tiếp vào TK HKD hiện có, không tính vào CP phát sinh."
            )
            cp_sotien = st.number_input("Số tiền chi (VNĐ)", min_value=0.0, step=50000.0, format="%.0f")
            cp_diengiai = st.text_area("Diễn giải", placeholder="VD: Tiền điện, nước, rác, mua vật tư, rút tiền TK HKD...", height=95)

            if st.form_submit_button("💸 Lưu Khoản Chi", type="primary", use_container_width=True):
                if cp_sotien > 0 and cp_diengiai.strip():
                    la_chi_hkd = (cp_loai == "💳 Chi từ TK HKD")
                    loai_luu = "Chi TK HKD" if la_chi_hkd else "Chi phí phát sinh"
                    try:
                        c.execute(
                            "INSERT INTO chi_phi_khac (ngay, dien_giai, so_tien, tru_tk_hkd, loai_gd) VALUES (%s, %s, %s, %s, %s)",
                            (cp_ngay.strftime("%Y-%m-%d"), cp_diengiai.strip(), float(cp_sotien), la_chi_hkd, loai_luu)
                        )
                        conn.commit()
                        st.success(f"✅ Đã lưu khoản **{loai_luu}** thành công!")
                        time.sleep(0.9)
                        st.rerun()
                    except Exception as e:
                        conn.rollback()
                        st.error(f"Lỗi hệ thống: {e}")
                else:
                    st.warning("⚠️ Vui lòng nhập diễn giải và số tiền phải lớn hơn 0.")

    with tab_nap_hkd:
        st.info("💡 Khoản nạp được **cộng trực tiếp vào TK HKD hiện có** của tháng tương ứng, không tính vào Doanh số hay Lợi nhuận tháng.")
        with st.form("form_nap_tk_hkd", clear_on_submit=True):
            nap_ngay = st.date_input("Ngày nạp tiền", ngay_mac_dinh_nhap, format="DD/MM/YYYY", key=f"ngay_nap_{thang_chon_display}")
            nap_sotien = st.number_input("Số tiền nạp vào TK HKD (VNĐ)", min_value=0.0, step=100000.0, format="%.0f")
            nap_diengiai = st.text_area("Nội dung / Nguồn nạp", placeholder="VD: Nạp bổ sung vốn lưu động, chuyển từ TK cá nhân vào TK HKD...", height=95)

            if st.form_submit_button("💰 Nạp Tiền Vào TK HKD", type="primary", use_container_width=True):
                if nap_sotien > 0 and nap_diengiai.strip():
                    try:
                        c.execute(
                            "INSERT INTO chi_phi_khac (ngay, dien_giai, so_tien, tru_tk_hkd, loai_gd) VALUES (%s, %s, %s, %s, %s)",
                            (nap_ngay.strftime("%Y-%m-%d"), nap_diengiai.strip(), float(nap_sotien), False, "Nạp TK HKD")
                        )
                        conn.commit()
                        st.success(f"✅ Đã nạp **{nap_sotien:,.0f} VNĐ** vào TK HKD hiện có!")
                        time.sleep(0.9)
                        st.rerun()
                    except Exception as e:
                        conn.rollback()
                        st.error(f"Lỗi hệ thống: {e}")
                else:
                    st.warning("⚠️ Vui lòng nhập nội dung nạp và số tiền phải lớn hơn 0.")

# Cột phải: Tổng hợp nhanh & Bảng Thu Chi Phát Sinh trong tháng
with col_table:
    st.markdown(f"**📋 Bảng thu chi phát sinh trong tháng {thang_chon_display}**")

    # 3 chỉ số tóm tắt thu chi phát sinh trong tháng
    m_tc1, m_tc2, m_tc3 = st.columns(3)
    m_tc1.metric("💰 Nạp vào TK HKD", f"+{nap_tk_hkd:,.0f} VNĐ")
    m_tc2.metric("💳 Chi từ TK HKD", f"-{chi_phi_tu_nhap_hkd:,.0f} VNĐ")
    m_tc3.metric("🧾 CP Phát Sinh (Lợi nhuận)", f"-{chi_phi_tu_nhap:,.0f} VNĐ")

    if not df_tc_thang.empty:
        loc_phan_loai = st.radio(
            "Lọc hiển thị:",
            ["Tất cả", "💰 Nạp TK HKD", "💳 Chi TK HKD", "🧾 Chi phí phát sinh"],
            horizontal=True,
            label_visibility="collapsed",
            key=f"loc_tc_{thang_chon_display}"
        )

        map_loc = {
            "💰 Nạp TK HKD": "Nạp TK HKD",
            "💳 Chi TK HKD": "Chi TK HKD",
            "🧾 Chi phí phát sinh": "Chi phí phát sinh",
        }
        df_hien_thi_goc = (
            df_tc_thang.copy()
            if loc_phan_loai == "Tất cả"
            else df_tc_thang[df_tc_thang['phan_loai'] == map_loc[loc_phan_loai]].copy()
        )

        def fmt_ngay_vn(val):
            try:
                return datetime.strptime(str(val).strip(), "%Y-%m-%d").strftime("%d/%m/%Y")
            except Exception:
                return str(val)

        def fmt_nhan_loai(val):
            if val == "Nạp TK HKD":
                return "🟢 Nạp TK HKD"
            if val == "Chi TK HKD":
                return "🔴 Chi TK HKD"
            return "🟠 Chi phí phát sinh"

        def fmt_tac_dong(val):
            if val == "Nạp TK HKD":
                return "+ TK HKD"
            if val == "Chi TK HKD":
                return "- TK HKD"
            return "- Lợi nhuận"

        def fmt_so_tien(row):
            dau = "+" if row['phan_loai'] == "Nạp TK HKD" else "-"
            return f"{dau}{row['so_tien']:,.0f}"

        if not df_hien_thi_goc.empty:
            df_hien_thi = pd.DataFrame({
                "Xóa": False,
                "ID": df_hien_thi_goc['id'].astype(int),
                "Ngày": df_hien_thi_goc['ngay'].apply(fmt_ngay_vn),
                "Phân Loại": df_hien_thi_goc['phan_loai'].apply(fmt_nhan_loai),
                "Số Tiền (VNĐ)": df_hien_thi_goc.apply(fmt_so_tien, axis=1),
                "Tác Động": df_hien_thi_goc['phan_loai'].apply(fmt_tac_dong),
                "Diễn Giải": df_hien_thi_goc['dien_giai'].fillna("")
            })

            st.caption("💡 Tích chọn vào cột **🗑️ Xóa** nếu muốn xóa dòng nhập sai.")
            edited_cp = st.data_editor(
                df_hien_thi,
                column_config={
                    "Xóa": st.column_config.CheckboxColumn("🗑️ Xóa", default=False),
                    "ID": st.column_config.NumberColumn("ID", disabled=True),
                    "Ngày": st.column_config.TextColumn("Ngày", disabled=True),
                    "Phân Loại": st.column_config.TextColumn("Phân Loại", disabled=True),
                    "Số Tiền (VNĐ)": st.column_config.TextColumn("Số Tiền (VNĐ)", disabled=True),
                    "Tác Động": st.column_config.TextColumn("Tác Động", disabled=True),
                    "Diễn Giải": st.column_config.TextColumn("Diễn Giải", disabled=True),
                },
                use_container_width=True,
                hide_index=True,
                key=f"editor_thu_chi_{thang_chon_display}_{loc_phan_loai}"
            )

            selected_del = edited_cp[edited_cp["Xóa"] == True]
            if not selected_del.empty:
                if st.button("🚨 Xóa các dòng đã chọn", type="primary", use_container_width=True, key="btn_xoa_chi_phi"):
                    ids_to_del = [int(x) for x in selected_del["ID"].tolist()]
                    try:
                        for cp_id in ids_to_del:
                            c.execute("DELETE FROM chi_phi_khac WHERE id = %s", (cp_id,))
                        conn.commit()
                        st.success(f"✅ Đã xóa thành công {len(ids_to_del)} dòng!")
                        time.sleep(0.9)
                        st.rerun()
                    except Exception as e:
                        conn.rollback()
                        st.error(f"Lỗi khi xóa dữ liệu: {e}")
        else:
            st.info(f"Không có giao dịch loại **{loc_phan_loai}** trong tháng {thang_chon_display}.")
    else:
        st.info(f"Chưa có giao dịch thu chi phát sinh nào được ghi nhận trong tháng {thang_chon_display}.")
