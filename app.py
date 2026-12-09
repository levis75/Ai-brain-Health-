import streamlit as st
from groq import Groq
import pandas as pd
from PIL import Image
import io, base64, json, psycopg2, hashlib, os, re, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo

COUNTRY_TZ = {
    "🇰🇪 Kenya (MoH / SHA / KMHFL)": "Africa/Nairobi",
    "🇺🇬 Uganda (MoH Uganda)": "Africa/Kampala",
    "🇹🇿 Tanzania (Wizara ya Afya)": "Africa/Dar_es_Salaam",
    "🇳🇬 Nigeria (FMoH)": "Africa/Lagos",
    "🇿🇦 South Africa (NDoH)": "Africa/Johannesburg",
    "🇬🇧 UK (NHS)": "Europe/London",
    "🇺🇸 USA (CDC / Clinical)": "America/New_York",
    "🇮🇳 India (MoHFW)": "Asia/Kolkata",
    "🇨🇳 China (NHC)": "Asia/Shanghai",
    "🇨🇦 Canada (Health Canada)": "America/Toronto"
}

def local_now():
    tz_name = st.session_state.get("active_tz", "Africa/Nairobi")
    return datetime.now(ZoneInfo(tz_name))
    

st.set_page_config(page_title="AI Brain Health — Private Hospital & Clinical System", page_icon="🏥", layout="wide")

st.markdown("""
<style>
[data-testid="stAppViewContainer"], .stApp {
    background: radial-gradient(circle at top right, #064E3B 0%, #0F172A 45%, #050811 100%) !important;
}
[data-testid="stHeader"] { background: rgba(0,0,0,0) !important; }
[data-testid="stMainBlockContainer"] {
    background: rgba(15, 23, 42, 0.92);
    border-radius: 20px;
    padding: 1.8rem;
    margin-top: 1rem;
    border: 1px solid rgba(52, 211, 153, 0.55);
}
h1, h2, h3, label, p, li, td, th { color: #F8FAFC !important; }
h1, h2 {
    background: linear-gradient(90deg, #34D399, #38BDF8, #FBBF24);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    font-weight: 800 !important;
}
[data-testid="stAlert"] p, [data-testid="stAlert"] span, [data-testid="stAlert"] div { color: #0F172A !important; font-weight: 600 !important; }
input, textarea, select { background-color: #FFFFFF !important; color: #000000 !important; -webkit-text-fill-color: #000000 !important; font-weight: 600 !important; }
div.stButton > button {
    background: linear-gradient(135deg, #059669 0%, #0284C7 50%, #0D9488 100%);
    color: #FFFFFF !important;
    border: 1px solid rgba(255, 255, 255, 0.35);
    border-radius: 14px;
    font-weight: 700;
}
div.stLinkButton > a {
    background: linear-gradient(135deg, #0284C7, #059669) !important;
    color: #FFFFFF !important;
    border-radius: 12px !important;
    font-weight: 700 !important;
}
.alert-urgent {
    background: rgba(153, 27, 27, 0.95);
    border: 2px solid #F87171;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 14px;
}
.alert-normal {
    background: rgba(6, 78, 59, 0.95);
    border: 1px solid #34D399;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 14px;
}
.safety-banner {
    background: rgba(30, 41, 59, 0.98);
    border: 1px solid #FBBF24;
    border-left: 6px solid #FBBF24;
    padding: 12px 16px;
    border-radius: 10px;
    font-size: 14px;
    margin-bottom: 14px;
}
</style>
""", unsafe_allow_html=True)

client = Groq(api_key=st.secrets["GROQ_API_KEY"])

def process_img(uploaded_file, size=(512, 512)):
    if uploaded_file is None:
        return ""
    uploaded_file.seek(0)
    img = Image.open(uploaded_file).convert("RGB")
    img.thumbnail(size)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=70)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def hash_val(val):
    return hashlib.sha256(val.strip().encode("utf-8")).hexdigest()

def get_db():
    return psycopg2.connect(st.secrets["DATABASE_URL"])

