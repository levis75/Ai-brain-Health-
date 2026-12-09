import streamlit as st
from groq import Groq
import pandas as pd
from PIL import Image
import io, base64, json, sqlite3, hashlib, os, re
from datetime import datetime

st.set_page_config(page_title="AI Brain Health — Global Clinical Triage & Hospital EMR", page_icon="🏥", layout="wide")

st.markdown("""
<style>
[data-testid="stAppViewContainer"], .stApp {
    background: radial-gradient(circle at top right, #064E3B 0%, #0F172A 45%, #050811 100%) !important;
}
[data-testid="stHeader"] { background: rgba(0,0,0,0) !important; }
[data-testid="stMainBlockContainer"] {
    background: rgba(15, 23, 42, 0.88);
    backdrop-filter: blur(8px);
    border-radius: 20px;
    padding: 1.8rem;
    margin-top: 1rem;
    border: 1px solid rgba(52, 211, 153, 0.55);
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65);
}
h1, h2, h3, label, p, li, td, th { color: #F8FAFC !important; text-shadow: 0 1px 3px rgba(0,0,0,0.9); }
h1, h2 {
    background: linear-gradient(90deg, #34D399, #38BDF8, #FBBF24);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    text-shadow: none !important;
    font-weight: 800 !important;
}
div.stButton > button {
    background: linear-gradient(135deg, #059669 0%, #0284C7 50%, #0D9488 100%);
    color: #FFFFFF !important;
    border: 1px solid rgba(255, 255, 255, 0.25);
    border-radius: 14px;
    font-weight: 700;
}
.alert-urgent {
    background: rgba(153, 27, 27, 0.90);
    border: 2px solid #F87171;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 14px;
}
.alert-normal {
    background: rgba(6, 78, 59, 0.88);
    border: 1px solid #34D399;
    border-radius: 14px;
    padding: 16px;
    margin-bottom: 14px;
}
.safety-banner {
    background: rgba(30, 41, 59, 0.92);
    border-left: 5px solid #FBBF24;
    padding: 10px 15px;
    border-radius: 8px;
    font-size: 13px;
    margin-bottom: 14px;
}
</style>
""", unsafe_allow_html=True)

client = Groq(api_key=st.secrets["GROQ_API_KEY"])

def process_img(uploaded_file, size=(900, 900)):
    if uploaded_file is None:
        return ""
    uploaded_file.seek(0)
    img = Image.open(uploaded_file).convert("RGB")
    img.thumbnail(size)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("utf-8")

def hash_val(val):
    return hashlib.sha256(val.strip().encode("utf-8")).hexdigest()

def init_db():
    conn = sqlite3.connect("hospital_emr_enterprise.db")
    c = conn.cursor()
    c.execute("CREATE TABLE IF NOT EXISTS staff (login_id TEXT PRIMARY KEY, full_name TEXT, facility_name TEXT, role_title TEXT, password_hash TEXT, pin_hash TEXT, avatar_b64 TEXT)")
    c.execute("""CREATE TABLE IF NOT EXISTS patient_visits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        facility_id TEXT,
        visit_date TEXT,
        patient_op_no TEXT,
        patient_name TEXT,
        age_sex TEXT,
        location_type TEXT,
        symptoms_reported TEXT,
        urgency_level TEXT,
        ai_triage_summary TEXT,
        visual_findings TEXT,
        doctor_final_decision TEXT,
        prescription_notes TEXT,
        status TEXT
    )""")
    conn.commit()
    conn.close()

def register_staff(lid, fname, hname, role, pw, pin, av):
    conn = sqlite3.connect("hospital_emr_enterprise.db")
    c = conn.cursor()
    try:
        c.execute("INSERT INTO staff VALUES (?, ?, ?, ?, ?, ?, ?)", (lid.lower().strip(), fname.strip(), hname.strip(), role.strip(), hash_val(pw), hash_val(pin), av))
        conn.commit()
        conn.close()
        return True
    except sqlite3.IntegrityError:
        conn.close()
        return False

def login_staff(lid, pw):
    conn = sqlite3.connect("hospital_emr_enterprise.db")
    c = conn.cursor()
    c.execute("SELECT full_name, facility_name, role_title, avatar_b64 FROM staff WHERE login_id=? AND password_hash=?", (lid.lower().strip(), hash_val(pw)))
    row = c.fetchone()
    conn.close()
    return row

