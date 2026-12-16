import streamlit as st
import pandas as pd
from datetime import date, datetime, timedelta, timezone
from fpdf import FPDF
import os
import urllib.request
import time
import random
from db_utils import get_connection, check_password

# ==========================================
# CẤU HÌNH TRANG & MÚI GIỜ
# ==========================================
st.set_page_config(page_title="Hệ Thống Nhân Sự WANCHI", page_icon="👥", layout="wide")

VN_TZ = timezone(timedelta(hours=7))
def lay_gio_vn():
    return datetime.now(VN_TZ)

# ==========================================
# 🔑 MẬT KHẨU GIÁM ĐỐC
# ==========================================
MAT_KHAU_GIAM_DOC = "tbk1102"
        
# --- PHẦN TẠO PHIẾU LƯƠNG PDF ---
FONT_FILE = "Roboto-Regular.ttf"
FONT_URL = "https://github.com/googlefonts/roboto/raw/main/src/hinted/Roboto-Regular.ttf"

@st.cache_resource
def download_font():
    if not os.path.exists(FONT_FILE):
        try: urllib.request.urlretrieve(FONT_URL, FONT_FILE)
        except: return False
    return True
download_font()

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

def generate_payslip_pdf(nv_name, ky_luong, data):
    pdf = FPDF()
    pdf.add_page()
    
    has_font = os.path.exists(FONT_FILE)
    if has_font:
        pdf.add_font("Roboto", "", FONT_FILE, uni=True)
        pdf.add_font("Roboto", "B", FONT_FILE, uni=True) 
        font_name = "Roboto"
    else: font_name = "Helvetica"

    def f_vn(val): return f"{val:,.0f}".replace(",", ".")
    def f_num(val): return str(int(val)) if val == int(val) else str(val).replace(".", ",")
        
    pdf.set_font(font_name, 'B' if has_font else '', 14)
    pdf.cell(100, 8, "PHIẾU LƯƠNG NHÂN VIÊN", ln=0, align='L')
    pdf.set_font(font_name, '', 12)
    pdf.cell(40, 8, "Tháng:", ln=0, align='R')
    pdf.set_font(font_name, 'B' if has_font else '', 12)
    pdf.cell(50, 8, ky_luong.split('/')[0] + "." + ky_luong.split('/')[1][-2:] if '/' in ky_luong else ky_luong, ln=1, align='C')
    
    pdf.set_font(font_name, '', 12)
    pdf.cell(35, 8, "Nhân viên:", ln=0, align='R')
    pdf.set_font(font_name, 'B' if has_font else '', 12)
    pdf.cell(65, 8, nv_name.upper(), ln=0, align='L')
    pdf.set_font(font_name, '', 12)
    pdf.cell(40, 8, "Bộ phận:", ln=0, align='R')
    pdf.cell(50, 8, data['bo_phan'], ln=1, align='C')
    
    pdf.ln(2)
    y = pdf.get_y()
    pdf.set_draw_color(50, 50, 50)
    pdf.line(10, y, 200, y)
    pdf.line(10, y+0.8, 200, y+0.8)
    pdf.ln(4)
    
    pdf.set_draw_color(180, 180, 180) 
    
    def pdf_row(label, col2="", col3="", col4="", col5="", col6="", bold_label=False, bold_total=False):
        pdf.set_font(font_name, 'B' if bold_label and has_font else '', 11)
        pdf.cell(65, 8, label, border='B', align='L')
        pdf.set_font(font_name, '', 11)
        pdf.cell(30, 8, col2, border='B', align='R')
        pdf.cell(15, 8, col3, border='B', align='C')
        pdf.set_font(font_name, 'B' if has_font else '', 11)
        pdf.cell(20, 8, col4, border='B', align='C')
        pdf.set_font(font_name, '', 11)
        pdf.cell(10, 8, col5, border='B', align='C')
        pdf.set_font(font_name, 'B' if bold_total and has_font else '', 11)
        pdf.cell(50, 8, col6, border='B', align='R', ln=1)

    l_cb, l_nl, t_nien, t_com = data['l_cb'], data['l_nl'], data['t_nien'], data['t_com']

    pdf_row("Lương cơ bản:", f_vn(l_cb), "ngày")
    if l_nl > 0: pdf_row("  + Năng lực:", f_vn(l_nl), "ngày")
    pdf_row("  + Thâm niên:", f_vn(t_nien), "ngày")
    
    l_chinh_thuc = l_cb + l_nl + t_nien
    pdf_row("Lương chính thức:", f_vn(l_chinh_thuc), "ngày")
    pdf_row("  + Tiền cơm:", f_vn(t_com), "ngày")
    
    l_thuc_lanh_ngay = l_chinh_thuc + t_com
    tong_luong_ngay = l_thuc_lanh_ngay * data['ngay_cong']
    pdf_row("Lương thực lãnh:", f_vn(l_thuc_lanh_ngay), "x", f"{f_num(data['ngay_cong'])} ngày", "=", f"{f_vn(tong_luong_ngay)} đ", bold_label=True)
    
    pdf_row("Tiền tăng ca ngày thường:", f_vn(data['tc_thuong_gia']), "x", f"{f_num(data['tc_thuong_gio'])} tiếng", "=", f"{f_vn(data['tien_tc_t'])} đ")
    pdf_row("Tiền tăng ca chủ nhật:", f_vn(data['tc_cn_gia']), "x", f"{f_num(data['tc_cn_gio'])} tiếng", "=", f"{f_vn(data['tien_tc_c'])} đ")
    
    pdf_row("Phụ cấp khác:", "", "", "", "", f"{f_vn(data['p_cap'])} đ")
    pdf_row("Thưởng:", "", "", "", "", f"{f_vn(data['thuong'])} đ")
    
    pdf_row("Tổng lương:", "", "", "", "", f"{f_vn(data['gross'])} đ", bold_label=True, bold_total=True)
    pdf_row("Tạm ứng:", "", "", "", "", f"{f_vn(data['tam_ung'])} đ")
    
    pdf_row("Thực lãnh:", "", "", "", "", f"{f_vn(data['thuc_lanh'])} đ", bold_label=True, bold_total=True)
    
    pdf.ln(3)
    pdf.set_font(font_name, '', 11)
    pdf.cell(22, 6, "Nhận xét:", ln=0)
    pdf.multi_cell(0, 6, data['ghi_chu'])
    
    try: return bytes(pdf.output())
    except: return pdf.output(dest='S').encode('latin-1')

