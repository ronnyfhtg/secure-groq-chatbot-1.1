import sys
import asyncio

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import os
import re
import io
import hashlib
import urllib.parse
import streamlit as str_lit
from dotenv import load_dotenv
from PIL import Image
from pypdf import PdfReader
import psycopg2
from groq import Groq

load_dotenv()

str_lit.set_page_config(
    page_title="AI Chatbot Secure - Groq Cloud Version",
    page_icon="⚡",
    layout="wide"
)

# ==========================================
# 🔑 PENGAMBILAN KREDENSIAL YANG AMAN & FLEKSIBEL
# ==========================================
DATABASE_URL = None
GROQ_API_KEY = None

# 1. Coba ambil dari Streamlit Secrets (untuk mode Cloud)
try:
    if "DATABASE_URL" in str_lit.secrets:
        DATABASE_URL = str_lit.secrets["DATABASE_URL"]
    if "GROQ_API_KEY" in str_lit.secrets:
        GROQ_API_KEY = str_lit.secrets["GROQ_API_KEY"]
except Exception:
    pass

# 2. Jika masih kosong, coba ambil dari Environment Variables / file .env (untuk mode Lokal)
if not DATABASE_URL:
    DATABASE_URL = os.getenv("DATABASE_URL")

if not GROQ_API_KEY:
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Validasi akhir untuk memastikan kredensial benar-benar terbaca
if not DATABASE_URL or not GROQ_API_KEY:
    str_lit.error("❌ **Konfigurasi Error:** `DATABASE_URL` atau `GROQ_API_KEY` tidak ditemukan!")
    str_lit.markdown("""
    **Cara Memperbaiki:**
    * **Jika di Lokal (Komputer):** Pastikan file `.env` sudah dibuat di folder proyek dengan format yang benar.
    * **Jika di Streamlit Cloud:** Pastikan Anda sudah memasukkan kodenya di menu **Settings > Secrets** pada dashboard Streamlit Cloud dengan format TOML yang benar.
    """)
    str_lit.stop()

# ==========================================
# 🗄️ FUNGSI INTERAKSI DATABASE POSTGRESQL (SUPABASE)
# ==========================================
def get_db_connection():
    try:
        return psycopg2.connect(DATABASE_URL)
    except Exception as e:
        str_lit.error(f"Gagal terhubung ke database PostgreSQL: {e}")
        str_lit.stop()

def hash_password(password: str) -> str:
    SALT = "my_secure_project_salt_2026"
    return hashlib.sha256((password + SALT).encode('utf-8')).hexdigest()

