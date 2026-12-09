import streamlit as st
import pandas as pd
from datetime import datetime, date, timedelta, timezone
import time
import os
import urllib.request
from fpdf import FPDF
from db_utils import get_connection, check_password

# ==========================================
# CẤU HÌNH MÚI GIỜ & FONT PDF
# ==========================================
VN_TZ = timezone(timedelta(hours=7))
def lay_gio_vn():
    return datetime.now(VN_TZ)

FONT_FILE = "Roboto-Regular.ttf"
FONT_URL = "https://github.com/googlefonts/roboto/raw/main/src/hinted/Roboto-Regular.ttf"

@st.cache_resource
def download_font():
    if not os.path.exists(FONT_FILE):
        try: urllib.request.urlretrieve(FONT_URL, FONT_FILE)
        except: pass
download_font()

# ==========================================
# KHỞI TẠO THƯ VIỆN CHUYỂN PDF SANG ẢNH
# ==========================================
try:
    import fitz  # PyMuPDF
    HAS_FITZ = True
except ImportError:
    HAS_FITZ = False

def convert_pdf_to_png(pdf_bytes):
    if not HAS_FITZ:
        st.error("⚠️ Hệ thống thiếu thư viện 'PyMuPDF' để xuất ảnh. Vui lòng chạy lệnh: pip install PyMuPDF")
        return None
    try:
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        page = doc.load_page(0) 
        pix = page.get_pixmap(dpi=200) 
        return pix.tobytes("png")
    except Exception as e:
        st.error(f"Lỗi khi chuyển đổi ảnh: {e}")
        return None

# ==========================================
# CẤU HÌNH GIAO DIỆN & BẢO MẬT
# ==========================================
st.set_page_config(page_title="Quản Lý Quỹ Thu Chi", page_icon="💰", layout="wide")

role = check_password()
if not role: st.stop()
if role == "employee":
    st.error("🛑 BẠN KHÔNG CÓ QUYỀN TRUY CẬP: Trang Quản Lý Quỹ chỉ dành cho Quản lý.")
    st.stop()

st.header("💰 Quản Lý Quỹ Thu Chi WANCHI")

# ==========================================
# 🛡️ LÁ CHẮN CHỐNG MẤT DỮ LIỆU (DATABASE GUARD)
# ==========================================
conn = get_connection()

def kiem_tra_du_lieu_thuc_te(connection):
    """Hàm bắn tín hiệu kiểm tra xem Neon có đang ngủ đông không"""
    try:
        if connection.closed != 0:
            return False
        cur = connection.cursor()
        cur.execute("SELECT 1") # Lệnh test nhẹ nhất để gọi Neon dậy
        cur.fetchone()
        return True
    except:
        return False

# Kích hoạt lá chắn
if not kiem_tra_du_lieu_thuc_te(conn):
    # Nếu mất kết nối, thử xóa cache và gọi Neon dậy 1 lần
    st.cache_resource.clear()
    conn = get_connection()
    
    # Nếu gọi lần 2 vẫn không được -> Đóng băng hệ thống
    if not kiem_tra_du_lieu_thuc_te(conn):
        st.error("🚨 LÁ CHẮN BẢO VỆ DỮ LIỆU ĐANG KÍCH HOẠT!")
        st.warning("⚠️ Mạng yếu hoặc Máy chủ Neon đang ngủ đông khiến dữ liệu xưởng chưa được tải về. Để chống tình trạng ghi đè làm mất dữ liệu cũ, hệ thống tạm thời KHÓA toàn bộ thao tác.")
        if st.button("🔄 Bấm vào đây để tải lại kết nối", type="primary"):
            st.rerun()
        st.stop() # 🛑 Lệnh này sẽ chặn đứng mọi code phía dưới, không cho hiện giao diện

c = conn.cursor()
# ==========================================

# ==========================================
# KHỞI TẠO BẢNG DỮ LIỆU & HÀM HỖ TRỢ
# ==========================================
try:
    c.execute("CREATE SCHEMA IF NOT EXISTS public;")
    c.execute('''CREATE TABLE IF NOT EXISTS public.quy_thu_chi (
                    id SERIAL PRIMARY KEY, 
                    ma_phieu TEXT, 
                    loai_gd TEXT, 
                    ngay_gd TEXT, 
                    so_tien DOUBLE PRECISION, 
                    noi_dung TEXT, 
                    co_hoa_don TEXT
                )''')
    c.execute('''CREATE TABLE IF NOT EXISTS public.cau_hinh_quy (
                    id SERIAL PRIMARY KEY, ten_cau_hinh TEXT UNIQUE, gia_tri TEXT
                )''')
    conn.commit()
except: 
    conn.rollback()