# ==========================================
# PHÂN QUYỀN HỆ THỐNG
# ==========================================
def xac_thuc_nhan_su():
    if st.session_state.get("password_correct"):
        return True
    
    if st.session_state.get("employee_logged_in"):
        return "employee"
        
    def password_entered():
        pwd = st.session_state.get("nhan_su_pwd", "")
        if pwd == "wanchi9187":
            st.session_state["password_correct"] = True
            st.session_state["logged_in"] = True
            if "nhan_su_pwd" in st.session_state:
                del st.session_state["nhan_su_pwd"]
        elif pwd == "nv":
            st.session_state["employee_logged_in"] = True
            if "nhan_su_pwd" in st.session_state:
                del st.session_state["nhan_su_pwd"]
        else:
            st.session_state["password_correct"] = False
            st.session_state["employee_logged_in"] = False

    st.text_input("🔑 Nhập mật khẩu hệ thống (Quản lý) hoặc 'nv' (Nhân viên):", type="password", on_change=password_entered, key="nhan_su_pwd")
    
    if "password_correct" in st.session_state and not st.session_state.get("password_correct") and not st.session_state.get("employee_logged_in"):
        st.error("😕 Mật khẩu không đúng!")
    return False

is_admin = xac_thuc_nhan_su()
if not is_admin: 
    st.stop()

if 'dashboard_unlocked' not in st.session_state:
    st.session_state.dashboard_unlocked = False

# ==========================================
# 🛡️ LÁ CHẮN CHỐNG MẤT DỮ LIỆU
# ==========================================
conn = get_connection()

def kiem_tra_du_lieu_thuc_te(connection):
    try:
        if connection.closed != 0:
            return False
        cur = connection.cursor()
        cur.execute("SELECT 1") 
        cur.fetchone()
        return True
    except:
        return False

if not kiem_tra_du_lieu_thuc_te(conn):
    st.cache_resource.clear()
    conn = get_connection()
    
    if not kiem_tra_du_lieu_thuc_te(conn):
        st.error("🚨 LÁ CHẮN BẢO VỆ DỮ LIỆU ĐANG KÍCH HOẠT!")
        st.warning("⚠️ Mạng yếu hoặc Máy chủ Neon đang ngủ đông khiến dữ liệu xưởng chưa được tải về. Để chống tình trạng ghi đè làm mất dữ liệu cũ, hệ thống tạm thời KHÓA toàn bộ thao tác.")
        if st.button("🔄 Bấm vào đây để tải lại kết nối", type="primary"):
            st.rerun()
        st.stop()

c = conn.cursor()
# ==========================================

def yeu_cau_pin_giam_doc(tab_key):
    st.markdown("<br>", unsafe_allow_html=True)
    col_khoa1, col_khoa2, col_khoa3 = st.columns([1, 2, 1])
    with col_khoa2:
        st.warning("🔒 **BẢO MẬT CẤP CAO:** Vui lòng nhập Mã PIN Giám Đốc để mở khóa Tab này.")
        with st.form(f"form_mat_khau_{tab_key}"):
            pin_input = st.text_input("Mã PIN / Mật khẩu:", type="password")
            if st.form_submit_button("🔓 Mở Khóa", type="primary", use_container_width=True):
                if pin_input == MAT_KHAU_GIAM_DOC:
                    st.session_state.dashboard_unlocked = True
                    st.rerun()
                else: st.error("❌ Mã PIN không chính xác!")

def nut_khoa_lai(tab_key):
    if st.button("🔒 Khóa Lại Két Sắt", key=f"lock_{tab_key}"):
        st.session_state.dashboard_unlocked = False
        st.rerun()

try:
    c.execute('''CREATE TABLE IF NOT EXISTS public.cau_hinh (
                    id SERIAL PRIMARY KEY, ten_cau_hinh TEXT UNIQUE, gia_tri TEXT
                )''')
    conn.commit()
except: pass

try:
    c.execute("ALTER TABLE public.cham_cong ADD COLUMN ve_som_co_phep BOOLEAN DEFAULT FALSE")
    conn.commit()
except:
    conn.rollback()

def lay_thong_tin_ma_ca():
    try:
        c.execute("SELECT gia_tri FROM public.cau_hinh WHERE ten_cau_hinh='MA_CA_HIEN_TAI'")
        r1 = c.fetchone()
        c.execute("SELECT gia_tri FROM public.cau_hinh WHERE ten_cau_hinh='THOI_GIAN_TAO_MA'")
        r2 = c.fetchone()
        if r1 and r2: return r1[0], r2[0]
    except: pass
    return None, None

def lay_cau_hinh_gio():
    c.execute("SELECT ten_cau_hinh, gia_tri FROM public.cau_hinh")
    rows = c.fetchall()
    config = {r[0]: r[1] for r in rows}
    return {
        'gio_vao': config.get('GIO_VAO_CA', '07:30'),
        'gio_ra': config.get('GIO_TAN_CA', '17:00'),
        'gio_ot': config.get('GIO_BAT_DAU_OT', '17:00'),
        'gio_tre': config.get('GIO_TINH_TRE', '07:45'),
        'gio_ve_som': config.get('GIO_VE_SOM', '16:45'),
        'so_lan_tre_toida': int(config.get('SO_LAN_TRE_TOI_DA', 3)),
        'tien_tham_nien': float(config.get('TIEN_THAM_NIEN_MOI_NAM', 10000)),
        'tien_thuong_sinh_nhat': float(config.get('THUONG_SINH_NHAT', 300000))
    }

try: df_nv = pd.read_sql("SELECT * FROM public.nhan_vien ORDER BY id DESC", conn)
except: df_nv = pd.DataFrame()

# ==========================================
# GIAO DIỆN HIỂN THỊ - PHÂN QUYỀN
# ==========================================
ma_ca, thoi_gian_tao = lay_thong_tin_ma_ca()
hom_nay = lay_gio_vn().strftime("%d/%m/%Y")
gio_hien_tai = lay_gio_vn().strftime("%H:%M")