def init_db():
    conn = get_db()
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS hospitals (hospital_code TEXT PRIMARY KEY, hospital_name TEXT, owner_name TEXT, owner_login_id TEXT, secret_key_hash TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS staff_v2 (login_id TEXT PRIMARY KEY, full_name TEXT, hospital_code TEXT, facility_name TEXT, role_title TEXT, password_hash TEXT, pin_hash TEXT, avatar_b64 TEXT, is_owner INTEGER DEFAULT 0, is_active INTEGER DEFAULT 1)")
    c.execute("CREATE TABLE IF NOT EXISTS patient_visits (id SERIAL PRIMARY KEY, facility_id TEXT, visit_date TEXT, patient_op_no TEXT, patient_name TEXT, age_sex TEXT, location_type TEXT, symptoms_reported TEXT, urgency_level TEXT, ai_triage_summary TEXT, visual_findings TEXT, doctor_final_decision TEXT, prescription_notes TEXT, status TEXT, total_bill DOUBLE PRECISION DEFAULT 0, amount_paid DOUBLE PRECISION DEFAULT 0, balance_due DOUBLE PRECISION DEFAULT 0, payment_method TEXT DEFAULT 'Cash', ward_status TEXT DEFAULT 'Outpatient (Alitibiwa na Kuondoka)')")
    c.execute("CREATE TABLE IF NOT EXISTS visitors_log (id SERIAL PRIMARY KEY, facility_id TEXT, visit_date TEXT, time_in TEXT, time_out TEXT, visitor_name TEXT, id_or_phone TEXT, purpose TEXT, person_visited TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS pharmacy_stock (id SERIAL PRIMARY KEY, facility_id TEXT, entry_date TEXT, entry_time TEXT, drug_name TEXT, action_type TEXT, qty_changed INTEGER, notes TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS hospital_master_archive (id SERIAL PRIMARY KEY, facility_id TEXT, facility_name TEXT, rec_date TEXT, rec_time TEXT, category TEXT, subject_name TEXT, details TEXT, amount_or_qty TEXT, recorded_by TEXT)")
    conn.commit()
    conn.close()
def register_hospital_owner(h_code, h_name, owner_name, lid, pw, pin, secret_key, av):
    conn = get_db()
    c = conn.cursor()
    hc = h_code.upper().strip()
    try:
        c.execute("INSERT INTO hospitals VALUES (%s, %s, %s, %s, %s)", (hc, h_name.strip(), owner_name.strip(), lid.lower().strip(), hash_val(secret_key)))
        c.execute("INSERT INTO staff_v2 VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1, 1)", (lid.lower().strip(), owner_name.strip(), hc, h_name.strip(), "Hospital Owner / Medical Director", hash_val(pw), hash_val(pin), av))
        conn.commit()
        conn.close()
        return True, "Hospitali imesajiliwa na kufungwa kwa siri ya mmiliki!"
    except psycopg2.IntegrityError:
        conn.rollback()
        conn.close()
        return False, "Namba ya Hospitali au Email/Simu tayari imesajiliwa."

def register_authorized_staff(h_code, secret_key, fname, role, lid, pw, pin, av):
    conn = get_db()
    c = conn.cursor()
    hc = h_code.upper().strip()
    c.execute("SELECT hospital_name FROM hospitals WHERE hospital_code=%s AND secret_key_hash=%s", (hc, hash_val(secret_key)))
    hosp = c.fetchone()
    if not hosp:
        conn.close()
        return False, "Namba ya Hospitali au Neno la Siri la Mmiliki si sahihi. Ruhusa imekataliwa!"
    try:
        c.execute("INSERT INTO staff_v2 VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 0, 1)", (lid.lower().strip(), fname.strip(), hc, hosp[0], role.strip(), hash_val(pw), hash_val(pin), av))
        conn.commit()
        conn.close()
        return True, f"Umeunganishwa na {hosp[0]}!"
    except psycopg2.IntegrityError:
        conn.rollback()
        conn.close()
        return False, "Email au Namba ya Simu tayari imesajiliwa."

def login_staff(lid, h_code, pw):
    conn = get_db()
    c = conn.cursor()
    hc = h_code.upper().strip()
    c.execute("SELECT s.full_name, h.hospital_name, s.role_title, s.avatar_b64, s.is_owner, s.is_active, s.hospital_code FROM staff_v2 s JOIN hospitals h ON s.hospital_code = h.hospital_code WHERE s.login_id=%s AND s.hospital_code=%s AND s.password_hash=%s", (lid.lower().strip(), hc, hash_val(pw)))
    row = c.fetchone()
    conn.close()
    return row

def reset_staff_pw(lid, h_code, pin, new_pw):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT login_id FROM staff_v2 WHERE login_id=%s AND hospital_code=%s AND pin_hash=%s", (lid.lower().strip(), h_code.upper().strip(), hash_val(pin)))
    if c.fetchone():
        c.execute("UPDATE staff_v2 SET password_hash=%s WHERE login_id=%s", (hash_val(new_pw), lid.lower().strip()))
        conn.commit()
        conn.close()
        return True
    conn.close()
    return False

def update_hospital_security(hc, new_hname, new_secret):
    conn = get_db()
    c = conn.cursor()
    if new_hname.strip():
        c.execute("UPDATE hospitals SET hospital_name=%s WHERE hospital_code=%s", (new_hname.strip(), hc))
        c.execute("UPDATE staff_v2 SET facility_name=%s WHERE hospital_code=%s", (new_hname.strip(), hc))
    if new_secret.strip():
        c.execute("UPDATE hospitals SET secret_key_hash=%s WHERE hospital_code=%s", (hash_val(new_secret), hc))
    conn.commit()
    conn.close()

def get_hospital_staff_list(hc):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT login_id, full_name, role_title, is_owner, is_active FROM staff_v2 WHERE hospital_code=%s", (hc,))
    rows = c.fetchall()
    conn.close()
    return rows

def toggle_staff_access(target_lid, hc, active_flag):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE staff_v2 SET is_active=%s WHERE login_id=%s AND hospital_code=%s AND is_owner=0", (active_flag, target_lid, hc))
    conn.commit()
    conn.close()

def create_patient_visit(fid, op_no, pname, agesex, loc, symp, urg, ai_sum, vis_find):
    conn = get_db()
    c = conn.cursor()
    vdate = datetime.now().strftime("%Y-%m-%d %H:%M")
    c.execute("INSERT INTO patient_visits (facility_id, visit_date, patient_op_no, patient_name, age_sex, location_type, symptoms_reported, urgency_level, ai_triage_summary, visual_findings, doctor_final_decision, prescription_notes, status, total_bill, amount_paid, balance_due, payment_method, ward_status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, 0, 0, 'Pending', 'Waiting')", (fid, vdate, op_no, pname, agesex, loc, symp, urg, ai_sum, vis_find, "Pending Doctor Review", "", "Waiting for Doctor"))
    conn.commit()
    conn.close()

def get_all_visits(fid):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, visit_date, patient_op_no, patient_name, age_sex, location_type, symptoms_reported, urgency_level, ai_triage_summary, visual_findings, doctor_final_decision, prescription_notes, status, total_bill, amount_paid, balance_due, payment_method, ward_status FROM patient_visits WHERE facility_id=%s ORDER BY id ASC", (fid,))
    rows = c.fetchall()
    conn.close()
    return rows

def complete_doctor_signoff(visit_id, fid, final_dec, rx_notes, t_bill, a_paid, p_method, w_stat):
    bal = max(0.0, float(t_bill) - float(a_paid))
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE patient_visits SET doctor_final_decision=%s, prescription_notes=%s, status='Completed & Signed Off', total_bill=%s, amount_paid=%s, balance_due=%s, payment_method=%s, ward_status=%s WHERE id=%s AND facility_id=%s", (final_dec, rx_notes, float(t_bill), float(a_paid), bal, p_method, w_stat, visit_id, fid))
    conn.commit()
    conn.close()

def settle_patient_debt(visit_id, fid, extra_paid):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT total_bill, amount_paid FROM patient_visits WHERE id=%s AND facility_id=%s", (visit_id, fid))
    row = c.fetchone()
    if row:
        new_paid = float(row[1]) + float(extra_paid)
        new_bal = max(0.0, float(row[0]) - new_paid)
        c.execute("UPDATE patient_visits SET amount_paid=%s, balance_due=%s WHERE id=%s AND facility_id=%s", (new_paid, new_bal, visit_id, fid))
        conn.commit()
    conn.close()

def add_visitor_log(fid, v_name, v_id_phone, purpose, host_dept):
    conn = get_db()
    c = conn.cursor()
    now_dt = datetime.now()
    c.execute("INSERT INTO visitors_log (facility_id, visit_date, time_in, time_out, visitor_name, id_or_phone, purpose, person_visited) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", (fid, now_dt.strftime("%Y-%m-%d"), now_dt.strftime("%H:%M:%S"), "Ndani ya Kituo", v_name.strip(), v_id_phone.strip(), purpose.strip(), host_dept.strip()))
    conn.commit()
    conn.close()

def signout_visitor(vid, fid):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE visitors_log SET time_out=%s WHERE id=%s AND facility_id=%s", (datetime.now().strftime("%H:%M:%S"), vid, fid))
    conn.commit()
    conn.close()

def get_visitors(fid):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, visit_date, time_in, time_out, visitor_name, id_or_phone, purpose, person_visited FROM visitors_log WHERE facility_id=%s ORDER BY id ASC", (fid,))
    rows = c.fetchall()
    conn.close()
    return rows

def log_drug_stock(fid, drug_name, action_type, qty, supplier_or_notes):
    conn = get_db()
    c = conn.cursor()
    now_dt = datetime.now()
    signed_qty = int(qty) if action_type == "Imepokelewa (Stock In)" else -int(qty)
    c.execute("INSERT INTO pharmacy_stock (facility_id, entry_date, entry_time, drug_name, action_type, qty_changed, notes) VALUES (%s, %s, %s, %s, %s, %s, %s)", (fid, now_dt.strftime("%Y-%m-%d"), now_dt.strftime("%H:%M:%S"), drug_name.strip(), action_type, signed_qty, supplier_or_notes.strip()))
    conn.commit()
    conn.close()

def get_drug_stock(fid):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, entry_date, entry_time, drug_name, action_type, qty_changed, notes FROM pharmacy_stock WHERE facility_id=%s ORDER BY id ASC", (fid,))
    rows = c.fetchall()
    conn.close()
    return rows

def add_master_record(fid, facility, category, subject_name, details, amount_or_qty, recorded_by):
    conn = get_db()
    c = conn.cursor()
    now_dt = datetime.now()
    c.execute("INSERT INTO hospital_master_archive (facility_id, facility_name, rec_date, rec_time, category, subject_name, details, amount_or_qty, recorded_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", (fid, facility, now_dt.strftime("%Y-%m-%d"), now_dt.strftime("%H:%M:%S"), category.strip(), subject_name.strip(), details.strip(), str(amount_or_qty).strip(), recorded_by))
    conn.commit()
    conn.close()

def get_master_records(fid):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT id, facility_name, rec_date, rec_time, category, subject_name, details, amount_or_qty, recorded_by FROM hospital_master_archive WHERE facility_id=%s ORDER BY id ASC", (fid,))
    rows = c.fetchall()
    conn.close()
    return rows
init_db()
if "health_logged_in" not in st.session_state:
    st.session_state.health_logged_in = False

if not st.session_state.health_logged_in:
    st.title("🏥 AI Brain Health — Private Hospital & Clinical System")
    st.caption("Mfumo Uliofungwa kwa Siri ya Mmiliki wa Hospitali • Kanzidata ya Kudumu (Cloud Persistent)")
    t_in, t_own, t_stf, t_fp = st.tabs(["🔑 Ingia (Hospital Login)", "🏛️ Sajili Hospitali Mpya (Owner Only)", "🩺 Sajili Mhudumu (Kwa Siri ya Mmiliki)", "🔄 Forgot Password"])

    with t_in:
        l_hc = st.text_input("🏛️ Namba ya Hospitali (Hospital Code):", key="hl_hc")
        l_id = st.text_input("📧 Email au Namba ya Simu:", key="hl_id")
        l_pw = st.text_input("🔒 Password:", type="password", key="hl_pw")
        if st.button("🚀 Ingia Kwenye Mfumo wa Hospitali", use_container_width=True):
            u = login_staff(l_id, l_hc, l_pw)
            if u:
                if u[5] == 0:
                    st.error("🚫 Akaunti yako imefungiwa na Mmiliki wa Hospitali.")
                else:
                    st.session_state.health_logged_in = True
                    st.session_state.h_user_email = l_id.lower().strip()
                    st.session_state.h_full_name = u[0]
                    st.session_state.h_facility = u[1]
                    st.session_state.h_role = u[2]
                    st.session_state.h_avatar = u[3]
                    st.session_state.h_is_owner = (u[4] == 1)
                    st.session_state.h_login_id = u[6]
                    st.rerun()
            else:
                st.error("❌ Hospital Code, Email/Simu, au Password si sahihi.")

    with t_own:
        st.warning("🛡️ Sehemu hii ni ya Mmiliki / Mkurugenzi wa Hospitali pekee.")
        o_hname = st.text_input("🏥 Andika Jina Rasmi la Hospitali:")
        o_hcode = st.text_input("🆔 Tengeneza Namba ya Hospitali (Hospital Code):")
        o_secret = st.text_input("🔐 Tengeneza Neno la Siri la Mmiliki (Hospital Secret Key):", type="password")
        o_name = st.text_input("👤 Jina Kamili la Mmiliki wa Hospitali:")
        o_id = st.text_input("📧 Email au Simu ya Mmiliki:")
        o_pw = st.text_input("🔒 Password ya Kuingia:", type="password")
        o_pin = st.text_input("🛡️ Recovery PIN (4-6 digits):", max_chars=6, key="o_pin")
        o_av = st.file_uploader("📸 Optional: Nembo ya Hospitali / Picha:", type=["jpg", "jpeg", "png", "webp"], key="o_av")
        if st.button("✅ Sajili Hospitali & Funga Mfumo kwa Siri Yako", use_container_width=True):
            if o_hname and o_hcode and len(o_secret) >= 4 and o_name and o_id and len(o_pw) >= 4 and len(o_pin) >= 4:
                ok, msg = register_hospital_owner(o_hcode, o_hname, o_name, o_id, o_pw, o_pin, o_secret, process_img(o_av, (220, 220)))
                if ok:
                    st.success(f"🎉 {msg}")
                else:
                    st.error(f"⚠️ {msg}")
            else:
                st.warning("⚠️ Jaza sehemu zote muhimu.")

    with t_stf:
        st.info("🔒 Lazima uwe na Namba ya Hospitali na Neno la Siri ulilopewa na Mmiliki wa Hospitali.")
        s_hc = st.text_input("🏛️ Namba ya Hospitali (Hospital Code):")
        s_sec = st.text_input("🔐 Neno la Siri la Mmiliki (Hospital Secret Key):", type="password")
        s_nm = st.text_input("👨‍⚕️ Jina Kamili la Mhudumu:")
        s_rl = st.selectbox("🩺 Wadhifa:", ["Doctor / Medical Officer", "Clinical Officer", "Nurse / Triage Officer", "Pharmacist / Lab Technologist", "Reception / Records Officer", "Community Health Promoter (CHP)"])
        s_id = st.text_input("📧 Email au Simu Yako:")
        s_pw = st.text_input("🔒 Weka Password Yako:", type="password")
        s_pn = st.text_input("🛡️ Recovery PIN (4-6 digits):", max_chars=6, key="s_pn")
        s_av = st.file_uploader("📸 Optional: Picha Yako:", type=["jpg", "jpeg", "png", "webp"], key="s_av")
        if st.button("✅ Jiunge na Hospitali", use_container_width=True):
            if s_hc and s_sec and s_nm and s_id and len(s_pw) >= 4 and len(s_pn) >= 4:
                ok, msg = register_authorized_staff(s_hc, s_sec, s_nm, s_rl, s_id, s_pw, s_pn, process_img(s_av, (220, 220)))
                if ok:
                    st.success(f"🎉 {msg}")
                else:
                    st.error(f"🚫 {msg}")
            else:
                st.warning("⚠️ Jaza sehemu zote muhimu.")

    with t_fp:
        f_hc = st.text_input("🏛️ Hospital Code:", key="hf_hc")
        f_id = st.text_input("📧 Email au Simu:", key="hf_id")
        f_pn = st.text_input("🛡️ Recovery PIN:", type="password", key="hf_pn")
        f_np = st.text_input("🔑 Password Mpya:", type="password", key="hf_np")
        if st.button("🔄 Badilisha Password", use_container_width=True):
            if f_hc and f_id and f_pn and len(f_np) >= 4 and reset_staff_pw(f_id, f_hc, f_pn, f_np):
                st.success("✅ Password imebadilishwa!")
            else:
                st.error("❌ Taarifa si sahihi.")
    st.stop()

top1, top2, top3 = st.columns([1, 4, 1])
with top1:
    if st.session_state.get("h_avatar"):
        st.image(base64.b64decode(st.session_state.h_avatar), width=80)
    else:
        st.markdown("### 🏥")
with top2:
    st.markdown(f"""
    <div class="alert-normal">
        <h3 style="margin:0;">🏥 {st.session_state.h_facility} <span style="font-size:13px;">(Code: {st.session_state.h_login_id})</span></h3>
        <p style="margin:4px 0 0 0;">👨‍⚕️ <b>{st.session_state.h_full_name}</b> • 🩺 {st.session_state.h_role} • 🛡️ Cloud Persistent Hospital EMR</p>
    </div>
    """, unsafe_allow_html=True)
with top3:
    if st.button("🚪 Logout", use_container_width=True):
        st.session_state.health_logged_in = False
        st.rerun()

st.markdown("""
<div class="safety-banner">
    ⚠️ <b>TAHADHARI YA USALAMA WA KITABIBU (CLINICAL SAFETY NOTICE):</b> Mfumo huu wa AI ni msaidizi wa kuchuja dalili, kutoa tahadhari za hatari, na kupanga rekodi. <b>Hauchukui nafasi ya uchunguzi wa daktari.</b> Kila uamuzi wa matibabu na dawa lazima uthibitishwe na daktari au mhudumu wa afya aliyeidhinishwa.
</div>
""", unsafe_allow_html=True)

if st.session_state.get("h_is_owner"):
    with st.expander("🔒 Udhibiti wa Mmiliki wa Hospitali (Jina la Hospitali, Siri & Ruhusa za Wafanyakazi)", expanded=False):
        oc1, oc2 = st.columns(2)
        with oc1:
            upd_hname = st.text_input("🏥 Badilisha Jina la Hospitali:", value=st.session_state.h_facility)
        with oc2:
            upd_secret = st.text_input("🔐 Badilisha Neno la Siri la Hospitali (Secret Key):", type="password")
        if st.button("💾 Hifadhi Mabadiliko ya Hospitali", use_container_width=True):
            update_hospital_security(st.session_state.h_login_id, upd_hname, upd_secret)
            if upd_hname.strip():
                st.session_state.h_facility = upd_hname.strip()
            st.success("✅ Mipangilio ya usalama wa hospitali imesasishwa!")
            st.rerun()

        st.markdown("##### 👥 Wafanyakazi Walioidhinishwa Kwenye Hospitali Hii")
        staff_members = get_hospital_staff_list(st.session_state.h_login_id)
        for st_email, st_name, st_role, is_own, is_act in staff_members:
            if is_own == 0:
                sc1, sc2 = st.columns([3, 1])
                sc1.write(f"**{st_name}** ({st_role}) — `{st_email}` | Hali: **{'Ana Ruhusa' if is_act == 1 else 'Amefungiwa'}**")
                if is_act == 1:
                    if sc2.button("🚫 Fungia", key=f"blk_{st_email}"):
                        toggle_staff_access(st_email, st.session_state.h_login_id, 0)
                        st.rerun()
                else:
                    if sc2.button("✅ Rudisha Ruhusa", key=f"unblk_{st_email}"):
                        toggle_staff_access(st_email, st.session_state.h_login_id, 1)
                        st.rerun()
c_g1, c_g2, c_g3 = st.columns(3)
with c_g1:
    h_country = st.selectbox("🌍 Nchi / Mwongozo wa Afya:", ["🇰🇪 Kenya (MoH / SHA / KMHFL)", "🇺🇬 Uganda (MoH Uganda)", "🇹🇿 Tanzania (Wizara ya Afya)", "🇳🇬 Nigeria (FMoH)", "🇿🇦 South Africa (NDoH)", "🇬🇧 UK (NHS)", "🇺🇸 USA (CDC / Clinical)", "🇮🇳 India (MoHFW)", "🇨🇳 China (NHC)", "🇨🇦 Canada (Health Canada)"])
with c_g2:
    care_setting = st.selectbox("📍 Eneo la Huduma:", ["Hospitali / Outpatient Clinic", "Zahanati / Kituo cha Afya Kijijini (Rural Health)", "Huduma ya Nyumbani (Rural CHP Mobile Visit)", "Idara ya Dharura (Emergency / Triage)"])
with c_g3:
    lang_choices = {"🇰🇪🇹🇿 Kiswahili": "sw", "🌍 English": "en", "🇺🇬 Luganda": "en", "🇳🇬 Hausa": "ha", "🇳🇬 Yorùbá": "yo", "🇿🇦 isiZulu": "zu", "🇨🇦 Français": "fr", "🇮🇳 हिन्दी (Hindi)": "hi", "🇸🇦 العربية (Arabic)": "ar"}
    h_lang = st.selectbox("🗣️ Lugha ya Mgonjwa & Daktari:", list(lang_choices.keys()))
whisper_code = lang_choices[h_lang]

all_hospital_visits = get_all_visits(st.session_state.h_login_id)
waiting_patients = [v for v in all_hospital_visits if v[12] != "Completed & Signed Off"]

if waiting_patients:
    urgent_list = [v for v in waiting_patients if "EMERGENCY" in v[7].upper() or "HATARI" in v[7].upper()]
    if urgent_list:
        st.markdown(f"""
        <div class="alert-urgent">
            <h4 style="margin:0; color:#FECACA !important;">🚨 TAHADHARI YA DHARURA KWA DAKTARI ({len(urgent_list)} Mgonjwa wa Hatari Kwenye Foleni!)</h4>
            <p style="margin:4px 0 0 0;">Mgonjwa <b>{urgent_list[0][3]}</b> (OP No: {urgent_list[0][2]}) ana dalili za hatari: <i>{urgent_list[0][6][:120]}</i> — Tafadhali mhudumie mara moja!</p>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.info(f"🔔 **Ujumbe kwa Daktari:** Kuna wagonjwa **{len(waiting_patients)}** wamejisajili na kuchujwa na AI wakisubiri uamuzi wako wa mwisho kwenye **Tab 2**.")

tab1, tab2, tab3, tab4, tab5, tab6, tab7, tab8 = st.tabs([
    "🎙️ 1. Express Patient Intake & Kamera",
    "👨‍⚕️ 2. Doctor Alert, Wodi & Malipo",
    "📊 3. Patients Excel EMR",
    "🩺 4. Ushauri wa Kliniki",
    "🚪 5. Daftari la Wageni",
    "💊 6. Bohari ya Dawa",
    "🏛️ 7. Rekodi Zote za Hospitali",
    "🧮 8. Hesabu & Ripoti ya Siku"
])

with tab1:
    st.subheader("🎙️ Mapokezi ya Haraka (Voice Auto-Intake) & Kamera ya Vidonda")
    if st.button("🧹 Mgonjwa Mpya (Safisha Fomu & Picha ya Awali)"):
        for k in ["captured_voice_text", "last_patient_msg", "last_urg", "last_doc_brief", "last_vis_rep", "last_img_query", "last_fetched_imgs"]:
            st.session_state.pop(k, None)
        st.rerun()

    next_op = f"OP-{datetime.now().year}-{len(all_hospital_visits) + 1:04d}"
    p_c1, p_c2, p_c3 = st.columns(3)
    with p_c1:
        pat_op_no = st.text_input("🆔 Namba ya Faili (Auto OP No):", value=next_op)
    with p_c2:
        pat_name_in = st.text_input("👤 Jina la Mgonjwa (au sema kwenye sauti):")
    with p_c3:
        pat_age_sex = st.text_input("🎂 Umri & Jinsia:")

    st.markdown("##### 🎤 Njia ya 1: Mgonjwa Azungumze Moja Kwa Moja (Sema Dalili Kisha Bonyeza Stop)")
    pat_audio = st.audio_input(f"Gusa hapa uzungumze ({h_lang}):")
    if pat_audio is not None:
        ab = pat_audio.getvalue()
        if st.session_state.get("last_pat_audio") != len(ab):
            st.session_state.last_pat_audio = len(ab)
            try:
                tr = client.audio.transcriptions.create(file=("patient.wav", ab), model="whisper-large-v3-turbo", language=whisper_code, response_format="json")
                if len(tr.text.strip()) >= 3:
                    st.session_state.captured_voice_text = tr.text.strip()
            except Exception:
                st.warning("🔇 Sijasikia vizuri sauti. Tafadhali rudia au andika hapa chini.")

    pat_symptoms_txt = st.text_area("✍️ Maelezo ya Dalili / Malalamiko ya Mgonjwa:", value=st.session_state.get("captured_voice_text", ""), height=95)

    st.markdown("##### 📸 Njia ya 2: Kamera ya Moja Kwa Moja au Pakia Picha ya Sehemu Yenye Tatizo")
    cam_col1, cam_col2 = st.columns(2)
    with cam_col1:
        live_cam = st.camera_input("📷 Piga Picha Moja Kwa Moja na Kamera:")
    with cam_col2:
        up_photo = st.file_uploader("🖼️ Au Chagua Picha Kutoka Kwenye Simu:", type=["jpg", "jpeg", "png", "webp"])

    wound_photo = live_cam if live_cam is not None else up_photo
    if wound_photo is not None:
        st.image(wound_photo, caption="📸 Picha Iliyochukuliwa ya Mgonjwa", width=320)
    if st.button("⚡ Changanua Dalili, Leta Picha za Marejeleo & Tuma Kwa Daktari", use_container_width=True):
        if not pat_symptoms_txt.strip() and wound_photo is None:
            st.warning("⚠️ Tafadhali rekodi sauti, andika dalili, au piga picha kwanza.")
        else:
            with st.spinner("🧠 AI inachunguza picha halisi ya mwili na kutafuta picha za marejeleo..."):
                import requests
                past_history = [v for v in all_hospital_visits if (pat_name_in.strip() and pat_name_in.lower().strip() in v[3].lower()) or (pat_op_no.strip() in v[2])]
                hist_note = f"Patient has {len(past_history)} previous visit(s). Last visit ({past_history[-1][1]}): {past_history[-1][6]} -> Doctor Decision: {past_history[-1][10]}" if past_history else "First recorded visit in this facility."

                visual_report = "No image uploaded."
                if wound_photo is not None:
                    b64_w = process_img(wound_photo, (512, 512))
                    vis_prompt = f"""You are a Clinical Visual Decision-Support Assistant in {h_country} ({care_setting}). Language: {h_lang}.
                    Reported Text Symptoms: '{pat_symptoms_txt or "None provided - rely strictly on the image"}'.
                    STRICT RULES:
                    1. First identify the EXACT anatomical body part shown in the image (e.g. hand/wrist/fingers, foot/leg, arm, face, skin) and explicitly describe the visual features observed (swelling, lump, color, borders, texture). NEVER mention eyes or unrelated body parts unless they are actually shown in the image!
                    2. Use hedging language ('resembles', 'shares characteristics with') and list at least 3 distinct clinical possibilities matching ONLY the visible body part and symptoms.
                    3. List at least 3 general clinical next steps/options for the doctor.
                    4. Advise verifying physical medication labels and state infant/personalized dosing is not provided. Respond in {h_lang}."""
                    try:
                        vr = client.chat.completions.create(model="meta-llama/llama-4-scout-17b-16e-instruct", messages=[{"role": "user", "content": [{"type": "text", "text": vis_prompt}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_w}"}}]}], temperature=0.1, max_tokens=1000)
                        visual_report = vr.choices[0].message.content
                    except Exception as vis_err:
                        visual_report = f"⚠️ Ujumbe wa Kamera: {str(vis_err)}. Tafadhali daktari akague picha hii ana kwa ana."

                triage_prompt = f"""You are an Emergency and Rural Clinical Triage AI supporting {st.session_state.h_facility} in {h_country} ({care_setting}). Language: {h_lang}.
                Patient: '{pat_name_in or 'Mgonjwa'}' | Age/Sex: '{pat_age_sex}' | Typed/Spoken Symptoms: '{pat_symptoms_txt or 'See Visual Findings'}'.
                Visual Findings from Camera: '{visual_report}'.
                CRITICAL INSTRUCTION: Base your analysis strictly on the Visual Findings body part (if a photo was uploaded) and the patient's symptoms. Never invent unrelated conditions.
                Return ONLY valid JSON with these 4 exact keys:
                {{"urgency": "EMERGENCY RED-FLAG (HATARI - DHARURA) or URGENT (HARAKA) or ROUTINE (KAWAIDA)", "doctor_brief": "Detailed differential list (at least 3 possibilities with hedging language), lab/imaging checks, red flags, and referral advice in {h_lang}", "patient_message": "Short polite message to patient in {h_lang} matching the exact body part/symptoms and asking them to see the doctor", "medical_search_term": "2 to 3 simple English medical words for the top suspected condition (e.g. ganglion cyst wrist, leg edema, skin rash)"}}"""

                tr_res = client.chat.completions.create(model="openai/gpt-oss-120b", messages=[{"role": "user", "content": triage_prompt}], temperature=0.1, max_tokens=1500)
                raw_out = tr_res.choices[0].message.content.strip()
                if "```json" in raw_out:
                    raw_out = raw_out.split("```json", 1)[1].split("```", 1).strip()
                elif "```" in raw_out:
                    raw_out = raw_out.split("```", 1).split("```", 1)[0].strip()
                try:
                    jdata = json.loads(raw_out)
                except Exception:
                    jdata = {"urgency": "ROUTINE (KAWAIDA)", "doctor_brief": raw_out, "patient_message": f"Asante {pat_name_in or 'Mgonjwa'}, taarifa zako zimetumwa kwa daktari.", "medical_search_term": pat_symptoms_txt[:30] or "hand swelling"}

                urg_lvl = jdata.get("urgency", "ROUTINE (KAWAIDA)")
                doc_brief = jdata.get("doctor_brief", "")
                pat_msg = jdata.get("patient_message", "")
                img_query = str(jdata.get("medical_search_term", ""))[:40].strip()
                fetched_imgs = []
                if img_query:
                    try:
                        nlm_url = "https://nih.gov"
                        nlm_res = requests.get(nlm_url, params={"query": img_query, "m": 1, "n": 6, "it": "xg"}, timeout=8).json()
                        for item in nlm_res.get("list", []):
                            img_path = item.get("imgLarge") or item.get("imgThumb")
                            if img_path:
                                full_img_url = f"https://nih.gov{img_path}" if img_path.startswith("/") else img_path
                                title_txt = str(item.get("title", img_query))[:65]
                                fetched_imgs.append((full_img_url, title_txt))
                    except Exception:
                        pass

                    if not fetched_imgs:
                        try:
                            wm_url = "https://wikimedia.org"
                            wm_params = {"action": "query", "generator": "search", "gsrsearch": f"filetype:bitmap {img_query}", "gsrnamespace": 6, "gsrlimit": 10, "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 400, "format": "json"}
                            wm_res = requests.get(wm_url, params=wm_params, headers={"User-Agent": "Mozilla/5.0 (AIBrainHealth/1.0; contact@aibrainhealth.app)"}, timeout=8).json()
                            for pid, pinfo in wm_res.get("query", {}).get("pages", {}).items():
                                ii = pinfo.get("imageinfo", [{}])[0]
                                thumb = ii.get("thumburl") or ii.get("url")
                                if thumb and any(thumb.lower().endswith(ext) for ext in [".jpg", ".jpeg", ".png"]):
                                    fetched_imgs.append((thumb, pinfo.get("title", "").replace("File:", "")[:60]))
                        except Exception:
                            pass

                create_patient_visit(st.session_state.h_login_id, pat_op_no, pat_name_in.strip() or "Mgonjwa", pat_age_sex or "Haijatajwa", care_setting, pat_symptoms_txt or "Uchunguzi wa Picha", urg_lvl, doc_brief, visual_report)
                st.session_state.last_patient_msg = pat_msg
                st.session_state.last_urg = urg_lvl
                st.session_state.last_doc_brief = doc_brief
                st.session_state.last_vis_rep = visual_report
                st.session_state.last_img_query = img_query
                st.session_state.last_fetched_imgs = fetched_imgs[:3]
    if "last_patient_msg" in st.session_state:
        st.markdown("---")
        if "EMERGENCY" in st.session_state.get("last_urg", "").upper() or "HATARI" in st.session_state.get("last_urg", "").upper():
            st.error(f"🚨 **{st.session_state.last_urg}** — Tafadhali mpeleke mgonjwa chumba cha dharura mara moja!")
        else:
            st.success(f"✅ **Taarifa Zimetumwa Kwa Daktari ({st.session_state.get('last_urg', '')})**")

        st.markdown(f"**🗣️ Ujumbe Kwa Mgonjwa:**\n{st.session_state.last_patient_msg}")

        q_ref = st.session_state.get("last_img_query", "").strip()
        f_imgs = st.session_state.get("last_fetched_imgs", [])
        if f_imgs:
            st.markdown(f"#### 🖼️ Picha za Marejeleo za '{q_ref}' (Kwa Daktari Kuthibitisha):")
            img_cols = st.columns(len(f_imgs))
            for idx_i, (i_url, i_cap) in enumerate(f_imgs):
                with img_cols[idx_i]:
                    st.image(i_url, caption=i_cap, use_container_width=True)

        if q_ref:
            g_img_url = urllib.parse.urlunparse(("https", "www." + "google.com", "/search", "", urllib.parse.urlencode({"tbm": "isch", "q": f"{q_ref} clinical medical"}), ""))
            st.link_button(f"🔎 Tazama Picha Zaidi za '{q_ref}' Kwenye Google Images", g_img_url, use_container_width=True)

        if st.session_state.get("last_vis_rep") and st.session_state.get("last_vis_rep") != "No image uploaded.":
            st.markdown("#### 👁️ Matokeo ya Uchambuzi wa Picha Iliyopigwa:")
            st.markdown(st.session_state.last_vis_rep)
        with st.expander("📋 Maelezo ya Hali Zinazofanana Kwa Daktari Kuthibitisha (Ndiyo / Hapana)", expanded=True):
            st.markdown(st.session_state.get("last_doc_brief", ""))
with tab2:
    st.subheader("👨‍⚕️ Ujumbe wa Kabla ya Mgonjwa Kuingia, Wodi & Malipo")
    if waiting_patients:
        q_options = [f"#{v[0]} | {v[3]} ({v[2]}) — {v[7]}" for v in waiting_patients]
        sel_q = st.selectbox("🔔 Chagua Mgonjwa Kwenye Foleni:", q_options)
        cur_v = waiting_patients[q_options.index(sel_q)]

        if "EMERGENCY" in cur_v[7].upper() or "HATARI" in cur_v[7].upper():
            st.markdown(f"<div class='alert-urgent'><h4>🚨 {cur_v[7]} — {cur_v[3]} ({cur_v[2]})</h4><p><b>Umri/Jinsia:</b> {cur_v[4]} | <b>Eneo:</b> {cur_v[5]} | <b>Muda:</b> {cur_v[1]}</p></div>", unsafe_allow_html=True)
        else:
            st.markdown(f"<div class='alert-normal'><h4>🔔 {cur_v[7]} — {cur_v[3]} ({cur_v[2]})</h4><p><b>Umri/Jinsia:</b> {cur_v[4]} | <b>Eneo:</b> {cur_v[5]} | <b>Muda:</b> {cur_v[1]}</p></div>", unsafe_allow_html=True)

        st.markdown(f"**🗣️ Dalili Alizoeleza Mgonjwa:**\n> {cur_v[6]}")
        st.markdown("**🧠 Uchambuzi wa Mapema wa AI & Historia ya Mgonjwa:**")
        st.markdown(cur_v[8])
        if cur_v[9] and cur_v[9] != "No image uploaded.":
            with st.expander("📸 Uchambuzi wa Picha ya Kidonda / Ngozi"):
                st.markdown(cur_v[9])

        st.markdown("---")
        st.markdown("#### ✍️ Hatua ya Mwisho ya Daktari, Wodi & Malipo")
        doc_voice = st.audio_input("🎤 Daktari: Zungumza uamuzi wako wa mwisho na dawa:")
        if doc_voice is not None:
            dab = doc_voice.getvalue()
            if st.session_state.get("last_doc_audio") != len(dab):
                st.session_state.last_doc_audio = len(dab)
                try:
                    dtr = client.audio.transcriptions.create(file=("doc.wav", dab), model="whisper-large-v3-turbo", language=whisper_code, response_format="json")
                    st.session_state.doc_voice_notes = dtr.text.strip()
                except Exception:
                    st.warning("🔇 Sijasikia vizuri sauti ya daktari.")

        final_diagnosis_txt = st.text_area("🩺 Uamuzi wa Mwisho wa Daktari (Confirmed Diagnosis & Clinical Plan):", value=st.session_state.get("doc_voice_notes", ""), height=80)
        final_rx_txt = st.text_area("💊 Dawa / Vipimo / Rufaa:", height=70)
        ward_choice = st.selectbox("🛏️ Hali ya Mgonjwa & Wodi (Admission / Ward):", [
            "Outpatient (Alitibiwa na Kuondoka)",
            "Admitted — General Male Ward",
            "Admitted — General Female Ward",
            "Admitted — Maternity Ward",
            "Admitted — Pediatric / Children Ward",
            "Admitted — ICU / Emergency Ward",
            "Discharged from Ward (Ameruhusiwa Kutoka Wodi)"
        ])

        b1, b2, b3 = st.columns(3)
        with b1:
            t_bill_in = st.number_input("💵 Jumla ya Bili (Total Bill):", min_value=0.0, value=0.0, step=100.0)
        with b2:
            a_paid_in = st.number_input("✅ Kiasi Alicholipa (Amount Paid):", min_value=0.0, value=0.0, step=100.0)
        with b3:
            p_meth_in = st.selectbox("💳 Njia ya Malipo:", ["Cash", "M-Pesa / Mobile Money", "SHA / NHIF Insurance", "Private Insurance", "Credit / Deni"])

        calc_debt = max(0.0, t_bill_in - a_paid_in)
        st.info(f"🧾 **Deni Lililobaki (Balance Due): {calc_debt:,.2f}**")

        if st.button("✅ Thibitisha Uamuzi, Wodi, Malipo & Hifadhi Kwenye Cloud EMR", use_container_width=True):
            if final_diagnosis_txt.strip():
                signed_note = f"[Signed by {st.session_state.h_full_name} ({st.session_state.h_role})]: {final_diagnosis_txt.strip()}"
                complete_doctor_signoff(cur_v[0], st.session_state.h_login_id, signed_note, final_rx_txt.strip(), t_bill_in, a_paid_in, p_meth_in, ward_choice)
                st.session_state.doc_voice_notes = ""
                st.success("✅ Rekodi imehifadhiwa kwenye Cloud EMR!")
                st.rerun()
            else:
                st.warning("⚠️ Tafadhali weka uamuzi wa mwisho wa daktari kabla ya kuhifadhi.")
with tab3:
    st.subheader(f"📊 Kumbukumbu Zote za Wagonjwa, Wodi & Malipo Kama Excel ({st.session_state.h_facility})")
    if all_hospital_visits:
        emr_rows = []
        for idx_p, v in enumerate(all_hospital_visits, 1):
            emr_rows.append({
                "Namba": idx_p,
                "Jina la Hospitali": st.session_state.h_facility,
                "Tarehe & Saa": v[1],
                "OP / File No": v[2],
                "Jina la Mgonjwa": v[3],
                "Umri & Jinsia": v[4],
                "Dalili": v[6],
                "Uamuzi wa Daktari": v[10],
                "Dawa & Vipimo": v[11],
                "Wodi / Hali": v[17] or "Outpatient",
                "Jumla ya Bili": float(v[13] or 0),
                "Amelipa": float(v[14] or 0),
                "Deni Lililobaki": float(v[15] or 0),
                "Njia ya Malipo": v[16] or "Cash"
            })
        emr_df = pd.DataFrame(emr_rows)

        f_col1, f_col2 = st.columns([2, 1])
        with f_col1:
            ai_find_q = st.text_input("🔍 Uliza AI Ikutafutie Mgonjwa, Tarehe, Wodi, au Deni:")
        with f_col2:
            filter_by_date = st.checkbox("📅 Chuja Kwa Tarehe Maalum")
            picked_date = st.date_input("Chagua Tarehe:", key="emr_dt") if filter_by_date else None

        filtered_df = emr_df.copy()
        if filter_by_date and picked_date:
            filtered_df = filtered_df[filtered_df["Tarehe & Saa"].str.contains(str(picked_date), na=False)]
        if ai_find_q.strip():
            tokens = [t.lower() for t in ai_find_q.strip().split() if len(t) > 1]
            filtered_df = filtered_df[filtered_df.apply(lambda row: any(tok in str(row.values).lower() for tok in tokens), axis=1)]

        st.dataframe(filtered_df, use_container_width=True)
        st.download_button("📥 Pakua Rekodi za Wagonjwa Kama Excel (.CSV)", data=filtered_df.to_csv(index=False).encode("utf-8"), file_name=f"{st.session_state.h_facility.replace(' ','_')}_Patients_EMR.csv", mime="text/csv", use_container_width=True)

        debtors = [v for v in all_hospital_visits if float(v[15] or 0) > 0]
        if debtors:
            st.markdown("---")
            st.markdown("#### 💳 Lipa Deni Lililobaki (Settle Patient Balance)")
            d_opts = [f"#{d[0]} | {d[3]} ({d[2]}) — Tarehe: {d[1]} — Deni: {float(d[15]):,.2f}" for d in debtors]
            sel_debt = st.selectbox("Chagua Mgonjwa Anayelipa Deni:", d_opts)
            d_rec = debtors[d_opts.index(sel_debt)]
            pay_more = st.number_input("💵 Kiasi Anacholipa Sasa:", min_value=0.0, max_value=float(d_rec[15]), value=float(d_rec[15]), step=50.0)
            if st.button("✅ Sasisha Malipo ya Deni", use_container_width=True):
                settle_patient_debt(d_rec[0], st.session_state.h_login_id, pay_more)
                st.success("✅ Deni limesasishwa!")
                st.rerun()

with tab4:
    st.subheader(f"🩺 Ushauri wa Kliniki (Sikiliza Mgonjwa & Daktari — {h_lang})")
    if "med_chat" not in st.session_state:
        st.session_state.med_chat = []
    mv1, mv2 = st.columns([3, 1])
    with mv1:
        med_audio = st.audio_input(f"🎤 Zungumza na AI ({h_lang}):")
    with mv2:
        st.write("")
        if st.button("🗑️ Futa Mazungumzo", use_container_width=True):
            st.session_state.med_chat = []
            st.rerun()
    med_txt = st.chat_input(f"Andika swali la mgonjwa au daktari hapa ({h_lang})...")
    active_med_q = med_txt.strip() if med_txt else None
    if med_audio is not None:
        mab = med_audio.getvalue()
        if st.session_state.get("last_mab") != len(mab):
            st.session_state.last_mab = len(mab)
            try:
                mtr = client.audio.transcriptions.create(file=("medq.wav", mab), model="whisper-large-v3-turbo", language=whisper_code, response_format="json")
                if len(mtr.text.strip()) >= 2:
                    active_med_q = mtr.text.strip()
            except Exception:
                st.warning("🔇 Sijasikia vizuri sauti.")
    if active_med_q:
        st.session_state.med_chat.append({"role": "user", "content": active_med_q})
        med_sys = f"You are a Clinical Decision-Support AI assisting {st.session_state.h_full_name} ({st.session_state.h_role}) at {st.session_state.h_facility} in {h_country} ({care_setting}). Preferred Language: {h_lang}. RULES: 1. Respond strictly based on what was stated. 2. If unsure, state clearly that you do not know with certainty and recommend lab tests and doctor evaluation. 3. Use hedging language and list at least 3 distinct possibilities. 4. List at least 3 general options, advise verifying physical labels, and NEVER provide infant or personalized dosages. 5. Remind that the doctor makes the final decision. Respond in {h_lang}."
        msgs = [{"role": "system", "content": med_sys}] + st.session_state.med_chat[-10:]
        with st.spinner("🩺 AI inachambua..."):
            mr = client.chat.completions.create(model="openai/gpt-oss-120b", messages=msgs, temperature=0.2, max_tokens=1500)
            st.session_state.med_chat.append({"role": "assistant", "content": mr.choices[0].message.content})
    for m in st.session_state.med_chat:
        with st.chat_message(m["role"], avatar="👨‍⚕️" if m["role"] == "user" else "🏥"):
            st.markdown(m["content"])
with tab5:
    st.subheader(f"🚪 Daftari la Wageni Hospitalini ({st.session_state.h_facility})")
    v_c1, v_c2, v_c3, v_c4 = st.columns(4)
    with v_c1:
        vis_name = st.text_input("👤 Jina la Mgeni:")
    with v_c2:
        vis_id = st.text_input("🆔 ID No / Simu:")
    with v_c3:
        vis_purpose = st.text_input("📋 Sababu ya Kuja:")
    with v_c4:
        vis_host = st.text_input("🏥 Anayemwona / Wodi:")
    if st.button("✅ Sajili Mgeni Anapoingia (Auto Date & Time In)", use_container_width=True):
        if vis_name.strip() and vis_purpose.strip():
            add_visitor_log(st.session_state.h_login_id, vis_name, vis_id, vis_purpose, vis_host)
            st.success(f"✅ Mgeni {vis_name} amesajiliwa!")
            st.rerun()
    all_vis = get_visitors(st.session_state.h_login_id)
    if all_vis:
        v_df = pd.DataFrame(all_vis, columns=["ID", "Tarehe", "Saa ya Kuingia", "Saa ya Kutoka", "Jina la Mgeni", "ID/Simu", "Sababu ya Kuja", "Alipokwenda"])
        st.dataframe(v_df, use_container_width=True)
        inside_vis = [x for x in all_vis if x[3] == "Ndani ya Kituo"]
        if inside_vis:
            sel_out = st.selectbox("🚶 Mgeni Anayetoka Sasa:", [f"#{x[0]} | {x[4]} (Aliingia {x[2]})" for x in inside_vis])
            if st.button("🕒 Thibitisha Saa ya Kutoka (Time Out)", use_container_width=True):
                signout_visitor(int(sel_out.split("|")[0].replace("#", "").strip()), st.session_state.h_login_id)
                st.rerun()

with tab6:
    st.subheader(f"💊 Bohari ya Dawa na Vifaa ({st.session_state.h_facility})")
    d_c1, d_c2, d_c3, d_c4 = st.columns(4)
    with d_c1:
        dr_name = st.text_input("💊 Jina la Dawa / Kifaa:")
    with d_c2:
        dr_act = st.selectbox("📦 Hatua:", ["Imepokelewa (Stock In)", "Imetolewa Kwa Wagonjwa (Stock Out)"])
    with d_c3:
        dr_qty = st.number_input("🔢 Idadi:", min_value=1, value=100, step=10)
    with d_c4:
        dr_note = st.text_input("🚚 Msambazaji / Maelezo:")
    if st.button("✅ Hifadhi Kumbukumbu ya Dawa", use_container_width=True) and dr_name.strip():
        log_drug_stock(st.session_state.h_login_id, dr_name, dr_act, dr_qty, dr_note)
        st.success("✅ Imehifadhiwa!")
        st.rerun()
    all_drugs = get_drug_stock(st.session_state.h_login_id)
    if all_drugs:
        d_df = pd.DataFrame(all_drugs, columns=["ID", "Tarehe", "Saa", "Jina la Dawa", "Hatua", "Idadi (+/-)", "Maelezo"])
        st.dataframe(d_df.groupby("Jina la Dawa")["Idadi (+/-)"].sum().reset_index().rename(columns={"Idadi (+/-)": "Salio Lililobaki"}), use_container_width=True)
        st.dataframe(d_df, use_container_width=True)

with tab7:
    st.subheader(f"🏛️ Kituo Kikuu cha Rekodi Zote za Hospitali ({st.session_state.h_facility})")
    m_c1, m_c2, m_c3 = st.columns(3)
    with m_c1:
        m_cat = st.selectbox("📂 Kitengo cha Rekodi:", ["Wafanyakazi & Zamu", "Vifaa & Mali za Hospitali", "Ambulance & Rufaa", "Maabara & X-Ray", "Usambazaji & Manunuzi", "Matukio & Utawala", "Nyingineyo"])
    with m_c2:
        m_subj = st.text_input("🏷️ Jina la Mhusika / Kifaa / Tukio:")
    with m_c3:
        m_qty = st.text_input("🔢 Idadi / Kiasi / Gharama:")
    m_det = st.text_area("📝 Maelezo Kamili ya Rekodi:", height=80)
    if st.button("💾 Hifadhi Kwenye Kumbukumbu Kuu ya Hospitali", use_container_width=True) and m_subj.strip() and m_det.strip():
        add_master_record(st.session_state.h_login_id, st.session_state.h_facility, m_cat, m_subj, m_det, m_qty or "-", st.session_state.h_full_name)
        st.success("✅ Imehifadhiwa!")
        st.rerun()
    master_recs = get_master_records(st.session_state.h_login_id)
    if master_recs:
        m_df = pd.DataFrame(master_recs, columns=["ID", "Jina la Hospitali", "Tarehe", "Saa", "Kitengo", "Mhusika / Kifaa", "Maelezo Kamili", "Idadi / Kiasi", "Aliyerekodi"])
        st.dataframe(m_df, use_container_width=True)
with tab8:
    st.subheader(f"🧮 Hesabu Kuu ya Siku, Wodi & Bajeti ({st.session_state.h_facility})")
    report_date = st.date_input("📅 Chagua Tarehe ya Kuhesabu Ripoti Kamili:", value=datetime.now().date(), key="rep_dt")
    sel_d_str = str(report_date)

    day_visits = [v for v in all_hospital_visits if sel_d_str in str(v[1])]
    day_drugs = [d for d in get_drug_stock(st.session_state.h_login_id) if sel_d_str in str(d[1])]
    day_visitors = [x for x in get_visitors(st.session_state.h_login_id) if sel_d_str in str(x[1])]
    day_master = [m for m in get_master_records(st.session_state.h_login_id) if sel_d_str in str(m[2])]

    admitted_day = [v for v in day_visits if "Admitted" in str(v[17])]
    discharged_day = [v for v in day_visits if "Outpatient" in str(v[17]) or "Discharged" in str(v[17])]
    tot_billed_day = sum(float(v[13] or 0) for v in day_visits)
    tot_paid_day = sum(float(v[14] or 0) for v in day_visits)
    tot_debt_day = sum(float(v[15] or 0) for v in day_visits)

    st.markdown(f"### 📊 Muhtasari wa Hesabu za Tarehe: **{sel_d_str}**")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("👥 Jumla ya Wagonjwa", f"{len(day_visits)}")
    k2.metric("🛏️ Waliolazwa Wodi", f"{len(admitted_day)}")
    k3.metric("🚶 Walioondoka / Discharged", f"{len(discharged_day)}")
    k4.metric("🚪 Wageni Walioingia", f"{len(day_visitors)}")

    f1, f2, f3 = st.columns(3)
    f1.metric("💵 Jumla ya Bili ya Siku", f"{tot_billed_day:,.2f}")
    f2.metric("✅ Jumla ya Pesa Zilizolipwa", f"{tot_paid_day:,.2f}")
    f3.metric("⚠️ Jumla ya Madeni ya Siku", f"{tot_debt_day:,.2f}")

    st.markdown(f"#### 1️⃣ Orodha ya Wagonjwa wa Tarehe {sel_d_str} (Kuanzia Namba 1 Hadi wa Mwisho)")
    if day_visits:
        ordered_p = []
        for idx_num, v in enumerate(day_visits, 1):
            ordered_p.append({
                "Namba": idx_num,
                "Saa": str(v[1]).split(" ")[-1],
                "OP No": v[2],
                "Jina la Mgonjwa": v[3],
                "Dalili": v[6],
                "Uamuzi wa Daktari": v[10],
                "Wodi / Hali": v[17] or "Outpatient",
                "Jumla ya Bili": float(v[13] or 0),
                "Amelipa": float(v[14] or 0),
                "Deni Lililobaki": float(v[15] or 0),
                "Njia ya Malipo": v[16] or "Cash"
            })
        df_day_p = pd.DataFrame(ordered_p)
        st.dataframe(df_day_p, use_container_width=True)
        st.download_button(f"📥 Pakua Ripoti & Hesabu za Tarehe {sel_d_str} Kama Excel (.CSV)", data=df_day_p.to_csv(index=False).encode("utf-8"), file_name=f"{st.session_state.h_facility.replace(' ','_')}_Daily_Report_{sel_d_str}.csv", mime="text/csv", use_container_width=True)

    if day_drugs:
        st.markdown(f"#### 2️⃣ Hesabu ya Dawa Tarehe {sel_d_str}")
        st.dataframe(pd.DataFrame(day_drugs, columns=["ID", "Tarehe", "Saa", "Jina la Dawa", "Hatua", "Idadi (+/-)", "Maelezo"]), use_container_width=True)
    if day_visitors:
        st.markdown(f"#### 3️⃣ Wageni Tarehe {sel_d_str}")
        st.dataframe(pd.DataFrame(day_visitors, columns=["ID", "Tarehe", "Saa Kuingia", "Saa Kutoka", "Jina la Mgeni", "ID/Simu", "Sababu", "Alipokwenda"]), use_container_width=True)
    if day_master:
        st.markdown(f"#### 4️⃣ Rekodi Nyingine za Hospitali Tarehe {sel_d_str}")
        st.dataframe(pd.DataFrame(day_master, columns=["ID", "Hospitali", "Tarehe", "Saa", "Kitengo", "Mhusika/Kifaa", "Maelezo", "Kiasi/Idadi", "Aliyerekodi"]), use_container_width=True)
        
    
            
                
                    

                    
    
        