# Nâng cấp an toàn cột so_tien từ REAL lên DOUBLE PRECISION (giữ nguyên toàn bộ dữ liệu cũ)
try:
    c.execute("""SELECT data_type FROM information_schema.columns
                 WHERE table_schema = 'public' AND table_name = 'quy_thu_chi' AND column_name = 'so_tien'""")
    col_info = c.fetchone()
    if col_info and str(col_info[0]).lower() == 'real':
        c.execute("ALTER TABLE public.quy_thu_chi ALTER COLUMN so_tien TYPE DOUBLE PRECISION")
        conn.commit()
except:
    conn.rollback()

def format_vn(value):
    try:
        v = float(value)
        if abs(v) < 0.5:
            v = 0.0
        return "{:,.0f}".format(v).replace(",", ".")
    except:
        return str(value)

def parse_ngay_gd(val):
    """Chuyển đổi chuỗi ngày giao dịch sang đối tượng date, hỗ trợ nhiều định dạng cũ."""
    s = str(val).strip() if val is not None else ""
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None

def get_quy_tac():
    """Lấy quy tắc thu chi từ database"""
    try:
        df_cf = pd.read_sql("SELECT ten_cau_hinh, gia_tri FROM public.cau_hinh_quy", conn)
        config = dict(zip(df_cf.ten_cau_hinh, df_cf.gia_tri))
        return {
            'ngay_nap': int(config.get('NGAY_NAP_QUY', 5)),
            'chi_sinh_nhat': float(config.get('CHI_SINH_NHAT', 500000))
        }
    except:
        return {'ngay_nap': 5, 'chi_sinh_nhat': 500000.0}

qt_hien_tai = get_quy_tac()

# ==========================================
# LẤY TOÀN BỘ LỊCH SỬ & TÍNH TỒN QUỸ LŨY KẾ
# ==========================================
loai_loi_tai_dl = None
try:
    df_all = pd.read_sql(
        "SELECT id, ma_phieu, loai_gd, ngay_gd, so_tien, noi_dung, co_hoa_don FROM public.quy_thu_chi ORDER BY id ASC",
        conn
    )
except Exception as e:
    loai_loi_tai_dl = str(e)
    df_all = pd.DataFrame(columns=['id', 'ma_phieu', 'loai_gd', 'ngay_gd', 'so_tien', 'noi_dung', 'co_hoa_don'])

if not df_all.empty:
    df_all['so_tien'] = pd.to_numeric(df_all['so_tien'], errors='coerce').fillna(0.0)
    df_all['loai_gd'] = df_all['loai_gd'].astype(str).str.strip()
    df_all['noi_dung'] = df_all['noi_dung'].fillna('').astype(str)
    df_all['co_hoa_don'] = df_all['co_hoa_don'].fillna('').astype(str)
    df_all['ngay_dt'] = df_all['ngay_gd'].apply(parse_ngay_gd)
    df_all['thang_nam'] = df_all['ngay_dt'].apply(
        lambda d: d.strftime("%m/%Y") if d is not None else "Không rõ ngày"
    )
    df_all['ngay_sort'] = df_all['ngay_dt'].apply(lambda d: d if d is not None else date.min)
    df_all['bien_dong'] = df_all.apply(
        lambda r: r['so_tien'] if r['loai_gd'] == 'Thu' else (-r['so_tien'] if r['loai_gd'] == 'Chi' else 0.0),
        axis=1
    )
    # Sắp xếp tăng dần theo thời gian để tính tồn quỹ lũy kế sau từng giao dịch
    df_all = df_all.sort_values(by=['ngay_sort', 'id'], ascending=[True, True]).reset_index(drop=True)
    df_all['ton_sau_gd'] = df_all['bien_dong'].cumsum()

    tong_thu_ht = float(df_all[df_all['loai_gd'] == 'Thu']['so_tien'].sum())
    tong_chi_ht = float(df_all[df_all['loai_gd'] == 'Chi']['so_tien'].sum())
else:
    tong_thu_ht, tong_chi_ht = 0.0, 0.0

ton_quy_ht = tong_thu_ht - tong_chi_ht
thang_hien_tai = lay_gio_vn().strftime("%m/%Y")

if not df_all.empty:
    df_thang_ht = df_all[df_all['thang_nam'] == thang_hien_tai]
    thu_thang_ht = float(df_thang_ht[df_thang_ht['loai_gd'] == 'Thu']['so_tien'].sum())
    chi_thang_ht = float(df_thang_ht[df_thang_ht['loai_gd'] == 'Chi']['so_tien'].sum())
else:
    thu_thang_ht, chi_thang_ht = 0.0, 0.0
chenh_lech_thang_ht = thu_thang_ht - chi_thang_ht