if not is_admin or is_admin == "employee":
    st.markdown("<h2 style='text-align: center; color: #4CAF50;'>📱 HỆ THỐNG CHẤM CÔNG WANCHI</h2>", unsafe_allow_html=True)
    st.markdown(f"### 📍 Điểm danh ngày: **{hom_nay}**")
    
    if not ma_ca:
        st.warning("⚠ Chủ xưởng chưa tạo mã ca làm việc. Vui lòng liên hệ Admin!")
    else:
        tg_tao_dt = datetime.fromisoformat(thoi_gian_tao)
        if tg_tao_dt.tzinfo is None: tg_tao_dt = tg_tao_dt.replace(tzinfo=VN_TZ)
        if lay_gio_vn() > (tg_tao_dt + timedelta(hours=13)):
            st.error("🛑 Mã ca làm việc đã hết hạn. Vui lòng báo Admin tạo mã mới!")
        else:
            st.info(f"🔑 Mã Ca Hôm Hôm Nay: **{ma_ca}**")
            
            col_c1, col_c2, col_c3 = st.columns([2, 1, 1])
            with col_c1: nv_cham_cong = st.selectbox("🙋‍♂ Chọn tên của bạn:", ["-- Chọn Tên --"] + df_nv['ten_nv'].tolist() if not df_nv.empty else ["-- Chọn Tên --"])
            with col_c2: pin_nhap = st.text_input("Mã PIN cá nhân:", type="password", max_chars=4)
            with col_c3: ma_ca_nhap = st.text_input("Mã CA tại xưởng:", type="password", max_chars=4)

            if nv_cham_cong != "-- Chọn Tên --" and pin_nhap and ma_ca_nhap:
                real_pin = df_nv[df_nv['ten_nv'] == nv_cham_cong].iloc[0]['ma_pin']
                if str(ma_ca_nhap).strip() == str(ma_ca).strip():
                    if str(pin_nhap).strip() == str(real_pin).strip():
                        c.execute("SELECT gio_vao, gio_ra FROM public.cham_cong WHERE ten_nv=%s AND ngay=%s", (nv_cham_cong, hom_nay))
                        trang_thai = c.fetchone()
                        
                        col_b1, col_b2 = st.columns(2)
                        if not trang_thai:
                            if col_b1.button("🟢 VÀO CA (Check-in)", type="primary", use_container_width=True):
                                c.execute("INSERT INTO public.cham_cong (ten_nv, ngay, gio_vao) VALUES (%s, %s, %s)", (nv_cham_cong, hom_nay, gio_hien_tai))
                                conn.commit(); st.success(f"✅ Đã vào ca lúc {gio_hien_tai}"); time.sleep(1); st.rerun()
                        elif trang_thai[1] is None:
                            st.info(f"Bạn đã vào ca lúc: {trang_thai[0]}")
                            if col_b2.button("🔴 TAN CA (Check-out)", type="primary", use_container_width=True):
                                c.execute("UPDATE public.cham_cong SET gio_ra=%s WHERE ten_nv=%s AND ngay=%s", (gio_hien_tai, nv_cham_cong, hom_nay))
                                conn.commit(); st.success(f"✅ Đã tan ca lúc {gio_hien_tai}"); time.sleep(1); st.rerun()
                        else:
                            st.success(f"✅ Đã hoàn thành ngày công. ({trang_thai[0]} - {trang_thai[1]})")
                    else: st.error("❌ Mã PIN cá nhân sai!")
                else: st.error("❌ Mã CA TẠI XƯỞNG không đúng!")