def init_db():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                password_hash TEXT NOT NULL,
                name TEXT NOT NULL,
                role TEXT NOT NULL
            )
        ''')
        cursor.execute("SELECT username FROM users WHERE username = 'admin'")
        if not cursor.fetchone():
            admin_pass = hash_password("admin123")
            cursor.execute("INSERT INTO users (username, password_hash, name, role) VALUES (%s, %s, %s, %s)", 
                           ("admin", admin_pass, "Administrator", "admin"))
        conn.commit()
        cursor.close()
        conn.close()
    except Exception as e:
        str_lit.error(f"Gagal menginisialisasi database PostgreSQL: {e}")

init_db()

def get_user_from_db(username: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT username, password_hash, name, role FROM users WHERE username = %s", (username,))
    row = cursor.fetchone()
    cursor.close()
    conn.close()
    if row:
        return {"username": row[0], "password_hash": row[1], "name": row[2], "role": row[3]}
    return None

def add_user_to_db(username: str, password_raw: str, name: str, role: str = "user") -> bool:
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT username FROM users WHERE username = %s", (username,))
    if cursor.fetchone():
        cursor.close()
        conn.close()
        return False
    hashed_password = hash_password(password_raw)
    cursor.execute(
        "INSERT INTO users (username, password_hash, name, role) VALUES (%s, %s, %s, %s)",
        (username, hashed_password, name, role)
    )
    conn.commit()
    cursor.close()
    conn.close()
    return True

# ==========================================
# 🔒 FUNGSI AUTENTIKASI
# ==========================================
def check_password():
    if "authenticated" not in str_lit.session_state:
        str_lit.session_state.authenticated = False
        str_lit.session_state.current_user = None

    if str_lit.session_state.authenticated:
        return True

    str_lit.markdown("<h2 style='text-align: center;'>🔒 Portal Masuk & Pendaftaran</h2>", unsafe_allow_html=True)
    str_lit.markdown("<p style='text-align: center;'>Silakan masuk atau daftarkan akun baru Anda.</p>", unsafe_allow_html=True)
    
    col1, col2, col3 = str_lit.columns([1, 2, 1])
    with col2:
        tab_login, tab_register = str_lit.tabs(["🔑 Login", "📝 Registrasi Akun Baru"])
        
        with tab_login:
            with str_lit.form("login_form"):
                username_input = str_lit.text_input("Username:").strip().lower()
                password_input = str_lit.text_input("Kata Sandi:", type="password")
                submit_login = str_lit.form_submit_button("Masuk 🚀", use_container_width=True)
                
                if submit_login:
                    if not username_input or not password_input:
                        str_lit.warning("⚠️ Silakan isi username dan kata sandi.")
                    else:
                        user_info = get_user_from_db(username_input)
                        if user_info and hash_password(password_input) == user_info["password_hash"]:
                            str_lit.session_state.authenticated = True
                            str_lit.session_state.current_user = user_info
                            str_lit.success(f"Selamat datang, {user_info['name']}!")
                            str_lit.rerun()
                        else:
                            str_lit.error("❌ Username atau kata sandi salah!")

        with tab_register:
            with str_lit.form("register_form"):
                new_name = str_lit.text_input("Nama Lengkap:")
                new_username = str_lit.text_input("Username Baru:").strip().lower()
                new_password = str_lit.text_input("Kata Sandi Baru:", type="password")
                confirm_password = str_lit.text_input("Konfirmasi Kata Sandi:", type="password")
                submit_register = str_lit.form_submit_button("Daftar Akun ✍️", use_container_width=True)
                
                if submit_register:
                    if not new_name or not new_username or not new_password:
                        str_lit.error("❌ Semua kolom wajib diisi!")
                    elif new_password != confirm_password:
                        str_lit.error("❌ Konfirmasi kata sandi tidak cocok!")
                    elif len(new_password) < 6:
                        str_lit.warning("⚠️ Kata sandi minimal harus 6 karakter.")
                    else:
                        success = add_user_to_db(new_username, new_password, new_name, "user")
                        if success:
                            str_lit.success("✅ Akun berhasil dibuat! Silakan pindah ke tab 'Login'.")
                        else:
                            str_lit.error("❌ Username sudah terpakai.")
    return False

if not check_password():
    str_lit.stop()

# ==========================================
# APLIKASI UTAMA (GROQ API)
# ==========================================
str_lit.title("⚡ Chatbot Super Cepat (Powered by Groq)")
str_lit.caption("Dikembangkan dengan Python, Streamlit, PostgreSQL (Supabase), dan Groq SDK")

@str_lit.cache_resource
def get_groq_client(api_key: str):
    return Groq(api_key=api_key)

client = get_groq_client(GROQ_API_KEY)

PERSONA_PRESETS = {
    "🤖 Asisten Umum": "Kamu adalah asisten AI yang ramah, sopan, dan membantu menjawab berbagai pertanyaan.",
    "💻 Pakar Koding / Developer": "Kamu adalah senior software engineer berpengalaman. Berikan penjelasan teknis yang rinci dan solutif.",
    "📐 Pakar Matematika": "Kamu adalah pakar matematika. Bantu menyelesaikan soal-soal matematika langkah demi langkah.",
    "🌐 Penerjemah (Indo-English)": "Kamu adalah penerjemah profesional.",
    "✍️ Custom Persona": ""
}

# ==========================================
# FUNGSI PEMBANTU
# ==========================================
def sanitize_text_with_detection(text: str):
    if not text:
        return "", 0
    sanitized_text = text
    patterns = [
        r'\b\d{18}\b', r'\b\d{16}\b', r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
        r'(\+62|0)8[1-9][0-9]{6,10}', r'\b(?:\d[ -]*?){13,19}\b'
    ]
    redaction_count = sum(len(re.findall(p, sanitized_text, flags=re.IGNORECASE)) for p in patterns)
    
    sanitized_text = re.sub(r'\b\d{18}\b', '[NIP DISAMARKAN]', sanitized_text)
    sanitized_text = re.sub(r'\b\d{16}\b', '[NIK DISAMARKAN]', sanitized_text)
    sanitized_text = re.sub(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[EMAIL DISAMARKAN]', sanitized_text)
    sanitized_text = re.sub(r'(\+62|0)8[1-9][0-9]{6,10}', '[NOMOR_TELEPON DISAMARKAN]', sanitized_text)
    sanitized_text = re.sub(r'\b(?:\d[ -]*?){13,19}\b', '[KARTU_KREDIT DISAMARKAN]', sanitized_text)
    
    return sanitized_text, redaction_count

def generate_image_url(prompt: str) -> str:
    encoded_prompt = urllib.parse.quote(prompt)
    return f"https://image.pollinations.ai/prompt/{encoded_prompt}?width=1024&height=1024&nologo=true"

def extract_text_from_pdf(pdf_file):
    pdf_reader = PdfReader(pdf_file)
    extracted_text = ""
    for page in pdf_reader.pages:
        text = page.extract_text()
        if text:
            extracted_text += text + "\n"
    return extracted_text

if "messages" not in str_lit.session_state:
    str_lit.session_state.messages = []

def convert_chat_to_markdown():
    chat_export = "# Riwayat Percakapan Groq AI\n\n"
    for msg in str_lit.session_state.messages:
        role_name = "👤 Pengguna" if msg["role"] == "user" else "🤖 AI"
        chat_export += f"### {role_name}:\n{msg['content']}\n\n---\n\n"
    return chat_export

# ==========================================
# SIDEBAR
# ==========================================
with str_lit.sidebar:
    current_user = str_lit.session_state.current_user
    str_lit.info(f"👤 **Pengguna:** {current_user['name']}\n\n🔑 **Role:** `{current_user['role'].upper()}`")
    
    if str_lit.button("🚪 Logout / Keluar", use_container_width=True):
        str_lit.session_state.authenticated = False
        str_lit.session_state.current_user = None
        str_lit.rerun()

    str_lit.divider()
    str_lit.header("⚙️ Pengaturan Model Groq")
    
    model_options = ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]
    selected_model = str_lit.selectbox("Pilih Model Groq:", model_options, index=0)
    temperature = str_lit.slider("🌡️ Temperatur:", 0.0, 1.0, 0.7, 0.1)
    
    str_lit.divider()
    str_lit.subheader("📄 Unggah Dokumen / Gambar")
    uploaded_file = str_lit.file_uploader("Unggah berkas (.pdf, .txt, .png, .jpg, .jpeg):", type=["pdf", "txt", "md", "png", "jpg", "jpeg"])
    
    file_content = ""
    loaded_image = None
    
    if uploaded_file is not None:
        file_ext = uploaded_file.name.split(".")[-1].lower()
        if file_ext in ["png", "jpg", "jpeg"]:
            loaded_image = Image.open(uploaded_file)
            str_lit.image(loaded_image, caption="Gambar Terunggah", use_container_width=True)
        else:
            try:
                if file_ext == "pdf":
                    raw_text = extract_text_from_pdf(uploaded_file)
                else:
                    raw_text = uploaded_file.read().decode("utf-8")
                file_content, doc_redact_count = sanitize_text_with_detection(raw_text)
                str_lit.success(f"✅ Berkas '{uploaded_file.name}' dimuat.")
            except Exception as e:
                str_lit.error(f"Gagal membaca berkas: {e}")

    str_lit.divider()
    str_lit.subheader("🎭 Peran / Persona AI")
    preset_choice = str_lit.selectbox("Pilih Template Peran:", list(PERSONA_PRESETS.keys()))
    custom_system_prompt = str_lit.text_area("System Prompt:", value=PERSONA_PRESETS[preset_choice], height=100)
    
    str_lit.divider()
    chat_file_data = convert_chat_to_markdown()
    str_lit.download_button("📄 Unduh Riwayat (.md)", chat_file_data, file_name="riwayat_chat.md", mime="text/markdown", use_container_width=True)
    
    if str_lit.button("🗑️ Reset Percakapan", use_container_width=True):
        str_lit.session_state.messages = []
        str_lit.rerun()

# ==========================================
# AREA CHATBOT & LOGIKA PERCAKAPAN GROQ
# ==========================================

for message in str_lit.session_state.messages:
    with str_lit.chat_message(message["role"]):
        str_lit.markdown(message["content"])
        if "image_url" in message:
            str_lit.image(message["image_url"], caption="🎨 Hasil Generasi Gambar AI")

if prompt := str_lit.chat_input("Ketik pesan atau instruksi pembuatan gambar..."):
    clean_user_prompt, prompt_redact_count = sanitize_text_with_detection(prompt)

    if prompt_redact_count > 0:
        str_lit.toast("⚠️ Data sensitif terdeteksi & disamarkan!", icon="🛡️")

    draw_keywords = ["gambarkan", "buatkan gambar", "lukiskan", "draw", "generate image", "buat gambar"]
    is_draw_request = any(kw in clean_user_prompt.lower() for kw in draw_keywords)

    with str_lit.chat_message("user"):
        str_lit.markdown(clean_user_prompt)

    if is_draw_request:
        str_lit.session_state.messages.append({"role": "user", "content": clean_user_prompt})
        with str_lit.chat_message("assistant"):
            with str_lit.spinner("🎨 Sedang menggambar..."):
                img_url = generate_image_url(clean_user_prompt)
                str_lit.image(img_url, caption=f"Hasil gambar untuk: {clean_user_prompt}")
                response_text = f"Berikut adalah gambar yang dihasilkan berdasarkan permintaan Anda: *'{clean_user_prompt}'*."
                str_lit.session_state.messages.append({
                    "role": "assistant", 
                    "content": response_text,
                    "image_url": img_url
                })
        str_lit.rerun()

    else:
        str_lit.session_state.messages.append({"role": "user", "content": clean_user_prompt})

        with str_lit.chat_message("assistant"):
            try:
                formatted_messages = []
                if custom_system_prompt:
                    formatted_messages.append({"role": "system", "content": custom_system_prompt})

                for msg in str_lit.session_state.messages[-11:-1]:
                    formatted_messages.append({"role": msg["role"], "content": msg["content"]})

                current_prompt_text = clean_user_prompt
                if file_content:
                    current_prompt_text = f"--- DOKUMEN ---\n{file_content}\n--- PERTANYAAN ---\n{clean_user_prompt}"

                formatted_messages.append({"role": "user", "content": current_prompt_text})

                response_stream = client.chat.completions.create(
                    model=selected_model,
                    messages=formatted_messages,
                    temperature=temperature,
                    stream=True
                )

                def stream_generator():
                    for chunk in response_stream:
                        if chunk.choices[0].delta.content:
                            yield chunk.choices[0].delta.content

                full_response = str_lit.write_stream(stream_generator())
                str_lit.session_state.messages.append({"role": "assistant", "content": full_response})
                str_lit.rerun()

            except Exception as e:
                str_lit.error(f"Terjadi kesalahan pada Groq API: {e}")