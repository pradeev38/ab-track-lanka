import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
import random

# --- Page Config ---
st.set_page_config(page_title="AB-Track Lanka", layout="wide", page_icon="💊")
st.title("💊 AB-Track Lanka: Antibiotic Monitoring System")

# --- Database Functions ---
def get_db_connection():
    conn = sqlite3.connect('ab_track.db')
    conn.row_factory = sqlite3.Row
    return conn

@st.cache_resource
def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    # Patients Table
    c.execute('''CREATE TABLE IF NOT EXISTS patients
                 (nic TEXT PRIMARY KEY, name TEXT, age INTEGER, gender TEXT, phone TEXT, address TEXT)''')
    
    # Prescriptions Table
    c.execute('''CREATE TABLE IF NOT EXISTS prescriptions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  nic TEXT, diagnosis TEXT, antibiotic TEXT, brand_name TEXT,
                  dose TEXT, frequency TEXT, duration TEXT, 
                  doctor_name TEXT, hospital TEXT, date TEXT, 
                  dispensed TEXT,
                  prescribed_by_email TEXT,
                  timestamp TEXT)''')
    
    # Multi-Image Table
    c.execute('''CREATE TABLE IF NOT EXISTS prescription_images
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  prescription_id INTEGER,
                  image_data BLOB)''')
    
    # User Management Table
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (email TEXT PRIMARY KEY, name TEXT, password TEXT, role TEXT, status TEXT)''')
    
    # Inserting Sample Patients
    c.execute("INSERT OR IGNORE INTO patients VALUES ('199912345678', 'Vithusha', 27, 'Female', '0771234567', 'Wellawatte, Colombo')")
    c.execute("INSERT OR IGNORE INTO patients VALUES ('199901610913', 'Sample Patient', 30, 'Male', '0719876543', 'Galle Road, Colombo')")
    
    conn.commit()
    conn.close()

init_db()

# --- Login Session State ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.user_role = None
    st.session_state.username = ""
    st.session_state.user_email = ""

# --- File Uploader Key & State Management ---
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0

if "uploaded_images_buffer" not in st.session_state:
    st.session_state.uploaded_images_buffer = []

# Toggle View State for History Images (Doctor Portal)
if "active_view_prescription_id" not in st.session_state:
    st.session_state.active_view_prescription_id = None

# Toggle View State for Admin Audit Logs (Admin Portal)
if "admin_active_view_id" not in st.session_state:
    st.session_state.admin_active_view_id = None

# --- Login Function ---
def login_user(username_or_email, password):
    old_credentials = {
        "doctor": {"password": "doc123", "role": "Doctor", "name": "Default Doctor"},
        "pharmacy": {"password": "ph123", "role": "Pharmacist", "name": "Default Pharmacist"},
        "admin": {"password": "admin123", "role": "Admin", "name": "System Admin"}
    }
    
    if username_or_email in old_credentials and old_credentials[username_or_email]["password"] == password:
        st.session_state.logged_in = True
        st.session_state.user_role = old_credentials[username_or_email]["role"]
        st.session_state.username = old_credentials[username_or_email]["name"]
        st.session_state.user_email = username_or_email
        st.success(f"🔓 Welcome {st.session_state.username} ({st.session_state.user_role})")
        st.rerun()
        return

    conn = get_db_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE email = ? AND password = ? AND status = 'Active'", (username_or_email, password))
    user = c.fetchone()
    conn.close()
    
    if user:
        st.session_state.logged_in = True
        st.session_state.user_role = user['role']
        st.session_state.username = user['name']
        st.session_state.user_email = user['email']
        st.success(f"🔓 Welcome {user['name']} ({user['role']})")
        st.rerun()
    else:
        st.error("❌ Invalid Credentials or Account Inactive")

def logout_user():
    st.session_state.logged_in = False
    st.session_state.user_role = None
    st.session_state.username = ""
    st.session_state.user_email = ""
    st.session_state.uploaded_images_buffer = []
    st.session_state.active_view_prescription_id = None
    st.session_state.admin_active_view_id = None
    st.rerun()

# --- App Flow Control ---
if not st.session_state.logged_in:
    st.subheader("🔐 Secure User Authentication")
    with st.form("login_form", clear_on_submit=False):
        username = st.text_input("Username or Email", placeholder="doctor OR doctor_name@gmail.com")
        password = st.text_input("Password", type="password")
        login_btn = st.form_submit_button("Sign In")
        if login_btn:
            login_user(username.lower().strip(), password)
else:
    st.sidebar.markdown(f"### 👤 Active User: **{st.session_state.username}**")
    st.sidebar.markdown(f"**Role:** {st.session_state.user_role}")
    if st.sidebar.button("Log Out"):
        logout_user()
    st.sidebar.markdown("---")

    # 1. DOCTOR PORTAL
    if st.session_state.user_role in ["Doctor", "Nurse"]:
        st.subheader(f"🔍 {st.session_state.user_role} Portal: Patient History & Entry")
        nic_input = st.text_input("Enter Patient NIC Number", value="", placeholder="e.g., 199912345678")
        
        if nic_input:
            conn = get_db_connection()
            c = conn.cursor()
            c.execute("SELECT * FROM patients WHERE nic = ?", (nic_input,))
            patient = c.fetchone()
            
            if patient:
                st.markdown(f"### 👤 Patient Profile: **{patient['name']}**")
                st.markdown(f"**Age:** {patient['age']} | **Gender:** {patient['gender']} | **Mobile:** {patient['phone']} | **Address:** {patient['address']}")
                
                c.execute("SELECT id, date, diagnosis, antibiotic, brand_name, dose, duration, doctor_name, timestamp FROM prescriptions WHERE nic = ? ORDER BY date DESC", (nic_input,))
                history_rows = c.fetchall()
                
                today = datetime.today()
                thirty_days_ago = today - timedelta(days=30)
                recent_count = 0
                for row in history_rows:
                    try:
                        prescription_date = datetime.strptime(row['date'], "%Y-%m-%d")
                        if prescription_date >= thirty_days_ago:
                            recent_count += 1
                    except:
                        pass
                if recent_count >= 2:
                    st.error(f"⚠️ **Warning: Patient has already received {recent_count} antibiotic courses within 30 days!**")
                
                # --- 📜 Row-By-Row Historical Toggle Viewer ---
                st.write("### 📜 Longitudinal Antibiotic History & Digital Copy Viewer")
                if history_rows:
                    col_h1, col_h2, col_h3, col_h4, col_h5, col_h6, col_h7, col_h8 = st.columns([1, 1.5, 2, 2, 1.5, 1, 1.5, 1.5])
                    with col_h1: st.markdown("**ID / Action**")
                    with col_h2: st.markdown("**Date**")
                    with col_h3: st.markdown("**Diagnosis**")
                    with col_h4: st.markdown("**Antibiotic Generic**")
                    with col_h5: st.markdown("**Brand Name**")
                    with col_h6: st.markdown("**Dose**")
                    with col_h7: st.markdown("**Doctor**")
                    with col_h8: st.markdown("**Logged Timestamp**")
                    st.markdown("<hr style='margin:0px; padding:0px; margin-bottom:10px;'/>", unsafe_allow_html=True)
                    
                    for row in history_rows:
                        pid = row['id']
                        col_r1, col_r2, col_r3, col_r4, col_r5, col_r6, col_r7, col_r8 = st.columns([1, 1.5, 2, 2, 1.5, 1, 1.5, 1.5])
                        
                        with col_r1:
                            if st.button(f"👁️ #{pid}", key=f"btn_view_{pid}", use_container_width=True):
                                if st.session_state.active_view_prescription_id == pid:
                                    st.session_state.active_view_prescription_id = None
                                else:
                                    st.session_state.active_view_prescription_id = pid
                                st.rerun()
                                
                        with col_r2: st.write(row['date'])
                        with col_r3: st.write(row['diagnosis'])
                        with col_r4: st.write(row['antibiotic'])
                        with col_r5: st.write(row['brand_name'])
                        with col_r6: st.write(row['dose'])
                        with col_r7: st.write(row['doctor_name'])
                        with col_r8: st.write(row['timestamp'])
                        
                        if st.session_state.active_view_prescription_id == pid:
                            with st.container():
                                st.markdown(f"<div style='background-color:#f0f2f6; padding:15px; border-radius:5px; margin-top:5px; margin-bottom:10px;'>", unsafe_allow_html=True)
                                c.execute("SELECT image_data FROM prescription_images WHERE prescription_id = ?", (pid,))
                                img_rows = c.fetchall()
                                if img_rows:
                                    st.markdown(f"#### 📸 Attached Prescription Copies for Entry ID: **#{pid}**")
                                    img_cols = st.columns(len(img_rows))
                                    for idx, img_r in enumerate(img_rows):
                                        with img_cols[idx]:
                                            st.image(img_r['image_data'], caption=f"Page {idx+1}", use_container_width=True)
                                else:
                                    st.info("No attachments available for this historical record.")
                                st.markdown("</div>", unsafe_allow_html=True)
                                
                        st.markdown("<hr style='margin:4px; padding:0px;'/>", unsafe_allow_html=True)
                else:
                    st.info("No previous records found.")
                    
                st.markdown("---")
                
                # --- ✍️ New Entry Section ---
                st.write("### ✍️ New Antibiotic Entry & Handwritten Multi-Upload Verification")
                st.markdown("### 📸 Live Image Upload Box")
                
                uploaded_files = st.file_uploader(
                    "Upload Scanned Pages/Photos of Handwritten Prescription", 
                    type=["png", "jpg", "jpeg"], 
                    accept_multiple_files=True, 
                    key=f"multi_uploader_{st.session_state.uploader_key}"
                )
                
                if uploaded_files:
                    st.session_state.uploaded_images_buffer = []
                    for f in uploaded_files:
                        file_bytes = f.read()
                        st.session_state.uploaded_images_buffer.append({"name": f.name, "data": file_bytes})
                
                if st.session_state.uploaded_images_buffer:
                    st.markdown("#### 🔍 Doctor's Verification Screen:")
                    for idx, img_item in enumerate(st.session_state.uploaded_images_buffer):
                        img_col, btn_col = st.columns([4, 1])
                        with img_col:
                            st.image(img_item['data'], caption=f"📄 Selected File: {img_item['name']}", width=250)
                        with btn_col:
                            st.write("") ; st.write("")
                            if st.button(f"❌ Cancel/Remove File", key=f"del_{idx}"):
                                st.session_state.uploaded_images_buffer = []
                                st.session_state.uploader_key += 1
                                st.rerun()
                                
                st.markdown("---")
                
                with st.form("new_entry_form", clear_on_submit=True):
                    col1, col2 = st.columns(2)
                    with col1:
                        diagnosis = st.text_input("Diagnosis", key="diag")
                        antibiotic = st.text_input("Antibiotic Generic Name", key="anti")
                        brand_name = st.text_input("Brand Name", key="brand")
                        dose = st.text_input("Dose", key="dose_val")
                    with col2:
                        frequency = st.text_input("Frequency", key="freq")
                        duration = st.text_input("Duration", key="dur")
                        doctor_name = st.text_input("Prescriber Name", value=st.session_state.username, key="doc_f")
                        hospital = st.text_input("Hospital/Clinic", key="hosp")
                    
                    save_btn = st.form_submit_button("💾 Validate & Upload Entire Prescription Profile to Central Registry", type="primary")
                    
                    if save_btn:
                        if not st.session_state.uploaded_images_buffer:
                            st.error("❌ Mandatory Rule Violation: You MUST upload at least ONE image!")
                        elif not diagnosis or not antibiotic:
                            st.warning("Please fill in Diagnosis and Antibiotic Generic Name.")
                        else:
                            current_date = datetime.today().strftime('%Y-%m-%d')
                            current_timestamp = datetime.today().strftime('%Y-%m-%d %H:%M:%S')
                            
                            c.execute("""INSERT INTO prescriptions (nic, diagnosis, antibiotic, brand_name, dose, frequency, duration, doctor_name, hospital, date, dispensed, prescribed_by_email, timestamp) 
                                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'No', ?, ?)""",
                                      (nic_input, diagnosis, antibiotic, brand_name, dose, frequency, duration, doctor_name, hospital, current_date, st.session_state.user_email, current_timestamp))
                            
                            new_prescription_id = c.lastrowid
                            for img_item in st.session_state.uploaded_images_buffer:
                                c.execute("INSERT INTO prescription_images (prescription_id, image_data) VALUES (?, ?)", (new_prescription_id, img_item['data']))
                            
                            conn.commit()
                            
                            st.session_state.uploaded_images_buffer = []
                            st.session_state.uploader_key += 1
                            st.session_state.active_view_prescription_id = None
                            
                            st.success(f"🎉 Successfully Verified under ID: {new_prescription_id}")
                            st.rerun()
            else:
                st.error(f"❌ Patient NIC '{nic_input}' not found in the national registry database.")
                st.write("### 🆕 Register New Patient Profile")
                
                with st.form("registration_form", clear_on_submit=False):
                    new_name = st.text_input("Full Name", placeholder="e.g., Perera Silva")
                    col_reg1, col_reg2 = st.columns(2)
                    with col_reg1:
                        new_age = st.number_input("Age", min_value=1, max_value=120, value=30)
                        new_phone = st.text_input("Mobile Number", placeholder="e.g., 077XXXXXXX")
                    with col_reg2:
                        new_gender = st.selectbox("Gender", ["Male", "Female", "Other"])
                        new_address = st.text_input("Home Address", placeholder="e.g., No 15, Galle Road, Colombo")
                        
                    register_btn = st.form_submit_button("Register New Patient Profile")
                    if register_btn:
                        if new_name and new_phone:
                            c.execute("INSERT INTO patients VALUES (?, ?, ?, ?, ?, ?)", (nic_input, new_name, new_age, new_gender, new_phone, new_address))
                            conn.commit()
                            st.success(f"👤 Patient '{new_name}' successfully registered!")
                            st.rerun()
                        elif not new_phone:
                            st.warning("Please enter a Mobile Number.")
                        else:
                            st.warning("Please enter the patient's full name.")
            conn.close()
        else:
            st.info("💡 Please enter a Patient NIC number above to view profile and history.")

    # 2. PHARMACIST PORTAL
    elif st.session_state.user_role in ["Pharmacist", "Pharmacy"]:
        st.subheader("🏪 Pharmacy Verification Module")
        nic_input = st.text_input("Enter Patient NIC for Verification", value="", placeholder="e.g., 199912345678")
        
        if nic_input:
            conn = get_db_connection()
            c = conn.cursor()
            c.execute("SELECT * FROM patients WHERE nic = ?", (nic_input,))
            pt_detail = c.fetchone()
            
            c.execute("SELECT id, date, antibiotic, brand_name, dose, duration, doctor_name, dispensed FROM prescriptions WHERE nic = ? AND dispensed = 'No' ORDER BY id DESC", (nic_input,))
            pending_prescriptions = c.fetchall()
            
            if pending_prescriptions:
                if pt_detail:
                    st.markdown(f"### 👤 Patient: **{pt_detail['name']}** | 📞 **Contact:** {pt_detail['phone']}")
                    st.markdown(f"🏠 **Address:** {pt_detail['address']}")
                st.warning(f"Found {len(pending_prescriptions)} pending prescription(s):")
                
                select_ph_id = st.selectbox("Choose ID to Cross-check", [p['id'] for p in pending_prescriptions])
                if select_ph_id:
                    c.execute("SELECT image_data FROM prescription_images WHERE prescription_id = ?", (select_ph_id,))
                    p_imgs = c.fetchall()
                    if p_imgs:
                        p_cols = st.columns(len(p_imgs))
                        for idx, pi in enumerate(p_imgs):
                            with p_cols[idx]:
                                st.image(pi['image_data'], use_container_width=True)
                
                st.markdown("---")
                for p in pending_prescriptions:
                    st.write(f"**Drug:** {p['antibiotic']} | **By:** {p['doctor_name']}")
                    if st.button(f"Mark as Dispensed (ID: {p['id']})", key=p['id']):
                        c.execute("UPDATE prescriptions SET dispensed = 'Yes' WHERE id = ?", (p['id'],))
                        conn.commit()
                        st.success("💊 Medicine issued successfully!")
                        st.rerun()
            else:
                st.info("No pending antibiotic prescriptions found.")
            conn.close()

    # 3. ADMIN PORTAL
    elif st.session_state.user_role == "Admin":
        st.subheader("📊 Admin Command & Control Centre")
        tab1, tab2, tab3 = st.tabs(["📈 National Analytics Dashboard", "👥 Staff Management", "📜 🔎 System Audit Logs & Multiple Image Inspection"])
        
        conn = get_db_connection()
        c = conn.cursor()
        
        with tab1:
            c.execute("SELECT COUNT(*) FROM prescriptions")
            total_presc = c.fetchone()[0]
            st.metric("Total System Records Uploaded", total_presc)
            
        with tab2:
            st.write("### ➕ Add New Hospital Staff Account")
            with st.form("add_new_staff_form", clear_on_submit=True):
                col_s1, col_s2 = st.columns(2)
                with col_s1:
                    staff_name = st.text_input("Staff Full Name", placeholder="e.g., Dr. Arul Kumar")
                    staff_email = st.text_input("Email Address (Login ID)", placeholder="e.g., arul@gmail.com")
                with col_s2:
                    staff_password = st.text_input("Login Password", type="password", placeholder="Password")
                    staff_role = st.selectbox("System Role / Privilege", ["Doctor", "Pharmacist", "Nurse", "Admin"])
                
                submit_staff = st.form_submit_button("💼 Register & Activate Staff Account")
                if submit_staff:
                    if staff_name and staff_email and staff_password:
                        try:
                            c.execute("INSERT INTO users VALUES (?, ?, ?, ?, 'Active')", (staff_email.lower().strip(), staff_name.strip(), staff_password, staff_role))
                            conn.commit()
                            st.success(f"🎉 Success! Account created for {staff_name} ({staff_role}).")
                            st.rerun()
                        except sqlite3.IntegrityError:
                            st.error(f"❌ Error: Email '{staff_email}' already exists!")
                    else:
                        st.warning("⚠️ Warning: Please fill in all fields.")
                        
            st.markdown("---")
            st.write("### 👥 Manage Registered System Users & Actions")
            c.execute("SELECT email, name, role, status FROM users")
            user_rows = c.fetchall()
            
            if user_rows:
                for row in user_rows:
                    u_email = row['email']
                    u_name = row['name']
                    u_role = row['role']
                    col_info, col_action = st.columns([4, 1])
                    with col_info:
                        st.markdown(f"👤 **{u_name}** ({u_role}) — ✉️ *{u_email}*")
                    with col_action:
                        if u_email == st.session_state.user_email:
                            st.write("🔒 *Current User*")
                        else:
                            if st.button(f"❌ Delete", key=f"del_user_{u_email}", type="secondary"):
                                c.execute("DELETE FROM users WHERE email = ?", (u_email,))
                                conn.commit()
                                st.success(f"🗑️ Account '{u_email}' removed successfully!")
                                st.rerun()
            else:
                st.info("No sub-staff accounts registered yet.")
            
        with tab3:
            st.write("### 🕵️‍♂️ Advanced Audit Logs & Image Inspection")
            c.execute("SELECT id, timestamp, prescribed_by_email, doctor_name, nic, antibiotic, brand_name FROM prescriptions ORDER BY timestamp DESC")
            audit_rows = c.fetchall()
            
            if audit_rows:
                col_ad1, col_ad2, col_ad3, col_ad4, col_ad5, col_ad6, col_ad7 = st.columns([1, 1.5, 2, 1.5, 1.5, 1.5, 1.5])
                with col_ad1: st.markdown("**ID / View**")
                with col_ad2: st.markdown("**Timestamp**")
                with col_ad3: st.markdown("**Account Email**")
                with col_ad4: st.markdown("**Doctor Name**")
                with col_ad5: st.markdown("**Patient NIC**")
                with col_ad6: st.markdown("**Antibiotic**")
                with col_ad7: st.markdown("**Brand Name**")
                st.markdown("<hr style='margin:0px; padding:0px; margin-bottom:10px;'/>", unsafe_allow_html=True)
                
                for row in audit_rows:
                    admin_id = row['id']
                    col_ar1, col_ar2, col_ar3, col_ar4, col_ar5, col_ar6, col_ar7 = st.columns([1, 1.5, 2, 1.5, 1.5, 1.5, 1.5])
                    
                    with col_ar1:
                        if st.button(f"👁️ #{admin_id}", key=f"adm_view_{admin_id}", use_container_width=True):
                            if st.session_state.admin_active_view_id == admin_id:
                                st.session_state.admin_active_view_id = None
                            else:
                                st.session_state.admin_active_view_id = admin_id
                            st.rerun()
                            
                    with col_ar2: st.write(row['timestamp'])
                    with col_ar3: st.write(row['prescribed_by_email'])
                    with col_ar4: st.write(row['doctor_name'])
                    with col_ar5: st.write(row['nic'])
                    with col_ar6: st.write(row['antibiotic'])
                    with col_ar7: st.write(row['brand_name'])
                    
                    if st.session_state.admin_active_view_id == admin_id:
                        with st.container():
                            st.markdown(f"<div style='background-color:#f0f2f6; padding:15px; border-radius:5px; margin-top:5px; margin-bottom:10px;'>", unsafe_allow_html=True)
                            c.execute("SELECT image_data FROM prescription_images WHERE prescription_id = ?", (admin_id,))
                            all_imgs = c.fetchall()
                            if all_imgs:
                                st.markdown(f"#### 📸 Verified Prescription Copies for Audit ID: **#{admin_id}**")
                                adm_cols = st.columns(len(all_imgs))
                                for idx, ai in enumerate(all_imgs):
                                    with adm_cols[idx]:
                                        st.image(ai['image_data'], caption=f"Attachment {idx+1}", use_container_width=True)
                            else:
                                st.info("No prescription images found for this logged record.")
                            st.markdown("</div>", unsafe_allow_html=True)
                            
                    st.markdown("<hr style='margin:4px; padding:0px;'/>", unsafe_allow_html=True)
            else:
                st.info("No logs available.")
        conn.close()