# HIỂN THỊ TỔNG QUAN NGÂN SÁCH NGAY ĐẦU TRANG (LŨY KẾ TOÀN THỜI GIAN)
st.markdown("### 🏦 TÌNH TRẠNG NGÂN SÁCH HIỆN TẠI (Lũy kế toàn bộ lịch sử)")
col_t1, col_t2, col_t3 = st.columns(3)
col_t1.metric("💰 TỔNG NẠP (THU)", f"{format_vn(tong_thu_ht)} VNĐ")
col_t2.metric("💸 TỔNG ĐÃ CHI", f"{format_vn(tong_chi_ht)} VNĐ")
icon_ton = "🟢" if ton_quy_ht >= 0 else "🔴"
col_t3.metric(f"{icon_ton} TỒN QUỸ HIỆN TẠI", f"{format_vn(ton_quy_ht)} VNĐ")
dau_cl = "+" if chenh_lech_thang_ht > 0 else ""
st.caption(
    f"📅 **Tháng hiện tại ({thang_hien_tai}):** Nạp **{format_vn(thu_thang_ht)} VNĐ** | "
    f"Chi **{format_vn(chi_thang_ht)} VNĐ** | "
    f"Chênh lệch: **{dau_cl}{format_vn(chenh_lech_thang_ht)} VNĐ** "
    f"— Tổng lịch sử đang lưu: **{len(df_all)} giao dịch** (không giới hạn số phiếu)."
)
st.markdown("---")

# ==========================================
# HÀM XUẤT PHIẾU PDF (THU / CHI)
# ==========================================
def generate_phieu_pdf(ma_phieu, loai_gd, ngay_gd, so_tien, noi_dung, co_hoa_don):
    pdf = FPDF()
    pdf.add_page()
    has_font = os.path.exists(FONT_FILE)
    if has_font:
        pdf.add_font("Roboto", "", FONT_FILE, uni=True)
        pdf.add_font("Roboto", "B", FONT_FILE, uni=True) 
        font_name = "Roboto"
    else: font_name = "Helvetica"

    start_y, start_x = 12, 65  
    try:
        if os.path.exists("logo.jpg"): pdf.image("logo.jpg", x=15, y=start_y, w=40)
        elif os.path.exists("logo.png"): pdf.image("logo.png", x=15, y=start_y, w=40)
        else:
            pdf.set_font(font_name, 'B', 18)
            pdf.set_xy(15, start_y + 3); pdf.cell(40, 10, "WANCHI", align="C")
    except:
        pdf.set_font(font_name, 'B', 18)
        pdf.set_xy(15, start_y + 3); pdf.cell(40, 10, "WANCHI", align="C")
    
    pdf.set_font(font_name, size=10)
    pdf.set_xy(start_x, start_y + 2)
    pdf.multi_cell(0, 5, "775 Võ Hữu Lợi, Xã Lê Minh Xuân, Huyện Bình Chánh, TP.HCM")
    pdf.set_xy(start_x, pdf.get_y() + 1)
    pdf.cell(0, 5, "SĐT: 0902.580.828 - 0937.572.577", ln=True)
    pdf.ln(12)

    pdf.set_font(font_name, 'B' if has_font else '', 16)
    tieu_de = "PHIẾU THU TIỀN" if loai_gd == "Thu" else "PHIẾU CHI TIỀN"
    pdf.cell(0, 10, tieu_de, ln=True, align="C")
    
    pdf.set_font(font_name, "", 11)
    pdf.cell(0, 6, f"Ngày: {ngay_gd}", ln=True, align="C")
    pdf.cell(0, 6, f"Mã Phiếu: {ma_phieu}", ln=True, align="C")
    pdf.ln(8)
    
    pdf.set_font(font_name, 'B' if has_font else '', 12)
    pdf.cell(40, 10, "Số tiền:", border=0)
    pdf.set_font(font_name, "", 12)
    pdf.cell(0, 10, f"{format_vn(so_tien)} VNĐ", ln=True)

    pdf.set_font(font_name, 'B' if has_font else '', 12)
    pdf.cell(40, 10, "Nội dung:", border=0)
    pdf.set_font(font_name, "", 12)
    pdf.multi_cell(0, 10, noi_dung)

    if loai_gd == "Chi":
        pdf.set_font(font_name, 'B' if has_font else '', 12)
        pdf.cell(40, 10, "Chứng từ (HĐ):", border=0)
        pdf.set_font(font_name, "", 12)
        pdf.cell(0, 10, co_hoa_don, ln=True)

    pdf.ln(15)
    
    pdf.set_font(font_name, "", 11)
    pdf.cell(95, 6, "Người Lập Phiếu", align='C')
    pdf.cell(95, 6, "Người Giao/Nhận Tiền", ln=True, align='C')
    pdf.cell(95, 6, "(Ký, ghi rõ họ tên)", align='C')
    pdf.cell(95, 6, "(Ký, ghi rõ họ tên)", align='C')
    
    try: return bytes(pdf.output())
    except:
        out = pdf.output(dest='S')
        return out.encode('latin-1') if isinstance(out, str) else bytes(out)