def reset_staff_pw(lid, pin, new_pw):
    conn = sqlite3.connect("hospital_emr_enterprise.db")
    c = conn.cursor()
    c.execute("SELECT login_id FROM staff WHERE login_id=? AND pin_hash=?", (lid.lower().strip(), hash_val(pin)))
    if c.fetchone():
        c.execute("UPDATE staff SET password_hash=? WHERE login_id=?", (hash_val(new_pw), lid.lower().strip()))
        conn.commit()
        conn.close()
        return True
    conn.close()
    return False

def create_patient_visit(fid, op_no, pname, agesex, loc, symp, urg, ai_sum, vis_find):
    conn = sqlite3.connect("hospital_emr_enterprise.db")
    c = conn.cursor()
    vdate = datetime.now().strftime("%Y-%m-%d %H:%M")
    c.execute("""INSERT INTO patient_visits
        (facility_id, visit_date, patient_op_no, patient_name, age_sex, location_type, symptoms_reported, urgency_level, ai_triage_summary, visual_findings, doctor_final_decision, prescription_notes, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (fid, vdate, op_no, pname, agesex, loc, symp, urg, ai_sum, vis_find, "Pending Doctor Review", "", "Waiting for Doctor"))
    conn.commit()
    conn.close()

def get_all_visits(fid):
    conn = sqlite3.connect("hospital_emr_enterprise.db")
    c = conn.cursor()
    c.execute("SELECT id, visit_date, patient_op_no, patient_name, age_sex, location_type, symptoms_reported, urgency_level, ai_triage_summary, visual_findings, doctor_final_decision, prescription_notes, status FROM patient_visits WHERE facility_id=? ORDER BY id DESC", (fid,))
    rows = c.fetchall()
    conn.close()
    return rows

def complete_doctor_signoff(visit_id, fid, final_dec, rx_notes):
    conn = sqlite3.connect("hospital_emr_enterprise.db")
    c = conn.cursor()
    c.execute("UPDATE patient_visits SET doctor_final_decision=?, prescription_notes=?, status='Completed & Signed Off' WHERE id=? AND facility_id=?", (final_dec, rx_notes, visit_id, fid))
    conn.commit()
    conn.close()

init_db()

if "health_logged_in" not in st.session_state:
    st.session_state.health_logged_in = False

if not st.session_state.health_logged_in:
    st.title("🏥 AI Brain Health — Global Clinical Triage & Hospital EMR")
    st.caption("Kwa Hospitali, Kliniki, Wahudumu wa Afya Vijijini (CHPs) & Wagonjwa • Swahili, English & Global Languages")
    t_in, t_up, t_fp = st.tabs(["🔑 Ingia (Staff / Clinic Login)", "📝 Sajili Kituo / Mhudumu", "🔄 Forgot Password"])

    with t_in:
        l_id = st.text_input("📧 Email au Namba ya Simu:", key="hl_id")
        l_pw = st.text_input("🔒 Password:", type="password", key="hl_pw")
        if st.button("🚀 Ingia Kwenye Mfumo wa Afya", use_container_width=True):
            u = login_staff(l_id, l_pw)
            if u:
                st.session_state.health_logged_in = True
                st.session_state.h_login_id = l_id.lower().strip()
                st.session_state.h_full_name = u[0]
                st.session_state.h_facility = u[1]
                st.session_state.h_role = u[2]
                st.session_state.h_avatar = u[3]
                st.rerun()
            else:
                st.error("❌ Email/Simu au Password si sahihi.")

    with t_up:
        r_nm = st.text_input("👨‍⚕️ Jina Kamili (Daktari / Muuguzi / CHP):")
        r_fc = st.text_input("🏥 Jina la Hospitali / Kliniki / Kituo cha Afya:")
        r_rl = st.selectbox("🩺 Wadhifa:", ["Doctor / Medical Officer", "Clinical Officer", "Nurse / Triage Officer", "Community Health Promoter (CHP - Rural)", "Pharmacist / Lab Technologist"])
        r_id = st.text_input("📧 Email au Namba ya Simu:")
        r_pw = st.text_input("🔒 Weka Password:", type="password")
        r_pn = st.text_input("🛡️ Recovery PIN (4-6 digits):", max_chars=6)
        r_av = st.file_uploader("📸 Optional: Picha Yako:", type=["jpg", "jpeg", "png", "webp"])
        if st.button("✅ Fungua Akaunti ya Kituo", use_container_width=True):
            if r_nm and r_fc and r_id and len(r_pw) >= 4 and len(r_pn) >= 4:
                if register_staff(r_id, r_nm, r_fc, r_rl, r_pw, r_pn, process_img(r_av, (220, 220))):
                    st.success("🎉 Akaunti imeundwa! Ingia sasa.")
                else:
                    st.warning("⚠️ Akaunti hiyo tayari imesajiliwa.")
            else:
                st.warning("⚠️ Jaza sehemu zote muhimu.")

    with t_fp:
        f_id = st.text_input("📧 Email au Simu:", key="hf_id")
        f_pn = st.text_input("🛡️ Recovery PIN:", type="password", key="hf_pn")
        f_np = st.text_input("🔑 Password Mpya:", type="password", key="hf_np")
        if st.button("🔄 Badilisha Password", use_container_width=True):
            if f_id and f_pn and len(f_np) >= 4 and reset_staff_pw(f_id, f_pn, f_np):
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
        <h3 style="margin:0;">🏥 {st.session_state.h_facility}</h3>
        <p style="margin:4px 0 0 0;">👨‍⚕️ <b>{st.session_state.h_full_name}</b> • 🩺 {st.session_state.h_role} • 🛡️ Clinical Decision Support & Auto-Excel EMR</p>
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

c_g1, c_g2, c_g3 = st.columns(3)
with c_g1:
    h_country = st.selectbox("🌍 Nchi / Mwongozo wa Afya:", ["🇰🇪 Kenya (MoH / SHA / KMHFL)", "🇺🇬 Uganda (MoH Uganda)", "🇹🇿 Tanzania (Wizara ya Afya)", "🇳🇬 Nigeria (FMoH)", "🇿🇦 South Africa (NDoH)", "🇬🇧 UK (NHS)", "🇺🇸 USA (CDC / Clinical)", "🇮🇳 India (MoHFW)", "🇨🇳 China (NHC)", "🇨🇦 Canada (Health Canada)"])
with c_g2:
    care_setting = st.selectbox("📍 Eneo la Huduma:", ["Hospitali / Outpatient Clinic", "Zahanati / Kituo cha Afya Kijijini (Rural Health)", "Huduma ya Nyumbani (Rural CHP Mobile Visit)", "Idara ya Dharura (Emergency / Triage)"])
with c_g3:
    lang_choices = {
        "🇰🇪🇹🇿 Kiswahili": "sw",
        "🌍 English": "en",
        "🇺🇬 Luganda": "en",
        "🇳🇬 Hausa": "ha",
        "🇳🇬 Yorùbá": "yo",
        "🇿🇦 isiZulu": "zu",
        "🇨🇦 Français": "fr",
        "🇮🇳 हिन्दी (Hindi)": "hi",
        "🇸🇦 العربية (Arabic)": "ar"
    }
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

tab1, tab2, tab3, tab4 = st.tabs([
    "🎙️ 1. Express Patient Intake & Kamera ya Vidonda",
    "👨‍⚕️ 2. Pre-Arrival Doctor Alert & Uamuzi wa Mwisho",
    "📊 3. Hospital Excel EMR & Historia ya Miaka Mingi",
    "🩺 4. Ushauri wa Daktari & Mgonjwa (Voice & Chat)"
])

with tab1:
    st.subheader("🎙️ Mapokezi ya Haraka (Voice Auto-Intake) & Kamera ya Vidonda")
    st.caption("Mgonjwa anabonyeza na kuzungumza jina na dalili zake (au mhudumu anaandika/anapiga picha kidonda). AI inahifadhi, inachunguza hatari, na inamtumia daktari taarifa kabla mgonjwa hajafika mlangoni.")

    next_op = f"OP-{datetime.now().year}-{len(all_hospital_visits) + 1:04d}"
    p_c1, p_c2, p_c3 = st.columns(3)
    with p_c1:
        pat_op_no = st.text_input("🆔 Namba ya Faili (Auto OP No):", value=next_op)
    with p_c2:
        pat_name_in = st.text_input("👤 Jina la Mgonjwa (au sema kwenye sauti):", placeholder="Mfano: Juma Mwangi")
    with p_c3:
        pat_age_sex = st.text_input("🎂 Umri & Jinsia:", placeholder="Mfano: 34 yrs / Male")

    st.markdown("##### 🎤 Njia ya 1: Mgonjwa Azungumze Moja Kwa Moja (Bonyeza & Sema Jina na Dalili)")
    pat_audio = st.audio_input(f"Gusa hapa uzungumze ({h_lang}) — Sema: 'Jina langu ni..., ninaumwa na...'")
    spoken_intake = ""
    if pat_audio is not None:
        ab = pat_audio.getvalue()
        if st.session_state.get("last_pat_audio") != len(ab):
            st.session_state.last_pat_audio = len(ab)
            try:
                tr = client.audio.transcriptions.create(file=("patient.wav", ab), model="whisper-large-v3-turbo", language=whisper_code, response_format="json")
                spoken_intake = tr.text.strip()
                st.session_state.captured_voice_text = spoken_intake
            except Exception:
                st.warning("🔇 Sijasikia vizuri sauti. Tafadhali rudia au andika hapa chini.")

    pat_symptoms_txt = st.text_area("✍️ Maelezo ya Dalili / Malalamiko ya Mgonjwa:", value=st.session_state.get("captured_voice_text", ""), height=95, placeholder="Andika dalili zote za mgonjwa hapa...")

    st.markdown("##### 📸 Njia ya 2: Kamera ya Kuchunguza Vidonda, Upele, au Dalili za Ngozi (Optional)")
    wound_photo = st.file_uploader("📷 Piga / Pakia Picha ya Kidonda au Sehemu Yenye Tatizo:", type=["jpg", "jpeg", "png", "webp"])

    if st.button("⚡ Changanua Dalili, Tuma Tahadhari Kwa Daktari & Hifadhi Kwenye Foleni", use_container_width=True):
        if not pat_symptoms_txt.strip() and not wound_photo:
            st.warning("⚠️ Tafadhali rekodi sauti, andika dalili, au pakia picha ya kidonda kwanza.")
        else:
            with st.spinner("🧠 AI inachambua dalili za hatari, historia ya nyuma, na kutuma ujumbe kwa daktari..."):
                # Angalia kama mgonjwa ana historia ya nyuma hospitalini (hata miaka 2 iliyopita)
                past_history = [v for v in all_hospital_visits if (pat_name_in.strip() and pat_name_in.lower().strip() in v[3].lower()) or (pat_op_no.strip() in v[2])]
                hist_note = f"Patient has {len(past_history)} previous visit(s). Last visit ({past_history[0][1]}): {past_history[0][6]} -> Doctor Decision: {past_history[0][10]}" if past_history else "First recorded visit in this facility."

                visual_report = "No image uploaded."
                if wound_photo:
                    b64_w = process_img(wound_photo)
                    vis_prompt = f"""
                    You are a Clinical Visual Decision-Support Assistant in {h_country} ({care_setting}). Language: {h_lang}.
                    Patient Symptoms: {pat_symptoms_txt}.
                    CRITICAL MEDICAL & DERMATOLOGY RULES:
                    1. First, explicitly describe the specific visual features observed in the uploaded image (color, borders, swelling, discharge, location, severity) before naming any condition.
                    2. Use careful hedging language ("resembles", "shares characteristics with", "is consistent with"). Never give a definitive diagnosis.
                    3. Provide a differential list of at least THREE distinct possible conditions with brief 1-2 sentence explanations.
                    4. List at least THREE general clinical next steps / diagnostic tests or general treatment options for the doctor to evaluate.
                    5. Explicitly advise double-checking physical medication labels and state that infant dosing or personalized dosing calculations are not provided.
                    Respond clearly in {h_lang}.
                    """
                    for m_id in ["meta-llama/llama-4-scout-17b-16e-instruct", "qwen/qwen3.8-27b", "meta-llama/llama-4-maverick-17b-128e-instruct"]:
                        try:
                            vr = client.chat.completions.create(
                                model=m_id,
                                messages=[{"role": "user", "content": [{"type": "text", "text": vis_prompt}, {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_w}"}}]}],
                                temperature=0.2, max_tokens=1100
                            )
                            visual_report = vr.choices[0].message.content
                            break
                        except Exception:
                            continue

                triage_prompt = f"""
                You are an Emergency & Rural Clinical Triage AI supporting {st.session_state.h_facility} in {h_country} ({care_setting}). Language: {h_lang}.
                Input Name: "{pat_name_in}" | Age/Sex: "{pat_age_sex}" | Patient Symptoms / Voice Transcript: "{pat_symptoms_txt}"
                Past Facility Record: "{hist_note}"
                Visual Skin/Wound Findings: "{visual_report}"

                TASKS:
                1. Extract the patient's full name if spoken in the transcript (if none, use "{pat_name_in or 'Unidentified Patient'}").
                2. Assess Urgency strictly as one of: "🚨 EMERGENCY RED-FLAG (HATARI - DHARURA)", "⚠️ URGENT (HARAKA)", or "✅ ROUTINE (KAWAIDA)".
                3. Identify any Red-Flag danger signs requiring immediate emergency care.
                4. Prepare a concise Pre-Arrival Briefing for the Doctor (suspected differential possibilities—at least 3 possibilities, recommended lab/clinical checks, and rural referral advice if in a rural clinic).
                5. Provide a polite message to the patient in {h_lang} telling them their details are saved and directing them to see the doctor for final confirmation.
                6. Follow strict safety: never prescribe infant doses or personalized drug dosages; remind clinician to verify labels.
                Return ONLY valid JSON:
with tab2:
    st.subheader("👨‍⚕️ Ujumbe wa Kabla ya Mgonjwa Kuingia & Uamuzi wa Mwisho wa Daktari")
    st.caption("Daktari anaona muhtasari wa AI na historia ya mgonjwa kabla hajafika mlangoni, kisha anazungumza au kuandika uamuzi wake wa mwisho.")

    if not waiting_patients:
        st.info("✅ Hakuna mgonjwa anayesubiri kwenye foleni kwa sasa.")
    else:
        q_options = [f"#{v[0]} | {v[3]} ({v[2]}) — {v[7]}" for v in waiting_patients]
        sel_q = st.selectbox("🔔 Chagua Mgonjwa Kwenye Foleni:", q_options)
        sel_idx = q_options.index(sel_q)
        cur_v = waiting_patients[sel_idx]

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
        st.markdown("#### ✍️ Hatua ya Mwisho & Uthibitisho wa Daktari (Clinician Sign-Off)")
        doc_voice = st.audio_input("🎤 Daktari: Zungumza uamuzi wako wa mwisho na dawa (AI itaandika):")
        if doc_voice is not None:
            dab = doc_voice.getvalue()
            if st.session_state.get("last_doc_audio") != len(dab):
                st.session_state.last_doc_audio = len(dab)
                try:
                    dtr = client.audio.transcriptions.create(file=("doc.wav", dab), model="whisper-large-v3-turbo", language=whisper_code, response_format="json")
                    st.session_state.doc_voice_notes = dtr.text.strip()
                except Exception:
                    st.warning("🔇 Sijasikia vizuri sauti ya daktari.")

        final_diagnosis_txt = st.text_area("🩺 Uamuzi wa Mwisho wa Daktari (Confirmed Diagnosis & Clinical Plan):", value=st.session_state.get("doc_voice_notes", ""), height=85)
        final_rx_txt = st.text_area("💊 Dawa / Vipimo / Rufaa (Verify Physical Labels & Standard Guidelines):", height=75)

        if st.button("✅ Thibitisha Uamuzi wa Mwisho & Hifadhi Kwenye Excel ya Hospitali", use_container_width=True):
            if final_diagnosis_txt.strip():
                signed_note = f"[Signed by {st.session_state.h_full_name} ({st.session_state.h_role})]: {final_diagnosis_txt.strip()}"
                complete_doctor_signoff(cur_v[0], st.session_state.h_login_id, signed_note, final_rx_txt.strip())
                st.session_state.doc_voice_notes = ""
                st.success("✅ Rekodi imethibitishwa na daktari na kuhifadhiwa kwenye Excel EMR!")
                st.rerun()
            else:
                st.warning("⚠️ Tafadhali weka uamuzi wa mwisho wa daktari kabla ya kuhifadhi.")

with tab3:
    st.subheader(f"📊 Kumbukumbu za Hospitali Kama Excel ({st.session_state.h_facility})")
    st.caption("Rekodi zote zinahifadhiwa kwa kudumu. Tafuta historia ya mgonjwa hata ya miaka 2 au zaidi iliyopita na pakua Excel (.CSV).")

    search_q = st.text_input("🔍 Tafuta Mgonjwa kwa Jina, OP Number, au Dalili (Historia ya Miaka Yote):", placeholder="Andika jina la mgonjwa au OP-2026-...")
    if not all_hospital_visits:
        st.info("Bado hakuna rekodi za wagonjwa zilizohifadhiwa.")
    else:
        emr_rows = []
        for v in all_hospital_visits:
            emr_rows.append({
                "Visit ID": v[0],
                "Tarehe & Muda": v[1],
                "OP / File No": v[2],
                "Jina la Mgonjwa": v[3],
                "Umri & Jinsia": v[4],
                "Eneo": v[5],
                "Dalili": v[6],
                "Kiwango cha Hatari": v[7],
                "Uamuzi wa Mwisho wa Daktari": v[10],
                "Dawa & Vipimo": v[11],
                "Hali": v[12]
            })
        emr_df = pd.DataFrame(emr_rows)
        if search_q.strip():
            mask = emr_df.apply(lambda row: search_q.lower().strip() in str(row.values).lower(), axis=1)
            emr_df = emr_df[mask]
            st.success(f"🔎 Zimepatikana rekodi **{len(emr_df)}** zinazolingana na '{search_q}'.")

        st.dataframe(emr_df, use_container_width=True)
        st.download_button("📥 Pakua Rekodi Zote za Hospitali Kama Excel (.CSV)", data=emr_df.to_csv(index=False).encode("utf-8"), file_name=f"{st.session_state.h_facility.replace(' ','_')}_Hospital_EMR.csv", mime="text/csv", use_container_width=True)

with tab4:
    st.subheader(f"🩺 Ushauri wa Kliniki (Sikiliza Mgonjwa & Daktari — {h_lang})")
    st.caption("Uliza swali lolote la kitabibu au zungumza na AI. Kama AI haina uhakika wa dawa au ugonjwa, itasema wazi bila kubuni.")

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
                else:
                    st.warning("🔇 Sijasikia vizuri, tafadhali rudia.")
            except Exception:
                st.warning("🔇 Sijasikia vizuri au sauti haikufika.")

    if active_med_q:
        st.session_state.med_chat.append({"role": "user", "content": active_med_q})
        med_sys = f"""
        You are a Clinical Decision-Support AI assisting {st.session_state.h_full_name} ({st.session_state.h_role}) at {st.session_state.h_facility} in {h_country} ({care_setting}).
        Preferred Language: {h_lang}.
        STRICT CLINICAL SAFETY RULES:
        1. Respond strictly based on what the patient or doctor stated. Never invent symptoms or facts.
        2. If you do not know a medication or condition with certainty, explicitly state: "Sijui kwa uhakika kuhusu hilo — linahitaji vipimo rasmi na tathmini ya daktari" (or equivalent in {h_lang}) and NEVER guess.
        3. When discussing possible conditions, always use hedging language and list at least 3 distinct possibilities rather than a single definitive diagnosis.
        4. When discussing treatments, list at least 3 general options, remind the user to verify physical medication labels, and NEVER provide infant dosages or personalized dosage calculations.
        5. Always remind that the doctor makes the final clinical decision.
        Respond fluently in {h_lang}.
        """
        msgs = [{"role": "system", "content": med_sys}] + st.session_state.med_chat[-10:]
        with st.spinner("🩺 AI inachambua kwa umakini..."):
            mr = client.chat.completions.create(model="openai/gpt-oss-120b", messages=msgs, temperature=0.2, max_tokens=1500)
            st.session_state.med_chat.append({"role": "assistant", "content": mr.choices[0].message.content})

    for m in st.session_state.med_chat:
        with st.chat_message(m["role"], avatar="👨‍⚕️" if m["role"] == "user" else "🏥"):
            st.markdown(m["content"])