else:
    if not st.session_state.dashboard_unlocked:
        st.header("👥 Cổng Quản Lý Nhân Sự WANCHI")
        st.markdown(f"### 📍 Điểm danh ngày: **{hom_nay}**")
        
        with st.expander("🔑 QUẢN LÝ MÃ CHẤM CÔNG (Dành cho Quản lý)", expanded=True):
            if ma_ca:
                try:
                    tg_tao_dt = datetime.fromisoformat(thoi_gian_tao).replace(tzinfo=VN_TZ) if thoi_gian_tao.endswith('Z') or '+' not in thoi_gian_tao else datetime.fromisoformat(thoi_gian_tao)
                    if tg_tao_dt.tzinfo is None:
                        tg_tao_dt = tg_tao_dt.replace(tzinfo=VN_TZ)
                    tg_het_han = tg_tao_dt + timedelta(hours=13)
                    
                    st.write(f"Mã hiện tại: **{ma_ca}** (Tạo lúc: {tg_tao_dt.strftime('%H:%M %d/%m')})")
                    if lay_gio_vn() > tg_het_han: 
                        st.error("⚠️ Mã này đã hết hạn 13h! Vui lòng tạo mã mới.")
                    else: 
                        st.success(f"Mã còn hiệu lực đến: {tg_het_han.strftime('%H:%M %d/%m')}")
                except Exception as e:
                    st.error("Lỗi đọc dữ liệu thời gian, vui lòng tạo mã mới.")
            
            if st.button("🔄 TẠO MÃ CA MỚI (Hiệu lực 13h)", type="primary"):
                moi_ma = str(random.randint(1000, 9999))
                bay_gio = lay_gio_vn().isoformat()
                c.execute("INSERT INTO public.cau_hinh (ten_cau_hinh, gia_tri) VALUES ('MA_CA_HIEN_TAI', %s) ON CONFLICT (ten_cau_hinh) DO UPDATE SET gia_tri = EXCLUDED.gia_tri", (moi_ma,))
                c.execute("INSERT INTO public.cau_hinh (ten_cau_hinh, gia_tri) VALUES ('THOI_GIAN_TAO_MA', %s) ON CONFLICT (ten_cau_hinh) DO UPDATE SET gia_tri = EXCLUDED.gia_tri", (bay_gio,))
                conn.commit()
                st.rerun()
                
        st.markdown("---")
        
        if not ma_ca:
            st.warning("⚠ Chủ xưởng chưa tạo mã ca làm việc. Vui lòng tạo mã ở khung trên!")
        else:
            tg_tao_dt = datetime.fromisoformat(thoi_gian_tao)
            if tg_tao_dt.tzinfo is None: tg_tao_dt = tg_tao_dt.replace(tzinfo=VN_TZ)
            if lay_gio_vn() > (tg_tao_dt + timedelta(hours=13)):
                pass 
            else:
                st.info("👇 Quản lý có thể trực tiếp quẹt thẻ tại đây:")
                col_ql1, col_ql2, col_ql3 = st.columns([2, 1, 1])
                with col_ql1: nv_cham_cong_ql = st.selectbox("🙋‍♂ Chọn tên của bạn:", ["-- Chọn Tên --"] + df_nv['ten_nv'].tolist() if not df_nv.empty else ["-- Chọn Tên --"], key="ql_nv_cham_cong")
                with col_ql2: pin_nhap_ql = st.text_input("Mã PIN cá nhân:", type="password", max_chars=4, key="ql_pin_nhap")
                with col_ql3: ma_ca_nhap_ql = st.text_input("Mã CA tại xưởng:", type="password", max_chars=4, key="ql_ma_ca_nhap")

                if nv_cham_cong_ql != "-- Chọn Tên --" and pin_nhap_ql and ma_ca_nhap_ql:
                    real_pin = df_nv[df_nv['ten_nv'] == nv_cham_cong_ql].iloc[0]['ma_pin']
                    if str(ma_ca_nhap_ql).strip() == str(ma_ca).strip():
                        if str(pin_nhap_ql).strip() == str(real_pin).strip():
                            c.execute("SELECT gio_vao, gio_ra FROM public.cham_cong WHERE ten_nv=%s AND ngay=%s", (nv_cham_cong_ql, hom_nay))
                            trang_thai = c.fetchone()
                            
                            col_b1, col_b2 = st.columns(2)
                            if not trang_thai:
                                if col_b1.button("🟢 VÀO CA (Check-in)", type="primary", use_container_width=True, key="ql_checkin"):
                                    c.execute("INSERT INTO public.cham_cong (ten_nv, ngay, gio_vao) VALUES (%s, %s, %s)", (nv_cham_cong_ql, hom_nay, gio_hien_tai))
                                    conn.commit(); st.success(f"✅ Đã vào ca lúc {gio_hien_tai}"); time.sleep(1); st.rerun()
                            elif trang_thai[1] is None:
                                st.info(f"Bạn đã vào ca lúc: {trang_thai[0]}")
                                if col_b2.button("🔴 TAN CA (Check-out)", type="primary", use_container_width=True, key="ql_checkout"):
                                    c.execute("UPDATE public.cham_cong SET gio_ra=%s WHERE ten_nv=%s AND ngay=%s", (gio_hien_tai, nv_cham_cong_ql, hom_nay))
                                    conn.commit(); st.success(f"✅ Đã tan ca lúc {gio_hien_tai}"); time.sleep(1); st.rerun()
                            else:
                                st.success(f"✅ Đã hoàn thành ngày công. ({trang_thai[0]} - {trang_thai[1]})")
                        else: st.error("❌ Mã PIN cá nhân sai!")
                    else: st.error("❌ Mã CA TẠI XƯỞNG không đúng!")
        
        st.markdown("---")

        try:
            df_cc = pd.read_sql(f"SELECT ten_nv, gio_vao, gio_ra, ve_som_co_phep FROM public.cham_cong WHERE ngay='{hom_nay}' ORDER BY gio_vao DESC", conn)
            if not df_cc.empty:
                df_cc['ve_som_co_phep'] = df_cc['ve_som_co_phep'].apply(lambda x: 'Có' if x else '')
                df_cc.columns = ["Tên Nhân Viên", "Giờ Vào", "Giờ Ra", "Xin Phép Về Sớm"]
                st.dataframe(df_cc, use_container_width=True, hide_index=True)
        except: pass
                
        st.write("---")
        st.warning("🔒 **BẢO MẬT CẤP CAO:** Vui lòng nhập Mã PIN Giám Đốc để truy cập vào Hồ sơ nhân sự, Tính lương và Cấu hình chấm công.")
        with st.form("form_mat_khau_giam_doc"):
            pin_input = st.text_input("Mã PIN / Mật khẩu Giám Đốc:", type="password")
            if st.form_submit_button("🔓 Mở Khóa Hệ Thống", type="primary", use_container_width=True):
                if pin_input == MAT_KHAU_GIAM_DOC:
                    st.session_state.dashboard_unlocked = True
                    st.rerun()
                else: st.error("❌ Mã PIN không chính xác!")
                
    else:
        st.header("👥 Quản Lý Nhân Sự & Lương WANCHI")
        if st.button("🔒 Khóa Lại Hệ Thống", key="lock_all"):
            st.session_state.dashboard_unlocked = False
            st.rerun()
            
        tab1, tab3, tab2, tab4 = st.tabs(["📁 Hồ Sơ Nhân Sự", "📱 Chấm Công", "💸 Tính Lương", "⚙ Cấu Hình Chấm Công"])

        # --- TAB 1: HỒ SƠ NHÂN SỰ ---
        with tab1:
            cf = lay_cau_hinh_gio()
            st.subheader("1. Thêm Nhân Viên Mới")
            with st.form("form_them_nv", clear_on_submit=True):
                col_n1, col_n2, col_n3, col_n4 = st.columns([2, 2, 2, 1])
                with col_n1:
                    ten_nv = st.text_input("Tên nhân viên (*)")
                    bo_phan = st.text_input("Bộ phận")
                    ngay_vao = st.date_input("Ngày vào làm", lay_gio_vn().date(), format="DD/MM/YYYY")
                    so_nam = (lay_gio_vn().date() - ngay_vao).days // 365
                    t_nien_fixed = so_nam * cf['tien_tham_nien'] if so_nam > 0 else 0
                    st.info(f"Thâm niên tự động: {so_nam} năm (+{t_nien_fixed:,.0f} đ/ngày)")
                with col_n2:
                    luong_cb = st.number_input("Lương cơ bản (VNĐ/ngày)", min_value=0, value=0, step=10000)
                    luong_nl = st.number_input("Lương năng lực (VNĐ/ngày)", min_value=0, value=0, step=10000)
                    t_com_fixed = st.number_input("Tiền cơm (VNĐ/ngày)", min_value=0, value=0, step=5000)
                with col_n3:
                    phu_cap_khac = st.number_input("Phụ cấp (VNĐ)", min_value=0, value=0, step=10000)
                    st.info("Giá TC được tự động tính khi Lưu.")
                with col_n4:
                    ma_pin_moi = st.text_input("Mã PIN (4 số)", value="0000", max_chars=4)

                if st.form_submit_button("💾 Lưu Hồ Sơ", type="primary") and ten_nv:
                    tc_thuong_calc = (luong_cb + luong_nl + t_nien_fixed) / 9.5 * 1.5
                    tc_cn_calc = (luong_cb + luong_nl + t_nien_fixed) / 9.5 * 2.0
                    try:
                        c.execute("""INSERT INTO public.nhan_vien 
                                     (ten_nv, bo_phan, ngay_vao_lam, luong_cb, luong_nang_luc, tham_nien, tien_com, tc_ngay_thuong_gia, tc_chu_nhat_gia, phu_cap_khac, ma_pin) 
                                     VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""", 
                                  (ten_nv.strip(), bo_phan, ngay_vao.strftime("%Y-%m-%d"), luong_cb, luong_nl, t_nien_fixed, t_com_fixed, tc_thuong_calc, tc_cn_calc, phu_cap_khac, ma_pin_moi))
                        conn.commit(); st.success(f"✅ Đã lưu!"); time.sleep(1); st.rerun()
                    except: st.error("Lỗi: Tên nhân viên này đã tồn tại!")

            st.markdown("---")
            st.subheader("2. Danh Sách Nhân Sự")
            if not df_nv.empty:
                df_nv.insert(0, "Xóa", False)
                edited_nv = st.data_editor(df_nv, hide_index=True, use_container_width=True)
                col_btn_1, col_btn_2 = st.columns(2)
                with col_btn_1:
                    if st.button("🔄 LƯU CẬP NHẬT THÔNG TIN", type="primary", use_container_width=True):
                        try:
                            for index, row in edited_nv.iterrows():
                                if not row['Xóa']:
                                    l_cb = float(row['luong_cb'])
                                    l_nl = float(row['luong_nang_luc'])
                                    
                                    try:
                                        nv_ngay_vao = datetime.strptime(str(row['ngay_vao_lam']), "%Y-%m-%d").date()
                                        so_nam_db = (lay_gio_vn().date() - nv_ngay_vao).days // 365
                                    except:
                                        so_nam_db = 0
                                    t_nien = so_nam_db * cf['tien_tham_nien'] if so_nam_db > 0 else 0
                                    
                                    tc_thuong_calc = (l_cb + l_nl + t_nien) / 9.5 * 1.5
                                    tc_cn_calc = (l_cb + l_nl + t_nien) / 9.5 * 2.0
                                    
                                    c.execute("""UPDATE public.nhan_vien SET ten_nv=%s, bo_phan=%s, ngay_vao_lam=%s, luong_cb=%s, luong_nang_luc=%s, tham_nien=%s, tien_com=%s, tc_ngay_thuong_gia=%s, tc_chu_nhat_gia=%s, phu_cap_khac=%s, ma_pin=%s WHERE id=%s""", 
                                              (str(row['ten_nv']).strip(), str(row['bo_phan']), str(row['ngay_vao_lam']), l_cb, l_nl, t_nien, float(row['tien_com']), tc_thuong_calc, tc_cn_calc, float(row['phu_cap_khac']), str(row['ma_pin']), int(row['id'])))
                            conn.commit(); st.success("✅ Đã cập nhật!"); time.sleep(1); st.rerun()
                        except Exception as e: st.error(f"⚠️ Lỗi: {e}")
                
                with col_btn_2:
                    with st.expander("🚨 Bấm vào đây để Xóa Nhân Sự", expanded=False):
                        st.warning("⚠ Hành động này sẽ xóa vĩnh viễn nhân sự đã chọn. Bạn có chắc chắn muốn xóa?")
                        if st.button("✔️ Xác nhận Xóa", type="primary", use_container_width=True):
                            try:
                                for index, row in edited_nv.iterrows():
                                    if row['Xóa']: 
                                        c.execute("DELETE FROM public.nhan_vien WHERE id=%s", (int(row['id']),))
                                conn.commit(); st.success("✅ Đã xóa thành công."); time.sleep(1); st.rerun()
                            except: pass

        # --- TAB 2: TÍNH LƯƠNG & XUẤT PHIẾU ---
        with tab2:
            if df_nv.empty: st.warning("⚠️ Vui lòng khai báo nhân sự ở Tab 1 trước!")
            else:
                cf = lay_cau_hinh_gio()
                st.subheader("BƯỚC 1: Chọn Nhân Viên & Tự Động Tính Công")
                col_s1, col_s2 = st.columns(2)
                with col_s1:
                    chon_nv_luong = st.selectbox("Chọn nhân viên:", df_nv['ten_nv'].tolist(), key="chon_nv_luong_pdf")
                    nv_data = df_nv[df_nv['ten_nv'] == chon_nv_luong].iloc[0]
                with col_s2:
                    ky_luong_str = st.text_input("Kỳ lương (MM/YYYY)", value=lay_gio_vn().strftime("%m/%Y"))

                c.execute("SELECT ngay, gio_vao, gio_ra, ve_som_co_phep FROM public.cham_cong WHERE ten_nv=%s AND ngay LIKE %s", (chon_nv_luong, f"%/{ky_luong_str}"))
                bang_cong = c.fetchall()

                auto_ngay_cong, auto_tc_thuong, auto_tc_cn, so_lan_tre, so_lan_ve_som, so_lan_xin_phep, so_lan_quen_ra_ca = 0.0, 0.0, 0.0, 0, 0, 0, 0
                for r in bang_cong:
                    ngay_str, g_vao, g_ra, co_phep = r
                    co_phep = bool(co_phep)
                    quen_ra_ca = False
                    
                    if not g_ra: 
                        quen_ra_ca = True
                        so_lan_quen_ra_ca += 1
                        
                    try:
                        d = datetime.strptime(ngay_str, "%d/%m/%Y")
                        is_sunday = (d.weekday() == 6)
                        t_in = datetime.strptime(g_vao, "%H:%M")
                        
                        ot_start = datetime.strptime(cf['gio_ot'], "%H:%M")
                        t_tre_muc = datetime.strptime(cf['gio_tre'], "%H:%M")
                        t_ve_som_muc = datetime.strptime(cf['gio_ve_som'], "%H:%M")
                        
                        if t_in > t_tre_muc:
                            so_lan_tre += 1
                        
                        if quen_ra_ca:
                            pass 
                        else:
                            t_out = datetime.strptime(g_ra, "%H:%M")
                            if t_out < t_ve_som_muc:
                                if co_phep:
                                    so_lan_xin_phep += 1
                                else:
                                    so_lan_ve_som += 1

                            ot_hrs = max(0, (t_out - ot_start).total_seconds() / 3600) if t_out > ot_start else 0
                            
                            if co_phep:
                                std_in = datetime.strptime(cf['gio_vao'], "%H:%M")
                                std_out = datetime.strptime(cf['gio_ra'], "%H:%M")
                                std_hrs = (std_out - std_in).total_seconds() / 3600
                                if std_hrs <= 0: std_hrs = 9.5
                                
                                worked_hrs = max(0, (t_out - t_in).total_seconds() / 3600)
                                reg_hrs = min(worked_hrs, std_hrs)
                                
                                if is_sunday: 
                                    auto_tc_cn += worked_hrs
                                else:
                                    auto_ngay_cong += reg_hrs / std_hrs
                                    auto_tc_thuong += ot_hrs
                            else:
                                if is_sunday: 
                                    auto_tc_cn += 8.0 + ot_hrs
                                else:
                                    auto_ngay_cong += 1.0 
                                    auto_tc_thuong += ot_hrs      
                    except: pass

                st.info(f"📅 Quét được **{len(bang_cong)}** ngày chấm công. Phát hiện **{so_lan_tre}** lần đi trễ, **{so_lan_ve_som}** lần về sớm không phép, **{so_lan_xin_phep}** lần xin phép về sớm, và **{so_lan_quen_ra_ca}** lỗi quên ra ca.")
                
                if so_lan_tre > cf['so_lan_tre_toida']:
                    st.error(f"🚨 CẢNH BÁO ĐỎ: Nhân viên này đã đi trễ {so_lan_tre} lần trong tháng (Vượt mức cho phép {cf['so_lan_tre_toida']} lần)!")
                
                if so_lan_xin_phep > 3:
                    st.error(f"🚨 CẢNH BÁO ĐỎ: Nhân viên này đã XIN PHÉP VỀ SỚM {so_lan_xin_phep} lần trong tháng (Vượt mức cho phép 3 lần)!")

                st.markdown("---")
                def s_int(val): return int(val) if pd.notna(val) else 0
                
                try:
                    ngay_vao_luong = datetime.strptime(str(nv_data['ngay_vao_lam']), "%Y-%m-%d").date()
                    so_nam_luong = (lay_gio_vn().date() - ngay_vao_luong).days // 365
                except:
                    so_nam_luong = 0
                t_nien_auto = so_nam_luong * cf['tien_tham_nien'] if so_nam_luong > 0 else 0

                col_l1, col_l2, col_l3 = st.columns(3)
                with col_l1:
                    l_cb = st.number_input("Lương cơ bản", value=s_int(nv_data.get('luong_cb', 0)), step=10000)
                    l_nl = st.number_input("Lương năng lực", value=s_int(nv_data.get('luong_nang_luc', 0)), step=10000)
                    t_nien = st.number_input("Tiền thâm niên (Tự động)", value=int(t_nien_auto), step=5000)
                    t_com = st.number_input("Tiền cơm", value=s_int(nv_data.get('tien_com', 0)), step=5000)
                    p_cap = st.number_input("Phụ cấp cố định", value=s_int(nv_data.get('phu_cap_khac', 0)), step=10000)

                with col_l2:
                    ngay_cong = st.number_input("Ngày công", min_value=0.0, value=float(round(auto_ngay_cong, 2)), step=0.5)
                    tc_thuong_gio = st.number_input("Giờ TC ngày", min_value=0.0, value=float(round(auto_tc_thuong, 2)), step=0.5)
                    tc_cn_gio = st.number_input("Giờ TC Chủ Nhật", min_value=0.0, value=float(round(auto_tc_cn, 2)), step=0.5)

                with col_l3:
                    thuong_khac = st.number_input("Thưởng thêm (Nhập tay)", min_value=0, value=0, step=100000)
                    thuong_tet = st.checkbox("🎉 Cộng thưởng Tết (Lương CB x 26 ngày)")
                    thuong_sn = st.checkbox(f"🎂 Cộng thưởng sinh nhật (+{cf['tien_thuong_sinh_nhat']:,.0f} đ)")
                    tam_ung = st.number_input("Tiền tạm ứng tự nhập nếu có", value=0, step=50000)
                    
                    tien_thuong_le = 0
                    ghi_chu_txt = []
                    
                    try:
                        if '/' in ky_luong_str:
                            thang_str, nam_str = ky_luong_str.split('/')
                            thang_str = thang_str.zfill(2)
                            for ngay_le in ["01/01", "30/04", "01/05", "02/09", "24/11"]:
                                le_dd, le_mm = ngay_le.split('/')
                                if le_mm == thang_str:
                                    tien_thuong_le += (l_cb + 100000)
                                    ghi_chu_txt.append(f"Lễ {ngay_le} (+100k & LCB)")
                    except: pass
                    
                    tien_thuong_tet = (l_cb * 26) if thuong_tet else 0
                    tien_thuong_sn = cf['tien_thuong_sinh_nhat'] if thuong_sn else 0
                    
                    tien_phu_cap_chuc_vu = 0
                    bo_phan_str = str(nv_data.get('bo_phan', '')).lower()
                    if 'quản lý' in bo_phan_str or 'kỹ thuật trưởng' in bo_phan_str:
                        tien_phu_cap_chuc_vu = 200000
                        ghi_chu_txt.append("Phụ cấp chức vụ (+200k)")
                        
                    if thuong_tet: ghi_chu_txt.append("Thưởng Tết (+26 ngày LCB)")
                    if thuong_sn: ghi_chu_txt.append("Thưởng sinh nhật")
                    
                    thuong = thuong_khac + tien_thuong_le + tien_thuong_tet + tien_thuong_sn + tien_phu_cap_chuc_vu
                    
                    if so_lan_tre > 0: ghi_chu_txt.append(f"Đi trễ {so_lan_tre} lần")
                    if so_lan_ve_som > 0: ghi_chu_txt.append(f"Về sớm {so_lan_ve_som} lần")
                    if so_lan_xin_phep > 0: ghi_chu_txt.append(f"Xin phép về sớm {so_lan_xin_phep} lần")
                    if so_lan_quen_ra_ca > 0: ghi_chu_txt.append(f"Lỗi quên ra ca: {so_lan_quen_ra_ca} lần")
                    ghi_chu = st.text_area("Ghi chú", value=", ".join(ghi_chu_txt) + "." if ghi_chu_txt else "")

                tien_cb, tien_nl, tien_tn, tien_com_th = l_cb * ngay_cong, l_nl * ngay_cong, t_nien * ngay_cong, t_com * ngay_cong
                tien_tc_t = float(nv_data.get('tc_ngay_thuong_gia', 0)) * tc_thuong_gio
                tien_tc_c = float(nv_data.get('tc_chu_nhat_gia', 0)) * tc_cn_gio
                gross = tien_cb + tien_nl + tien_tn + tien_com_th + tien_tc_t + tien_tc_c + p_cap + thuong
                thuc_lanh = gross - tam_ung

                st.markdown(f"### 💰 THỰC LÃNH: **{thuc_lanh:,.0f} VNĐ**")
                
                # --- CHỌN ĐỊNH DẠNG XUẤT ---
                st.markdown("**📁 Tùy chọn xuất Phiếu Lương:**")
                loai_xuat_pl = st.radio(
                    "Lựa chọn định dạng xuất:", 
                    ["Chỉ xuất file PDF", "Chỉ xuất file Ảnh (PNG)", "Xuất cả PDF và Ảnh"], 
                    horizontal=True, 
                    key="radio_xuat_pl",
                    index=1 
                )
                
                st.markdown("---")
                col_btn_pdf1, col_btn_pdf2, col_btn_pdf3 = st.columns([1, 1, 1])
                
                with col_btn_pdf1:
                    if st.button("💾 TẠO FILE PHIẾU LƯƠNG", type="primary", use_container_width=True):
                        data_dict = {
                            'bo_phan': nv_data.get('bo_phan', ''), 'l_cb': l_cb, 'l_nl': l_nl, 't_nien': t_nien, 't_com': t_com,
                            'ngay_cong': ngay_cong, 'tc_thuong_gia': float(nv_data.get('tc_ngay_thuong_gia', 0)), 'tc_thuong_gio': tc_thuong_gio,
                            'tien_tc_t': tien_tc_t, 'tc_cn_gia': float(nv_data.get('tc_chu_nhat_gia', 0)), 'tc_cn_gio': tc_cn_gio,
                            'tien_tc_c': tien_tc_c, 'p_cap': p_cap, 'thuong': thuong, 'gross': gross, 'tam_ung': tam_ung, 'thuc_lanh': thuc_lanh, 'ghi_chu': ghi_chu
                        }
                        
                        st.session_state['pdf_luong'] = generate_payslip_pdf(chon_nv_luong, ky_luong_str, data_dict)
                        st.session_state['pdf_luong_name'] = f"Phieu_Luong_{chon_nv_luong.replace(' ', '_')}.pdf"
                        
                        img_luong = convert_pdf_to_png(st.session_state['pdf_luong'])
                        if img_luong:
                            st.session_state['img_luong'] = img_luong
                            
                        st.success("✅ Đã tạo Phiếu Lương thành công! Vui lòng tải file bên cạnh.")
                
                if 'pdf_luong' in st.session_state:
                    if "PDF" in loai_xuat_pl or "Cả" in loai_xuat_pl:
                        with col_btn_pdf2:
                            st.download_button("🖨️ TẢI PHIẾU LƯƠNG (PDF)", data=st.session_state['pdf_luong'], file_name=st.session_state['pdf_luong_name'], mime="application/pdf", type="primary", use_container_width=True)
                    
                    if ("Ảnh" in loai_xuat_pl or "Cả" in loai_xuat_pl) and st.session_state.get('img_luong'):
                        with col_btn_pdf3:
                            img_name_luong = st.session_state['pdf_luong_name'].replace('.pdf', '.png')
                            st.download_button("🖼️ TẢI PHIẾU LƯƠNG (ẢNH)", data=st.session_state['img_luong'], file_name=img_name_luong, mime="image/png", type="primary", use_container_width=True)

        # --- TAB 3: CHẤM CÔNG ---
        with tab3:
            st.markdown(f"### 📍 Điểm danh ngày: **{hom_nay}**")

            with st.expander("🔑 QUẢN LÝ MÃ CHẤM CÔNG (Dành cho Quản lý)", expanded=True):
                if ma_ca:
                    try:
                        tg_tao_dt = datetime.fromisoformat(thoi_gian_tao).replace(tzinfo=VN_TZ) if thoi_gian_tao.endswith('Z') or '+' not in thoi_gian_tao else datetime.fromisoformat(thoi_gian_tao)
                        if tg_tao_dt.tzinfo is None:
                            tg_tao_dt = tg_tao_dt.replace(tzinfo=VN_TZ)
                        tg_het_han = tg_tao_dt + timedelta(hours=13)
                        
                        st.write(f"Mã hiện tại: **{ma_ca}** (Tạo lúc: {tg_tao_dt.strftime('%H:%M %d/%m')})")
                        if lay_gio_vn() > tg_het_han: 
                            st.error("⚠️ Mã này đã hết hạn 13h! Vui lòng tạo mã mới.")
                        else: 
                            st.success(f"Mã còn hiệu lực đến: {tg_het_han.strftime('%H:%M %d/%m')}")
                    except Exception as e:
                        st.error("Lỗi đọc dữ liệu thời gian, vui lòng tạo mã mới.")
                
                if st.button("🔄 TẠO MÃ CA MỚI (Hiệu lực 13h)", type="primary"):
                    moi_ma = str(random.randint(1000, 9999))
                    bay_gio = lay_gio_vn().isoformat()
                    c.execute("INSERT INTO public.cau_hinh (ten_cau_hinh, gia_tri) VALUES ('MA_CA_HIEN_TAI', %s) ON CONFLICT (ten_cau_hinh) DO UPDATE SET gia_tri = EXCLUDED.gia_tri", (moi_ma,))
                    c.execute("INSERT INTO public.cau_hinh (ten_cau_hinh, gia_tri) VALUES ('THOI_GIAN_TAO_MA', %s) ON CONFLICT (ten_cau_hinh) DO UPDATE SET gia_tri = EXCLUDED.gia_tri", (bay_gio,))
                    conn.commit()
                    st.rerun()

            with st.expander("🛠️ CÔNG CỤ SỬA GIỜ CHẤM CÔNG (Giám Đốc)", expanded=True):
                ngay_sua = st.date_input("Chọn ngày cần sửa:", lay_gio_vn().date(), format="DD/MM/YYYY")
                ngay_sua_str = ngay_sua.strftime("%d/%m/%Y")
                
                c.execute("SELECT ten_nv, gio_vao, gio_ra, ve_som_co_phep FROM public.cham_cong WHERE ngay=%s ORDER BY gio_vao DESC", (ngay_sua_str,))
                du_lieu_cu = c.fetchall()
                
                if du_lieu_cu:
                    st.info("👉 Chỉnh sửa trực tiếp Giờ Vào, Giờ Ra (HH:MM) hoặc tick chọn Có phép ngay trên bảng, sau đó bấm Lưu.")
                    df_sua = pd.DataFrame(du_lieu_cu, columns=['ten_nv', 'gio_vao', 'gio_ra', 've_som_co_phep'])
                    df_sua['ve_som_co_phep'] = df_sua['ve_som_co_phep'].apply(lambda x: bool(x) if pd.notna(x) else False)
                    
                    edited_df = st.data_editor(
                        df_sua,
                        column_config={
                            "ten_nv": st.column_config.TextColumn("Nhân Viên", disabled=True),
                            "gio_vao": st.column_config.TextColumn("Giờ Vào (HH:MM)"),
                            "gio_ra": st.column_config.TextColumn("Giờ Ra (HH:MM)"),
                            "ve_som_co_phep": st.column_config.CheckboxColumn("☑️ Xin phép về sớm")
                        },
                        hide_index=True,
                        use_container_width=True,
                        key="editor_sua_cong"
                    )
                    
                    if st.button("💾 LƯU THAY ĐỔI VÀO HỆ THỐNG", type="primary", use_container_width=True):
                        try:
                            for index, row in edited_df.iterrows():
                                gv = str(row['gio_vao']) if pd.notna(row['gio_vao']) and str(row['gio_vao']).strip() != "" else None
                                gr = str(row['gio_ra']) if pd.notna(row['gio_ra']) and str(row['gio_ra']).strip() != "" else None
                                cp = bool(row['ve_som_co_phep'])
                                
                                c.execute("UPDATE public.cham_cong SET gio_vao=%s, gio_ra=%s, ve_som_co_phep=%s WHERE ten_nv=%s AND ngay=%s", 
                                          (gv, gr, cp, str(row['ten_nv']), ngay_sua_str))
                            conn.commit()
                            st.success(f"✅ Đã lưu toàn bộ thay đổi cho ngày {ngay_sua_str}!")
                            time.sleep(1)
                            st.rerun()
                        except Exception as e:
                            st.error(f"Lỗi khi lưu: {e}")
                else:
                    st.warning(f"⚠ Chưa có dữ liệu chấm công nào trong ngày {ngay_sua_str}.")
                    
                st.markdown("---")
                st.markdown("**➕ Bổ sung dữ liệu chấm công (Tạo mới)**")
                nv_bs = st.selectbox("Chọn nhân viên để bổ sung công:", ["-- Chọn --"] + df_nv['ten_nv'].tolist(), key="nv_bs_cc")
                if nv_bs != "-- Chọn --":
                    if st.button(f"➕ Thêm {nv_bs} vào ngày {ngay_sua_str}"):
                        c.execute("INSERT INTO public.cham_cong (ten_nv, ngay, gio_vao) VALUES (%s, %s, %s)", (nv_bs, ngay_sua_str, "07:30"))
                        conn.commit()
                        st.rerun()

            st.markdown("---")
            try:
                df_cc = pd.read_sql(f"SELECT ten_nv, gio_vao, gio_ra, ve_som_co_phep FROM public.cham_cong WHERE ngay='{hom_nay}' ORDER BY gio_vao DESC", conn)
                if not df_cc.empty:
                    df_cc['ve_som_co_phep'] = df_cc['ve_som_co_phep'].apply(lambda x: 'Có' if x else '')
                    df_cc.columns = ["Tên Nhân Viên", "Giờ Vào", "Giờ Ra", "Xin Phép Về Sớm"]
                    st.dataframe(df_cc, use_container_width=True, hide_index=True)
            except: pass

        # --- TAB 4: CẤU HÌNH CHẤM CÔNG ---
        with tab4:
            st.subheader("⚙ Cài Đặt Quy Tắc Chấm Công, Phạt Đi Trễ & Về Sớm")
            st.info("💡 Hệ thống hiện chỉ đếm số lần đi trễ/về sớm và hiển thị cảnh báo đỏ nếu vượt mức cho phép, không tự động cấn trừ tiền.")
            cf = lay_cau_hinh_gio()
            
            with st.form("form_cau_hinh_cc"):
                c1, c2 = st.columns(2)
                with c1:
                    st.markdown("**1. Thời gian làm việc**")
                    gio_vao_moi = st.time_input("Giờ bắt đầu làm việc (Ghi chú)", datetime.strptime(cf['gio_vao'], "%H:%M").time())
                    gio_ra_moi = st.time_input("Giờ kết thúc ca làm (Mặc định nếu quên quẹt thẻ)", datetime.strptime(cf['gio_ra'], "%H:%M").time())
                    gio_ot_moi = st.time_input("Thời điểm bắt đầu tính Tăng Ca (OT)", datetime.strptime(cf['gio_ot'], "%H:%M").time())
                    
                    st.markdown("**3. Cách tính tăng ca & Quên quẹt thẻ (Tự động)**")
                    st.info("- Ngày thường = (CB + Năng lực + Thâm niên) / 9.5 * 150%\n- Chủ nhật = (CB + Năng lực + Thâm niên) / 9.5 * 200%\n- Quên ra ca: Không tính ngày công, không tính tăng ca, tự động ghi nhận 1 lỗi quên ra ca.\n*(Hệ thống sẽ tự động tính và lưu vào Hồ sơ nhân sự)*")
                    
                    st.markdown("**5. Cách tính thưởng Lễ, Tết, Mừng sinh nhật & Phụ cấp chức vụ**")
                    st.info("- **Lễ 1/1, 30/4, 1/5, 2/9, 24/11**: Lương CB + 100.000đ.\n- **Thưởng Tết**: Lương CB x 26 ngày.\n- **Mừng sinh nhật**: 300.000đ.\n- **Quản lý / Kỹ thuật trưởng**: Tự động cộng thêm 200.000đ/tháng (Có thể chỉnh sửa số tiền này lúc tính lương).\n*(Hệ thống tự động cộng thưởng Lễ khi chọn đúng tháng. Thưởng Tết và Mừng sinh nhật có nút tích chọn ở phần Tính lương)*")
                with c2:
                    st.markdown("**2. Quy tắc Đi trễ & Về sớm**")
                    gio_tre_moi = st.time_input("Sau giờ này tính là đi trễ", datetime.strptime(cf['gio_tre'], "%H:%M").time())
                    tre_toida_moi = st.number_input("Số lần đi trễ tối đa (Trước khi báo đỏ)", value=cf['so_lan_tre_toida'], step=1)
                    gio_ve_som_moi = st.time_input("Quẹt thẻ ra trước giờ này tính là về sớm", datetime.strptime(cf['gio_ve_som'], "%H:%M").time())
                    
                    st.markdown("**4. Cách tính thâm niên**")
                    tien_tham_nien_moi = st.number_input("Số tiền cộng thêm cho 1 năm làm việc (VNĐ/ngày)", value=int(cf['tien_tham_nien']), step=5000)
                    
                    st.markdown("**6. Thưởng Sinh Nhật**")
                    tien_thuong_sn_moi = st.number_input("Tiền thưởng sinh nhật (VNĐ)", value=int(cf['tien_thuong_sinh_nhat']), step=50000)
                
                if st.form_submit_button("💾 LƯU CẤU HÌNH", type="primary", use_container_width=True):
                    queries = [
                        ("GIO_VAO_CA", gio_vao_moi.strftime("%H:%M")),
                        ("GIO_TAN_CA", gio_ra_moi.strftime("%H:%M")),
                        ("GIO_BAT_DAU_OT", gio_ot_moi.strftime("%H:%M")),
                        ("GIO_TINH_TRE", gio_tre_moi.strftime("%H:%M")),
                        ("GIO_VE_SOM", gio_ve_som_moi.strftime("%H:%M")),
                        ("SO_LAN_TRE_TOI_DA", str(tre_toida_moi)),
                        ("TIEN_THAM_NIEN_MOI_NAM", str(tien_tham_nien_moi)),
                        ("THUONG_SINH_NHAT", str(tien_thuong_sn_moi))
                    ]
                    for key, val in queries:
                        c.execute("INSERT INTO public.cau_hinh (ten_cau_hinh, gia_tri) VALUES (%s, %s) ON CONFLICT (ten_cau_hinh) DO UPDATE SET gia_tri = EXCLUDED.gia_tri", (key, val))
                    conn.commit()
                    st.success("✅ Đã lưu cấu hình chấm công mới thành công!")
                    time.sleep(1)
                    st.rerun()