# ==========================================
# GIAO DIỆN NGƯỜI DÙNG
# ==========================================
tab1, tab2, tab3, tab4 = st.tabs(["📥 Nạp Ngân Sách (Thu)", "📤 Chi Tiền", "📊 Sổ Quỹ & Chỉnh Sửa", "⚙️ Quy Tắc Thu Chi"])

# --- TAB 1: NẠP NGÂN SÁCH ---
with tab1:
    st.subheader("📥 Nhập Khoản Thu / Nạp Ngân Sách")
    st.info(f"💡 **Quy tắc quỹ:** Lịch nạp quỹ định kỳ là **Ngày {qt_hien_tai['ngay_nap']} hàng tháng**.")
    with st.form("form_thu_quy", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            ngay_thu = st.date_input("Ngày nạp tiền", lay_gio_vn().date(), format="DD/MM/YYYY")
            so_tien_thu = st.number_input("Số tiền nạp (VNĐ)", min_value=0.0, step=100000.0, format="%.0f")
        with c2:
            nd_thu = st.text_area("Nội dung / Nguồn thu")
            
        st.markdown("**📁 Tùy chọn in phiếu Thu:**")
        loai_xuat_thu = st.radio("Định dạng xuất Phiếu Thu:", ["Chỉ xuất file PDF", "Chỉ xuất file Ảnh (PNG)", "Xuất cả PDF và Ảnh"], horizontal=True, index=1, key="rd_thu")

        if st.form_submit_button("💾 LƯU PHIẾU THU", type="primary"):
            if so_tien_thu > 0 and nd_thu.strip():
                ma_phieu = f"PT_{int(time.time())}"
                ngay_str = ngay_thu.strftime("%d/%m/%Y")
                
                c.execute("""INSERT INTO public.quy_thu_chi (ma_phieu, loai_gd, ngay_gd, so_tien, noi_dung, co_hoa_don) 
                             VALUES (%s, 'Thu', %s, %s, %s, %s)""", 
                          (ma_phieu, ngay_str, so_tien_thu, nd_thu, "Không áp dụng"))
                conn.commit()
                
                st.session_state['pdf_gd'] = generate_phieu_pdf(ma_phieu, "Thu", ngay_str, so_tien_thu, nd_thu, "Không áp dụng")
                st.session_state['ten_file_gd'] = f"{ma_phieu}.pdf"
                st.session_state['rd_xuat'] = loai_xuat_thu
                
                img_gd = convert_pdf_to_png(st.session_state['pdf_gd'])
                if img_gd:
                    st.session_state['img_gd'] = img_gd
                    
                st.success("✅ Đã ghi nhận Phiếu Thu vào hệ thống!")
                time.sleep(1.5)
                st.rerun()
            else:
                st.warning("⚠️ Vui lòng nhập số tiền lớn hơn 0 và ghi rõ nội dung nạp quỹ.")

# --- TAB 2: CHI TIỀN ---
with tab2:
    st.subheader("📤 Tạo Phiếu Chi Tiền")
    st.info(f"🎂 **Định mức chi sinh nhật:** Mua bánh, đồ ăn là **{format_vn(qt_hien_tai['chi_sinh_nhat'])} VNĐ**.")
    with st.form("form_chi_quy", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            ngay_chi = st.date_input("Ngày chi tiền", lay_gio_vn().date(), format="DD/MM/YYYY")
            so_tien_chi = st.number_input("Số tiền chi (VNĐ)", min_value=0.0, step=50000.0, format="%.0f")
            kem_hoa_don = st.radio("Tình trạng chứng từ:", ["Có hóa đơn", "Không có hóa đơn"], index=0, horizontal=True)
        with c2:
            nd_chi = st.text_area("Nội dung chi (Ghi rõ mục đích sử dụng)")
            
        st.markdown("**📁 Tùy chọn in phiếu Chi:**")
        loai_xuat_chi = st.radio("Định dạng xuất Phiếu Chi:", ["Chỉ xuất file PDF", "Chỉ xuất file Ảnh (PNG)", "Xuất cả PDF và Ảnh"], horizontal=True, index=1, key="rd_chi")

        if st.form_submit_button("💸 LƯU PHIẾU CHI", type="primary"):
            if so_tien_chi > 0 and nd_chi.strip():
                ma_phieu = f"PC_{int(time.time())}"
                ngay_str = ngay_chi.strftime("%d/%m/%Y")
                
                c.execute("""INSERT INTO public.quy_thu_chi (ma_phieu, loai_gd, ngay_gd, so_tien, noi_dung, co_hoa_don) 
                             VALUES (%s, 'Chi', %s, %s, %s, %s)""", 
                          (ma_phieu, ngay_str, so_tien_chi, nd_chi, kem_hoa_don))
                conn.commit()
                
                st.session_state['pdf_gd'] = generate_phieu_pdf(ma_phieu, "Chi", ngay_str, so_tien_chi, nd_chi, kem_hoa_don)
                st.session_state['ten_file_gd'] = f"{ma_phieu}.pdf"
                st.session_state['rd_xuat'] = loai_xuat_chi
                
                img_gd = convert_pdf_to_png(st.session_state['pdf_gd'])
                if img_gd:
                    st.session_state['img_gd'] = img_gd
                    
                st.success("✅ Đã ghi nhận Phiếu Chi vào hệ thống!")
                time.sleep(1.5)
                st.rerun()
            else:
                st.warning("⚠️ Vui lòng nhập số tiền lớn hơn 0 và ghi rõ nội dung chi.")

# --- HIỂN THỊ NÚT TẢI XUỐNG CHO CẢ 2 TAB THU & CHI ---
if 'pdf_gd' in st.session_state:
    st.markdown("---")
    st.info("🖨️ **Bản In Giao Dịch Vừa Tạo (Hoặc Vừa Sửa):**")
    dl_c1, dl_c2 = st.columns(2)
    loai_xuat = str(st.session_state.get('rd_xuat', ''))
    
    if "PDF" in loai_xuat or "cả" in loai_xuat.lower():
        with dl_c1:
            st.download_button("📥 TẢI PHIẾU (PDF)", data=st.session_state['pdf_gd'], file_name=st.session_state['ten_file_gd'], mime="application/pdf", type="primary", use_container_width=True)
            
    if ("Ảnh" in loai_xuat or "cả" in loai_xuat.lower()) and st.session_state.get('img_gd'):
        with dl_c2:
            img_name = st.session_state['ten_file_gd'].replace('.pdf', '.png')
            st.download_button("🖼️ TẢI PHIẾU (ẢNH)", data=st.session_state['img_gd'], file_name=img_name, mime="image/png", type="primary", use_container_width=True)

# --- TAB 3: SỔ QUỸ, BỘ LỌC THEO THÁNG & CHỈNH SỬA ---
with tab3:
    if loai_loi_tai_dl:
        st.error(f"Lỗi tải dữ liệu quỹ: {loai_loi_tai_dl}")
    elif df_all.empty:
        st.info("Chưa có phát sinh giao dịch nạp / chi quỹ nào.")
    else:
        st.subheader("📊 Sổ Quỹ Thu Chi Theo Tháng")

        # Tạo danh sách tháng (luôn gồm tháng hiện tại + toàn bộ tháng có trong lịch sử, sắp xếp mới -> cũ)
        tap_thang_hop_le = set()
        tap_thang_hop_le.add((lay_gio_vn().year, lay_gio_vn().month))
        co_khong_ro_ngay = False
        for d in df_all['ngay_dt']:
            if d is not None:
                tap_thang_hop_le.add((d.year, d.month))
            else:
                co_khong_ro_ngay = True

        ds_thang_sap_xep = [f"{m:02d}/{y}" for (y, m) in sorted(tap_thang_hop_le, reverse=True)]
        if co_khong_ro_ngay:
            ds_thang_sap_xep.append("Không rõ ngày")
        ds_lua_chon_thang = ["Tất cả"] + ds_thang_sap_xep
        idx_mac_dinh = ds_lua_chon_thang.index(thang_hien_tai) if thang_hien_tai in ds_lua_chon_thang else 0

        col_f1, col_f2, col_f3 = st.columns([1.2, 1, 1.8])
        with col_f1:
            thang_loc = st.selectbox("🗓️ Lọc theo tháng:", ds_lua_chon_thang, index=idx_mac_dinh)
        with col_f2:
            loai_loc = st.selectbox("🏷️ Loại giao dịch:", ["Tất cả", "Thu", "Chi"], index=0)
        with col_f3:
            tu_khoa = st.text_input("🔍 Tìm mã phiếu / nội dung:", placeholder="Nhập từ khóa tìm kiếm...").strip()

        # TÍNH TỔNG HỢP KỲ KẾ TOÁN (luôn tính trên toàn bộ giao dịch của kỳ, không bị méo khi lọc Thu/Chi hoặc từ khóa)
        if thang_loc == "Tất cả":
            df_theo_ky = df_all.copy()
            c_m1, c_m2, c_m3, c_m4 = st.columns(4)
            c_m1.metric("💰 TỔNG THU (Tất cả)", f"{format_vn(tong_thu_ht)} VNĐ")
            c_m2.metric("💸 TỔNG CHI (Tất cả)", f"{format_vn(tong_chi_ht)} VNĐ")
            c_m3.metric(f"{icon_ton} TỒN QUỸ HIỆN TẠI", f"{format_vn(ton_quy_ht)} VNĐ")
            c_m4.metric("📄 TỔNG SỐ PHIẾU", f"{len(df_all)} phiếu")

            # Bảng tổng hợp theo từng tháng (giúp xem nhanh dòng tiền qua các tháng)
            with st.expander("📈 Xem Bảng Tổng Hợp Thu - Chi Theo Từng Tháng", expanded=False):
                ton_chay = float(df_all[df_all['ngay_dt'].isna()]['bien_dong'].sum())
                ds_tong_hop = []
                for (y, m) in sorted(tap_thang_hop_le):
                    key_m = f"{m:02d}/{y}"
                    df_m = df_all[df_all['thang_nam'] == key_m]
                    if df_m.empty:
                        continue
                    thu_m = float(df_m[df_m['loai_gd'] == 'Thu']['so_tien'].sum())
                    chi_m = float(df_m[df_m['loai_gd'] == 'Chi']['so_tien'].sum())
                    ton_cuoi_m = ton_chay + thu_m - chi_m
                    ds_tong_hop.append({
                        "Tháng": key_m,
                        "Tồn Đầu Kỳ (VNĐ)": format_vn(ton_chay),
                        "Tổng Thu (VNĐ)": format_vn(thu_m),
                        "Tổng Chi (VNĐ)": format_vn(chi_m),
                        "Chênh Lệch (VNĐ)": format_vn(thu_m - chi_m),
                        "Tồn Cuối Kỳ (VNĐ)": format_vn(ton_cuoi_m),
                        "Số Phiếu": len(df_m),
                    })
                    ton_chay = ton_cuoi_m
                if ds_tong_hop:
                    st.dataframe(pd.DataFrame(ds_tong_hop[::-1]), use_container_width=True, hide_index=True)
                else:
                    st.info("Chưa có dữ liệu phát sinh theo tháng.")
        elif thang_loc == "Không rõ ngày":
            df_theo_ky = df_all[df_all['thang_nam'] == "Không rõ ngày"].copy()
            thu_ky = float(df_theo_ky[df_theo_ky['loai_gd'] == 'Thu']['so_tien'].sum())
            chi_ky = float(df_theo_ky[df_theo_ky['loai_gd'] == 'Chi']['so_tien'].sum())
            c_m1, c_m2, c_m3 = st.columns(3)
            c_m1.metric("📥 THU (Không rõ ngày)", f"{format_vn(thu_ky)} VNĐ")
            c_m2.metric("📤 CHI (Không rõ ngày)", f"{format_vn(chi_ky)} VNĐ")
            c_m3.metric("📄 SỐ PHIẾU", f"{len(df_theo_ky)} phiếu")
        else:
            m_chon, y_chon = map(int, thang_loc.split('/'))
            dau_thang = date(y_chon, m_chon, 1)
            df_truoc_ky = df_all[df_all['ngay_sort'] < dau_thang]
            df_theo_ky = df_all[df_all['thang_nam'] == thang_loc].copy()

            ton_dau_ky = float(df_truoc_ky['bien_dong'].sum())
            thu_ky = float(df_theo_ky[df_theo_ky['loai_gd'] == 'Thu']['so_tien'].sum())
            chi_ky = float(df_theo_ky[df_theo_ky['loai_gd'] == 'Chi']['so_tien'].sum())
            ton_cuoi_ky = ton_dau_ky + thu_ky - chi_ky
            icon_cuoi_ky = "🟢" if ton_cuoi_ky >= 0 else "🔴"

            c_m1, c_m2, c_m3, c_m4 = st.columns(4)
            c_m1.metric(f"💼 TỒN ĐẦU KỲ (Trước {thang_loc})", f"{format_vn(ton_dau_ky)} VNĐ")
            c_m2.metric(f"📥 THU THÁNG {thang_loc}", f"{format_vn(thu_ky)} VNĐ")
            c_m3.metric(f"📤 CHI THÁNG {thang_loc}", f"{format_vn(chi_ky)} VNĐ")
            c_m4.metric(f"{icon_cuoi_ky} TỒN CUỐI KỲ ({thang_loc})", f"{format_vn(ton_cuoi_ky)} VNĐ")

        # Áp dụng bộ lọc phụ (Loại giao dịch & Từ khóa) cho bảng hiển thị
        df_loc = df_theo_ky.copy()
        if loai_loc != "Tất cả":
            df_loc = df_loc[df_loc['loai_gd'] == loai_loc]
        if tu_khoa:
            mask_tk = (
                df_loc['ma_phieu'].fillna('').astype(str).str.contains(tu_khoa, case=False, na=False) |
                df_loc['noi_dung'].fillna('').astype(str).str.contains(tu_khoa, case=False, na=False)
            )
            df_loc = df_loc[mask_tk]

        # Hiển thị giao dịch mới nhất lên đầu
        df_loc_hien_thi = df_loc.sort_values(by=['ngay_sort', 'id'], ascending=[False, False]).copy()

        if not df_loc_hien_thi.empty:
            if loai_loc != "Tất cả" or tu_khoa:
                tong_tien_loc = float(df_loc_hien_thi['so_tien'].sum())
                st.caption(
                    f"🔎 Đang hiển thị **{len(df_loc_hien_thi)} / {len(df_theo_ky)}** giao dịch khớp điều kiện lọc — "
                    f"Tổng tiền các dòng đang hiển thị: **{format_vn(tong_tien_loc)} VNĐ**."
                )
            else:
                st.caption(f"📋 Hiển thị toàn bộ **{len(df_loc_hien_thi)}** giao dịch của kỳ **{thang_loc}** (mới nhất ở trên cùng).")

            df_hien_thi = pd.DataFrame({
                "Mã Phiếu": df_loc_hien_thi['ma_phieu'],
                "Loại": df_loc_hien_thi['loai_gd'],
                "Ngày": df_loc_hien_thi['ngay_gd'],
                "Số Tiền (VNĐ)": df_loc_hien_thi['so_tien'].apply(format_vn),
                "Tồn Sau GD (VNĐ)": df_loc_hien_thi['ton_sau_gd'].apply(format_vn),
                "Nội Dung": df_loc_hien_thi['noi_dung'],
                "Hóa Đơn": df_loc_hien_thi['co_hoa_don'],
            })

            def highlight_loai(val):
                if val == 'Thu': return 'color: green; font-weight: bold'
                elif val == 'Chi': return 'color: red; font-weight: bold'
                return ''

            def highlight_ton(val):
                if str(val).startswith('-'): return 'color: red; font-weight: bold'
                return 'color: green; font-weight: bold'

            styled_df = (
                df_hien_thi.style
                .map(highlight_loai, subset=['Loại'])
                .map(highlight_ton, subset=['Tồn Sau GD (VNĐ)'])
            )
            st.dataframe(styled_df, use_container_width=True, hide_index=True)

            # Nút xuất bảng kê CSV cho kỳ đang xem
            csv_export = df_hien_thi.to_csv(index=False).encode('utf-8-sig')
            ten_ky_file = "Tat_Ca" if thang_loc == "Tất cả" else thang_loc.replace("/", "_")
            st.download_button(
                label=f"📥 Xuất Bảng Kê Kỳ {thang_loc} (CSV)",
                data=csv_export,
                file_name=f"So_Quy_Wanchi_{ten_ky_file}.csv",
                mime="text/csv"
            )
        else:
            st.info(f"Không có giao dịch nào trong kỳ **{thang_loc}** khớp với bộ lọc hiện tại. Chọn **'Tất cả'** hoặc tháng khác để xem lịch sử cũ.")

        # --- CÔNG CỤ CHỈNH SỬA PHIẾU BỊ SAI ---
        st.markdown("---")
        st.subheader("🛠️ Công Cụ Chỉnh Sửa Phiếu Bị Sai")

        chon_toan_bo_de_sua = st.checkbox(
            "Hiển thị phiếu của toàn bộ lịch sử để chọn sửa",
            value=(thang_loc == "Tất cả" or df_loc_hien_thi.empty),
            key=f"chk_sua_all_{thang_loc}"
        )
        df_nguon_sua = (
            df_all.sort_values(by=['ngay_sort', 'id'], ascending=[False, False])
            if chon_toan_bo_de_sua else df_loc_hien_thi
        )

        if not df_nguon_sua.empty:
            map_nhan_phieu = {}
            ds_lua_chon_sua = ["-- Chọn --"]
            for _, r in df_nguon_sua.iterrows():
                nd_ngan = r['noi_dung'].replace("\n", " ")[:40]
                nhan = f"#{int(r['id'])} | {r['ma_phieu']} | {r['ngay_gd']} | {r['loai_gd']} | {format_vn(r['so_tien'])} VNĐ — {nd_ngan}"
                map_nhan_phieu[nhan] = int(r['id'])
                ds_lua_chon_sua.append(nhan)

            nhan_chon = st.selectbox("📌 Chọn Phiếu cần sửa:", ds_lua_chon_sua)

            if nhan_chon != "-- Chọn --":
                id_sua = map_nhan_phieu[nhan_chon]
                row_data = df_all[df_all['id'] == id_sua].iloc[0]
                phieu_sua = row_data['ma_phieu']
                loai_phieu = row_data['loai_gd']
                d_ngay_cu = row_data['ngay_dt'] if row_data['ngay_dt'] is not None else lay_gio_vn().date()

                with st.form("form_sua_quy"):
                    st.info(f"Đang chỉnh sửa phiếu **{phieu_sua}** ({loai_phieu})")
                    col_s1, col_s2 = st.columns(2)
                    with col_s1:
                        ngay_moi = st.date_input("Sửa Ngày giao dịch", d_ngay_cu, format="DD/MM/YYYY")
                        tien_moi = st.number_input("Sửa Số tiền (VNĐ)", value=float(row_data['so_tien']), min_value=0.0, step=50000.0, format="%.0f")

                        if loai_phieu == "Chi":
                            hd_idx = 0 if row_data['co_hoa_don'] == "Có hóa đơn" else 1
                            hd_moi = st.radio("Sửa tình trạng hóa đơn:", ["Có hóa đơn", "Không có hóa đơn"], index=hd_idx, horizontal=True)
                        else:
                            hd_moi = "Không áp dụng"

                    with col_s2:
                        nd_moi = st.text_area("Sửa Nội dung", value=row_data['noi_dung'], height=130)

                    st.markdown("**📁 Tùy chọn in lại phiếu sau khi sửa:**")
                    loai_xuat_sua = st.radio("Định dạng xuất:", ["Chỉ xuất file PDF", "Chỉ xuất file Ảnh (PNG)", "Xuất cả PDF và Ảnh"], horizontal=True, index=1, key="rd_sua")

                    if st.form_submit_button("💾 LƯU CẬP NHẬT PHIẾU NÀY", type="primary"):
                        if tien_moi > 0 and nd_moi.strip():
                            ngay_moi_str = ngay_moi.strftime("%d/%m/%Y")

                            c.execute("""UPDATE public.quy_thu_chi 
                                         SET ngay_gd=%s, so_tien=%s, noi_dung=%s, co_hoa_don=%s 
                                         WHERE id=%s""",
                                      (ngay_moi_str, tien_moi, nd_moi, hd_moi, int(row_data['id'])))
                            conn.commit()

                            # Lưu lại bản in mới
                            st.session_state['pdf_gd'] = generate_phieu_pdf(phieu_sua, loai_phieu, ngay_moi_str, tien_moi, nd_moi, hd_moi)
                            st.session_state['ten_file_gd'] = f"{phieu_sua}.pdf"
                            st.session_state['rd_xuat'] = loai_xuat_sua

                            img_gd = convert_pdf_to_png(st.session_state['pdf_gd'])
                            if img_gd:
                                st.session_state['img_gd'] = img_gd

                            st.success(f"✅ Đã cập nhật thành công phiếu {phieu_sua}!")
                            time.sleep(1.5)
                            st.rerun()
                        else:
                            st.warning("⚠️ Số tiền phải lớn hơn 0 và cần có nội dung.")
        else:
            st.caption("Không có phiếu nào trong phạm vi đang chọn để sửa.")

# --- TAB 4: QUY TẮC THU CHI ---
with tab4:
    st.subheader("⚙️ Cài Đặt Quy Tắc Thu Chi")
    st.markdown("Quản lý các mốc thời gian và hạn mức ngân sách định kỳ.")
    
    with st.form("form_quy_tac"):
        col_q1, col_q2 = st.columns(2)
        with col_q1:
            ngay_nap_moi = st.number_input("Ngày nạp quỹ hàng tháng", min_value=1, max_value=31, value=int(qt_hien_tai['ngay_nap']), step=1)
        with col_q2:
            chi_sn_moi = st.number_input("Hạn mức chi sinh nhật (Mua bánh, đồ ăn)", min_value=0.0, value=float(qt_hien_tai['chi_sinh_nhat']), step=50000.0)
            
        if st.form_submit_button("💾 LƯU QUY TẮC", type="primary", use_container_width=True):
            try:
                c.execute("INSERT INTO public.cau_hinh_quy (ten_cau_hinh, gia_tri) VALUES ('NGAY_NAP_QUY', %s) ON CONFLICT (ten_cau_hinh) DO UPDATE SET gia_tri = EXCLUDED.gia_tri", (str(ngay_nap_moi),))
                c.execute("INSERT INTO public.cau_hinh_quy (ten_cau_hinh, gia_tri) VALUES ('CHI_SINH_NHAT', %s) ON CONFLICT (ten_cau_hinh) DO UPDATE SET gia_tri = EXCLUDED.gia_tri", (str(chi_sn_moi),))
                conn.commit()
                st.success("✅ Đã lưu quy tắc thành công!")
                time.sleep(1)
                st.rerun()
            except Exception as e:
                conn.rollback()
                st.error(f"Lỗi khi lưu quy tắc: {e}")
                
    st.markdown("---")
    st.info(f"""
    💡 **Tóm tắt quy tắc hiện tại:**
    - Hệ thống yêu cầu nạp tiền định kỳ vào **Ngày {qt_hien_tai['ngay_nap']} hàng tháng**.
    - Ngân sách cho mỗi lần chi sinh nhật (mua bánh, đồ ăn) là **{format_vn(qt_hien_tai['chi_sinh_nhat'])} VNĐ**.
    """)
