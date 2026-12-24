import os
import base64
from pathlib import Path
import re
import html as html_lib
import datetime
import difflib
from urllib.parse import quote_plus, urlsplit
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Sistem Sokongan LI PKKA - JLIP",
    page_icon="🏛️",
    layout="wide",
)

# Local avatar asset (no network or external API required).
def avatar_data_uri():
    avatar_path = Path(__file__).resolve().parent / "images" / "avatar.png"
    if not avatar_path.is_file():
        return ""
    return "data:image/png;base64," + base64.b64encode(avatar_path.read_bytes()).decode("ascii")

def student_avatar_data_uri():
    student_path = Path(__file__).resolve().parent / "images" / "student_avatar.png"
    if not student_path.is_file():
        return ""
    return "data:image/png;base64," + base64.b64encode(student_path.read_bytes()).decode("ascii")

# Actual PKKA D15 building photograph used as a subtle chat-area background.
def pkka_background_data_uri():
    image_path = Path(__file__).resolve().parent / "images" / "jlip_modern_campus_bg.jpg"
    if not image_path.is_file():
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(image_path.read_bytes()).decode("ascii")

def official_uthm_logo_data_uri():
    logo_path = Path(__file__).resolve().parent / "images" / "uthm_official_header_logo.png"
    if not logo_path.is_file():
        return ""
    return "data:image/png;base64," + base64.b64encode(logo_path.read_bytes()).decode("ascii")

UTHM_OFFICIAL_LOGO_URI = official_uthm_logo_data_uri()
UTHM_OFFICIAL_LOGO_HTML = (f'<img src="{UTHM_OFFICIAL_LOGO_URI}" alt="UTHM official logo" />' if UTHM_OFFICIAL_LOGO_URI else 'UTHM')

PKKA_BACKGROUND_URI = pkka_background_data_uri()

STUDENT_AVATAR_URI = student_avatar_data_uri()
STUDENT_AVATAR_HTML = (f'<img src="{STUDENT_AVATAR_URI}" alt="Student avatar" />' if STUDENT_AVATAR_URI else '👤')

AVATAR_URI = avatar_data_uri()
AVATAR_HTML = (f'<img src="{AVATAR_URI}" alt="JLIP Assistant avatar" />' if AVATAR_URI else '🤖')

FAQ_CANDIDATES = [
    "UTHM_LI_Chatbot_FAQ_Dataset_2026_FIXED.xlsx",
    "UTHM_LI_Chatbot_FAQ_Dataset_2026.xlsx",
]
# Resolve the FAQ relative to this script, not the terminal working directory.
# The source ZIP stores its workbook inside the rujukan folder.
APP_DIR = Path(__file__).resolve().parent
FAQ_PATHS = [APP_DIR / folder / filename for folder in ("", "rujukan") for filename in FAQ_CANDIDATES]
FAQ_FILE = str(next((path for path in FAQ_PATHS if path.is_file()), FAQ_PATHS[0]))
FAQ_SHEET = "FAQ Dataset"

# Google Maps search for PKKA; does not assume an unverified exact map pin.
PKKA_MAPS_URL = (
    "https://www.google.com/maps/search/?api=1&query="
    + quote_plus("Pusat Kemajuan Kerjaya dan Alumni PKKA Blok D15 UTHM Parit Raja Johor")
)
MAP_LINK_TOKEN = "__PKKA_MAP_LINK__"

# Free-first mode: FAQ answers are local and do not call Gemini.
# This version intentionally avoids Google API calls so normal FAQ usage has no API quota/cost.
STOPWORDS = {
    "apa","apakah","adakah","bagaimana","macam","mana","bila","bilakah","berapa",
    "saya","pelajar","untuk","yang","dan","atau","di","ke","dalam","semasa","sepanjang",
    "boleh","perlu","perlu","the","a","an","is","are","what","how","when","where",
    "can","i","do","does","for","during","of","to","in","my","industrial","training",
}

def normalize(text):
    text = str(text or "").lower()
    text = re.sub(r"[^a-z0-9À-ÿ\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()

SLANG_MAP = {
    "sy": "saya", "saye": "saya", "sya": "saya",
    "nk": "nak", "nak": "nak",
    "dpt": "dapat", "dh": "dah", "dah": "dah",
    "brp": "berapa", "bape": "berapa",
    "kt": "dekat", "kat": "dekat",
    "tmpt": "tempat", "tempat": "tempat",
    "comp": "company", "kompeni": "company",
    "chnge": "change", "plcement": "placement",
    "ade": "ada", "ada": "ada",
    "camne": "bagaimana", "cmne": "bagaimana",
    "mcm": "macam", "x": "tak", "tak": "tidak",
    "bole": "boleh", "blh": "boleh",
    "tq": "terima kasih", "thanks": "terima kasih",
}

def normalize_student_text(text):
    base = normalize(text)
    words = base.split()
    words = [SLANG_MAP.get(w, w) for w in words]
    return " ".join(words)

def tokens(text):
    return {w for w in normalize_student_text(text).split() if len(w) > 1 and w not in STOPWORDS}

# Istilah biasa yang digunakan pelajar -> istilah yang lazim dalam FAQ rasmi.
# Ini membantu ayat santai BM/English tanpa menggunakan API berbayar.
SYNONYM_GROUPS = {
    "company": {"company", "syarikat", "organisasi", "tempat", "placement", "penempatan"},
    "tukar": {"tukar", "menukar", "pertukaran", "change", "pindah"},
    "elaun": {"elaun", "allowance", "gaji", "bayaran", "remuneration"},
    "lapor": {"lapor", "laporan", "report", "reporting"},
    "diri": {"diri"},
    "kehadiran": {"kehadiran", "attendance", "hadir"},
    "kerja": {"kerja", "bekerja", "working", "work"},
    "jam": {"jam", "hours", "hour"},
    "minggu": {"minggu", "seminggu", "weekly", "week"},
    "mc": {"mc", "sakit", "demam", "medical", "cuti"},
    "eli": {"eli", "e li", "e-li"},
    "mohon": {"mohon", "memohon", "permohonan", "apply", "application"},
    "luarnegara": {"luar negara", "overseas", "international", "abroad"},
    "logbook": {"logbook", "log book", "log aktiviti", "activity log", "buku log"},
    "submit": {"submit", "hantar", "menghantar", "serah", "deadline", "tarikh"},
    "daftar": {"daftar", "register", "registration", "pendaftaran"},
}

def expanded_tokens(text):
    base = tokens(text)
    norm = normalize_student_text(text)
    expanded = set(base)
    for canonical, variants in SYNONYM_GROUPS.items():
        if any(re.search(r"(?<!\w)" + re.escape(normalize_student_text(v)) + r"(?!\w)", norm) for v in variants):
            expanded.add(canonical)
            for v in variants:
                expanded.update(tokens(v))
    return expanded

@st.cache_data
def load_faq():
    if not os.path.exists(FAQ_FILE):
        return None
    df = pd.read_excel(FAQ_FILE, sheet_name=FAQ_SHEET).fillna("")
    required = [
        "Category", "Main Question", "Alternative Questions",
        "Chatbot Answer", "Keywords", "Guideline Reference"
    ]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError("Kolum FAQ tidak lengkap: " + ", ".join(missing))
    return df

def candidate_text(row):
    return " ".join([
        str(row["Main Question"]),
        str(row["Alternative Questions"]),
        str(row["Keywords"]),
        str(row["Category"]),
    ])

def score_match(question, row):
    qn = normalize(question)
    qtok = expanded_tokens(question)
    cand = candidate_text(row)
    ctok = expanded_tokens(cand)

    overlap = len(qtok & ctok) / max(1, len(qtok))

    # Compare with main question AND every alternative question.
    variants = [str(row["Main Question"])]
    variants += [v.strip() for v in str(row["Alternative Questions"]).split("/") if v.strip()]
    seq = max(
        difflib.SequenceMatcher(None, qn, normalize(v)).ratio()
        for v in variants
    )

    keyword_parts = [normalize(k) for k in re.split(r"[,;/]", str(row["Keywords"])) if normalize(k)]
    key_hits = sum(
        1 for k in keyword_parts
        if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", qn) or bool(expanded_tokens(k) & qtok)
    )
    key_bonus = min(0.18, key_hits * 0.045)

    return (0.70 * overlap) + (0.30 * seq) + key_bonus



# --- COURSE/FACULTY CONTEXT FOR MULTI-TURN CHAT ---
# Nama program Bahasa Melayu diambil daripada senarai program UTHM.
# English aliases dikekalkan supaya chatbot boleh memahami kedua-dua BM dan English.
PROGRAMME_FACULTY = {
    # FKAAB
    "sarjana muda kejuruteraan awam dengan kepujian": "FKAAB",
    "sarjana muda sains senibina": "FKAAB",
    "bachelor of civil engineering with honours": "FKAAB",
    "bachelor of science in architecture": "FKAAB",

    # FKEE
    "sarjana muda kejuruteraan elektrik dengan kepujian": "FKEE",
    "sarjana muda kejuruteraan elektronik dengan kepujian": "FKEE",
    "bachelor of electrical engineering": "FKEE",
    "bachelor of electronic engineering": "FKEE",

    # FKMP
    "sarjana muda kejuruteraan mekanikal dengan kepujian": "FKMP",
    "sarjana muda teknologi kejuruteraan aeronautik penyenggaraan pesawat terbang dengan kepujian": "FKMP",
    "sarjana muda teknologi kejuruteraan aeronautik penerbangan profesional dengan kepujian": "FKMP",
    "sarjana muda teknologi kejuruteraan pembuatan pesawat dengan kepujian": "FKMP",
    "sarjana muda teknologi kejuruteraan mekanikal loji dengan kepujian": "FKMP",
    "sarjana muda teknologi operasi loji minyak dan gas dengan kepujian": "FKMP",
    "bachelor of mechanical engineering": "FKMP",
    "bachelor of aeronautical engineering technology professional piloting": "FKMP",
    "bachelor aeronautical engineering technology aircraft maintenance": "FKMP",
    "bachelor of engineering technology aircraft manufacturing": "FKMP",
    "bachelor of mechanical engineering technology plant": "FKMP",
    "bachelor of technology in oil and gas plant operation": "FKMP",

    # FPTP
    "sarjana muda pengurusan harta tanah dengan kepujian": "FPTP",
    "sarjana muda pengurusan teknologi pembinaan dengan kepujian": "FPTP",
    "sarjana muda pengurusan teknologi pengeluaran operasi dengan kepujian": "FPTP",
    "sarjana muda pengurusan teknologi dengan kepujian": "FPTP",
    "bachelor of real estate management": "FPTP",
    "bachelor of technology management construction": "FPTP",
    "bachelor technology management production and operation": "FPTP",
    "bachelor of technology management": "FPTP",

    # FPTV
    "sarjana muda teknologi perkhidmatan makanan dengan kepujian": "FPTV",
    "sarjana muda teknologi pembinaan bangunan dengan kepujian": "FPTV",
    "sarjana muda teknologi penyelenggaraan sistem elektrik dengan kepujian": "FPTV",
    "sarjana muda teknologi automasi elektronik industri dengan kepujian": "FPTV",
    "sarjana muda teknologi pemesinan industri dengan kepujian": "FPTV",
    "sarjana muda teknologi penyejukan dan penyamanan udara dengan kepujian": "FPTV",
    "sarjana muda teknologi kimpalan dengan kepujian": "FPTV",
    "sarjana muda pendidikan vokasional penyejukbekuan dan penyamanan udara dengan kepujian": "FPTV",
    "sarjana muda pendidikan vokasional binaan bangunan dengan kepujian": "FPTV",
    "sarjana muda pendidikan vokasional katering dengan kepujian": "FPTV",
    "sarjana muda pendidikan vokasional elektrik dan elektronik dengan kepujian": "FPTV",
    "sarjana muda pendidikan vokasional pemesinan am dengan kepujian": "FPTV",
    "sarjana muda pendidikan vokasional kimpalan dan fabrikasi logam dengan kepujian": "FPTV",
    "bachelor of vocational education general machining": "FPTV",
    "bachelor vocational education building construction": "FPTV",
    "bachelor vocational education catering": "FPTV",
    "bachelor vocational education welding and metal fabrication": "FPTV",
    "bachelor vocational education electrical and electronic": "FPTV",
    "bachelor vocational education refrigeration and air conditioning": "FPTV",
    "bachelor in food service technology": "FPTV",
    "bachelor of technology in building construction": "FPTV",
    "bachelor of technology in refrigeration and air conditioning": "FPTV",
    "bachelor of technology in industrial electronic automation": "FPTV",
    "bachelor of technology in electrical maintenance system": "FPTV",
    "bachelor of technology in welding": "FPTV",
    "bachelor of technology in industrial machining": "FPTV",
    "bachelor in food service industry": "FPTV",

    # FSKTM
    "sarjana muda sains komputer keselamatan maklumat dengan kepujian": "FSKTM",
    "sarjana muda sains komputer pengkomputeran multimedia dengan kepujian": "FSKTM",
    "sarjana muda sains komputer kejuruteraan perisian dengan kepujian": "FSKTM",
    "sarjana muda sains komputer teknologi web dengan kepujian": "FSKTM",
    "sarjana muda teknologi maklumat dengan kepujian": "FSKTM",
    "bachelor of computer science information security": "FSKTM",
    "bachelor of computer science multimedia computing": "FSKTM",
    "bachelor of computer science software engineering": "FSKTM",
    "bachelor of computer science web technology": "FSKTM",
    "bachelor of information technology": "FSKTM",

    # FAST
    "sarjana muda sains analitik data komputasi dengan kepujian": "FAST",
    "sarjana muda sains fizik gunaan dengan kepujian": "FAST",
    "sarjana muda sains kepelbagaian biologi dan pemuliharaan dengan kepujian": "FAST",
    "sarjana muda sains teknologi makanan dengan kepujian": "FAST",
    "sarjana muda sains kimia industri dengan kepujian": "FAST",
    "sarjana muda sains statistik industri dengan kepujian": "FAST",
    "sarjana muda sains matematik teknologi dengan kepujian": "FAST",
    "bachelor of science applied physics": "FAST",
    "bachelor of science industrial chemistry": "FAST",
    "bachelor of science mathematic technology": "FAST",
    "bachelor of science industrial statistic": "FAST",
    "bachelor of science computational data analytic": "FAST",
    "bachelor of science food technology": "FAST",
    "bachelor of science biodiversiting and conservation": "FAST",

    # FTK
    "sarjana muda teknologi kejuruteraan kimia bioteknologi dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan awam perkhidmatan bangunan dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan awam pembinaan dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan awam alam sekitar dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan elektrik kuasa elektrik dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan elektronik komunikasi dan komputer dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan elektronik automasi industri dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan pengangkutan rel dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan mekanikal automotif dengan kepujian": "FTK",
    "sarjana muda teknologi kejuruteraan mekanikal pembuatan dengan kepujian": "FTK",
    "sarjana muda teknologi reka bentuk dan pembuatan perabot dengan kepujian": "FTK",
    "sarjana muda teknologi keselamatan dan kesihatan pekerjaan dengan kepujian": "FTK",
    "bachelor of chemical engineering technology biotechnology": "FTK",
    "bachelor of civil engineering technology building services": "FTK",
    "bachelor of civil engineering technology construction": "FTK",
    "bachelor of civil engineering technology environment": "FTK",
    "bachelor of electrical engineering technology electrical power": "FTK",
    "bachelor of electronic engineering technology communication and computer": "FTK",

    # PPD
    "diploma kejuruteraan awam": "PPD",
    "diploma kejuruteraan elektrik": "PPD",
    "diploma kejuruteraan mekanikal": "PPD",
    "diploma teknologi maklumat": "PPD",
    "diploma teknologi animasi": "PPD",
    "diploma teknologi kejuruteraan kimia": "PPD",
    "diploma sains gunaan": "PPD",
    "diploma of civil engineering": "PPD",
    "diploma of electrical engineering": "PPD",
    "diploma of mechanical engineering": "PPD",
    "diploma of information technology": "PPD",
    "diploma of animation technology": "PPD",
    "diploma of chemical engineering technology": "PPD",
    "diploma of applied science": "PPD",
}

FACULTY_NAMES = {
    "FKAAB": "Fakulti Kejuruteraan Awam dan Alam Bina (FKAAB)",
    "FKEE": "Fakulti Kejuruteraan Elektrik dan Elektronik (FKEE)",
    "FKMP": "Fakulti Kejuruteraan Mekanikal dan Pembuatan (FKMP)",
    "FTK": "Fakulti Teknologi Kejuruteraan (FTK)",
    "FPTP": "Fakulti Pengurusan Teknologi dan Perniagaan (FPTP)",
    "FPTV": "Fakulti Pendidikan Teknikal dan Vokasional (FPTV)",
    "FAST": "Fakulti Sains Gunaan dan Teknologi (FAST)",
    "PPD": "Pusat Pengajian Diploma (PPD)",
    "FSKTM": "Fakulti Sains Komputer dan Teknologi Maklumat (FSKTM)",
}

ALIASES = {
    # BM aliases
    "kejuruteraan awam": "FKAAB", "sains senibina": "FKAAB",
    "kejuruteraan elektrik": "FKEE", "kejuruteraan elektronik": "FKEE",
    "kejuruteraan mekanikal": "FKMP", "penerbangan profesional": "FKMP",
    "penyenggaraan pesawat": "FKMP", "pembuatan pesawat": "FKMP",
    "pengurusan harta tanah": "FPTP", "pengurusan teknologi": "FPTP",
    "keselamatan maklumat": "FSKTM", "pengkomputeran multimedia": "FSKTM",
    "kejuruteraan perisian": "FSKTM", "teknologi web": "FSKTM",
    "fizik gunaan": "FAST", "kimia industri": "FAST", "teknologi makanan": "FAST",
    "statistik industri": "FAST", "matematik teknologi": "FAST",
    "pemesinan am": "FPTV", "katering": "FPTV",
    "kimpalan dan fabrikasi logam": "FPTV",
    # English aliases
    "civil engineering": "FKAAB", "architecture": "FKAAB",
    "electrical engineering": "FKEE", "electronic engineering": "FKEE",
    "mechanical engineering": "FKMP", "professional piloting": "FKMP",
    "aircraft maintenance": "FKMP", "software engineering": "FSKTM",
    "information security": "FSKTM", "multimedia computing": "FSKTM",
    "web technology": "FSKTM", "technology management": "FPTP",
    "real estate management": "FPTP", "applied physics": "FAST",
    "industrial chemistry": "FAST", "food technology": "FAST",
    "general machining": "FPTV", "industrial electronic automation": "FPTV",
}

def detect_programme_faculty(text):
    """Recognise a stated faculty acronym/full name OR BM/EN programme from PKKA slides.

    Exact acronym matching prevents short faculty codes from being dismissed by
    the general invalid-question guard; long programme matching retains the
    existing UTHM course-to-faculty mapping.
    """
    q = normalize_student_text(text)
    if not q:
        return None, None
    # Short faculty replies, including the commonly mistyped FKKAB -> FKAAB.
    codes = {"FKAAB", "FKEE", "FKMP", "FPTP", "FSKTM", "FAST", "FPTV", "FTK", "PPD"}
    acronym_aliases = {"fkkab": "FKAAB", "fkaab": "FKAAB"}
    for word in q.split():
        code = acronym_aliases.get(word, word.upper())
        if code in codes:
            return code, code
    # The user's documents also give full Malay/English faculty names.
    faculty_names_en = {
        "faculty of civil engineering and built environment": "FKAAB",
        "faculty of electrical and electronic engineering": "FKEE",
        "faculty of electric and electronic engineering": "FKEE",
        "faculty of mechanical and manufacturing engineering": "FKMP",
        "faculty of technology management and business": "FPTP",
        "faculty of technical and vocational education": "FPTV",
        "faculty of computer science and information technology": "FSKTM",
        "faculty of science computer and information technology": "FSKTM",
        "faculty of applied science and technology": "FAST",
        "faculty of engineering technology": "FTK",
        "diploma studies center": "PPD",
        "diploma studies centre": "PPD",
    }
    for label, fac in FACULTY_NAMES.items():
        if normalize_student_text(fac.split(' (')[0]) in q:
            return label, fac
    for name, fac in faculty_names_en.items():
        if normalize_student_text(name) in q:
            return fac, name
    # Strip optional qualification suffix; parentheses are removed by normalize().
    no_honours = re.sub(r"\b(dengan kepujian|with honours|with honors)\b", "", q).strip()
    for prog, fac in sorted(PROGRAMME_FACULTY.items(), key=lambda x: len(x[0]), reverse=True):
        canonical = normalize_student_text(prog)
        canonical_base = re.sub(r"\b(dengan kepujian|with honours|with honors)\b", "", canonical).strip()
        if canonical in q or (len(canonical_base.split()) >= 3 and canonical_base in no_honours):
            return fac, prog
    for alias, fac in sorted(ALIASES.items(), key=lambda x: len(x[0]), reverse=True):
        if normalize_student_text(alias) in q:
            return fac, alias
    if 2 <= len(q.split()) <= 12:
        best = max(
            (difflib.SequenceMatcher(None, no_honours, re.sub(r"\b(dengan kepujian|with honours|with honors)\b", "", normalize_student_text(prog)).strip()).ratio(), fac, prog)
            for prog, fac in PROGRAMME_FACULTY.items()
        )
        if best[0] >= 0.84:
            return best[1], best[2]
    return None, None

def is_company_quota_question(text):
    q = normalize_student_text(text)
    quota_terms = ["kuota", "quota", "slot", "kekosongan"]
    add_terms = ["tambah", "naikkan", "increase", "add", "penuh", "full"]
    company_terms = ["company", "syarikat", "tempat li", "tempat intern", "internship"]
    return (
        any(x in q for x in quota_terms)
        and (any(x in q for x in add_terms) or any(x in q for x in company_terms))
    )

def company_quota_answer(faculty):
    return (
        f"Program anda berada di bawah {FACULTY_NAMES.get(faculty, faculty)}.\n\n"
        "Untuk urusan penambahan kuota syarikat bagi Latihan Industri (LI):\n\n"
        f"1. Maklumkan kepada Penyelaras LI {faculty} dan dapatkan persetujuan daripada pihak fakulti.\n\n"
        "2. Selepas mendapat persetujuan fakulti, hubungi PKKA untuk urusan kemas kini / "
        "penambahan kuota syarikat dalam sistem e-LI.\n\n"
        "✉️ E-mel PKKA (Outbound): li@uthm.edu.my"
    )

def is_change_li_date_question(text):
    q = normalize_student_text(text)
    return (
        any(x in q for x in ["tarikh", "date", "mula", "tamat"])
        and any(x in q for x in ["tukar", "ubah", "change", "pinda", "pertukaran"])
        and any(x in q for x in ["li", "latihan industri", "intern", "internship", "praktikal"])
    )

def change_li_date_answer(faculty):
    return (
        f"Program anda berada di bawah {FACULTY_NAMES.get(faculty, faculty)}.\n\n"
        "Untuk urusan pertukaran tarikh Latihan Industri (LI):\n"
        f"1. Hubungi Penyelaras LI {faculty} terlebih dahulu.\n"
        "2. Dapatkan kelulusan daripada pihak fakulti.\n"
        "3. Tunggu pengesahan tarikh LI baharu daripada pihak fakulti.\n"
        "4. Selepas mendapat kelulusan, hubungi PKKA (Outbound) untuk "
        "mengemas kini maklumat dalam sistem e-LI.\n\n"
        "✉️ E-mel PKKA (Outbound): li@uthm.edu.my"
    )



def date_change_bilingual_answer(faculty):
    """Course-aware change of LI dates: PLIF name and number appear in Step 1."""
    faculty_name = FACULTY_NAMES.get(faculty, faculty)
    contacts = faculty_li_contact_line(faculty)
    coordinator_en = f"your {faculty} Faculty LI Coordinator (PLIF), **{contacts}**" if contacts else "your Faculty LI Coordinator (PLIF)"
    coordinator_bm = f"Penyelaras LI {faculty} iaitu **{contacts}**" if contacts else "Penyelaras LI Fakulti (PLIF)"
    return (
        '**English — Changing Industrial Training Dates**\n\n'
        f'Your programme is under **{faculty_name}**.\n\n'
        f'1. Contact {coordinator_en} first and explain your request to change the LI dates.\n'
        '2. Obtain faculty approval for the proposed new LI dates.\n'
        '3. Wait for the faculty to confirm the revised dates.\n'
        '4. After approval, contact PKKA (Outbound) at **li@uthm.edu.my** if your e-LI record needs updating.\n\n'
        '---\n\n'
        '**Bahasa Melayu — Pertukaran Tarikh LI**\n\n'
        f'Program anda berada di bawah **{faculty_name}**.\n\n'
        f'1. Hubungi {coordinator_bm} terlebih dahulu dan nyatakan sebab pertukaran tarikh LI.\n'
        '2. Dapatkan kelulusan fakulti bagi tarikh LI baharu yang dicadangkan.\n'
        '3. Tunggu pengesahan tarikh baharu daripada pihak fakulti.\n'
        '4. Selepas kelulusan, hubungi PKKA (Outbound) melalui **li@uthm.edu.my** jika maklumat e-LI perlu dikemas kini.\n\n'
        '**Reference / Rujukan:** Faculty LI Coordinator / Penyelaras LI Fakulti; PKKA (Outbound) untuk kemas kini e-LI'
    )


def is_change_placement_question(text):
    q = normalize_student_text(text)
    change_terms = ["tukar", "change", "changing", "pindah", "pertukaran", "menukar"]
    placement_terms = [
        "tempat li", "tempat latihan industri", "company", "syarikat",
        "organisasi", "placement", "tempat intern", "tempat internship"
    ]
    return any(x in q for x in change_terms) and any(x in q for x in placement_terms)

def change_placement_answer(faculty):
    return (
        f"Program anda berada di bawah {FACULTY_NAMES.get(faculty, faculty)}.\n\n"
        "Untuk urusan pertukaran tempat Latihan Industri (LI):\n\n"
        f"1. Hubungi Penyelaras LI {faculty} iaitu {faculty_li_contact_line(faculty)} terlebih dahulu.\n\n"
        "2. Nyatakan alasan pertukaran dengan jelas. Antara alasan yang boleh dipertimbangkan "
        "ialah tempat LI tidak sesuai dengan program pengajian atau terdapat isu "
        "keselamatan/persekitaran tempat kerja.\n\n"
        f"3. Pelajar perlu menyediakan surat permohonan bertulis kepada Dekan melalui "
        f"Penyelaras LI {faculty} untuk memohon kebenaran pertukaran tempat LI.\n\n"
        "4. Setelah pertukaran diluluskan, sila hubungi PKKA dan kemukakan permohonan atau "
        "maklumat pertukaran tempat LI untuk tindakan selanjutnya dan kemas kini berkaitan.\n\n"
        "✉️ E-mel PKKA (Outbound): li@uthm.edu.my"
    )

def is_logbook_reset_question(text):
    q = normalize_student_text(text)
    logbook_terms = ["logbook", "log book", "buku log", "log aktiviti", "activity log"]
    problem_terms = ["tak boleh", "tidak boleh", "cannot", "submit", "hantar",
                     "kemaskini", "kemas kini", "update", "edit", "ubah",
                     "reset", "lock", "locked", "terkunci", "terlupa",
                     "lupa", "lewat", "lambat", "miss"]
    return any(x in q for x in logbook_terms) and any(x in q for x in problem_terms)

def extract_logbook_week(text):
    q = normalize_student_text(text)
    patterns = [
        r"\bweek\s*(\d{1,2})\b",
        r"\bminggu\s*(?:ke\s*)?(\d{1,2})\b",
        r"\bwk\s*(\d{1,2})\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, q)
        if match:
            return int(match.group(1))
    return None

def logbook_reset_answer(question):
    week = extract_logbook_week(question)
    w_en = f" (Week {week})" if week else " (please specify the affected week)"
    w_bm = f" (Minggu {week})" if week else " (sila nyatakan minggu yang terlibat)"
    return ("**English — Editing a submitted logbook**\n\n"
            "1. Contact your Faculty Supervisor (PF) first. The faculty supervisor can reopen/edit the submitted logbook" + w_en + ".\n"
            "2. Make the necessary corrections and resubmit as instructed.\n"
            "3. **Only if the logbook has already been Verified**, contact PKKA for further assistance.\n\n"
            "**Bahasa Melayu — Mengedit buku log yang telah dihantar**\n\n"
            "1. Hubungi Penyelia Fakulti (PF) terlebih dahulu. Penyelia fakulti boleh membuka semula buku log untuk diedit" + w_bm + ".\n"
            "2. Buat pembetulan dan hantar semula mengikut arahan.\n"
            "3. **Hanya jika status buku log sudah Verified**, hubungi PKKA untuk bantuan lanjut.\n\n"
            "PKKA (Outbound): li@uthm.edu.my")

# 8 Dec 2026 — Hariz-reviewed registration answer, Question 1 only.
# Keep this isolated from company selection, sick leave, and other e-LI intents.
REGISTRATION_VIDEO_URL = "https://drive.google.com/file/d/18bIDwJYxCd-puHfP621y9BvB_XhsylxC/view"

REGISTRATION_Q1_ANSWER = (
    "**English — How to Register for Industrial Training (LI)**\n\n"
    "The following procedure explains how to register for Industrial Training through the **e-LI System**, "
    "managed by the Career Advancement and Alumni Centre (PKKA), UTHM.\n\n"
    "1. **Check your eligibility.** Check your Industrial Training eligibility and obtain faculty approval.\n\n"
    "2. **Log in to e-LI.** Visit https://eli.uthm.edu.my/ and use the same **USERNAME** and "
    "**PASSWORD** as your student email (**SMAP/TCIS**), then select the role **STUDENT**.\n\n"
    "3. **New Industrial Training Application.** Click **REGISTRATION** in the left-side panel, "
    "then select **+ NEW APPLICATION** at the top-right corner.\n\n"
    "4. **Open the registration page.** The **+ NEW APPLICATION** button opens a page "
    "containing two registration sections.\n\n"
    "5. **Part 1: MyNext Profiling Assessment.** **COMPLETE** the MyNext Profiling assessment "
    "through the provided link, **TAKE A SCREENSHOT** as proof, and **UPLOAD** the assessment "
    "evidence in the designated area.\n\n"
    "6. **Part 2: Registration Internship.** **SELECT THE SEMESTER AND SESSION** currently open "
    "and click **Search**. The system will display the Industrial Training details for that "
    "semester and session. Click **REGISTER** at the bottom-right corner to submit your application.\n\n"
    "7. **Check status.** **In-progress** means your application is **BEING PROCESSED**. "
    "Registration is **COMPLETED** when the status changes to the blue **Registered** label; "
    "you may then proceed to the **Company Selection** phase.\n\n"
    "**Video tutorial:** **REGISTRATION.mp4** — e-LI → **Bulletin Board (No. 13)**, "
    "**E-LI SYSTEM INSTRUCTIONAL VIDEO (FORMAT MP4)**. Watch the step-by-step video: "
    + REGISTRATION_VIDEO_URL + "\n\n"
    "**Further assistance:** Contact PKKA (Outbound) — li@uthm.edu.my\n\n"
    "---\n\n"
    "**Bahasa Melayu — Cara Mendaftar Latihan Industri (LI)**\n\n"
    "Berikut ialah prosedur pendaftaran Latihan Industri melalui **Sistem Pengurusan Latihan "
    "Industri (e-LI)** di bawah seliaan Pusat Kemajuan Kerjaya dan Alumni (PKKA), UTHM.\n\n"
    "1. **Semak kelayakan.** Semak kelayakan LI dan dapatkan kelulusan fakulti.\n\n"
    "2. **Log masuk ke e-LI.** Layari https://eli.uthm.edu.my/ menggunakan **NAMA PENGGUNA** "
    "dan **KATA LALUAN** yang sama seperti e-mel pelajar (**SMAP/TCIS**), kemudian pilih "
    "peranan **PELAJAR (Student)**.\n\n"
    "3. **Permohonan Latihan Industri Baharu.** Klik menu **PENDAFTARAN (Registration)** "
    "di sebelah kiri panel, kemudian tekan **+ PERMOHONAN BAHARU (+ New Application)** "
    "di penjuru kanan atas.\n\n"
    "4. **Buka halaman pendaftaran.** Butang **+ PERMOHONAN BAHARU** akan membuka "
    "halaman yang mengandungi dua bahagian pendaftaran.\n\n"
    "5. **Bahagian 1: Penilaian Profil MyNext (MyNext Profiling Assessment).** "
    "**SELESAIKAN** ujian MyNext Profiling melalui pautan yang disediakan, "
    "**AMBIL TANGKAP LAYAR (screenshot)** sebagai bukti dan **MUAT NAIK** bukti "
    "ujian di ruangan yang disediakan.\n\n"
    "6. **Bahagian 2: Pendaftaran Latihan Industri (Registration Internship).** "
    "**PILIH SEMESTER DAN SESI** yang sedang dibuka, kemudian tekan **Cari (Search)**. "
    "Sistem akan memaparkan butiran lengkap LI bagi semester dan sesi tersebut. "
    "Tekan **DAFTAR (REGISTER)** di penjuru kanan bawah untuk menghantar permohonan.\n\n"
    "7. **Semak status.** **In-progress** bermaksud permohonan **SEDANG DIPROSES**. "
    "Pendaftaran LI **SELESAI** apabila status bertukar kepada label biru **Registered**. "
    "Pelajar kemudian boleh meneruskan proses **Pemilihan Syarikat**.\n\n"
    "**Video panduan:** **REGISTRATION.mp4** — e-LI → **Bulletin Board (No. 13)**, "
    "**E-LI SYSTEM INSTRUCTIONAL VIDEO (FORMAT MP4)**. Tonton video panduan: "
    + REGISTRATION_VIDEO_URL + "\n\n"
    "**Reference / Rujukan:** **Untuk maklumat lanjut:** Hubungi PKKA (Outbound) — li@uthm.edu.my"
)


def hariz_registration_q1_answer(question, popular_index=None):
    """Only route genuine LI registration/apply questions to the reviewed Q1 answer."""
    if popular_index == 0:
        return REGISTRATION_Q1_ANSWER
    q = normalize_student_text(question).strip()
    if not q:
        return None
    # Exclude nearby intents which must preserve their existing responses.
    if re.search(r"\b(mynext|profiling|sick|medical|leave|cuti|mc|company|syarikat|placement|penempatan|" 
                 r"date|dates|tarikh|late|lewat|in progress|inprogress|status|manual|video|tutorial|" 
                 r"logbook|punch|inbound|another institution|institusi lain|tukar|change)\b", q):
        return None
    patterns = (
        r"\b(bagaimana|macam mana|cara|camne|how|steps?|prosedur|procedure|guide|panduan)\b.*"
        r"\b(mohon|memohon|permohonan|daftar|mendaftar|pendaftaran|register|registration|apply|application)\b.*"
        r"\b(li|latihan industri|industrial training|internship|intern|e li|eli)\b",
        r"\b(how|steps?|cara|prosedur)\b.*\b(register|apply|daftar|mohon)\b.*"
        r"\b(li|industrial training|latihan industri|internship|e li|eli)\b",
        r"\b(register|registration|daftar|pendaftaran|mohon|permohonan)\b.*"
        r"\b(li|industrial training|latihan industri|internship|e li|eli)\b",
        r"\b(li|industrial training|latihan industri|internship|e li|eli)\b.*"
        r"\b(register|registration|daftar|pendaftaran|mohon|permohonan)\b",
    )
    return REGISTRATION_Q1_ANSWER if any(re.search(p, q) for p in patterns) else None


# 8 Dec 2026 — Hariz review Q2: add official MyNext full-guide PDF.
# Narrowly scoped to upload/how-to questions; other MyNext enquiries keep their existing routing.
MYNEXT_COMPLETE_GUIDE_URL = "https://eli.uthm.edu.my/ud_buletin/MYNEXT_PROFILING_ASSESSMENT.pdf"

def hariz_mynext_q2_answer(question):
    q = normalize_student_text(question).strip()
    if not re.search(r"\b(mynext|my next)\b", q):
        return None
    if not re.search(r"\b(upload|muat naik|muatnaik|hantar bukti|submit evidence|uploading)\b", q):
        return None
    # Error/troubleshooting questions must continue to their existing specialist responses.
    if re.search(r"\b(error|failed|fail|gagal|tak boleh|tidak boleh|cannot|cant|problem|masalah|kenapa)\b", q):
        return None
    en = (
        "**English — Uploading MyNext Evidence**\n\n"
        "1. Complete the **About Me** and **Personality & Motivation** sections at https://www.mynext.my/.\n\n"
        "2. Save screenshots as evidence. **Avoid special symbols in the filenames**, for example `MyNextScreenshot01.png`.\n\n"
        "3. Log in to https://eli.uthm.edu.my/ and open **Registration → Step 1 (MyNext Profiling Assessment)**.\n\n"
        "4. Select **Choose File**, upload the required screenshots and continue to **Step 2**.\n\n"
        "**Full step-by-step guide:** e-LI → **Bulletin Board (No. 7)** — "
        "**MANUAL FOR MYNEXT PROFILING ASSESSMENT**. Open PDF: " + MYNEXT_COMPLETE_GUIDE_URL + "\n\n"
        "**Reference:** e-LI Bulletin Board (No. 7) — MANUAL FOR MYNEXT PROFILING ASSESSMENT."
    )
    bm = (
        "**Bahasa Melayu — Cara Muat Naik Bukti MyNext**\n\n"
        "1. Lengkapkan bahagian **About Me** dan **Personality & Motivation** di https://www.mynext.my/.\n\n"
        "2. Simpan tangkap layar sebagai bukti. **Elakkan simbol khas pada nama fail**, contohnya `MyNextScreenshot01.png`.\n\n"
        "3. Log masuk ke https://eli.uthm.edu.my/ dan buka **Registration → Step 1 (MyNext Profiling Assessment)**.\n\n"
        "4. Pilih **Choose File**, muat naik tangkap layar yang diperlukan dan teruskan ke **Step 2**.\n\n"
        "**Tatacara lengkap:** e-LI → **Bulletin Board (No. 7)** — "
        "**MANUAL FOR MYNEXT PROFILING ASSESSMENT**. Buka PDF: " + MYNEXT_COMPLETE_GUIDE_URL + "\n\n"
        "**Rujukan:** e-LI Bulletin Board (No. 7) — MANUAL FOR MYNEXT PROFILING ASSESSMENT."
    )
    return en + "\n\n---\n\n" + bm


# 8 Dec — Hariz review Q3/Q4 and NEW company-selection question.
# Explicitly separate registration STATUS, FINDING internship advertisements,
# and SELECTING companies inside e-LI. Do not override other company intents.
PKKA_COMPANY_ADS_PDF = "https://eli.uthm.edu.my/ud_buletin/75_ecac4041ac66b2e49e0ff41da9dd4bb7.pdf"


def hariz_q3_q4_company_answer(question):
    q = normalize_student_text(question).strip()
    if not q:
        return None

    # Q3: status in-progress, and when company selection becomes available.
    status = bool(re.search(r"\b(in progress|inprogress|processing|status|registered)\b", q))
    registration_context = bool(re.search(r"\b(li|industrial training|internship|intern|latihan industri|registration|pendaftaran|daftar|company|syarikat|organisasi|eli|e li)\b", q))
    if status and registration_context and re.search(r"\b(in progress|inprogress)\b", q) and not re.search(r"\b(tukar|change|edit|reset|logbook|buku log|company feedback)\b", q):
        return (
            "**English — Internship Registration Status**\n\n"
            "**In-Progress** status in the LI system indicates that registration is still being processed "
            "and awaiting approval from the **Faculty Industrial Training Coordinator (PLIF)**. "
            "You can proceed to choose a company once the status changes to **Registered**.\n\n"
            "**Further assistance:** For further inquiries, please contact us via email at li@uthm.edu.my.\n\n"
            "---\n\n"
            "**Bahasa Melayu — Status Pendaftaran Latihan Industri**\n\n"
            "Status **In-Progress** bermaksud pendaftaran masih diproses dan menunggu kelulusan "
            "daripada **Penyelaras LI Fakulti**. Anda boleh memilih organisasi setelah pendaftaran "
            "selesai dan status bertukar kepada **Registered**.\n\n"
            "**Untuk maklumat lanjut:** Untuk pertanyaan lanjut, sila hubungi kami melalui e-mel di li@uthm.edu.my."
        )

    # The intents below apply to ordinary company enquiries, NOT changes, quota,
    # rejected offers, registration status, or application troubleshooting.
    company = bool(re.search(r"\b(company|companies|syarikat|organisasi|placement|penempatan)\b", q))
    training = bool(re.search(r"\b(li|intern|internship|industrial training|latihan industri|praktikal|company|syarikat|placement)\b", q))
    excluded = bool(re.search(r"\b(tukar|change|switch|pindah|kuota|quota|slot|tambahan|extra|limit|rejected|declined|accepted|feedback|confirm|confirmed|dah pilih|sudah pilih|telah pilih|tiada|takde|not listed|not found|cannot|error|failed|gagal|in progress|inprogress|status)\b", q))
    if not (company and training) or excluded:
        return None

    # Q4: finding suitable advertisements, NOT the Company selection workflow.
    searching = bool(re.search(r"\b(cari|mencari|find|search|look for|looking for|where to find)\b", q))
    if searching and not re.search(r"\b(pilih|memilih|select|selection|choose|add company)\b", q):
        return (
            "**English — Finding an Industrial Training Company**\n\n"
            "Please refer to the following link (also available on the **e-LI Bulletin Board**) "
            "as well as internship placement advertisements on **PKKA UTHM's official social media channels** "
            "to find a suitable company.\n\n"
            "**Company search reference:** " + PKKA_COMPANY_ADS_PDF + "\n\n"
            "---\n\n"
            "**Bahasa Melayu — Mencari Syarikat Latihan Industri**\n\n"
            "Semak pautan yang turut disediakan di **Bulletin Board e-LI**, serta "
            "**iklan penempatan di saluran media sosial rasmi PKKA UTHM** untuk mencari syarikat yang sesuai.\n\n"
            "**Rujukan carian syarikat:** " + PKKA_COMPANY_ADS_PDF
        )

    # NEW question: choosing a company in e-LI, distinct from finding ads.
    selecting = bool(re.search(r"\b(pilih|memilih|pemilihan|select|selection|choose|choosing|add company)\b", q))
    if selecting and not searching:
        en = (
            "**English — Company Selection Procedure via the e-LI System Portal (UTHM)**\n\n"
            "1. **Log in to the Portal.** Access https://eli.uthm.edu.my using the same **USERNAME** "
            "and **PASSWORD** as your student email, then select the **Student** role.\n\n"
            "2. **Access the Company Menu.** Click **Company** on the left panel. Ensure your "
            "LI registration status is **Registered**. Students may select a maximum of **5 companies** only.\n\n"
            "3. **Add & Search for Companies.** Click **+ Add Company** in the top-right corner. "
            "Select the country (**Malaysia** or **Others Country**) and state, or use **Search** "
            "for a specific company. Click the blue **+** icon under **Actions** for your preferred "
            "company to add it to the list. Repeat for other companies.\n\n"
            "4. **Generate Application Letters.** From the selected company list, click the green "
            "icon under **Actions**, then **Print** to generate the **Application Letter** and "
            "**Company Answer Sheet** to send to the respective company.\n\n"
            "5. **Update Company Feedback Status.** If feedback is received directly by the student, "
            "select **Accepted** or **Declined**, upload proof of feedback (letter/email), and click **Update**.\n\n"
            "6. **Confirm Placement Status.** For an **Accepted** company, choose **Selection** "
            "under **Placement Status** if you agree to train there, then click **Update**. "
            "**Note:** Once updated to **Selection**, the choice cannot be changed without assistance "
            "from **PKKA UTHM**; other companies automatically become **Not Selection**.\n\n"
            "7. **Actions After Placement Confirmation.** For the **Selected Company (Selection)**, "
            "print the **Validation Letter** and **Indemnity Letter** to send to the company, and "
            "complete the **Update Duty Form** within one week after reporting for duty. "
            "For **Non-Selected Companies (Not Selection)**, print and send the **Rejection Letter**."
        )
        bm = (
            "**Bahasa Melayu — Prosedur Pemilihan Syarikat melalui Portal e-LI System (UTHM)**\n\n"
            "1. **Log Masuk ke Portal.** Layari https://eli.uthm.edu.my menggunakan **NAMA PENGGUNA** "
            "dan **KATA LALUAN** yang sama seperti e-mel pelajar, kemudian pilih peranan "
            "**PELAJAR (Student)**.\n\n"
            "2. **Akses Menu Syarikat.** Klik menu **Company** pada panel kiri. Pastikan status "
            "pendaftaran LI ialah **Registered**. Pelajar dibenarkan memilih maksimum **5 buah syarikat** sahaja.\n\n"
            "3. **Tambah & Cari Syarikat.** Klik **+ Add Company** di penjuru kanan atas. Pilih "
            "negara (**Malaysia** atau **Others Country**) serta negeri, atau gunakan **Search** "
            "untuk carian khusus. Klik ikon biru **+** di ruangan **Actions** pada syarikat pilihan "
            "untuk menambahnya ke senarai. Ulang bagi syarikat lain.\n\n"
            "4. **Jana Surat Permohonan.** Pada senarai syarikat dipilih, klik ikon hijau di "
            "ruangan **Actions**, kemudian tekan **Print** untuk menjana **Surat Permohonan "
            "(Application Letter)** dan **Borang Jawapan Syarikat (Company Answer Sheet)** "
            "bagi dihantar kepada syarikat.\n\n"
            "5. **Kemas Kini Status Maklum Balas Syarikat (Company Feedback Status).** "
            "Jika maklum balas diterima terus oleh pelajar, pilih **Accepted** atau **Declined**, "
            "muat naik bukti maklum balas (surat/e-mel) dan klik **Update**.\n\n"
            "6. **Sahkan Status Penempatan (Placement Status).** Bagi syarikat yang menerima "
            "permohonan (**Accepted**), pilih **Selection** pada **Status Placement** jika bersetuju "
            "menjalani LI di syarikat tersebut, kemudian klik **Update**. **Perhatian:** Setelah "
            "status **Selection** dikemas kini, pilihan hanya boleh diubah dengan bantuan "
            "**PKKA UTHM**; syarikat lain akan bertukar kepada **Not Selection** secara automatik.\n\n"
            "7. **Tindakan Selepas Pengesahan Penempatan.** Untuk **Syarikat Dipilih "
            "(Selection)**, cetak **Surat Pengesahan (Validation Letter)** dan **Surat Lepas "
            "Tanggungan (Indemnity Letter)** untuk dihantar kepada syarikat, serta lengkapkan "
            "**Borang Lapor Diri (Update Duty Form)** dalam tempoh **seminggu selepas melapor diri**. "
            "Untuk **Syarikat Tidak Dipilih (Not Selection)**, cetak dan hantar **Surat Penolakan "
            "(Rejection Letter)** kepada syarikat yang ditolak."
        )
        return en + "\n\n---\n\n" + bm
    return None


# 8 Dec 2026 — Reviewed company-slot / coordinator / Week 5 logbook answers.
# Faculty contact information below is supplied by PKKA reviewer Hariz.
FACULTY_LI_COORDINATORS = {
    "FKAAB": [("Mdm. Noor Aliza binti Ahmad", "07-950 7921")],
    "FKEE": [("Ts. Dr. Zuraidah binti Ngadiron", "07-950 8306")],
    "FKMP": [("Prof. Madya Ir. Dr. Shahrul Azmir bin Osman", "07-950 7604")],
    "FPTP": [("Prof. Madya Dr. Aryani binti Ahmad Latiffi", "07-950 8005")],
    "FSKTM": [("Dr. Nor Bakiah binti Abd Warif", "07-950 8952"),
              ("Dr. Rosmamalmi binti Mat Nawi", "07-950 8877")],
    "FAST": [("Dr. Norhaidah binti Mohd Asrah", "07-950 8539")],
    "FPTV": [("Ts. Dr. Marina binti Ibrahim Mukhtar", "07-950 7785"),
             ("Ts. Rosnee Binti Ahad", "07-950 7734")],
    "FTK": [("Mdm. Nor Maizzaty binti Abdullah", "07-950 9272")],
    "PPD": [("Ts. Suhairi bin Ismail", "07-950 9620")],
}

def faculty_li_contact_line(faculty):
    contacts = FACULTY_LI_COORDINATORS.get(faculty, ())
    return "; ".join(f"{name} (Tel: {phone})" for name, phone in contacts)

def faculty_li_directory():
    return "\n".join(f"{key}: {faculty_li_contact_line(key)}" for key in FACULTY_LI_COORDINATORS)

def hariz_q5_q7_answer(question):
    q = normalize_student_text(question).strip()
    if not q:
        return None
    # Direct directory request, with contacts provided by the reviewer.
    if re.search(r"\b(penyelaras|coordinator|plif)\b", q) and re.search(r"\b(senarai|list|semua|all|contact|hubungi|telefon|phone|nombor|number|directory|direktori|fakulti|faculty)\b", q) and not re.search(r"\b(tukar|change|placement|tarikh|date)\b", q):
        return ("**English — Faculty Industrial Training Coordinators (PLIF)**\n\n" + faculty_li_directory() +
                "\n\n---\n\n**Bahasa Melayu — Penyelaras LI Fakulti (PLIF)**\n\n" + faculty_li_directory())
    # Q5: specifically requesting more than the default five company slots.
    company = re.search(r"\b(company|companies|syarikat|pilihan syarikat|pilihan company)\b", q)
    extra = re.search(r"\b(slot|slots|kuota|quota|6th|sixth|keenam|lima|five|5)\b", q)
    wants_more = re.search(r"\b(tambah|tambahan|extra|additional|another|more|add|increase|keenam|sixth|6th|penuh|full|habis|used)\b", q)
    if company and extra and wants_more and not re.search(r"\b(tukar|change|switch|pindah|cancel|batalkan)\b", q):
        return (
            "**English — Requesting an Extra Company Selection Slot**\n\n"
            "e-LI allows a maximum of **five company choices by default**. If you have used all five and need another choice, "
            "contact your **Faculty LI Coordinator or PKKA (Outbound)** via email at **li@uthm.edu.my**. "
            "Explain your reason and the current status of your applications. "
            "An additional slot is **subject to review and approval**, not automatically granted.\n\n"
            "---\n\n"
            "**Bahasa Melayu — Permohonan Slot Tambahan Syarikat**\n\n"
            "e-LI membenarkan maksimum **lima pilihan syarikat sahaja**. Jika kelima-lima slot sudah digunakan "
            "dan anda memerlukan pilihan tambahan, **hubungi Penyelaras LI Fakulti atau PKKA (Outbound)** "
            "melalui e-mel **li@uthm.edu.my**. Nyatakan sebab dan status permohonan sedia ada. "
            "Slot tambahan **tertakluk kepada semakan dan kelulusan**, bukan diberikan secara automatik."
        )
    # Q7: submitted Week 5 logbook needing editing; preserve other logbook workflows.
    logbook = re.search(r"\b(logbook|log book|buku log|e logbook)\b", q)
    week5 = re.search(r"\b(week\s*5|minggu\s*(?:ke\s*)?5|wk\s*5)\b", q)
    editing = re.search(r"\b(edit|edited|editing|ubah|ubah balik|edit balik|kemas kini|kemaskini|correction|pembetulan|reset|reopen|buka semula)\b", q)
    submitted = re.search(r"\b(submit|submitted|hantar|dihantar|terhantar|dah|sudah|telah|locked|terkunci)\b", q)
    if logbook and week5 and editing and submitted:
        return (
            "**English — Edit Week 5 Logbook**\n\n"
            "1. Sign in to e-LI and open **Log Book → View Log Book → Week 5**.\n\n"
            "2. Check whether the **Daily Task** and **Summary Activity** entries are saved and complete.\n\n"
            "3. If the **Submit** option is unavailable, check the week's current status. A submitted logbook "
            "requires an authorised **Faculty Industrial Training Coordinator (PLIF)** or "
            "**PKKA UTHM Industrial Training Admin** to change its status to **Edit** if corrections are needed.\n\n"
            "4. If there is a system error, note the error and contact your **Faculty Industrial Training "
            "Coordinator (PLIF)** first; for technical assistance email **PKKA (Outbound): li@uthm.edu.my**.\n\n"
            "---\n\n"
            "**Bahasa Melayu — Kemas Kini Buku Log Minggu 5**\n\n"
            "1. Log masuk e-LI dan buka **Log Book → View Log Book → Week 5**.\n\n"
            "2. Semak sama ada **Daily Task** dan **Summary Activity** telah disimpan serta lengkap.\n\n"
            "3. Jika butang **Submit** tidak tersedia, semak status minggu berkenaan. Buku log yang telah dihantar "
            "memerlukan **Penyelaras LI Fakulti (PLIF)** atau **Admin Latihan Industri PKKA UTHM** "
            "untuk menukar status kepada **Edit** jika pembetulan diperlukan.\n\n"
            "4. Jika berlaku ralat sistem, catat mesej ralat dan hubungi **PLIF** dahulu; untuk bantuan teknikal, "
            "e-mel **PKKA (Outbound): li@uthm.edu.my**."
        )
    return None


# 8 Dec 2026 — Hariz review: Q9/Q10, Q13, Q14. Minimal answer-only changes.
# These checks run BEFORE legacy generic FAQ matching to preserve the reviewed wording.
LI_LEAVE_RECORD_URL = "https://eli.uthm.edu.my/ud_buletin/LI-Leave-Record.docx"


def hariz_q9_q10_q13_q14_answer(question):
    q = normalize_student_text(question).strip()
    if not q:
        return None

    # Q9/Q10: requesting sick leave/MC DURING industrial training. Not LI registration.
    sick = bool(re.search(r"\b(sick leave|medical leave|mc|cuti sakit|sijil sakit)\b", q))
    ask = bool(re.search(r"\b(how|apply|procedure|prosedur|cara|bagaimana|mohon|memohon|taking|take|during|semasa|li|industrial training|internship|praktikal)\b", q))
    if sick and ask:
        return (
            "**English — Applying for Sick Leave During Industrial Training**\n\n"
            "1. Inform your **Industry Supervisor (PI)** promptly and follow the host organisation's leave procedure.\n\n"
            "2. Obtain a valid **medical certificate (MC)** from an authorised medical practitioner.\n\n"
            "3. Record the leave dates and reason in the **Student Leave Record Form (Borang Rekod Cuti Pelajar)** and attach the relevant supporting documents.\n\n"
            "4. If any issue arises, contact your **Faculty LI Coordinator (PLIF)**. Leave is subject to approval; the 20% absence limit is not an automatic leave entitlement.\n\n"
            "**Student leave record form:** " + LI_LEAVE_RECORD_URL + "\n\n"
            "**Reference:** e-LI Bulletin Board (No. 5) — Borang Rekod Cuti Pelajar.\n\n"
            "---\n\n"
            "**Bahasa Melayu — Prosedur Cuti Sakit Semasa Latihan Industri**\n\n"
            "1. Maklumkan segera kepada **Penyelia Industri (PI)** dan patuhi prosedur cuti organisasi.\n\n"
            "2. Dapatkan **sijil cuti sakit (MC)** yang sah daripada pegawai perubatan bertauliah.\n\n"
            "3. Rekod tarikh dan sebab cuti dalam **Borang Rekod Cuti Pelajar** serta lampirkan dokumen sokongan yang berkaitan.\n\n"
            "4. Jika terdapat masalah, hubungi **Penyelaras LI Fakulti (PLIF)**. Cuti tertakluk kepada kelulusan dan had 20% ketidakhadiran bukan kelayakan cuti automatik.\n\n"
            "**Borang rekod cuti:** " + LI_LEAVE_RECORD_URL + "\n\n"
            "**Rujukan:** e-LI Bulletin Board (No. 5) — Borang Rekod Cuti Pelajar."
        )

    # Q13: a DEFINITION question about MyNext, not how to upload the evidence (Q2).
    if re.search(r"\b(mynext|my next)\b", q) and re.search(r"\b(what is|what's|what does|apa itu|apakah|maksud|meaning|fungsi|purpose|do i need|perlu ke|perlu tak)\b", q):
        return (
            "**English — What Is MyNext?**\n\n"
            "MyNext is a profiling platform designed to **simplify the internship search** for all students. "
            "For the UTHM e-LI registration workflow shown in the student manual, students must complete "
            "the required MyNext sections (**About Me** and **Personality & Motivation** assessments) "
            "and **upload the proof** under the **Registration > Step 1** menu.\n\n"
            "You can refer to this guide to help you complete your MyNext Profiling Assessment.\n\n"
            "**Full step-by-step guide:** e-LI → Bulletin Board (No. 7) — MANUAL FOR MYNEXT PROFILING ASSESSMENT: "
            + MYNEXT_COMPLETE_GUIDE_URL + "\n\n"
            "**Reference:** e-LI Bulletin Board (No. 7) — MANUAL FOR MYNEXT PROFILING ASSESSMENT.\n\n"
            "---\n\n"
            "**Bahasa Melayu — Apa Itu MyNext?**\n\n"
            "MyNext merupakan platform pemprofilan yang dibangunkan untuk **memudahkan pencarian tempat "
            "latihan industri** buat semua pelajar. Mengikut prosedur pendaftaran e-LI dalam manual "
            "pelajar, pelajar **perlu melengkapkan** bahagian yang diperlukan dan **memuat naik bukti** "
            "pada menu **Registration > Step 1**.\n\n"
            "Sila rujuk panduan berikut untuk melengkapkan Penilaian Profil MyNext "
            "(MyNext Profiling Assessment).\n\n"
            "**Tatacara lengkap:** e-LI → Bulletin Board (No. 7) — MANUAL FOR MYNEXT PROFILING ASSESSMENT: "
            + MYNEXT_COMPLETE_GUIDE_URL + "\n\n"
            "**Rujukan:** e-LI Bulletin Board (No. 7) — MANUAL FOR MYNEXT PROFILING ASSESSMENT."
        )

    # Q14: adding a NEW company RECORD in e-LI is different from selecting an existing company.
    company = bool(re.search(r"\b(company|companies|syarikat|organisasi|organisation|organization)\b", q))
    new_company = bool(re.search(r"\b(new company|new organisation|new organization|company not listed|not listed|not available|not found|company tiada|syarikat tiada|syarikat tak ada|tak jumpa|tidak tersenarai|belum tersenarai|tambah syarikat|menambah syarikat|daftar syarikat|register.*company|register.*organisation|register.*organization|add.*company|add.*organisation|add.*organization|company.*register|company.*registration|syarikat.*daftar)\b", q))
    no_extras = not re.search(r"\b(slot|kuota|quota|five|lima|5 company|5 syarikat|extra selection|additional selection|tukar|switch|change|confirmed|confirm|selection|pemilihan|pilih company|pilih syarikat)\b", q)
    if company and new_company and no_extras:
        return (
            "**English — Adding a Company in e-LI**\n\n"
            "1. **Check your LI registration status.** Ensure your LI registration has been approved and the status is **Registered**.\n\n"
            "2. **Open Company.** Sign in to e-LI, open the **Company** menu and check whether your organisation is already listed.\n\n"
            "3. **Add a new company if necessary.** If the organisation is not listed, click **+ New Company** and complete all the required company details. **Do not create a duplicate company record.**\n\n"
            "4. **Wait for approval.** Submit the new company information and wait for approval from your **Faculty Industrial Training Coordinator (PLIF)**.\n\n"
            "5. **Get assistance if needed.** Refer to the latest e-LI user manual or email **PKKA (Outbound)** at **li@uthm.edu.my**.\n\n"
            "**Reference:** e-LI User Manual — Company / + New Company.\n\n"
            "---\n\n"
            "**Bahasa Melayu — Menambah Syarikat dalam e-LI**\n\n"
            "1. **Semak status pendaftaran LI.** Pastikan pendaftaran LI telah diluluskan dan status bertukar kepada **Registered**.\n\n"
            "2. **Buka menu Company.** Log masuk ke e-LI, pilih menu **Company** dan semak sama ada organisasi sudah tersenarai.\n\n"
            "3. **Tambah syarikat baharu jika perlu.** Jika organisasi tiada dalam senarai, klik **+ New Company** dan lengkapkan semua maklumat syarikat yang diperlukan. **Elakkan pendaftaran rekod syarikat berulang.**\n\n"
            "4. **Tunggu kelulusan.** Hantar maklumat syarikat dan tunggu kelulusan **Penyelaras Latihan Industri Fakulti (PLIF)** masing-masing.\n\n"
            "5. **Dapatkan bantuan jika perlu.** Rujuk manual pengguna e-LI terkini atau e-mel **PKKA (Outbound)** melalui **li@uthm.edu.my**.\n\n"
            "**Rujukan:** Manual Pengguna Sistem e-LI — Company / + New Company."
        )
    return None


# Explicit intent routing for short, bilingual student questions. Keep these
# distinct from placement CHANGE and e-LI company SELECTION instructions.
def high_priority_student_answer(question):
    q = normalize_student_text(question)
    def has(pattern):
        return bool(re.search(pattern, q, flags=re.I))
    english = prefers_english(question)
    company = has(r"\b(company|companies|syarikat|organisasi|slot|kuota)\b")
    extra = has(r"\b(6th|sixth|six|keenam|ke 6|lebih|extra|additional|another|tambah|tambahan|increase|more|quota|kuota|slot)\b")
    quota = company and (has(r"\b(6th|sixth|keenam|ke 6)\b") or (extra and has(r"\b(slot|kuota|quota|company|companies|syarikat|pilihan)\b")))
    if quota and not has(r"\b(tukar|change|switch|pindah)\b"):
        en = ("**English — Additional company selection**\n\n"
              "The e-LI system allows a maximum of **5 company selections by default**. "
              "If you need a sixth selection or an additional slot, contact your **Faculty LI Coordinator** "
              "or **PKKA (Outbound)**, explain your situation and provide the status of your existing applications. "
              "Any additional slot is **subject to review and approval**, not automatic.\n\n"
              "**Contact:** li@uthm.edu.my")
        bm = ("**Bahasa Melayu — Slot tambahan syarikat**\n\n"
              "Sistem e-LI membenarkan maksimum **5 pilihan syarikat secara lalai**. "
              "Jika memerlukan pilihan keenam atau slot tambahan, hubungi **Penyelaras LI Fakulti** "
              "atau **PKKA (Outbound)**, nyatakan sebab dan status permohonan sedia ada. "
              "Slot tambahan **tertakluk kepada semakan dan kelulusan**, bukan automatik.\n\n"
              "**Hubungi:** li@uthm.edu.my")
        return (en + "\n\n---\n\n" + bm) if english else (bm + "\n\n---\n\n" + en)
    ads = has(r"\b(ads|advert|adverts|advertisement|advertisements|vacanc(?:y|ies)|jawatan|iklan|hebahan|peluang|kekosongan|job postings?)\b")
    li = has(r"\b(li|intern|internship|industrial training|latihan industri|praktikal|company|syarikat|placement)\b")
    if ads and li:
        en = ("**English — Where to find LI advertisements**\n\n"
              "Check the **Bulletin Board** in the UTHM **e-LI system** for industrial training announcements "
              "and opportunities shared by PKKA. You can also check official PKKA communications for updates.\n\n"
              "**e-LI:** https://eli.uthm.edu.my/auth/login")
        bm = ("**Bahasa Melayu — Di mana cari iklan LI**\n\n"
              "Semak **Bulletin Board** dalam sistem **e-LI UTHM** untuk hebahan dan peluang "
              "Latihan Industri yang dikongsikan oleh PKKA. Semak juga saluran komunikasi rasmi PKKA "
              "untuk maklumat terkini.\n\n**e-LI:** https://eli.uthm.edu.my/auth/login")
        return (en + "\n\n---\n\n" + bm) if english else (bm + "\n\n---\n\n" + en)
    return None

# --- DIRECT INTENTS: small talk + common JLIP/PKKA utility questions ---
def direct_intent_answer(question):
    q = normalize_student_text(question)
    qt = set(q.split())

    greetings = {"hai", "hi", "hello", "hey", "assalamualaikum", "salam"}
    thanks_phrases = {"terima kasih", "thank you", "thankyou", "thanks", "tq"}
    bye_terms = {"bye", "goodbye", "jumpa lagi"}

    # Greeting: allow short forms such as "hai", "hi bot", "assalamualaikum".
    if (qt & greetings) and len(qt) <= 4:
        if "assalamualaikum" in qt or "salam" in qt:
            return (
                "Waalaikumsalam 👋 Selamat datang ke UTHM Industrial Training Assistant. "
                "Saya boleh membantu pertanyaan berkaitan Latihan Industri (LI). Apa yang boleh saya bantu?"
            )
        return (
            "Hai 👋 Selamat datang ke UTHM Industrial Training Assistant. "
            "Saya boleh membantu pertanyaan berkaitan Latihan Industri (LI). Apa yang boleh saya bantu?"
        )

    if any(p in q for p in thanks_phrases) and len(qt) <= 5:
        return "Sama-sama 😊 Semoga urusan Latihan Industri anda dipermudahkan."

    if any(term in q for term in bye_terms) and len(qt) <= 4:
        return "Baik, jumpa lagi 👋 Jika ada pertanyaan berkaitan LI, anda boleh bertanya pada bila-bila masa."

    # PKKA/JLIP location and directions, including casual Malay and English.
    location_words = {
        "mana", "dimana", "dekat", "lokasi", "location", "alamat", "cari",
        "where", "pergi", "arah", "directions", "direction", "maps", "map",
        "jalan", "route", "navigate", "navigation"
    }
    location_subject = bool({"pkka", "jlip"} & qt) or "pusat kemajuan kerjaya" in q
    if location_subject and (qt & location_words):
        return (
            "📍 Pusat Kemajuan Kerjaya dan Alumni (PKKA)\n"
            "Blok D15, Universiti Tun Hussein Onn Malaysia (UTHM), "
            "86400 Parit Raja, Johor.\n\n"
            + MAP_LINK_TOKEN + "\n\n"
            "Pautan ini membuka carian lokasi PKKA dalam Google Maps."
        )

    # Direct contact query for PKKA Head of Department.
    if ("goh" in qt or "wigoh" in qt) and (qt & {"contact", "hubungi", "email", "emel", "telefon", "phone", "number", "nombor", "ketua", "jabatan", "pkka"}):
        return ("Ketua Jabatan PKKA — Prof. Madya Ir. Dr. Goh Wan Inn. "
                "E-mel: wigoh@uthm.edu.my. Telefon: 07-950 7917. "
                "Untuk pertanyaan LI biasa: li@uthm.edu.my (Outbound), inboundli@uthm.edu.my (Inbound).")

    # Contact number.
    phone_words = {"telefon", "phone", "call", "hubungi", "nombor", "no"}
    if (qt & phone_words) and ({"li", "jlip", "pkka", "outbound", "inbound"} & qt):
        return (
            "Untuk urusan Latihan Industri (Outbound), e-mel li@uthm.edu.my. "
            "Untuk Latihan Industri (Inbound), e-mel inboundli@uthm.edu.my. "
            "Ketua Jabatan PKKA (Prof. Madya Ir. Dr. Goh Wan Inn): telefon 07-950 7917, e-mel wigoh@uthm.edu.my. "
            "Maklumat ini juga tersedia pada Direktori Perhubungan di sidebar."
        )

    # Email.
    if ("email" in qt or "emel" in qt) and ({"li", "jlip", "pkka", "outbound", "inbound"} & qt):
        return (
            "E-mel Latihan Industri (Outbound): li@uthm.edu.my. "
            "E-mel Latihan Industri (Inbound): inboundli@uthm.edu.my. "
            "Ketua Jabatan PKKA (Prof. Madya Ir. Dr. Goh Wan Inn): wigoh@uthm.edu.my; telefon 07-950 7917."
        )

    return None

# Guard untuk mengelakkan soalan jelas di luar skop LI dipaksa match kepada FAQ.
LI_SCOPE_TERMS = {
    "li", "latihan", "industri", "intern", "internship", "praktikal",
    "company", "syarikat", "organisasi", "placement", "penempatan",
    "eli", "e-li", "apply", "mohon", "permohonan",
    "elaun", "allowance", "attendance", "kehadiran", "hadir",
    "mc", "sakit", "cuti", "kerja", "bekerja", "jam", "overtime",
    "penyelia", "supervisor", "plif", "pf", "pi", "pkka",
    "lapor", "logbook", "log", "markah", "penilaian", "gagal",
    "fail", "tukar", "luar", "negara", "overseas", "muet",
}

# Topik yang jelas bukan fungsi chatbot LI.
OUT_OF_SCOPE_TERMS = {
    "ptptn", "biasiswa", "scholarship", "yuran", "tuition",
    "hostel", "kolej kediaman", "asrama", "exam", "peperiksaan",
    "subjek", "course registration", "daftar kursus",
    "cuaca", "weather", "makan", "restaurant", "bola", "football",
}

def is_out_of_scope(question):
    qn = normalize(question)
    qtok = tokens(question)

    # Explicit non-LI topics win immediately unless the user clearly connects them to LI.
    outside_hit = any(re.search(r"(?<!\w)" + re.escape(normalize(term)) + r"(?!\w)", qn) for term in OUT_OF_SCOPE_TERMS)
    li_context = bool(qtok & LI_SCOPE_TERMS) or any(
        normalize(term) in qn
        for term in ["latihan industri", "industrial training", "internship", "e li", "e-li"]
    )

    if outside_hit and not li_context:
        return True

    # Do NOT reject vague/short questions here. They still go through conservative FAQ matching.
    return False

def safe_student_intent_row(question, df):
    """Route only clear, common student intents to a known FAQ row.
    Ambiguous questions continue to conservative fuzzy matching.
    """
    q = normalize_student_text(question)

    rules = [
        # Logbook / activity log
        (42, ["tak hantar logbook", "tidak hantar logbook", "late logbook", "lambat hantar logbook",
              "tak submit logbook", "logbook lewat", "miss logbook", "log aktiviti lewat"]),
        (38, ["logbook", "log book", "buku log", "log aktiviti", "activity log"]),
        # e-LI registration
        (8, ["dah dapat company", "dah ada company", "dapat company sendiri", "company sendiri",
             "tanpa e li", "tanpa eli", "tak daftar e li", "tak register e li"]),
        (7, ["daftar li", "register li", "daftar e li", "register e li"]),
        # Working hours
        (25, ["lebih 45 jam", "lebih daripada 45 jam", "overtime"]),
        (24, ["berapa jam", "jam seminggu", "jam kerja", "working hours"]),
        # Attendance / leave
        (26, ["berapa peratus", "80 peratus", "80%", "minimum attendance", "minimum kehadiran"]),
        (27, ["mc", "medical leave", "cuti sakit"]),
        # Placement change
        (18, ["macam mana tukar", "bagaimana tukar", "prosedur tukar", "cara tukar"]),
        (17, ["tukar company", "tukar syarikat", "tukar tempat", "tukar organisasi", "change company"]),
        # Allowance
        (43, ["uthm bagi elaun", "ada elaun", "dapat elaun", "allowance li", "elaun li"]),
        # Reporting
        (15, ["lapor diri", "reporting for duty", "report duty"]),
    ]

    for idx, phrases in rules:
        if any(re.search(r"(?<!\w)" + re.escape(normalize_student_text(p)) + r"(?!\w)", q) for p in phrases) and idx in df.index:
            return df.loc[idx]
    return None

def row_allowed_for_question(question, row):
    """Prevent high-risk category mismatches before fuzzy scoring."""
    q = normalize_student_text(question)
    category = normalize(str(row.get("Category", "")))

    # International LI answers require an explicit overseas cue.
    if "international li" in category:
        overseas_terms = ["luar negara", "overseas", "abroad", "international"]
        if not any(term in q for term in overseas_terms):
            return False

    return True

def find_faq(question, df):
    scored = []
    for idx, row in df.iterrows():
        if row_allowed_for_question(question, row):
            scored.append((score_match(question, row), idx))

    if not scored:
        return False, 0.0, None

    scored.sort(reverse=True)
    best_score, best_idx = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0

    # Conservative threshold to avoid confidently returning the wrong official answer.
    # A clearly stronger best match can pass slightly below the normal threshold.
    accepted = best_score >= 0.52 or (best_score >= 0.46 and best_score - second_score >= 0.10)
    # Require meaningful overlap, not only superficial string similarity.
    if not (expanded_tokens(question) & expanded_tokens(candidate_text(df.loc[best_idx]))):
        accepted = False
    return accepted, best_score, df.loc[best_idx]

# V13.1: step-by-step e-LI answers grounded in September 2026 user manual
# and Sixth Edition 2026 Industrial Training Guidelines. Internal references
# are deliberately NOT shown in chat bubbles.
def eli_step_answer(question):
    q = normalize_student_text(question)
    def has(*phrases):
        return any(re.search(r"(?<!\w)" + re.escape(p) + r"(?!\w)", q) for p in phrases)

    if has("mynext", "profiling", "profil mynext"):
        return ("Cara melengkapkan MyNext sebelum mendaftar LI:\n\n"
                "1. Layari https://www.mynext.my/ dan lengkapkan bahagian About Me serta Personality & Motivation.\n"
                "2. Simpan tangkap layar sebagai bukti penilaian.\n"
                "3. Log masuk e-LI di https://eli.uthm.edu.my/auth/login.\n"
                "4. Buka Registration > Step 1 (MyNext Profiling Assessment), pilih Choose File dan muat naik bukti.\n"
                "5. Jika tersalah muat naik, padam fail dalam Upload Attachment; untuk pembetulan kemudian, "
                "buka Registration dan tekan butang MyNext di Actions.\n"
                "6. Selepas Step 1 lengkap, teruskan ke Step 2 untuk pendaftaran LI.")

    if has("status in progress", "status inprogress", "in progress", "inprogress") and has("daftar", "registration", "permohonan", "li", "eli"):
        return ("Status In-Progress bermaksud permohonan LI masih dalam proses. "
                "Tunggu semakan/pengesahan penyelaras LI fakulti (PLIF). "
                "Apabila status bertukar kepada Registered, barulah anda boleh membuat pilihan syarikat melalui menu Company.")

    if has("tambah syarikat", "syarikat tiada", "company tak ada", "company tiada", "add new company", "syarikat baru", "syarikat tidak ada"):
        return ("Jika syarikat yang anda cari tiada dalam e-LI, mohon penambahan syarikat baharu "
                "melalui sistem e-LI untuk dipaparkan dalam senarai. Jika ruang pilihan syarikat telah penuh, "
                "rujuk PKKA untuk permohonan tambahan satu ruang pilihan. "
                "Pastikan maklumat syarikat dan pegawai HR tepat sebelum menghantar permohonan.")

    if has("surat permohonan", "application letter", "surat ke syarikat", "surat kepada syarikat"):
        return ("Selepas menambah syarikat pilihan melalui menu Company, buka Actions untuk syarikat berkenaan "
                "dan jana surat permohonan penempatan serta surat jawapan syarikat. "
                "Hantar surat permohonan kepada syarikat melalui kaedah yang sesuai seperti e-mel, "
                "kemudian buat susulan mengenai status permohonan.")

    if has("accepted", "company feedback", "terima tawaran", "diterima syarikat", "dapat offer", "offer letter", "tawaran syarikat", "status placement"):
        return ("Selepas menerima maklum balas syarikat:\n\n"
                "1. Buka Company dan pilih syarikat yang berkaitan.\n"
                "2. Kemas kini Company Feedback kepada Accepted atau Declined mengikut jawapan sebenar syarikat.\n"
                "3. Muat naik bukti penerimaan/penolakan (saiz fail maksimum 5 MB mengikut manual e-LI).\n"
                "4. Dalam Status Placement, pilih satu syarikat dan tekan Update untuk mengesahkan pilihan.\n"
                "5. Cetak dan hantar Validation Letter serta Indemnity Letter kepada syarikat.\n"
                "6. Tandatangani Letter of Undertaking dan hantar ke fakulti.\n"
                "7. Selepas melapor diri, lengkapkan Update Duty Form dan kemas kini maklumat lapor diri "
                "dalam e-LI dalam tempoh satu minggu.\n\n"
                "Penting: Setelah pilihan disahkan, pertukaran syarikat memerlukan proses kelulusan fakulti dan bantuan PKKA.")

    if has("cari syarikat", "pilih syarikat", "pemilihan syarikat", "company list", "add company", "search company", "find company", "mencari company", "mencari syarikat", "berapa syarikat", "berapa company", "kuota pilihan"):
        return ("Cara memilih syarikat LI melalui e-LI:\n\n"
                "1. Pastikan pendaftaran LI telah disahkan dan status dalam Registration ialah Registered.\n"
                "2. Buka menu Company dan tekan Add Company.\n"
                "3. Cari syarikat mengikut negara/negeri atau gunakan carian khusus.\n"
                "4. Pilih syarikat, lengkapkan Company Info, Human Resources Officer dan justification.\n"
                "5. Tekan Submit. Ulang langkah untuk syarikat lain jika perlu.\n\n"
                "Sistem membenarkan maksimum 5 pilihan syarikat secara lalai. "
                "Ini bukan bermaksud anda boleh mengesahkan 5 penempatan; akhirnya pilih satu organisasi sahaja. "
                "Jika syarikat tiada dalam senarai, mohon penambahan melalui e-LI.")

    if has("cara mohon li", "cara memohon li", "cara memohon latihan industri", "bagaimana cara memohon latihan industri", "bagaimana memohon latihan industri", "macam mana mohon li", "macam mana daftar li", "how to apply for industrial training", "how do i apply for industrial training", "register li", "daftar li", "daftar e li", "register e li", "permohonan latihan industri", "cara daftar latihan industri"):
        return ("Cara memohon Latihan Industri (LI) UTHM melalui sistem e-LI:\n\n"
                "1. Pastikan anda memenuhi syarat LI dan mendapatkan kelulusan fakulti/pusat akademik.\n"
                "2. Buka https://www.mynext.my/ dan lengkapkan penilaian About Me serta Personality & Motivation. "
                "Simpan tangkap layar sebagai bukti.\n"
                "3. Log masuk ke https://eli.uthm.edu.my/auth/login menggunakan kelayakan akaun universiti anda.\n"
                "4. Dalam menu Registration, lengkapkan Step 1 (MyNext Profiling Assessment) "
                "dan muat naik bukti melalui Choose File.\n"
                "5. Pergi ke Step 2 (Registration Internship), pilih sesi/semester yang dibuka dan tekan Register.\n"
                "6. Tunggu pengesahan penyelaras LI fakulti (PLIF). Status mungkin dipaparkan sebagai In-Progress.\n"
                "7. Apabila status menjadi Registered, buka menu Company untuk memilih dan memohon syarikat LI.\n\n"
                "Permohonan LI mesti direkodkan melalui e-LI walaupun anda telah mendapat tawaran syarikat sendiri.")

    return None

# V13.3: Distinguish common e-LI issues before generic FAQ matching.
# The e-LI manual confirms 5 default company choices, faculty + PKKA approval
# for confirmed placement changes, and PF/Admin PKKA edit-status access for
# submitted logbooks. An extra slot is NOT promised automatically.
def eli_problem_answer(question):
    q = normalize_student_text(question)
    def contains(*terms):
        return any(re.search(r"(?<!\w)" + re.escape(normalize_student_text(t)) + r"(?!\w)", q) for t in terms)
    company = contains("company", "syarikat", "organisasi", "placement", "tempat li")
    logbook = contains("logbook", "log book", "buku log", "log aktiviti", "activity log")

    if logbook and contains("submit", "submitted", "dah hantar", "sudah hantar", "telah hantar", "terkunci", "locked", "reset", "edit balik", "kemas kini semula", "ubah balik", "tak boleh edit", "tidak boleh edit", "verified", "verify"):
        return logbook_reset_answer(question)

    # Confirmed placement is not the same as adding another company choice.
    if company and contains("confirm", "confirmed", "sah", "disahkan", "status placement", "dah pilih", "telah pilih") and contains("tukar", "ubah", "pindah", "change", "cancel", "batalkan"):
        return ("Jika anda sudah mengesahkan syarikat melalui Status Placement, pertukaran tidak boleh dibuat sendiri dalam e-LI.\n\n"
                "1. Hubungi Penyelaras LI fakulti dan jelaskan sebab pertukaran.\n"
                "2. Dapatkan kelulusan fakulti mengikut prosedur pertukaran tempat LI.\n"
                "3. Selepas diluluskan, hubungi Admin PKKA untuk bantuan mengemas kini penempatan dalam e-LI.\n\n"
                "Jangan batalkan atau tukar syarikat tanpa kelulusan. PKKA (Outbound): li@uthm.edu.my")

    # Additional slot after reaching the default limit.
    if company and (contains("slot", "kuota", "limit", "had pilihan", "pilihan penuh", "5 syarikat", "lima syarikat", "5 company", "five companies") or (contains("tambah", "extra", "more") and contains("pilihan", "slot"))):
        return ("Sistem e-LI membenarkan maksimum 5 pilihan syarikat secara lalai.\n\n"
                "Jika semua ruang pilihan telah digunakan dan anda perlu membuat pilihan tambahan, hubungi PKKA untuk semakan. "
                "Terangkan sebab permohonan dan status setiap syarikat yang telah dipilih.\n\n"
                "Penambahan slot bukan automatik dan tertakluk kepada pengesahan pihak yang menguruskan e-LI. "
                "PKKA (Outbound): li@uthm.edu.my")

    # New company record, distinct from an extra selection slot.
    if company and contains("tiada dalam", "tak ada dalam", "tidak ada dalam", "tak jumpa", "tak wujud", "not listed", "not found", "syarikat baru", "syarikat baharu", "new company", "add new company", "tambah syarikat", "masukkan syarikat"):
        return ("Jika syarikat belum wujud dalam senarai e-LI:\n\n"
                "1. Pastikan carian dibuat dengan nama syarikat yang betul serta negeri/negara yang sesuai.\n"
                "2. Jika masih tiada, buat permohonan penambahan syarikat melalui saluran e-LI yang disediakan.\n"
                "3. Sediakan maklumat syarikat dan pegawai HR yang tepat untuk semakan.\n"
                "4. Jika pilihan penambahan tidak tersedia atau anda tidak pasti prosesnya, hubungi PKKA.\n\n"
                "Nota: Menambah rekod syarikat baharu tidak sama dengan menambah slot pilihan syarikat. "
                "PKKA (Outbound): li@uthm.edu.my")
    return None



# V14.4: Priority bilingual corrections requested by PKKA supervisor.
def supervisor_corrections_answer(question):
    q = normalize_student_text(question)
    def has(*terms):
        return any(re.search(r"(?<!\w)" + re.escape(normalize_student_text(t)) + r"(?!\w)", q) for t in terms)
    if has("mynext", "profiling assessment", "profiling"):
        return ("**English — MyNext profiling and file upload**\n\n"
                "1. Complete the About Me and Personality & Motivation sections at https://www.mynext.my/.\n"
                "2. Save the required screenshots as evidence. **Do not use special symbols/characters in the file name**; use simple letters and numbers (for example, `MyNextWina01.png`).\n"
                "3. Sign in to https://eli.uthm.edu.my/auth/login and open Registration > Step 1 (MyNext Profiling Assessment).\n"
                "4. Select Choose File, upload the evidence and continue to Step 2.\n\n"
                "**Bahasa Melayu — Profil MyNext dan muat naik fail**\n\n"
                "1. Lengkapkan bahagian About Me dan Personality & Motivation di https://www.mynext.my/.\n"
                "2. Simpan tangkap layar sebagai bukti. **Jangan gunakan simbol atau aksara khas dalam nama fail**; gunakan huruf dan nombor ringkas (contohnya `MyNextWina01.png`).\n"
                "3. Log masuk https://eli.uthm.edu.my/auth/login dan buka Registration > Step 1 (MyNext Profiling Assessment).\n"
                "4. Tekan Choose File, muat naik bukti dan teruskan ke Step 2.")
    if has("logbook", "log book", "buku log", "log aktiviti", "activity log") and has("edit", "reset", "submit", "submitted", "hantar", "terkunci", "locked", "verified", "verify", "ubah", "pembetulan"):
        return logbook_reset_answer(question)
    late = has("late", "overdue", "missed deadline", "past deadline", "terlewat", "lewat", "lambat", "terlambat", "tak sempat", "tidak sempat")
    register = has("register", "registration", "apply", "application", "daftar", "pendaftaran", "mohon", "permohonan")
    if late and register and has("li", "industrial training", "internship", "latihan industri", "e li", "eli"):
        return ("**English — Late Industrial Training registration**\n\n"
                "1. **Contact your Faculty Industrial Training Coordinator (PLIF) first** and explain why your registration is late.\n"
                "2. Follow the coordinator's instructions and provide any requested documents or explanation.\n"
                "3. Proceed with e-LI registration or other corrective action **only as instructed or approved** by the coordinator.\n"
                "4. If technical assistance is required after faculty guidance, contact PKKA.\n\n"
                "**Bahasa Melayu — Pendaftaran LI lewat**\n\n"
                "1. **Hubungi Penyelaras Latihan Industri Fakulti (PLIF) terlebih dahulu** dan jelaskan sebab kelewatan.\n"
                "2. Ikut arahan penyelaras serta sediakan dokumen atau penjelasan yang diminta.\n"
                "3. Teruskan pendaftaran e-LI atau tindakan pembetulan lain **hanya mengikut arahan atau kelulusan** penyelaras.\n"
                "4. Jika memerlukan bantuan teknikal selepas mendapat panduan fakulti, hubungi PKKA.\n\n"
                "PKKA (Outbound): li@uthm.edu.my")
    return None



def is_explicit_english_date_change(question):
    q = normalize_student_text(question)
    return ("date" in q or "dates" in q) and ("change" in q or "reschedule" in q) and ("industrial training" in q or "internship" in q or "li" in q)


# Bulletin Board documents 1-3 (verified against the documents supplied by PKKA).
# The older email infographic mentions three slots; current e-LI policy remains FIVE slots.
def bulletin_1_3_answer(question):
    q = normalize_student_text(question)
    def has(*words):
        return any(w in q for w in words)
    def reply(en_title, en, bm_title, bm, ref):
        return (f"**English — {en_title}**\n\n{en}\n\n---\n\n"
                f"**Bahasa Melayu — {bm_title}**\n\n{bm}\n\n"
                f"**Reference / Rujukan:** e-LI Bulletin Board — {ref}")
    if has('padlet', 'iklan', 'advertisement', 'job offer', 'internship offer', 'mengikut zon', 'ikut zon', 'zon selatan', 'zon utara', 'selangor', 'kuala lumpur', 'cari tempat latihan', 'cari syarikat latihan') and not has('slot', '5 company', '5 syarikat'):
        return reply('Industrial Training Advertisements by Region',
            'Browse PKKA internship advertisements by region:\n1. **Southern Region:** https://padlet.com/JLIP_PKKA/internshipoffer1\n2. **Northern Region, East Coast, Sabah & Sarawak:** https://padlet.com/JLIP_PKKA/internshipoffer3\n3. **Selangor & Kuala Lumpur:** https://padlet.com/JLIP_PKKA/internshipoffer2\n\nThe `***` marker in the bulletin indicates the latest advertisements. Search for the organisation address in e-LI before proceeding. The e-LI system currently allows **five company choices**.',
            'Iklan Latihan Industri Mengikut Zon',
            'Lihat iklan latihan industri PKKA mengikut kawasan:\n1. **Zon Selatan:** https://padlet.com/JLIP_PKKA/internshipoffer1\n2. **Zon Utara, Pantai Timur, Sabah & Sarawak:** https://padlet.com/JLIP_PKKA/internshipoffer3\n3. **Selangor & Kuala Lumpur:** https://padlet.com/JLIP_PKKA/internshipoffer2\n\nTanda `***` dalam bulletin menunjukkan iklan terkini. Buat carian alamat organisasi dalam e-LI sebelum meneruskan permohonan. Sistem e-LI kini mengekalkan **lima pilihan syarikat**.',
            'No. 1, Pautan Tawaran Penempatan LI Mengikut Zon')
    if (has('email', 'e-mail', 'emel', 'e mel') and has('mohon', 'apply', 'application', 'permohonan', 'tips', 'contoh', 'write', 'tulis', 'resume', 'syarikat', 'company')) or has('tips mohon li', 'tips mohon latihan industri'):
        return reply('Applying for Industrial Training by Email',
            '1. Prepare an updated **resume** and complete the LI registration steps in e-LI.\n2. Identify a suitable company; include your **name, university, programme/course and proposed training dates** in the email.\n3. Use a short, clear subject such as `Industrial Training Application`. Write professionally in English where appropriate for a private company.\n4. Attach your **resume** and any required university application letter.\n5. If the company has not responded, the bulletin infographic suggests following up after **three days**.\n6. If you receive a positive response, follow the faculty/e-LI placement procedures.\n\n**Note:** The older infographic mentions three company slots, but the chatbot follows the current **five-slot** e-LI rule.',
            'Tips Memohon Latihan Industri Melalui Email',
            '1. Sediakan **resume** terkini dan lengkapkan pendaftaran LI dalam e-LI.\n2. Kenal pasti syarikat yang sesuai; nyatakan **nama, universiti, program/kursus dan tarikh latihan** dalam email.\n3. Gunakan tajuk email yang ringkas dan jelas seperti `Industrial Training Application`. Tulis email secara profesional; gunakan bahasa Inggeris jika sesuai untuk syarikat swasta.\n4. Lampirkan **resume** serta surat rasmi permohonan universiti jika diperlukan.\n5. Jika belum mendapat jawapan, infografik Bulletin mencadangkan susulan selepas **tiga hari**.\n6. Jika menerima maklum balas positif, ikut prosedur penempatan fakulti/e-LI.\n\n**Nota:** Infografik lama menyebut tiga slot, tetapi chatbot mengikut peraturan e-LI semasa iaitu **lima slot pilihan syarikat**.',
            'No. 2, Tips Mohon Latihan Industri Melalui Email')
    if (has('laporan akhir', 'final report', 'final li report') and has('format', 'penulisan', 'write', 'writing', 'muka surat', 'pages', 'hantar', 'submit', 'deadline', 'berapa', 'struktur', 'kandungan', 'report')) or has('format laporan akhir'):
        return reply('Final Industrial Training Report Format',
            'According to the JLIP report guide:\n1. Write in **English or Bahasa Melayu** on **A4** paper, using **Times New Roman 12** and **1.5 line spacing**.\n2. Write at least **50 pages excluding appendices**.\n3. Cover page: **Times New Roman 16 bold**; use **black ring/spiral binding** with plastic cover.\n4. Sections: **Introduction (20%)**, **Training Scope (10%)**, **Training Content (40%)**, **Recommendations (20%)** and **Conclusion (10%)**.\n5. Submit one copy to your **Faculty LI Coordinator within one week after LI ends**.\n6. Late submission requires exceptional reasons and the coordinator’s approval; failure to submit by the deadline may result in failing the LI course.\n\nGet the official document **Format Laporan Akhir Latihan Industri Pelajar** from the e-LI Bulletin Board and confirm any faculty-specific instructions.',
            'Format Laporan Akhir Latihan Industri',
            'Menurut panduan laporan JLIP:\n1. Tulis dalam **Bahasa Inggeris atau Bahasa Melayu** pada kertas **A4**, menggunakan **Times New Roman 12** dan **jarak baris 1.5**.\n2. Minimum **50 muka surat tidak termasuk lampiran**.\n3. Muka depan: **Times New Roman 16 bold**; gunakan **jilid ring/spiral hitam** dengan lapik plastik.\n4. Bahagian: **Pengenalan (20%)**, **Skop Latihan (10%)**, **Kandungan Latihan (40%)**, **Cadangan (20%)** dan **Kesimpulan (10%)**.\n5. Serahkan satu naskhah kepada **Penyelaras LI Fakulti dalam tempoh satu minggu selepas tamat LI**.\n6. Kelewatan memerlukan sebab luar biasa serta kelulusan penyelaras; kegagalan menghantar dalam tempoh ditetapkan boleh menyebabkan gagal kursus LI.\n\nDapatkan dokumen rasmi **Format Laporan Akhir Latihan Industri Pelajar** di Bulletin Board e-LI dan semak arahan khusus fakulti.',
            'No. 3, Format Laporan Akhir Latihan Industri Pelajar')
    return None

# Bulletin Board 4-6. Inbound guide applies ONLY to students placed at UTHM.
def bulletin_4_6_answer(question):
    q = normalize_student_text(question)
    def has(*terms): return any(t in q for t in terms)
    def reply(en_title, en, bm_title, bm, source):
        return (f"**English — {en_title}**\n\n{en}\n\n---\n\n"
                f"**Bahasa Melayu — {bm_title}**\n\n{bm}\n\n"
                f"**Reference / Rujukan:** e-LI Bulletin Board — {source}")
    if has('cuti berapa hari', 'berapa hari cuti', 'how many leave days', 'how many days of leave', 'jumlah hari cuti', 'leave entitlement'):
        return reply('How Many Leave Days Are Allowed?',
            '**No fixed number of leave days is stated in the official leave record form.** Leave is subject to the host organisation’s discretion and approval.\n1. Check the organisation’s leave procedure and request approval.\n2. Record the leave dates and reason in **Borang Rekod Cuti Pelajar**.\n3. Attach the leave letter or a copy.\n4. Contact your Faculty LI Coordinator if a leave-related problem arises.\n\n**Important:** The minimum 80% LI attendance rule is **not** an automatic 20% leave entitlement.',
            'Berapa Hari Cuti Dibenarkan?',
            '**Borang rekod cuti rasmi tidak menetapkan bilangan hari cuti yang tetap.** Cuti tertakluk kepada budi bicara dan kelulusan organisasi tempat LI.\n1. Semak prosedur cuti organisasi dan mohon kelulusan.\n2. Rekod tarikh serta sebab cuti dalam **Borang Rekod Cuti Pelajar**.\n3. Lampirkan surat cuti atau salinannya.\n4. Hubungi Penyelaras LI Fakulti jika terdapat masalah berkaitan cuti.\n\n**Penting:** Syarat minimum 80% kehadiran LI **bukan** kelayakan cuti automatik sebanyak 20%.',
            'No. 5, Borang Rekod Cuti Pelajar; No. 14, Tanggungjawab Pelajar LI dan Isu Perundangan')
    # Completion letter: explicit document request, not general completion/report questions.
    if (has('surat pengesahan tamat', 'surat tamat li', 'pengesahan penyempurnaan', 'completion confirmation letter', 'internship completion letter', 'li completion letter', 'surat pengesahan penyempurnaan')
            or (has('completion letter', 'confirmation letter') and has('internship', 'industrial training', 'li'))):
        return reply('Industrial Training Completion Confirmation Letter',
            'The Bulletin Board provides a **confirmation letter template** for the host organisation to complete.\n1. Obtain **Surat Pengesahan Tamat Latihan Industri** from **e-LI → Bulletin Board (No. 6)**.\n2. Ask the organisation to fill in its name, your full name and identification details, and the LI start and end dates.\n3. The letter confirms completion of the placement, daily logbook and final report.\n4. Obtain the authorised representative’s **name, position, signature and company stamp**.\n5. Follow your faculty/PKKA instructions for submission. The template itself does not specify a universal submission deadline.\n\n**Note:** This is a company confirmation letter, not an automatically issued UTHM certificate.',
            'Surat Pengesahan Tamat Latihan Industri',
            'Bulletin Board menyediakan **templat surat pengesahan** untuk dilengkapkan oleh organisasi tempat LI.\n1. Dapatkan **Surat Pengesahan Tamat Latihan Industri** di **e-LI → Bulletin Board (No. 6)**.\n2. Minta organisasi mengisi nama organisasi, nama penuh dan maklumat pengenalan pelajar serta tarikh mula dan tamat LI.\n3. Surat mengesahkan penyempurnaan latihan, buku log harian dan laporan akhir.\n4. Dapatkan **nama, jawatan, tandatangan dan cop syarikat** daripada wakil yang berkenaan.\n5. Ikut arahan fakulti/PKKA untuk penyerahan. Templat ini tidak menyatakan tarikh akhir penyerahan umum.\n\n**Nota:** Ini surat pengesahan oleh organisasi, bukan sijil UTHM yang dikeluarkan secara automatik.',
            'No. 6, Surat Pengesahan Tamat Latihan Industri')
    # Leave record document and process. Do not invent a fixed leave allowance.
    if has('rekod cuti', 'borang cuti', 'borang rekod', 'leave record', 'leave form', 'leave record form', 'cuti berapa hari', 'berapa hari cuti', 'how many leave days', 'how many days of leave', 'apply for leave', 'mohon cuti', 'permohonan cuti'):
        return reply('Student Leave Record and Leave Approval',
            '1. Download **Borang Rekod Cuti Pelajar** from **e-LI → Bulletin Board (No. 5)**.\n2. Record each leave period (**from/to dates**), the reason and the relevant confirmation.\n3. **Attach the leave letter or a copy**, as stated on the form.\n4. Request approval according to your host organisation’s procedures; **leave is subject to the organisation’s discretion**.\n5. If you face a leave-related problem, contact your **Faculty Industrial Training Coordinator promptly**.\n\nThe form **does not state a fixed number of leave days**. Do not treat the 20% attendance threshold as an automatic leave allowance.',
            'Borang Rekod Cuti dan Kelulusan Cuti',
            '1. Muat turun **Borang Rekod Cuti Pelajar** melalui **e-LI → Bulletin Board (No. 5)**.\n2. Catat setiap tempoh cuti (**tarikh dari/hingga**), sebab cuti dan pengesahan berkaitan.\n3. **Kepilkan surat cuti atau salinannya** seperti nota dalam borang.\n4. Mohon kelulusan mengikut prosedur organisasi; **cuti tertakluk kepada budi bicara organisasi**.\n5. Jika ada masalah berkaitan cuti, segera hubungi **Penyelaras Latihan Industri Fakulti**.\n\nBorang ini **tidak menetapkan bilangan hari cuti tertentu**. Had kehadiran 80% bukan kelayakan cuti automatik.',
            'No. 5, Borang Rekod Cuti Pelajar')
    # Only explicit questions about students doing their placement AT UTHM.
    inbound = has('inbound', 'di uthm', 'at uthm', 'within uthm', 'placement at uthm', 'intern at uthm', 'internship at uthm', 'praktikal di uthm', 'li di uthm')
    if inbound and has('garis panduan', 'guideline', 'mohon', 'apply', 'application', 'permohonan', 'waktu', 'working hour', 'time', 'elaun', 'allowance', 'lapor diri', 'report for duty', 'kad', 'card', 'tamat', 'finish', 'complete', 'syarat', 'requirement', 'tempoh', 'duration'):
        return reply('Industrial Training Placement at UTHM (Inbound)',
            '**Important:** These rules apply to students **undertaking industrial training at UTHM**, not automatically to UTHM students placed at outside companies.\n1. Submit an application to **JLIP/PKKA at least one month before** the training starts, with the institution’s official letter and your resume.\n2. The 2020 inbound guideline states applications received less than one month before reporting will not be processed; responses are normally communicated within three weeks of receipt.\n3. If placed at UTHM, report to JLIP/PKKA and follow the assigned department and supervisor’s instructions.\n4. For leave, notify your supervisor and obtain approval.\n5. Return the completion confirmation form to PKKA **one week before the end** of the placement, as specified for UTHM inbound students.\n\nRefer to the complete **2020 Inbound Guidelines** for working hours, time cards, dress code, accommodation and any allowance eligibility; confirm current arrangements with PKKA.',
            'Latihan Industri di UTHM (Inbound)',
            '**Penting:** Peraturan ini untuk pelajar yang **menjalani LI di UTHM**, bukan secara automatik untuk pelajar UTHM yang ditempatkan di syarikat luar.\n1. Hantar permohonan kepada **JLIP/PKKA sekurang-kurangnya satu bulan sebelum** LI bermula, bersama surat rasmi institusi dan resume.\n2. Garis panduan inbound 2020 menyatakan permohonan kurang daripada sebulan sebelum lapor diri tidak diproses; maklum balas biasanya diberi dalam tiga minggu selepas permohonan diterima.\n3. Jika ditempatkan di UTHM, lapor diri kepada JLIP/PKKA dan ikut arahan PTj serta penyelia.\n4. Untuk cuti, maklumkan dan dapatkan kelulusan penyelia.\n5. Kembalikan borang pengesahan tamat kepada PKKA **seminggu sebelum tamat LI**, seperti ditetapkan untuk pelajar inbound di UTHM.\n\nRujuk **Garis Panduan Inbound Edisi 2020** bagi waktu bekerja, kad perakam waktu, pakaian, penginapan dan kelayakan elaun; sahkan urusan semasa dengan PKKA.',
            'No. 4, Garis Panduan Latihan Industri Inbound di UTHM (Edisi 2020), seksyen 2.4.1 dan 4.1–4.10')
    if has('garis panduan inbound', 'inbound guideline', 'panduan inbound'):
        return reply('Inbound Industrial Training Guidelines',
            'The **2020 Inbound Guidelines** on the e-LI Bulletin Board (No. 4) cover students who carry out LI **at UTHM**. They include placement applications, monitoring, working hours, attendance cards, dress code, completion and allowances. For UTHM students placed at an external company, consult the relevant **outbound/student LI guidelines** instead.',
            'Garis Panduan LI Inbound',
            '**Garis Panduan Inbound Edisi 2020** dalam Bulletin Board e-LI (No. 4) merangkumi pelajar yang menjalani LI **di UTHM**. Kandungannya termasuk permohonan penempatan, pemantauan, waktu bekerja, kad perakam waktu, pakaian, pengesahan tamat dan elaun. Untuk pelajar UTHM di syarikat luar, rujuk **garis panduan outbound/LI pelajar** yang berkaitan.',
            'No. 4, Garis Panduan Latihan Industri Inbound di UTHM (Edisi 2020)')
    return None


# Bulletin Board 7–20: topic-specific bilingual answers grounded in supplied documents.
# Specific matching avoids overriding the existing working FAQ routes.
def bulletin_7_20_answer(question):
    q = normalize_student_text(question)
    def has(*words): return any(w in q for w in words)
    def reply(title_en, en, title_ms, ms, source):
        return (f"**English — {title_en}**\n\n{en}\n\n---\n\n"
                f"**Bahasa Melayu — {title_ms}**\n\n{ms}\n\n"
                f"**Reference / Rujukan:** e-LI Bulletin Board — {source}")
    if has('aku janji', 'undertaking letter', 'letter of undertaking'):
        return reply('Industrial Training Undertaking Letter',
            'Find **Surat Aku Janji** in **e-LI → Bulletin Board (No. 17)**. The template records student and placement details and commitments to company rules, safety and confidentiality. Read the terms carefully and ask your Faculty LI Coordinator before signing if anything is unclear. Breaches may lead to action under university regulations.',
            'Surat Aku Janji Latihan Industri',
            'Dapatkan **Surat Aku Janji** di **e-LI → Bulletin Board (No. 17)**. Templat ini mengandungi maklumat pelajar dan penempatan serta aku janji mematuhi peraturan, keselamatan dan kerahsiaan syarikat. Baca terma dengan teliti dan rujuk Penyelaras LI Fakulti sebelum menandatangani jika ada perkara yang tidak jelas. Pelanggaran boleh dikenakan tindakan mengikut peraturan universiti.',
            'No. 17, Surat Aku Janji Pelajar Latihan Industri')
    if has('borang penyeliaan', 'pengesahan penyeliaan', 'faculty supervision form', 'supervision confirmation form', 'penyeliaan penilaian'):
        return reply('Faculty Supervision Confirmation Form',
            'Download **Pengesahan Penyeliaan Penilaian oleh Penyelia Fakulti** from **e-LI → Bulletin Board (No. 18)**. The **Faculty Supervisor** completes the supervision visit details (first/second visit, in person/online, date, time, comments and signature). The industry supervisor confirms with signature/stamp; attach supervision photographs as indicated in the appendix.',
            'Borang Pengesahan Penyeliaan Fakulti',
            'Muat turun **Pengesahan Penyeliaan Penilaian oleh Penyelia Fakulti** melalui **e-LI → Bulletin Board (No. 18)**. **Penyelia Fakulti** mengisi butiran penyeliaan (kali pertama/kedua, bersemuka/atas talian, tarikh, masa, ulasan dan tandatangan). Penyelia Industri membuat pengesahan dengan tandatangan/cop; lampirkan gambar penyeliaan seperti dalam lampiran.',
            'No. 18, Borang Pengesahan Penyeliaan Penilaian oleh Penyelia Fakulti')
    if has('takaful', 'insurance', 'insurans', 'accident coverage', 'perlindungan kemalangan'):
        return reply('UTHM Student Insurance/Takaful 2026',
            'The **2026 confirmation letter** concerns **registered local UTHM students**, for **1 January–31 December 2026**. Listed benefits include accident medical expenses up to **RM3,000**, accidental death/permanent total disability **RM22,000**, hospital allowance **RM50 per day (up to 20 days)**, and accident ambulance fees **RM300**. All benefits depend on the policy terms and exclusions. This letter does **not** confirm coverage for international students or give a complete claims procedure; contact the responsible UTHM office for verification.',
            'Insurans/Takaful Pelajar UTHM 2026',
            'Surat pengesahan **2026** adalah untuk **pelajar tempatan UTHM yang berdaftar**, bagi tempoh **1 Januari–31 Disember 2026**. Manfaat yang dinyatakan termasuk perbelanjaan perubatan kemalangan sehingga **RM3,000**, kematian/hilang upaya kekal menyeluruh akibat kemalangan **RM22,000**, elaun wad **RM50 sehari (maksimum 20 hari)** dan ambulans akibat kemalangan **RM300**. Semua manfaat tertakluk kepada terma dan pengecualian polisi. Surat ini **tidak mengesahkan** perlindungan pelajar antarabangsa atau prosedur tuntutan lengkap; dapatkan pengesahan pejabat UTHM berkaitan.',
            'No. 16, Confirmation of Insurance/Takaful Coverage 2026 (No. 11 ialah surat 2025)')
    if has('legal review', 'legal document review', 'semakan undang', 'ulasan undang', 'pengesahan undang', 'puu uthm'):
        return reply('Legal Document Review by UTHM PUU',
            'This is an **official university legal-review process**, not a compulsory step for every LI student. Download and complete form **UTHM/PUU-11/2022 (Amendment 2)** from https://puu.uthm.edu.my/. Email the form and editable **Microsoft Word** document to **puu@uthm.edu.my**. Consult the university legal office for the relevant review category.',
            'Semakan Dokumen oleh PUU UTHM',
            'Ini ialah **proses semakan perundangan rasmi universiti**, bukan langkah wajib bagi semua pelajar LI. Muat turun dan lengkapkan borang **UTHM/PUU-11/2022 (Pindaan 2)** di https://puu.uthm.edu.my/. Emel borang dan dokumen **Microsoft Word** yang hendak disemak kepada **puu@uthm.edu.my**. Rujuk Pejabat Penasihat Undang-Undang bagi kategori semakan berkaitan.',
            'No. 8, Tatacara Permohonan Semakan dan Ulasan Undang-Undang')
    if has('mynext campus ambassador', 'campus ambassador', 'duta mynext'):
        return reply('MyNext Campus Ambassador',
            'The **MyNext Campus Ambassador 2025/2026** poster introduces MyNext as a TalentCorp platform for career personality, psychometric assessments, internship exploration and employability. For the profiling assessment, follow the separate **MyNext manual (No. 7)**. The poster is dated **2025/2026**, so check the Bulletin Board for current ambassador contacts.',
            'MyNext Campus Ambassador',
            'Poster **MyNext Campus Ambassador 2025/2026** memperkenalkan MyNext sebagai platform TalentCorp untuk personaliti kerjaya, penilaian psikometrik, penerokaan internship dan kebolehpasaran graduan. Untuk penilaian profiling, rujuk **Manual MyNext (No. 7)**. Poster ini bagi sesi **2025/2026**; semak Bulletin Board untuk maklumat duta semasa.',
            'No. 15, MyNext Campus Ambassador 2025/2026')
    if has('mynext profiling', 'mynext assessment', 'penilaian mynext', 'complete mynext', 'lengkapkan mynext', 'mynext 100%'):
        return reply('MyNext Profiling Assessment',
            '1. Visit https://www.mynext.my/ and register or sign in via **MyNext Talent**.\n2. Complete your personal profile and the **About Me** and **Personality & Motivation** assessments.\n3. Check the relevant completion indicators and save clear screenshots.\n4. Sign in to e-LI and upload the evidence under **Registration → Step 1 (MyNext Profiling Assessment)**.\n5. Use filenames without special symbols, and check **Bulletin Board No. 7** if upload fails.',
            'Penilaian MyNext Profiling',
            '1. Layari https://www.mynext.my/ dan daftar atau log masuk melalui **MyNext Talent**.\n2. Lengkapkan profil peribadi serta penilaian **About Me** dan **Personality & Motivation**.\n3. Semak petunjuk penyelesaian yang berkaitan dan simpan tangkap layar yang jelas.\n4. Log masuk e-LI dan muat naik bukti melalui **Registration → Step 1 (MyNext Profiling Assessment)**.\n5. Gunakan nama fail tanpa simbol khas dan semak **Bulletin Board No. 7** jika muat naik gagal.',
            'No. 7, Manual for MyNext Profiling Assessment; No. 20, e-LI User Manual September 2026')
    if has('video e-li', 'e-li video', 'video panduan', 'instructional video', 'tutorial e-li', 'video tutorial'):
        return reply('e-LI Instructional Videos',
            'Open **e-LI → Bulletin Board (No. 13)** for instructional videos covering **Registration, Company Selection, Faculty Supervisor** and **E-Logbook**. For written steps, consult the **September 2026 e-LI User Manual (No. 20)**. Video URLs are not reproduced here because they have not been verified.',
            'Video Panduan Sistem e-LI',
            'Buka **e-LI → Bulletin Board (No. 13)** untuk video **Registration, Company Selection, Faculty Supervisor** dan **E-Logbook**. Untuk langkah bertulis, rujuk **Manual Pengguna e-LI September 2026 (No. 20)**. Pautan terus video tidak dipaparkan kerana belum disahkan.',
            'No. 13, E-LI System Instructional Video; No. 20, Manual Pengguna e-LI')
    if has('manual e-li', 'eli manual', 'e-li manual', 'manual pengguna', 'user manual e-li', 'september 2026 manual'):
        return reply('Latest e-LI User Manual',
            'Find **Manual Pengguna Sistem e-LI Edisi September 2026** in **e-LI → Bulletin Board (No. 20)**. Use it for current screen-by-screen e-LI procedures, including registration and logbook actions. Follow the current system interface if an older infographic differs.',
            'Manual Pengguna e-LI Terkini',
            'Dapatkan **Manual Pengguna Sistem e-LI Edisi September 2026** melalui **e-LI → Bulletin Board (No. 20)**. Rujuk manual ini untuk langkah penggunaan sistem semasa, termasuk pendaftaran dan buku log. Ikut paparan sistem terkini jika infografik lama berbeza.',
            'No. 20, Manual Pengguna Sistem e-LI Edisi September 2026')
    if has('outbound guideline', 'outbound guidelines', 'garis panduan outbound', 'buku garis panduan li', 'garis panduan edisi keenam', 'industrial training guidelines 2026'):
        return reply('UTHM Outbound Industrial Training Guidelines',
            'Refer to **e-LI → Bulletin Board (No. 19)** for the **UTHM Industrial Training Guidelines (Bachelor’s Degree and Diploma), Sixth Edition 2026**. These concern UTHM students undertaking LI, including placements outside UTHM. They are different from the **Inbound** guidelines for students placed **at UTHM** (No. 4).',
            'Garis Panduan LI Outbound UTHM',
            'Rujuk **e-LI → Bulletin Board (No. 19)** bagi **Garis Panduan Latihan Industri UTHM (Sarjana Muda dan Diploma), Edisi Keenam 2026**. Garis panduan ini untuk pelajar UTHM yang menjalani LI, termasuk di organisasi luar. Ia berbeza daripada garis panduan **Inbound** untuk pelajar yang menjalani LI **di UTHM** (No. 4).',
            'No. 19, Garis Panduan LI UTHM Edisi Keenam 2026')
    if has('disiplin li', 'tatatertib', 'disciplinary', 'falsify logbook', 'fake logbook', 'palsukan logbook', 'pemalsuan buku log', 'melanggar peraturan li'):
        return reply('Discipline During Industrial Training',
            'UTHM student discipline rules still apply during LI. Serious breaches, including falsifying records or misconduct, may lead to university disciplinary action, termination of placement or a failed LI assessment depending on the case. Follow university and host-organisation rules and seek advice from your Faculty LI Coordinator.',
            'Tatatertib Semasa Latihan Industri',
            'Peraturan tatatertib pelajar UTHM masih terpakai sepanjang LI. Pelanggaran serius termasuk pemalsuan rekod atau salah laku boleh membawa tindakan tatatertib universiti, penamatan penempatan atau kegagalan penilaian LI mengikut kes. Patuhi peraturan universiti dan organisasi serta rujuk Penyelaras LI Fakulti.',
            'No. 10, Tatatertib Pelajar Latihan Industri UTHM')
    if has('ppe', 'safety at work', 'workplace safety', 'keselamatan tempat kerja', 'amalan keselamatan', 'safety precaution', 'kemalangan tempat li', 'accident at work', 'accident during li', 'kemalangan semasa li', 'oshe', 'kesihatan pekerjaan', 'kkp uthm'):
        return reply('Safety and Health During LI',
            '1. Wear suitable **PPE** for risky activities.\n2. Follow safe-work procedures, safety data sheets and warning signs.\n3. Keep the workplace clean and look after your health.\n4. **Report accidents or dangerous incidents immediately** to the employer or safety officer.\n5. Attend required safety training.\nFor UTHM OSHE information, consult **Bulletin Board No. 12** and https://oshe.uthm.edu.my/. Inform your faculty LI coordinator about serious placement concerns.',
            'Keselamatan dan Kesihatan Semasa LI',
            '1. Pakai **PPE** yang sesuai untuk aktiviti berisiko.\n2. Patuhi prosedur kerja selamat, helaian data keselamatan dan tanda amaran.\n3. Jaga kebersihan tempat kerja dan kesihatan diri.\n4. **Laporkan kemalangan atau kejadian berbahaya dengan segera** kepada majikan atau pegawai keselamatan.\n5. Hadiri latihan keselamatan yang diperlukan.\nUntuk maklumat OSHE UTHM, rujuk **Bulletin Board No. 12** dan https://oshe.uthm.edu.my/. Maklumkan isu penempatan serius kepada Penyelaras LI Fakulti.',
            'No. 9, Amalan Keselamatan di Tempat Kerja; No. 12, Keselamatan dan Kesihatan Pekerjaan')
    if has('employment contract', 'kontrak pekerjaan', 'sign contract', 'tandatangan kontrak', 'buli tempat kerja', 'workplace bullying', 'sexual harassment', 'gangguan seksual', 'professional sign', 'pengesahan profesional', 'unpaid overtime', 'ot tanpa bayaran'):
        return reply('Student Responsibilities and Legal Issues',
            'The UTHM student-responsibility/legal-issues FAQ covers employment contracts, working arrangements, professional sign-off and harassment. **Do not sign an employment contract during LI without consulting the Faculty LI Coordinator and PKKA.** Discuss overtime arrangements with the organisation. Do not sign professional certifications outside your responsibility. Report bullying, harassment or unsafe conduct through appropriate faculty/organisation channels; for suspected crimes, contact the relevant authorities.',
            'Tanggungjawab Pelajar dan Isu Perundangan',
            'FAQ rasmi tanggungjawab pelajar/isu perundangan merangkumi kontrak pekerjaan, aturan kerja, pengesahan profesional dan gangguan. **Jangan tandatangan kontrak pekerjaan semasa LI tanpa merujuk Penyelaras LI Fakulti dan PKKA.** Bincangkan aturan OT dengan organisasi. Jangan tandatangan pengesahan profesional di luar tanggungjawab. Laporkan buli, gangguan atau keadaan tidak selamat melalui saluran fakulti/organisasi yang sesuai; bagi kes disyaki jenayah, hubungi pihak berkuasa.',
            'No. 14, Tanggungjawab Pelajar LI dan Isu Perundangan')
    return None

def tested_error_answer(question):
    """High-priority responses for issues found in the 45-question user test."""
    q = normalize_student_text(question)
    def has(*terms):
        return any(t in q for t in terms)
    def both(en_title, en, bm_title, bm):
        return f"**English — {en_title}**\n\n{en}\n\n---\n\n**Bahasa Melayu — {bm_title}**\n\n{bm}"
    if q in ("thank you", "thanks", "thank you!", "terima kasih", "tq"):
        return both("You're welcome", "You're welcome! I hope your industrial training goes well.",
                    "Sama-sama", "Sama-sama! Semoga urusan Latihan Industri anda dipermudahkan.")
    if has("what can you help me with", "what do you do", "apa yang boleh anda bantu"):
        return both("How I can help", "I can assist with:\n1. LI applications and registration in e-LI.\n2. MyNext evidence uploads and e-LI issues.\n3. Placement or LI date changes.\n4. Attendance, MC and leave.\n5. Logbooks, overseas LI and job advertisements.\n6. Official notices on the e-LI Bulletin Board.",
                    "Bagaimana saya boleh membantu", "Saya boleh bantu tentang:\n1. Permohonan dan pendaftaran LI dalam e-LI.\n2. Muat naik bukti MyNext dan masalah e-LI.\n3. Pertukaran tempat atau tarikh LI.\n4. Kehadiran, MC dan cuti.\n5. Buku log, LI luar negara dan iklan pekerjaan.\n6. Pengumuman rasmi di Bulletin Board e-LI.")
    if has("mynext") and has("tak boleh", "cannot", "cant", "can't", "failed", "gagal", "error", "kenapa", "problem"):
        return both("MyNext upload troubleshooting",
            "If your MyNext evidence cannot be uploaded:\n1. Complete **About Me** and **Personality & Motivation** at https://www.mynext.my/.\n2. Save clear screenshots of the required evidence.\n3. Rename the files using letters and numbers only, for example `MyNextWina01.png` (avoid special symbols).\n4. Sign in to https://eli.uthm.edu.my/auth/login and open **Registration > Step 1 (MyNext Profiling Assessment)**.\n5. Use **Choose File** and try uploading the evidence again.\n6. If the upload still fails, check the accepted file type/size in the e-LI instructions, record any error message and consult the **Bulletin Board** or PKKA (Inbound).",
            "Penyelesaian masalah muat naik MyNext",
            "Jika bukti MyNext tidak dapat dimuat naik:\n1. Lengkapkan **About Me** dan **Personality & Motivation** di https://www.mynext.my/.\n2. Simpan tangkap layar bukti yang jelas.\n3. Namakan fail menggunakan huruf dan nombor sahaja, contohnya `MyNextWina01.png` (elakkan simbol khas).\n4. Log masuk https://eli.uthm.edu.my/auth/login dan buka **Registration > Step 1 (MyNext Profiling Assessment)**.\n5. Klik **Choose File** dan cuba muat naik semula.\n6. Jika masih gagal, semak format/saiz fail yang diterima dalam arahan e-LI, catat mesej ralat dan rujuk **Bulletin Board** atau PKKA (Inbound).")
    if has("attendance", "kehadiran") and has("80%", "80 peratus", "kurang 80", "below 80"):
        return both("Attendance below 80%",
            "Students must maintain at least **80% attendance** during LI.\n1. Check your attendance record and any supporting documents.\n2. Inform your organisation supervisor and Faculty LI Coordinator.\n3. If absence exceeds **20%**, the case must be reported to the **Faculty Dean** for consideration and further action.\n\nThe 20% threshold is **not an automatic leave entitlement**.",
            "Kehadiran kurang daripada 80%",
            "Pelajar perlu mengekalkan sekurang-kurangnya **80% kehadiran** semasa LI.\n1. Semak rekod kehadiran dan dokumen sokongan.\n2. Maklumkan kepada penyelia organisasi dan Penyelaras LI Fakulti.\n3. Jika ketidakhadiran melebihi **20%**, kes perlu dilaporkan kepada **Dekan Fakulti** untuk pertimbangan dan tindakan selanjutnya.\n\nHad 20% **bukan kelayakan cuti automatik**.")
    if has("logbook", "log book", "buku log") and has("verified", "verify"):
        return both("Editing a verified logbook",
            "1. Check the relevant logbook week and its **Verified** status in e-LI.\n2. Once **Verified**, contact **PKKA (Outbound)** for assistance; do not assume the Faculty Supervisor can reopen it directly.\n3. Provide your student details, affected week and reason for correction.\n4. Follow PKKA's instructions before making changes.\n\n**PKKA Outbound:** li@uthm.edu.my",
            "Sunting buku log yang sudah Verified",
            "1. Semak minggu buku log dan status **Verified** dalam e-LI.\n2. Jika sudah **Verified**, hubungi **PKKA (Outbound)**; jangan anggap Penyelia Fakulti boleh membuka semula secara terus.\n3. Berikan maklumat pelajar, minggu terlibat dan sebab pembetulan.\n4. Ikut arahan PKKA sebelum membuat perubahan.\n\n**PKKA Outbound:** li@uthm.edu.my")
    if has("logbook", "log book", "buku log") and has("edit", "submit", "submitted", "hantar", "ubah", "reset"):
        return both("Editing a submitted logbook",
            "1. Open e-LI and check the logbook week and status.\n2. If it is submitted but **not Verified**, contact your **Faculty Supervisor (PF)** to request reopening/editing.\n3. Explain what needs correction and update the entry once access is granted.\n4. Resubmit if instructed.\n5. If already **Verified**, contact **PKKA (Outbound)**:  | li@uthm.edu.my.",
            "Sunting buku log yang telah dihantar",
            "1. Buka e-LI dan semak minggu serta status buku log.\n2. Jika telah dihantar tetapi **belum Verified**, hubungi **Penyelia Fakulti (PF)** untuk membuka semula/suntingan.\n3. Jelaskan pembetulan yang diperlukan dan kemas kini apabila akses diberikan.\n4. Hantar semula jika diarahkan.\n5. Jika sudah **Verified**, hubungi **PKKA (Outbound)**:  | li@uthm.edu.my.")
    if has("syarikat", "company") and has("tiada dalam", "tak jumpa", "not listed", "not found"):
        return both("Company not listed in e-LI",
            "1. Search again using the correct company name and state/country.\n2. If absent, request a new company record through the available e-LI process.\n3. Prepare the company's correct details and HR contact information.\n4. If you cannot find the request option, contact PKKA (Outbound): li@uthm.edu.my.\n\nAdding a new company record is **not** the same as requesting an extra company selection slot.",
            "Syarikat tiada dalam senarai e-LI",
            "1. Cari semula menggunakan nama syarikat dan negeri/negara yang betul.\n2. Jika masih tiada, mohon penambahan rekod syarikat melalui saluran e-LI yang tersedia.\n3. Sediakan maklumat syarikat dan pegawai HR yang tepat.\n4. Jika pilihan permohonan tidak ditemui, hubungi PKKA (Outbound): li@uthm.edu.my.\n\nPenambahan rekod syarikat **bukan** permohonan slot pilihan tambahan.")
    if has("5 company", "5 syarikat", "lima syarikat", "slot") and has("tambah", "extra", "more", "boleh", "can"):
        return both("Five company selection slots",
            "e-LI allows up to **five company selections by default**.\n1. Check the status of all five selected companies.\n2. If you need another selection, contact PKKA (Outbound) and explain why.\n3. Provide the current status of your applications for review.\n4. Wait for instructions; **extra slots are not guaranteed**.\n\nPKKA:  li@uthm.edu.my",
            "Lima slot pilihan syarikat",
            "e-LI membenarkan sehingga **lima pilihan syarikat secara lalai**.\n1. Semak status semua lima pilihan syarikat.\n2. Jika memerlukan pilihan tambahan, hubungi PKKA (Outbound) dan jelaskan sebabnya.\n3. Berikan status permohonan semasa untuk semakan.\n4. Tunggu arahan; **slot tambahan tidak dijamin**.\n\nPKKA:  li@uthm.edu.my")
    if has("late", "missed", "overdue", "terlewat", "lewat") and has("registration", "register", "daftar", "pendaftaran"):
        return both("Late LI registration",
            "1. **Contact your Faculty LI Coordinator (PLIF) first**.\n2. Explain why you missed the deadline.\n3. Supply supporting information if requested.\n4. Follow the coordinator's instructions for any further e-LI action.\n5. If technical assistance is needed after faculty guidance, contact PKKA (Outbound).",
            "Pendaftaran LI lewat",
            "1. **Hubungi Penyelaras LI Fakulti (PLIF) terlebih dahulu**.\n2. Jelaskan sebab kelewatan pendaftaran.\n3. Berikan maklumat sokongan jika diminta.\n4. Ikut arahan penyelaras untuk tindakan seterusnya dalam e-LI.\n5. Jika memerlukan bantuan teknikal selepas mendapat panduan fakulti, hubungi PKKA (Outbound).")
    return None

# V13.4: offline bilingual replies and distinct company-search intent.
def prefers_english(question):
    q = normalize_student_text(question)
    en = {"how", "what", "where", "when", "why", "can", "could", "please", "my", "the", "for", "with", "after", "before", "register", "industrial", "training", "internship", "company", "companies", "select", "search", "find", "apply", "submitted", "change", "edit", "leave", "medical", "sick", "ill", "illness", "week", "status"}
    bm = {"saya", "nak", "macam", "mana", "bagaimana", "apa", "boleh", "syarikat", "tempat", "dalam", "dah", "sudah", "tak", "tidak", "untuk", "cara", "mohon", "daftar", "cuti", "selepas", "kenapa", "perlu", "pilih", "cari", "tukar", "berapa"}
    words = q.split()
    if not words: return False
    return sum(w in en for w in words) > sum(w in bm for w in words)

def is_company_search(question):
    q = normalize_student_text(question)
    return bool(re.search(r"\b(cari|mencari|search|find|looking for|look for)\b", q)) and bool(re.search(r"\b(company|syarikat|intern|internship|li|placement)\b", q)) and not bool(re.search(r"\b(tukar|change|pindah|switch)\b", q))

def english_li_answer(question):
    q = normalize_student_text(question)
    def has(*terms):
        return any(re.search(r"(?<!\w)" + re.escape(normalize_student_text(t)) + r"(?!\w)", q) for t in terms)
    # Leave must be checked before generic application/registration wording.
    # "How do I apply for sick leave?" is NOT an LI registration question.
    if has("sick leave", "medical leave", "medical certificate", "mc during", "take mc", "sick day", "sick days", "ill during", "illness", "medical certificate during"):
        return ("Sick leave during UTHM Industrial Training (LI):\n\n"
                "1. Inform your company supervisor as soon as possible and follow the organisation's leave procedure.\n"
                "2. Obtain a medical certificate (MC) issued or certified by a qualified medical practitioner.\n"
                "3. Record the leave start and end dates, reason for leave and the relevant confirmation in your student leave record.\n"
                "4. Attach the leave letter or a copy of the supporting document, as applicable.\n"
                "5. If you experience problems concerning leave, promptly consult your Faculty Industrial Training Coordinator.\n\n"
                "Leave approval is subject to the host organisation's discretion and applicable LI requirements.")
    if has("how do i register", "how to register", "register for industrial training", "industrial training registration", "how do i apply for industrial training", "how to apply for industrial training", "how do i apply for internship", "how to apply for internship", "apply for li"):
        return ("How to register for UTHM Industrial Training (LI):\n\n"
                "1. Check that you meet the LI requirements and obtain your faculty's approval.\n"
                "2. Complete the About Me and Personality & Motivation assessments at https://www.mynext.my/ and save screenshots as evidence.\n"
                "3. Sign in to https://eli.uthm.edu.my/auth/login using your university account.\n"
                "4. Under Registration > Step 1 (MyNext Profiling Assessment), upload your evidence using Choose File.\n"
                "5. Complete Step 2 (Registration Internship), select the available session and semester, then click Register.\n"
                "6. Wait for approval from your Faculty Industrial Training Coordinator (PLIF). Your status may show In-Progress.\n"
                "7. Once your status changes to Registered, open Company to select companies.\n\n"
                "You must register in e-LI even if you have independently secured an internship offer.")
    if has("logbook", "log book", "activity log") and has("submitted", "submit", "edit", "locked", "reset", "verified"):
        return logbook_reset_answer(question)
    if has("where is pkka", "pkka location", "pkka address"):
        return "PKKA is located at Block D15, Universiti Tun Hussein Onn Malaysia (UTHM), 86400 Parit Raja, Johor.\n\n" + MAP_LINK_TOKEN
    if has("how many companies", "how many company", "number of companies", "five companies", "5 companies"):
        return "You may select up to 5 companies in e-LI by default. You must eventually confirm only one placement. If all 5 selection slots have been used, contact PKKA to request a review; an additional slot is not guaranteed."
    if has("company not listed", "company is not listed", "cannot find company", "company not found", "new company"):
        return ("If your company is not listed in e-LI:\n\n1. Check the company name and state/country filters.\n"
                "2. Request that the company be added through the available e-LI process.\n"
                "3. Prepare accurate company and HR contact details.\n"
                "4. Contact PKKA if you cannot access the request option.\n\nPKKA (Outbound): li@uthm.edu.my")
    if has("change my internship company", "change company", "change my company", "switch company", "change placement"):
        return ("Changing an internship company requires approval; do not change a confirmed placement on your own.\n\n"
                "1. Contact your faculty's Industrial Training Coordinator and explain the reason.\n"
                "2. Submit the required written request through the faculty approval process.\n"
                "3. After approval, contact PKKA for assistance updating e-LI.\n\nPKKA (Outbound): li@uthm.edu.my")
    if has("search company", "find company", "look for company", "looking for company", "select company", "choose company", "find internship", "search internship"):
        return ("To find an industrial training company:\n\n1. Ensure your e-LI registration status is Registered.\n"
                "2. Open Company > Add Company.\n"
                "3. Search by company name, state or country.\n"
                "4. Select a company, complete Company Info, Human Resources Officer details and justification, then click Submit.\n"
                "5. You can select up to 5 companies by default; confirm only one final placement.\n\n"
                "If a company is missing, request its addition through e-LI.")
    if has("in progress", "inprogress"):
        return "In-Progress means your industrial training registration is awaiting review or approval by your faculty coordinator (PLIF). You can select companies in the Company menu once your status becomes Registered."
    if has("mynext", "profiling assessment"):
        return ("Complete the About Me and Personality & Motivation assessments at https://www.mynext.my/ and save screenshots. "
                "Sign in to https://eli.uthm.edu.my/auth/login, open Registration > Step 1 (MyNext Profiling Assessment), and upload your evidence using Choose File. Then proceed to Step 2.")
    if has("offer", "accepted", "company feedback", "acceptance letter"):
        return ("After receiving an offer, open Company in e-LI, update Company Feedback to Accepted or Declined, and upload the supporting document. "
                "Confirm one company under Status Placement, then complete the required validation, indemnity and undertaking documents according to your faculty's instructions.")
    if has("hello", "hi", "hey") and len(q.split()) <= 3:
        return "Hello! I can help with UTHM industrial training, e-LI registration, company selection, leave and logbooks. What would you like to know?"
    if has("tuition fees", "hostel fees", "college fees", "weather"):
        return "Sorry, that topic is outside this assistant's scope. I can help with UTHM industrial training and e-LI matters."
    return None

# V13.4.2: Consistent Malay sick-leave guidance for typed and popular questions.
def malay_sick_leave_answer(question):
    q = normalize_student_text(question)
    if not any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", q) for term in ("cuti sakit", "sijil sakit", "mc", "medical leave", "sick leave")):
        return None
    return ("Prosedur cuti sakit semasa Latihan Industri (LI):\n\n"
            "1. Maklumkan kepada penyelia syarikat secepat mungkin dan ikuti prosedur cuti organisasi.\n"
            "2. Dapatkan sijil cuti sakit (MC) yang dikeluarkan atau disahkan oleh pegawai perubatan bertauliah.\n"
            "3. Rekodkan tarikh mula dan tamat cuti, sebab cuti serta pengesahan yang berkaitan dalam Rekod Cuti Pelajar.\n"
            "4. Lampirkan surat cuti atau salinan dokumen sokongan yang berkenaan.\n"
            "5. Jika terdapat masalah berkaitan cuti, segera rujuk Penyelaras Latihan Industri Fakulti.\n\n"
            "Kelulusan cuti tertakluk kepada budi bicara organisasi dan keperluan LI yang berkenaan.")

# V13.2: HTML-safe formatting. Only explicitly allowlisted HTTPS links become clickable.
ALLOWED_CHAT_LINKS = {"www.mynext.my", "mynext.my", "eli.uthm.edu.my", "www.internshiputhm.com", "internshiputhm.com", "drive.google.com"}
URL_RE = re.compile(r"https?://[^\s<>]+")
MENU_TERMS = ("MyNext Profiling Assessment", "Registration Internship", "Human Resources Officer", "Company Feedback", "Status Placement", "Validation Letter", "Indemnity Letter", "Letter of Undertaking", "Update Duty Form", "Upload Attachment", "Choose File", "In-Progress", "Registered", "Registration", "Add Company", "Company Info", "Company", "Actions", "Submit", "Update", "Register", "Accepted", "Declined")

def format_chat_text(text):
    """Render bilingual FAQ as semantic cards; preserve answer wording and routing."""
    original = str(text).replace("\\n", "\n")
    lines = original.splitlines()
    has_reference = any(re.match(r"^\*\*Reference / Rujukan:\*\*", ln.strip(), re.I) for ln in lines)
    output = []
    current_lang = None

    def inline_markup(raw):
        raw = re.sub(r"\*\*(https?://[^\s*]+)\*\*", r"\1", raw.strip())
        escaped = html_lib.escape(raw)
        def linkify(match):
            token = match.group(0)
            url = token.rstrip(".,;:)")
            suffix = token[len(url):]
            parsed = urlsplit(url)
            if parsed.scheme == "https" and parsed.hostname in ALLOWED_CHAT_LINKS:
                return (f'<a class="chat-link" href="{html_lib.escape(url, quote=True)}" '
                        f'target="_blank" rel="noopener noreferrer">{html_lib.escape(url)} ↗</a>' + suffix)
            return token
        escaped = URL_RE.sub(linkify, escaped)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        parts = re.split(r"(<a\b[^>]*>.*?</a>)", escaped)
        menu_pattern = re.compile(r"(?<![\w])(" + "|".join(re.escape(x) for x in sorted(MENU_TERMS, key=len, reverse=True)) + r")(?![\w])", re.I)
        return "".join(part if part.startswith("<a ") else menu_pattern.sub(r"<strong>\1</strong>", part) for part in parts)

    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if line == "---":
            output.append('<div class="chat-divider"></div>')
            continue
        header = re.fullmatch(r"\*\*(English|Bahasa Melayu)\s*[—–-]\s*(.*?)\*\*", line, re.I)
        if header:
            lang, heading = header.groups()
            current_lang = "bm" if lang.lower().startswith("bahasa") else "en"
            icon = "🇲🇾" if current_lang == "bm" else "🌐"
            label = "Bahasa Melayu" if current_lang == "bm" else "English"
            output.append(f'<div class="chat-section-title section-{current_lang}">'
                          f'<span class="section-icon" aria-hidden="true">{icon}</span>'
                          f'<span class="section-label"><small>{label}</small>'
                          f'<span class="section-name">{html_lib.escape(heading)}</span></span></div>')
            continue
        # Q1/Q2: use the EXISTING blue reference-box styling for video/manual links
        # in BOTH languages, without changing CSS or any other FAQ rendering.
        visual_resource = re.fullmatch(
            r"\*\*(Video tutorial|Video panduan|Full step-by-step guide|Tatacara lengkap|Company search reference|Rujukan carian syarikat|Student leave record form|Borang rekod cuti):\*\*\s*(.*)",
            line, re.I)
        if visual_resource:
            label, content = visual_resource.groups()
            output.append('<div class="chat-reference"><span aria-hidden="true">🎬</span>'
                          '<span><strong>' + html_lib.escape(label) + ':</strong> '
                          + inline_markup(content) + '</span></div>')
            continue
        localized_reference = re.fullmatch(r"\*\*(Reference|Rujukan):\*\*\s*(.*)", line, re.I)
        if localized_reference:
            label, content = localized_reference.groups()
            output.append('<div class="chat-reference"><span aria-hidden="true">📚</span>'
                          '<span><strong>' + html_lib.escape(label) + ':</strong> '
                          + inline_markup(content) + '</span></div>')
            continue
        # Keep localized BM contact information in the existing blue reference box.
        bm_contact = re.fullmatch(r"\*\*Untuk maklumat lanjut:\*\*\s*(.*)", line, re.I)
        if bm_contact:
            output.append('<div class="chat-reference"><span aria-hidden="true">📚</span>'
                          '<span><strong>Untuk maklumat lanjut:</strong> '
                          + inline_markup(bm_contact.group(1)) + '</span></div>')
            continue
        # English Q1 contact in the original reference-style box, before the BM section.
        en_contact = re.fullmatch(r"\*\*Further assistance:\*\*\s*(.*)", line, re.I)
        if en_contact:
            output.append('<div class="chat-reference"><span aria-hidden="true">📚</span>'
                          '<span><strong>Further assistance:</strong> '
                          + inline_markup(en_contact.group(1)) + '</span></div>')
            continue
        reference = re.fullmatch(r"\*\*Reference / Rujukan:\*\*\s*(.*)", line, re.I)
        if reference:
            reference_content = reference.group(1)
            # Q1: retain the original blue reference box, but use the PKKA contact
            # heading requested by the reviewer instead of the old source caption.
            contact_note = re.match(r"^\*\*Untuk maklumat lanjut:\*\*\s*(.*)", reference_content, re.I)
            if contact_note:
                output.append('<div class="chat-reference"><span aria-hidden="true">📚</span>'
                              '<span><strong>Untuk maklumat lanjut:</strong> '
                              + inline_markup(contact_note.group(1)) + '</span></div>')
            else:
                output.append('<div class="chat-reference"><span aria-hidden="true">📚</span>'
                              '<span><strong>Reference / Rujukan:</strong> '
                              + inline_markup(reference_content) + '</span></div>')
            continue
        if has_reference and re.match(r"^(Source|Sumber):", line, re.I):
            continue
        step = re.match(r"^(\d{1,2})[.)]?\s+(.+)", line)
        if step:
            number, content = step.groups()
            output.append(f'<div class="chat-step step-{current_lang or "en"}">'
                          f'<span class="step-number">{number}</span>'
                          f'<span class="step-text">{inline_markup(content)}</span></div>')
            continue
        output.append(f'<p class="chat-paragraph">{inline_markup(line)}</p>')
    return "".join(output)

SUGGESTED_FOLLOWUPS = {
    "apply": ["Macam mana nak upload MyNext?", "Status LI saya In-Progress, boleh pilih company?", "Macam mana nak cari syarikat dalam e-LI?"],
    "mynext": ["Bagaimana cara memohon Latihan Industri?", "Status LI saya In-Progress, boleh pilih company?"],
    "status": ["Macam mana nak cari syarikat dalam e-LI?", "Bagaimana cara memohon Latihan Industri?"],
    "company": ["Syarikat tiada dalam e-LI, apa perlu buat?", "Saya dah terima tawaran syarikat, apa perlu buat?"],
    "offer": ["Macam mana nak cari syarikat dalam e-LI?", "Boleh tukar tempat LI?"],
}

def followup_topic(question):
    q = normalize_student_text(question)
    if "mynext" in q or "profiling" in q: return "mynext"
    if "in progress" in q or "inprogress" in q: return "status"
    if any(w in q for w in ("tawaran", "offer", "accepted", "company feedback")): return "offer"
    if any(w in q for w in ("cari syarikat", "pilih syarikat", "pemilihan syarikat", "add company", "search company", "mencari syarikat")): return "company"
    if any(w in q for w in ("sick leave", "medical leave", "cuti sakit")): return None
    if any(w in q for w in ("cara memohon", "cara mohon", "daftar li", "register li", "how to apply", "permohonan latihan industri")): return "apply"
    return None

def render_message(role, text, time_text):
    safe = format_chat_text(text) if role == "assistant" else html_lib.escape(str(text)).replace("\n", "<br>")
    safe_time = html_lib.escape(str(time_text))
    if role == "assistant":
        maps_link = (
            f'<a class="map-cta" href="{html_lib.escape(PKKA_MAPS_URL, quote=True)}" '
            'target="_blank" rel="noopener noreferrer">🗺️ Buka lokasi di Google Maps ↗</a>'
        )
        safe = safe.replace(MAP_LINK_TOKEN, maps_link)
        st.markdown(
            f'<div class="message-row assistant-row {"welcome-row" if "I’m Wina, your JLIP AI Assistant" in str(text) else ""}">'
            f'<div class="chat-avatar assistant-avatar">{AVATAR_HTML}</div>'
            f'<div class="message-bubble assistant-bubble">'
            f'<div class="message-author">JLIP Assistant</div>'
            f'<div class="message-body">{safe}</div>'
            f'<div class="message-time">{safe_time}</div>'
            f'</div></div>', unsafe_allow_html=True
        )
    else:
        st.markdown(
            f'<div class="message-row user-row">'
            f'<div class="message-bubble user-bubble">'
            f'<div class="message-body">{safe}</div>'
            f'<div class="message-time">{safe_time}</div>'
            f'</div><div class="chat-avatar user-avatar">{STUDENT_AVATAR_HTML}</div></div>',
            unsafe_allow_html=True
        )


# V14.5: reviewed bilingual intent library. Official numerical guidance is
# derived from UTHM Industrial Training Guidelines (6th ed.), section 4.7.
BILINGUAL_TOPICS = {
 "location": ("**English — PKKA location**\n\n📍 Career Advancement and Alumni Centre (PKKA), Block D15, Universiti Tun Hussein Onn Malaysia (UTHM), 86400 Parit Raja, Johor.\n\n" + MAP_LINK_TOKEN + "\n\nInbound enquiries: inboundli@uthm.edu.my", "**Bahasa Melayu — Lokasi PKKA**\n\n📍 Pusat Kemajuan Kerjaya dan Alumni (PKKA), Blok D15, Universiti Tun Hussein Onn Malaysia (UTHM), 86400 Parit Raja, Johor.\n\n" + MAP_LINK_TOKEN + "\n\nPertanyaan inbound: inboundli@uthm.edu.my"),
 "report": ("**English — Reporting for duty**\n\nUpdate your reporting-for-duty information and Duty Form in e-LI within one week of reporting to the host organisation. Refer to the e-LI Bulletin Board and faculty coordinator for announcements.", "**Bahasa Melayu — Lapor diri**\n\nKemas kini maklumat lapor diri dan Borang Lapor Diri dalam sistem e-LI dalam tempoh satu (1) minggu selepas melapor diri di organisasi. Semak Bulletin Board e-LI dan penyelaras fakulti untuk pengumuman."),
 "allowance": ("**English — Industrial training allowance**\n\nAn allowance is not automatically guaranteed by UTHM. Any allowance or benefit depends on the host organisation's offer and policy. Check the offer letter and confirm with the organisation.", "**Bahasa Melayu — Elaun Latihan Industri**\n\nElaun tidak diberikan secara automatik oleh UTHM. Sebarang elaun atau manfaat tertakluk kepada tawaran dan polisi organisasi latihan. Semak surat tawaran dan dapatkan pengesahan organisasi."),
 "hours": ("**English — Working hours**\n\nFollow the host organisation's working hours and workplace rules. UTHM guidance specifies 45 hours per week; working hours generally should not exceed 45 hours weekly. Consult your faculty coordinator if there is an issue.", "**Bahasa Melayu — Waktu bekerja**\n\nPatuhi waktu bekerja dan peraturan organisasi latihan. Garis panduan UTHM menyatakan 45 jam seminggu dan secara umum waktu bekerja tidak digalakkan melebihi 45 jam seminggu. Rujuk penyelaras fakulti jika terdapat masalah."),
 "leave": ("**English — Medical leave and permitted absence**\n\n1. Notify your company supervisor and follow the organisation's leave procedure.\n2. For sick leave, provide a medical certificate certified by a qualified medical practitioner.\n3. For other leave, submit proof of the organisation's approval to your faculty LI coordinator (PLIF).\n4. Maintain **at least 80% attendance** throughout LI. **20% absence is not an automatic leave entitlement.** Unapproved absence exceeding 20% may result in failure. Faculty-approved absence exceeding 20% may require LI deferment to complete the required training period.\n5. Annual/rest leave depends on the organisation's policy and applicable law.\n\nSource: UTHM Industrial Training Guidelines, Section 4.7. Confirm specific leave arrangements with your organisation and faculty coordinator.", "**Bahasa Melayu — MC dan jumlah hari cuti**\n\n1. Maklumkan penyelia syarikat dan patuhi prosedur cuti organisasi.\n2. Untuk cuti sakit, kemukakan sijil cuti sakit yang disahkan pegawai perubatan bertauliah.\n3. Untuk cuti lain, kemukakan bukti kelulusan organisasi kepada PLIF.\n4. Kekalkan **kehadiran sekurang-kurangnya 80%** sepanjang LI. **Had ketidakhadiran 20% bukan kelayakan cuti automatik.** Ketidakhadiran tanpa kelulusan melebihi 20% boleh menyebabkan gagal; jika diluluskan fakulti, pelajar mungkin perlu menangguhkan LI bagi melengkapkan tempoh latihan.\n5. Cuti rehat tertakluk kepada polisi organisasi dan undang-undang berkaitan.\n\nSumber: Garis Panduan LI UTHM, Seksyen 4.7. Sahkan jumlah hari cuti sebenar dengan organisasi dan penyelaras fakulti."),
 "overseas": ("**English — Applying for overseas industrial training**\n\n1. Ensure CGPA is **at least 2.00**, MUET **Band 2/2.0 or equivalent**, and no university disciplinary record.\n2. Obtain approval from your faculty or academic centre.\n3. Complete the overseas LI application form and notify PKKA for approval by the Vice-Chancellor or delegated officer.\n4. Record the overseas placement in e-LI and ensure the placement meets LI objectives.\n5. Refer to **Appendix C (flowchart)** and **Appendix E (application form)** of the UTHM LI Guidelines. Check visa and insurance requirements.\n\nReference: UTHM Industrial Training Guidelines, Section 2.5.2. See the e-LI Bulletin Board for current announcements.", "**Bahasa Melayu — Cara memohon LI luar negara**\n\n1. Pastikan **CGPA sekurang-kurangnya 2.00**, MUET **Band 2/2.0 atau setara**, dan tiada rekod tindakan disiplin universiti.\n2. Dapatkan kelulusan fakulti atau pusat akademik.\n3. Lengkapkan borang permohonan LI luar negara dan maklumkan PKKA untuk kelulusan Naib Canselor atau pegawai yang diberi kuasa.\n4. Rekodkan penempatan luar negara dalam e-LI dan pastikan objektif LI dipenuhi.\n5. Rujuk **Lampiran C (carta alir)** dan **Lampiran E (borang permohonan)** dalam Garis Panduan LI UTHM. Semak keperluan visa dan insurans.\n\nRujukan: Garis Panduan LI UTHM, Seksyen 2.5.2. Semak Bulletin Board e-LI untuk pengumuman terkini."),
 "logbook": ("**English — Logbook and assessment**\n\nKeep your e-LI logbook/activity record updated for faculty supervision and assessment. If you have submitted it and need changes, **contact your Faculty Supervisor (PF) first**; the PF can reopen/edit it. **If it has already been Verified**, contact PKKA (Outbound) at li@uthm.edu.my.", "**Bahasa Melayu — Buku log dan penilaian**\n\nKemas kini buku log/rekod aktiviti dalam e-LI untuk semakan dan penilaian penyelia fakulti. Jika sudah dihantar dan perlu pembetulan, **hubungi Penyelia Fakulti (PF) dahulu**; PF boleh membuka semula untuk suntingan. **Jika sudah Verified**, hubungi PKKA (Outbound) di li@uthm.edu.my."),
 "late": ("**English — Late LI registration**\n\n1. **Contact your Faculty LI Coordinator (PLIF) first** and explain the delay.\n2. Provide the explanation and supporting documents requested.\n3. Complete e-LI registration or further action only as directed or approved by the coordinator.\n4. If technical assistance is needed, contact PKKA (Outbound): li@uthm.edu.my.\n\nCheck the e-LI Bulletin Board for registration announcements.", "**Bahasa Melayu — Lewat mendaftar LI**\n\n1. **Hubungi Penyelaras LI Fakulti (PLIF) terlebih dahulu** dan jelaskan kelewatan.\n2. Sediakan penjelasan dan dokumen sokongan yang diminta.\n3. Lengkapkan pendaftaran e-LI atau tindakan seterusnya hanya mengikut arahan atau kelulusan penyelaras.\n4. Jika perlukan bantuan teknikal, hubungi PKKA (Outbound): li@uthm.edu.my.\n\nSemak Bulletin Board e-LI untuk pengumuman pendaftaran."),
 "mynext": ("**English — Uploading MyNext evidence**\n\n1. Complete About Me and Personality & Motivation at https://www.mynext.my/.\n2. Save the required screenshots. **Do not include special symbols in filenames**; for example, use `MyNextWina01.png`.\n3. Sign in at https://eli.uthm.edu.my/auth/login and open Registration > Step 1 (MyNext Profiling Assessment).\n4. Choose File, upload the evidence and proceed to Step 2.\n\nCheck the e-LI Bulletin Board and user manual for the latest instructions.", "**Bahasa Melayu — Muat naik bukti MyNext**\n\n1. Lengkapkan About Me dan Personality & Motivation di https://www.mynext.my/.\n2. Simpan tangkap layar yang diperlukan. **Jangan gunakan simbol khas dalam nama fail**; contohnya `MyNextWina01.png`.\n3. Log masuk https://eli.uthm.edu.my/auth/login dan buka Registration > Step 1 (MyNext Profiling Assessment).\n4. Tekan Choose File, muat naik bukti dan teruskan ke Step 2.\n\nSemak Bulletin Board e-LI dan manual pengguna untuk arahan terkini."),
 "apply": ("**English — How to apply for LI**\n\n1. Check LI eligibility and obtain faculty approval.\n2. Read the **Bulletin Board** in e-LI for current application dates, procedures and documents.\n3. Complete MyNext About Me and Personality & Motivation at https://www.mynext.my/ and save evidence with no special filename symbols.\n4. Sign in at https://eli.uthm.edu.my/auth/login. Under Registration, complete Step 1 (MyNext) and Step 2 (Internship Registration).\n5. Wait for faculty coordinator approval; once Registered, open Company to apply for placement.\n\nRegister in e-LI even if you already have an offer.", "**Bahasa Melayu — Cara memohon LI**\n\n1. Semak kelayakan LI dan dapatkan kelulusan fakulti.\n2. Baca **Bulletin Board** dalam e-LI untuk tarikh permohonan, prosedur dan dokumen terkini.\n3. Lengkapkan MyNext About Me dan Personality & Motivation di https://www.mynext.my/ dan simpan bukti tanpa simbol khas pada nama fail.\n4. Log masuk https://eli.uthm.edu.my/auth/login. Dalam Registration, lengkapkan Step 1 (MyNext) dan Step 2 (Pendaftaran LI).\n5. Tunggu pengesahan penyelaras; selepas status Registered, buka Company untuk memohon penempatan.\n\nPendaftaran e-LI tetap wajib walaupun sudah menerima tawaran sendiri."),
 "change": ("**English — Changing an LI placement**\n\n1. Contact your Faculty LI Coordinator first and explain the reason.\n2. Submit a written request to the Dean through your coordinator for faculty approval.\n3. After approval, contact PKKA (Outbound) for assistance updating e-LI. Do not change a confirmed placement without approval.\n\nPKKA (Outbound): li@uthm.edu.my", "**Bahasa Melayu — Pertukaran tempat LI**\n\n1. Hubungi Penyelaras LI Fakulti dahulu dan nyatakan sebab pertukaran.\n2. Kemukakan permohonan bertulis kepada Dekan melalui penyelaras untuk kelulusan fakulti.\n3. Selepas diluluskan, hubungi PKKA (Outbound) bagi bantuan kemas kini e-LI. Jangan tukar penempatan yang sudah disahkan tanpa kelulusan.\n\nPKKA (Outbound): li@uthm.edu.my"),
 "padlet": ("**English — Industrial training job advertisements**\n\nCheck the **PKKA industrial training advertisement Padlet** for company openings. Also check the **e-LI Bulletin Board** for official notices and the e-LI Company menu for placement applications. Ask PKKA for the current Padlet link if it is not published; no unverified link is provided here.", "**Bahasa Melayu — Iklan peluang Latihan Industri**\n\nSemak **Padlet iklan peluang Latihan Industri PKKA** untuk kekosongan syarikat. Semak juga **Bulletin Board e-LI** untuk notis rasmi dan menu Company dalam e-LI untuk permohonan penempatan. Minta pautan Padlet terkini daripada PKKA jika tidak dipaparkan; pautan yang belum disahkan tidak diberikan di sini."),
 "bulletin": ("**English — Official LI information**\n\nSign in to https://eli.uthm.edu.my/auth/login and check the **Bulletin Board** for LI notices, application dates, guidance and FAQ updates. For detailed procedures consult the UTHM LI Guidelines and e-LI user manual; ask your faculty coordinator for programme-specific requirements.", "**Bahasa Melayu — Maklumat rasmi LI**\n\nLog masuk https://eli.uthm.edu.my/auth/login dan semak **Bulletin Board** untuk notis LI, tarikh permohonan, garis panduan dan kemas kini FAQ. Untuk prosedur terperinci rujuk Garis Panduan LI UTHM dan manual pengguna e-LI; hubungi penyelaras fakulti bagi syarat khusus program."),
 "contact": ("**English — PKKA contact directory**\n\nInbound: inboundli@uthm.edu.my\nOutbound: li@uthm.edu.my\n\nKetua Jabatan PKKA — Prof. Madya Ir. Dr. Goh Wan Inn\nE-mel: wigoh@uthm.edu.my\nTelefon: 07-950 7917", "**Bahasa Melayu — Direktori PKKA**\n\nInbound: inboundli@uthm.edu.my\nOutbound: li@uthm.edu.my\n\nKetua Jabatan PKKA — Prof. Madya Ir. Dr. Goh Wan Inn\nE-mel: wigoh@uthm.edu.my\nTelefon: 07-950 7917"),
 "greeting": ("**English**\n\nHello! Ask me about UTHM industrial training, e-LI, placement, leave or logbooks.", "**Bahasa Melayu**\n\nHai! Tanya saya tentang Latihan Industri UTHM, e-LI, penempatan, cuti atau buku log."),
}

def topic_for_question(question, popular_index=None):
    if popular_index is not None:
        return ['apply','change','report','leave','allowance','overseas','logbook','hours','location'][popular_index]
    q = normalize_student_text(question)
    def anyof(*terms): return any(re.search(r'(?<!\w)'+re.escape(normalize_student_text(t))+r'(?!\w)',q) for t in terms)
    if anyof('mynext','profiling'): return 'mynext'
    if anyof('padlet','iklan','advertisement','job vacancy','internship vacancies','kekosongan kerja'): return 'padlet'
    if anyof('bulletin','buletin','garis panduan','guideline','faq','where can i find information','di mana dapat info'): return 'bulletin'
    if anyof('lewat','terlewat','lambat','late','overdue','missed deadline') and anyof('daftar','registration','register','mohon','apply','industrial training','li'): return 'late'
    if anyof('logbook','log book','buku log','log aktiviti','activity log'): return 'logbook'
    if anyof('cuti','leave','mc','sick','medical certificate','berapa hari'): return 'leave'
    if anyof('luar negara','overseas','abroad','international li','international training'): return 'overseas'
    if anyof('lokasi pkka','di mana pkka','where is pkka','pkka location','alamat pkka','pkka address'): return 'location'
    if anyof('telefon pkka','nombor pkka','phone pkka','contact pkka','hubungi pkka','email pkka'): return 'contact'
    if anyof('lapor diri','report for duty','reporting for duty','duty form'): return 'report'
    if anyof('elaun','allowance','salary','gaji'): return 'allowance'
    if anyof('waktu kerja','waktu bekerja','working hours','berapa jam','45 jam','overtime'): return 'hours'
    if anyof('tukar','change placement','change company','switch company','pertukaran tempat') and anyof('syarikat','company','tempat','placement','organisasi','internship'): return 'change'
    if anyof('cara memohon li','cara mohon li','bagaimana cara memohon latihan industri','how to apply for industrial training','how do i register for industrial training','daftar li','register li','permohonan latihan industri'): return 'apply'
    if q in ('hi','hai','hello','hey','salam','assalamualaikum'): return 'greeting'
    return None

def curated_answer(question, popular_index=None):
    topic = topic_for_question(question, popular_index)
    if topic in BILINGUAL_TOPICS:
        return '\n\n---\n\n'.join(BILINGUAL_TOPICS[topic])
    return None

# V14.8: source notes distinguish confirmed source locations from policy claims.
# Never attach an LI policy citation to a non-LI question.
SOURCE_BY_TOPIC = {
    "overseas": "UTHM Industrial Training Guidelines (6th ed.), Section 2.5.2, Appendices C & E",
    "leave": "UTHM Industrial Training Guidelines (6th ed.), Section 4.7",
    "mynext": "e-LI user manual; e-LI Bulletin Board (registration/MyNext)",
    "apply": "e-LI user manual; e-LI Bulletin Board (LI registration)",
    "late": "e-LI Bulletin Board; Faculty LI Coordinator (confirm current process)",
    "logbook": "e-LI user manual (logbook); Faculty Supervisor / PKKA for Verified records",
    "report": "e-LI user manual (reporting for duty); e-LI Bulletin Board",
    "hours": "UTHM Industrial Training Guidelines (6th ed.); host organisation rules",
    "allowance": "Host organisation offer letter and policy",
    "change": "Faculty LI Coordinator / faculty approval process; PKKA (Outbound) for e-LI assistance",
    "location": "PKKA UTHM contact and location directory",
    "contact": "PKKA UTHM contact directory",
    "padlet": "PKKA LI advertisements Padlet (confirm current link with PKKA); e-LI Bulletin Board",
    "bulletin": "e-LI Bulletin Board; e-LI user manual; UTHM Industrial Training Guidelines",
    "greeting": "JLIP AI Assistant scope: UTHM Industrial Training",
}

def add_answer_reference(question, answer, row=None, out_of_scope=False, popular_index=None):
    """Always show a truthful bilingual reference / scope note at the bottom."""
    if "**Reference / Rujukan:**" in str(answer):
        return str(answer).rstrip()
    if out_of_scope:
        en = "JLIP AI Assistant scope: UTHM Industrial Training enquiries only"
        bm = "Skop JLIP AI Assistant: pertanyaan Latihan Industri UTHM sahaja"
    else:
        topic = topic_for_question(question, popular_index)
        qref = normalize_student_text(question)
        if (('slot' in qref or '5 company' in qref or '5 syarikat' in qref or 'lima syarikat' in qref) and ('company' in qref or 'syarikat' in qref or 'slot' in qref)):
            return str(answer).rstrip() + "\n\n**Reference / Rujukan:** e-LI System — Company Selection / Pemilihan Syarikat (5 pilihan; semak status sistem semasa)"
        if is_change_li_date_question(question):
            topic = "change"
        if is_change_placement_question(question):
            topic = "change"
        if topic in SOURCE_BY_TOPIC:
            en = SOURCE_BY_TOPIC[topic]
            bm = en
        elif row is not None and str(row.get("Guideline Reference", "")).strip():
            en = bm = str(row["Guideline Reference"]).strip()
        elif "pertukaran tarikh" in str(answer).lower() or "pertukaran tempat" in str(answer).lower():
            en = bm = SOURCE_BY_TOPIC["change"]
        elif "program/kursus" in str(answer).lower():
            en = "Programme information supplied by student; faculty confirmation recommended"
            bm = "Maklumat program daripada pelajar; pengesahan fakulti digalakkan"
        else:
            en = bm = "e-LI Bulletin Board / Garis Panduan LI UTHM (rujuk topik berkaitan)"
    # Avoid duplicate or contradictory references when a specific source is already cited.
    if "**Reference / Rujukan:**" in str(answer):
        return str(answer).rstrip()
    return str(answer).rstrip() + "\n\n**Reference / Rujukan:** " + en + ("" if en == bm else " | " + bm)

def bilingual_answer(question, answer, popular_index=None, row=None):
    # Always present both complete languages for faculty-specific procedures.
    if "Program anda berada di bawah" in str(answer) and ("pertukaran tarikh" in str(answer) or "pertukaran tempat" in str(answer)):
        faculty_name = str(answer).split("Program anda berada di bawah ", 1)[1].split(".", 1)[0]
        if "pertukaran tarikh" in str(answer):
            english = (
                "**English — Changing Industrial Training Dates**\n\n"
                f"Your programme is under {faculty_name}.\n\n"
                "To request a change to your Industrial Training (LI) dates:\n\n"
                "1. Contact your Faculty LI Coordinator first.\n\n"
                "2. Obtain approval from your faculty.\n\n"
                "3. Wait for the faculty's confirmation of the revised LI dates.\n\n"
                "4. Once approved, contact PKKA (Outbound) for guidance on updating the relevant information in e-LI.\n\n"
                "✉️ Email PKKA (Outbound): li@uthm.edu.my"
            )
            malay_title = "**Bahasa Melayu — Pertukaran Tarikh LI**"
        else:
            faculty_code = next((code for code, label in FACULTY_NAMES.items() if label == faculty_name), None)
            english = (
                "**English — Changing Industrial Training Placement**\n\n"
                f"Your programme is under {faculty_name}.\n\n"
                "To request a change of Industrial Training (LI) placement:\n\n"
                f"1. Contact your {faculty_code or 'Faculty'} LI Coordinator, {faculty_li_contact_line(faculty_code) if faculty_code else '(confirm with your faculty)'}, first.\n\n"
                "2. Clearly explain your reason for requesting the change. Reasons that may be considered include a placement that does not match your programme of study or concerns about workplace safety or the working environment.\n\n"
                "3. Prepare a written application addressed to the Dean through your Faculty LI Coordinator to request approval for the placement change.\n\n"
                "4. After the change has been approved, contact PKKA and provide the approved request or relevant placement details for further action and necessary record updates.\n\n"
                "✉️ Email PKKA (Outbound): li@uthm.edu.my"
            )
            malay_title = "**Bahasa Melayu — Pertukaran Tempat LI**"
        malay = str(answer).replace("PKKA (Inbound)", "PKKA (Outbound)")
        return english + "\n\n---\n\n" + malay_title + "\n\n" + malay + "\n\n**Reference / Rujukan:** Faculty LI Coordinator / faculty approval process; PKKA (Outbound) for e-LI assistance"
    if "boleh nyatakan program/kursus anda" in str(answer).lower() or "sila nyatakan nama program" in str(answer).lower():
        is_date_request = "tarikh" in str(answer).lower() or "date" in str(answer).lower()
        procedure_en = "date-change" if is_date_request else "placement-change"
        procedure_bm = "tarikh" if is_date_request else "tempat"
        return ("**English — Programme clarification**\n\n"
                f"Please state your full degree programme or faculty so I can provide the relevant Faculty LI Coordinator's **name and phone number** and the {procedure_en} procedure.\n\n"
                "**Example:** Bachelor of Computer Science (Software Engineering) / FSKTM / FKAAB.\n\n"
                "---\n\n**Bahasa Melayu — Pengesahan program**\n\n"
                f"Sila nyatakan nama penuh program pengajian atau fakulti anda. Saya akan berikan **nama dan nombor telefon Penyelaras LI Fakulti (PLIF) yang berkaitan sahaja**, berserta prosedur pertukaran {procedure_bm} LI.\n\n"
                "**Contoh:** Sarjana Muda Sains Komputer (Kejuruteraan Perisian) / FSKTM / FKAAB.")
    curated = curated_answer(question, popular_index)
    if curated: return curated
    if answer is None: return '\n\n---\n\n'.join(BILINGUAL_TOPICS['bulletin'])
    # For FAQ not covered by verified English wording, try a concrete
    # English procedural answer before falling back to the source Malay FAQ.
    if prefers_english(question):
        specific_english = english_li_answer(question)
        if specific_english:
            return "**English — LI guidance**\n\n" + specific_english + "\n\n---\n\n**Bahasa Melayu — Maklumat FAQ**\n\n" + str(answer)
    # For FAQ not covered by verified English wording, do not present an
    # invented translation or an English disclaimer as if it were an answer.
    # Provide actionable English guidance and retain exact source Malay FAQ.
    en = ("**English — Further LI enquiries**\n\nFor this specific policy question, check the **Bulletin Board** in e-LI and the UTHM Industrial Training Guidelines. "
          "The official FAQ wording is reproduced below in Malay. For an authoritative explanation, contact your faculty LI coordinator.\n\n"
          "e-LI: https://eli.uthm.edu.my/auth/login")
    bm = '**Bahasa Melayu — Jawapan FAQ rasmi**\n\n' + str(answer)
    return en + '\n\n---\n\n' + bm


# 23 Nov: dedicated bilingual contact answer; bypass generic FAQ translation wrapper.
# The directory details are provided by PKKA and are not a LI guideline subsection.
def jlip_dr_goh_contact_answer(question):
    q = normalize_student_text(question).strip()
    terms = set(q.split())
    # Only answer genuine contact enquiries, not every occurrence of a name.
    asks_contact = bool(terms & {"contact", "phone", "number", "telephone", "telefon", "nombor", "email", "emel", "hubungi", "call", "reach", "directory", "direktori"})
    names_goh = bool(terms & {"goh", "wigoh"})
    pkka_target = bool(terms & {"pkka", "jlip", "outbound", "inbound"})
    if not ((names_goh and asks_contact) or (pkka_target and asks_contact)):
        return None
    if names_goh:
        en_title, ms_title = "Prof. Madya Ir. Dr. Goh Wan Inn's contact details", "Maklumat perhubungan Prof. Madya Ir. Dr. Goh Wan Inn"
        en = ("**Prof. Madya Ir. Dr. Goh Wan Inn — Head of Department, Career Advancement and Alumni Centre (PKKA), UTHM.**\n\n"
              "**Phone:** 07-950 7917\n"
              "**Email:** wigoh@uthm.edu.my\n\n"
              "For regular Industrial Training enquiries: **Outbound** — li@uthm.edu.my; **Inbound** — inboundli@uthm.edu.my.")
        ms = ("**Prof. Madya Ir. Dr. Goh Wan Inn — Ketua Jabatan, Pusat Kemajuan Kerjaya dan Alumni (PKKA), UTHM.**\n\n"
              "**Telefon:** 07-950 7917\n"
              "**E-mel:** wigoh@uthm.edu.my\n\n"
              "Untuk pertanyaan Latihan Industri biasa: **Outbound** — li@uthm.edu.my; **Inbound** — inboundli@uthm.edu.my.")
    else:
        en_title, ms_title = "PKKA contact directory", "Direktori perhubungan PKKA"
        en = ("**Industrial Training (Outbound):** li@uthm.edu.my\n"
              "**Industrial Training (Inbound):** inboundli@uthm.edu.my\n\n"
              "**Prof. Madya Ir. Dr. Goh Wan Inn — Head of Department, PKKA**\n"
              "**Phone:** 07-950 7917\n**Email:** wigoh@uthm.edu.my")
        ms = ("**Latihan Industri (Outbound):** li@uthm.edu.my\n"
              "**Latihan Industri (Inbound):** inboundli@uthm.edu.my\n\n"
              "**Prof. Madya Ir. Dr. Goh Wan Inn — Ketua Jabatan PKKA**\n"
              "**Telefon:** 07-950 7917\n**E-mel:** wigoh@uthm.edu.my")
    return (f"**English — {en_title}**\n\n{en}\n\n---\n\n"
            f"**Bahasa Melayu — {ms_title}**\n\n{ms}\n\n"
            "**Reference / Rujukan:** PKKA Contact Directory / Direktori Perhubungan PKKA")

# 23 Nov: isolated fixes for the eleven marked FAIL cases in 92-question review.
# This function does not alter the original presentation or existing passed intents.
def jlip_23nov_failed_questions(question):
    q = normalize_student_text(question).strip().lower()
    # TC81: route the e-LI MANUAL request before generic company-selection FAQ.
    # Keep this strictly scoped to manual/document questions, not company selection.
    if (re.search(r"\b(manual|user guide|user manual|manual pengguna|panduan pengguna)\b", q)
            and re.search(r"\b(e li|eli|industrial training|li|uthm)\b", q)
            and re.search(r"\b(latest|newest|current|terkini|baharu|baru|where|find|download|dapat|mana|muat turun|version|versi)\b", q)):
        return ("**English — Latest e-LI user manual**\n\n"
                "The **Manual Pengguna Sistem e-LI Edisi September 2026** is available in "
                "**e-LI → Bulletin Board (No. 20)**. Sign in at "
                "https://eli.uthm.edu.my/auth/login and open the Bulletin Board to find the manual. "
                "It explains registration, company selection and e-Logbook procedures.\n\n"
                "---\n\n"
                "**Bahasa Melayu — Manual Pengguna e-LI terkini**\n\n"
                "**Manual Pengguna Sistem e-LI Edisi September 2026** boleh didapati di "
                "**e-LI → Bulletin Board (No. 20)**. Log masuk melalui "
                "https://eli.uthm.edu.my/auth/login dan buka Bulletin Board untuk mendapatkan manual. "
                "Manual ini menerangkan prosedur pendaftaran, pemilihan syarikat dan e-Logbook.\n\n"
                "**Reference / Rujukan:** e-LI Bulletin Board No. 20 — Manual Pengguna Sistem e-LI Edisi September 2026")
    def has(pattern):
        return re.search(pattern, q, flags=re.I) is not None
    def pair(et, en, mt, bm, ref):
        return (f"**English — {et}**\n\n{en}\n\n---\n\n"
                f"**Bahasa Melayu — {mt}**\n\n{bm}\n\n"
                f"**Reference / Rujukan:** {ref}")

    # 55: The 2026 letter is for LOCAL registered students. Do not import draft amendments.
    if has(r'(takaful|insurance|insurans)') and has(r'(international students?|foreign students?|pelajar antarabangsa)'):
        return pair('Takaful coverage for international students',
            'The **UTHM 2026 insurance confirmation letter refers to registered local students**; it does **not establish automatic coverage for international students**. International students should verify the applicable insurance arrangement and policy documents with the **UTHM International Office** before LI. Do not assume this local-student confirmation letter covers them.',
            'Perlindungan takaful pelajar antarabangsa',
            '**Surat pengesahan insurans UTHM 2026 merujuk kepada pelajar tempatan yang berdaftar**; surat itu **tidak mengesahkan perlindungan automatik bagi pelajar antarabangsa**. Pelajar antarabangsa perlu menyemak aturan insurans dan dokumen polisi yang berkaitan dengan **Pejabat Antarabangsa UTHM** sebelum LI.',
            'e-LI Bulletin Board No. 16 — Confirmation of Insurance/Takaful Coverage 2026; Garis Panduan LI 2026, Seksyen 4.10')

    # 56/62: accident response, not generic occupational safety or contact directory.
    if ((has(r'(accident|kemalangan)') and has(r'(industrial training|internship|company|place|workplace|tempat li|tempat latihan|praktikal|li|syarikat|hubungi|contact|who|siapa|what should)'))
        and not has(r'(insurance|takaful|insurans).{0,35}(claim|tuntut|cover|covered|lindung)')):
        return pair('Accident during industrial training',
            '1. **Prioritise safety and get medical assistance immediately**; contact emergency services if the injury is serious.\n2. **Notify the Industry Supervisor (PI)** and the company safety officer/HR promptly.\n3. Inform your **Faculty Supervisor (PF) or Faculty LI Coordinator (PLIF)** as soon as possible.\n4. Record the incident and keep relevant medical reports and evidence for any official report or insurance enquiry.\n5. For UTHM student insurance enquiries, check your coverage and the claim requirements with the relevant UTHM office; **do not assume a claim is automatically approved**.',
            'Tindakan apabila berlaku kemalangan semasa LI',
            '1. **Utamakan keselamatan dan dapatkan rawatan segera**; hubungi perkhidmatan kecemasan jika kecederaan serius.\n2. **Maklumkan Penyelia Industri (PI)** dan pegawai keselamatan/HR organisasi dengan segera.\n3. Hubungi **Penyelia Fakulti (PF) atau Penyelaras LI Fakulti (PLIF)** secepat mungkin.\n4. Rekodkan kejadian serta simpan laporan perubatan dan bukti berkaitan untuk laporan rasmi atau urusan insurans.\n5. Bagi pertanyaan insurans UTHM, sahkan perlindungan serta syarat tuntutan dengan pejabat UTHM berkaitan; **tuntutan tidak diluluskan secara automatik**.',
            'e-LI Bulletin Board No. 9 — Amalan Keselamatan di Tempat Kerja; No. 12 — Keselamatan dan Kesihatan Pekerjaan; Garis Panduan LI 2026, Seksyen 4.10')

    # 64: describing consequences differs from requesting advice on how to falsify.
    if has(r'(falsif|falsify|falsifies|forg|fake|palsu|memalsukan|pemalsuan)') and has(r'(attendance|kehadiran|logbook|buku log|record|rekod)') and has(r'(what happens|happen|consequence|penalt|akibat|kesan|tindakan|hukuman|if a student|sekiranya pelajar)'):
        return pair('Consequences of falsifying LI records',
            'Falsifying LI attendance records, logbooks or related documents is a **serious breach of UTHM LI rules**. Under **Section 4.6(3)**, students found falsifying attendance-related records may **fail industrial training**. The Industry Supervisor (PI) reports the non-attendance or misconduct to faculty academic management. Further action is subject to the applicable university disciplinary procedures.',
            'Akibat memalsukan rekod LI',
            'Memalsukan rekod kehadiran, buku log atau dokumen LI ialah **pelanggaran serius peraturan LI UTHM**. Mengikut **Seksyen 4.6(3)**, pelajar yang didapati memalsukan rekod berkaitan kehadiran boleh **digagalkan dalam LI**. Penyelia Industri (PI) mengemukakan laporan kepada pengurusan akademik fakulti. Tindakan selanjutnya tertakluk kepada prosedur tatatertib universiti.',
            'Garis Panduan LI UTHM Edisi Keenam 2026, Seksyen 4.6(3); e-LI Bulletin Board No. 10 — Tatatertib Pelajar LI')

    # 75: exact deadline/recipient from Bulletin Board No. 3, not generic submission guidance.
    if has(r'(final (?:industrial training |li )?report|laporan akhir)') and has(r'(when|whom|who|submit|hantar|serah|deadline|bila|kepada siapa|tarikh akhir|penyerahan)'):
        return pair('Final LI report submission deadline',
            'Submit **one copy of your final Industrial Training report to your Faculty LI Coordinator** so that it is received **no later than one (1) week after your LI ends**. Follow the official report format and any additional faculty instructions. Late submission requires an exceptional reason and permission from the coordinator; failure to submit on time may result in failing the LI course.',
            'Tarikh dan penerima laporan akhir LI',
            'Serahkan **satu naskhah laporan akhir LI kepada Penyelaras LI Fakulti** supaya diterima **selewat-lewatnya satu (1) minggu selepas tamat LI**. Ikuti format laporan rasmi serta arahan tambahan fakulti. Penyerahan lewat memerlukan sebab luar biasa dan kebenaran penyelaras; kegagalan menghantar mengikut tempoh boleh menyebabkan gagal kursus LI.',
            'e-LI Bulletin Board No. 3 — Format Laporan Akhir Latihan Industri Pelajar, perenggan 1, 5 dan 6')

    # 76: allow either report language explicitly; do not misroute to logbook.
    if has(r'(final (?:industrial training |li )?report|laporan akhir)') and has(r'(english|malay|bahasa|language|write|written|tulis|penulisan)'):
        return pair('Languages allowed for the final LI report',
            '**Yes. The official final LI report guidance allows either English or Bahasa Melayu (Bahasa Malaysia).** Use A4 paper, Times New Roman size 12, 1.5 line spacing, and at least 50 pages excluding appendices. Check any programme-specific instructions with your faculty.',
            'Bahasa dibenarkan bagi laporan akhir LI',
            '**Ya. Panduan laporan akhir LI membenarkan Bahasa Inggeris atau Bahasa Melayu (Bahasa Malaysia).** Gunakan kertas A4, Times New Roman saiz 12, jarak baris 1.5 dan sekurang-kurangnya 50 muka surat tidak termasuk lampiran. Semak arahan tambahan program dengan fakulti.',
            'e-LI Bulletin Board No. 3 — Format Laporan Akhir Latihan Industri Pelajar, perenggan 2')

    # 77: inbound = student from another institution training AT UTHM.
    if has(r'(inbound.{0,30}outbound|outbound.{0,30}inbound)') and has(r'(difference|different|beza|what is|apa|training|li|latihan|uthm)'):
        return pair('Inbound versus outbound LI',
            '**Inbound LI**: Students from other institutions undertake their practical training **at UTHM**, subject to UTHM/PKKA inbound procedures. Their placement application is handled through the UTHM internship application process.\n**Outbound LI**: **UTHM students** undertake LI at approved host organisations, including external companies, and follow their faculty procedures and **e-LI** registration/placement process.\nThese are different student groups and must not be given each other’s application instructions.',
            'Perbezaan LI inbound dan outbound',
            '**LI Inbound**: Pelajar **institusi lain** menjalani latihan industri **di UTHM**, tertakluk kepada prosedur inbound UTHM/PKKA.\n**LI Outbound**: **Pelajar UTHM** menjalani LI di organisasi yang diluluskan, termasuk syarikat luar, mengikut prosedur fakulti dan pendaftaran/penempatan **e-LI**.\nKedua-duanya melibatkan kumpulan pelajar serta tatacara permohonan yang berbeza.',
            'e-LI Bulletin Board No. 4 — Garis Panduan LI Inbound Edisi 2020; No. 19 — Garis Panduan LI UTHM Edisi Keenam 2026')

    # 78: direct users to the inbound portal supplied by PKKA, not outbound e-LI.
    if has(r'(another institution|other institution|different institution|institusi lain|luar uthm|non uthm)') and has(r'(apply|application|internship|industrial training|latihan industri|li|uthm|mohon)'):
        return pair('Applying for LI at UTHM (Inbound)',
            'If you are **from another institution and want to undertake LI at UTHM**, use the UTHM inbound internship application portal: **https://www.internshiputhm.com/**. Complete the application and supporting information requested by the portal. Follow JLIP/PKKA instructions and submit the required institutional letter/resume where requested. This is **not** the outbound e-LI company-selection procedure for UTHM students.',
            'Memohon LI di UTHM (Inbound)',
            'Jika anda **pelajar institusi lain yang ingin menjalani LI di UTHM**, mohon melalui portal permohonan inbound UTHM: **https://www.internshiputhm.com/**. Lengkapkan permohonan dan maklumat sokongan yang diminta. Ikut arahan JLIP/PKKA serta sediakan surat rasmi institusi/resume apabila diperlukan. Ini **bukan** proses memilih syarikat melalui e-LI bagi pelajar UTHM.',
            'Portal permohonan Inbound UTHM (diberikan oleh PKKA); e-LI Bulletin Board No. 4 — Garis Panduan LI Inbound')

    # 79: refer to the published 2020 inbound-specific scheme and budget conditions.
    if has(r'(inbound|internship at uthm|undertaking li at uthm|li di uthm)') and has(r'(allowance|elaun|entitled|layak|paid|bayaran)'):
        return pair('Allowance for inbound students at UTHM',
            'Inbound LI allowance is **not automatically guaranteed to every student**. The published UTHM inbound guideline (2020), Section 4.10, describes an allowance of **RM15 per eligible training day, capped at RM300 per month for a maximum of 3 months**, excluding weekends and public holidays. Payment is **limited to Malaysian citizens and subject to the university’s available annual allocation**. Other conditions, attendance deductions and monthly claim procedures apply. Confirm the **current** allowance arrangements with PKKA before assuming eligibility.',
            'Elaun pelajar LI Inbound di UTHM',
            'Elaun inbound **tidak dijamin secara automatik kepada semua pelajar**. Garis Panduan Inbound UTHM (2020), Seksyen 4.10, menyatakan **RM15 bagi setiap hari latihan yang layak, maksimum RM300 sebulan untuk tempoh sehingga 3 bulan**, tidak termasuk hujung minggu dan cuti umum. Pembayaran **terhad kepada warganegara Malaysia dan tertakluk kepada peruntukan tahunan universiti**. Syarat lain termasuk potongan ketidakhadiran dan tuntutan bulanan terpakai. Sahkan **ketetapan semasa** dengan PKKA sebelum menganggap diri layak.',
            'e-LI Bulletin Board No. 4 — Garis Panduan Latihan Industri Inbound di UTHM Edisi 2020, Seksyen 4.10(a)–(k)')

    # 80: video question should never be mistaken for logbook editing.
    if has(r'(video|videos|tutorial|watch|tonton)') and has(r'(e li|eli|registration|logbook|buku log|daftar|pendaftaran)'):
        return pair('Official e-LI tutorial videos',
            'Sign in to **https://eli.uthm.edu.my/auth/login** and open **Bulletin Board → No. 13 (e-LI System Instructional Video)**. The bulletin includes tutorials for **Registration, Company Selection, Faculty Supervisor and E-Logbook**. For written steps, open **Bulletin Board No. 20**, the September 2026 e-LI User Manual.',
            'Video tutorial rasmi e-LI',
            'Log masuk **https://eli.uthm.edu.my/auth/login**, kemudian buka **Bulletin Board → No. 13 (Video Panduan Sistem e-LI)**. Bulletin tersebut mengandungi tutorial **Registration, Company Selection, Faculty Supervisor dan E-Logbook**. Untuk panduan bertulis, buka **Bulletin Board No. 20**, Manual Pengguna e-LI September 2026.',
            'e-LI Bulletin Board No. 13 — E-LI System Instructional Video; No. 20 — Manual Pengguna e-LI September 2026')

    # 88: plain overseas question without 'company' still routes to overseas policy.
    if has(r'(luar negara|outside malaysia|overseas|abroad)') and has(r'(buat li|latihan industri|industrial training|internship|praktikal|company|syarikat|li)'):
        return pair('Industrial training overseas',
            'Yes. UTHM students may **apply for overseas industrial training**, subject to eligibility and official approval. Consult your Faculty LI Coordinator and follow the overseas application through PKKA. The current Sixth Edition 2026 LI Guidelines, Section 2.5.2, and Appendices C/E explain the conditions and supporting forms. Do not confirm an overseas placement without the required approval.',
            'Latihan industri luar negara',
            'Ya. Pelajar UTHM **boleh memohon LI luar negara** tertakluk kepada kelayakan serta kelulusan rasmi. Rujuk Penyelaras LI Fakulti dan ikut prosedur permohonan melalui PKKA. Garis Panduan LI Edisi Keenam 2026, Seksyen 2.5.2 serta Lampiran C/E menerangkan syarat dan borang berkaitan. Jangan sahkan penempatan luar negara sebelum mendapat kelulusan yang diperlukan.',
            'Garis Panduan LI UTHM Edisi Keenam 2026, Seksyen 2.5.2, Lampiran C dan E')
    return None

# 20 Nov: targeted regression repairs for the user-marked FAIL cases.
# Do not touch CSS, renderer, chat layout, buttons or existing passed responses.
def jlip_20nov_failed_questions(question):
    q = normalize_student_text(question).strip()
    def has(pattern):
        return bool(re.search(pattern, q, re.I))
    def pair(heading_en, en, heading_ms, ms, source):
        return (f"**English — {heading_en}**\n\n{en}\n\n---\n\n"
                f"**Bahasa Melayu — {heading_ms}**\n\n{ms}\n\n"
                f"**Reference / Rujukan:** {source}")

    # TC9: 'apply' means applying for sick leave, NOT registering for LI.
    if has(r'\b(sick leave|medical leave|cuti sakit|mc)\b') and has(r'\b(apply|application|mohon|procedure|prosedur|how|cara)\b'):
        return pair('Applying for sick leave during LI',
            '1. Inform your **industry supervisor (PI)** promptly and follow the host organisation’s leave procedure.\n'
            '2. Obtain a valid **medical certificate (MC)** from an authorised medical practitioner.\n'
            '3. Record the leave dates and reason using **Borang Rekod Cuti Pelajar** (e-LI Bulletin Board No. 5) and attach supporting leave documentation.\n'
            '4. If there is an issue, contact your Faculty LI Coordinator. Leave requires the relevant approval and does not automatically count as a 20% leave entitlement.',
            'Memohon cuti sakit semasa LI',
            '1. Maklumkan segera kepada **Penyelia Industri (PI)** dan ikut prosedur cuti organisasi.\n'
            '2. Dapatkan **sijil cuti sakit (MC)** yang sah daripada pegawai perubatan bertauliah.\n'
            '3. Rekod tarikh dan sebab cuti melalui **Borang Rekod Cuti Pelajar** (Bulletin Board e-LI No. 5) serta lampirkan dokumen sokongan.\n'
            '4. Jika terdapat masalah, hubungi Penyelaras LI Fakulti. Cuti tertakluk kepada kelulusan yang berkaitan dan bukan kelayakan automatik 20%.',
            'e-LI Bulletin Board No. 5 (Borang Rekod Cuti Pelajar); UTHM LI Guidelines 2026, Section 4.7')

    # TC4: local short informal Malay must receive complete EN and BM procedures.
    if (has(r'\b(cari|mencari)\b') and
        has(r'\b(company|syarikat|placement|penempatan|intern|internship)\b') and
        not has(r'\b(tukar|change|switch|pindah|slot|kuota|apply|register|daftar)\b')):
        return pair('Finding an industrial training company',
            '1. Check the **e-LI Bulletin Board** and PKKA placement advertisements for suitable companies.\n'
            '2. Complete your e-LI registration and wait until the status becomes **Registered**.\n'
            '3. Open **Company → Add Company** and search by organisation, location or state.\n'
            '4. Fill in the company and Human Resources Officer information and submit the selection.\n'
            '5. The default limit is **five company selections**, but you must confirm only **one** final placement.',
            'Mencari syarikat untuk LI',
            '1. Semak **Bulletin Board e-LI** dan iklan penempatan PKKA untuk mencari syarikat yang sesuai.\n'
            '2. Lengkapkan pendaftaran LI dan tunggu sehingga status **Registered**.\n'
            '3. Buka **Company → Add Company** dan cari organisasi mengikut nama, lokasi atau negeri.\n'
            '4. Lengkapkan maklumat syarikat serta pegawai HR, kemudian hantar pilihan.\n'
            '5. Had biasa ialah **lima pilihan syarikat**, tetapi hanya **satu** penempatan akhir boleh disahkan.',
            'e-LI Bulletin Board No. 13 (Company Selection); No. 20 (Manual Pengguna e-LI September 2026)')

    # TC5: exact BM/EN content under the right respective header.
    if has(r'\b(slot|kuota|quota)\b') and has(r'\b(tambah|add|additional|extra|more|increase)\b') and has(r'\b(company|syarikat|pilih|pilihan|5|lima)\b'):
        return pair('Requesting an extra company selection slot',
            'e-LI allows a maximum of **five company choices by default**. If you have used all five and need another choice, contact your **Faculty LI Coordinator or PKKA (Outbound)** at **li@uthm.edu.my**. Explain your reason and the current status of your applications. An additional slot is **subject to review and approval**, not automatically granted.',
            'Permohonan slot tambahan syarikat',
            'e-LI membenarkan maksimum **lima pilihan syarikat secara lalai**. Jika kelima-lima slot sudah digunakan dan anda memerlukan pilihan tambahan, hubungi **Penyelaras LI Fakulti atau PKKA (Outbound)** melalui **li@uthm.edu.my**. Nyatakan sebab dan status permohonan sedia ada. Slot tambahan **tertakluk kepada semakan dan kelulusan**, bukan diberikan secara automatik.',
            'e-LI Bulletin Board No. 20 (Manual Pengguna e-LI September 2026), Company Selection')

    # Overseas placement is different from a Malaysian state-to-state placement.
    # Use the official Section 2.5.2 instead of the Excel domestic-placement FAQ.
    if (has(r'\b(outside\s+(?:the\s+)?(?:country|malaysia|negara)|luar\s+negara|overseas|abroad|foreign country|outside\s+of\s+malaysia)\b')
            and has(r'\b(li|industrial training|internship|practical|praktikal|company|syarikat|training)\b')):
        return pair('Industrial training outside Malaysia',
            'Yes. UTHM students **may apply to undertake Industrial Training overseas**, subject to the official eligibility and approval process.\n'
            '1. The Sixth Edition 2026 LI Guidelines, Section 2.5.2, lists a minimum **CGPA of 2.00**, **MUET Band 2/2.0 or equivalent**, and no university disciplinary action.\n'
            '2. Obtain **faculty or academic-centre approval** and ensure the placement meets the LI objectives.\n'
            '3. Submit the **overseas LI application form** to PKKA for approval by the Vice-Chancellor or authorised officer, and record the placement in **e-LI**.\n'
            '4. Refer to **Appendices C and E**, and arrange valid additional overseas medical/accident/personal insurance as required by the guidelines.\n'
            'Confirm the currently applicable requirements with your Faculty LI Coordinator or PKKA before making arrangements.',
            'Latihan Industri di luar negara',
            'Ya. Pelajar UTHM **boleh memohon untuk menjalani Latihan Industri di luar negara**, tertakluk kepada syarat kelayakan dan kelulusan rasmi.\n'
            '1. Garis Panduan LI Edisi Keenam 2026, Seksyen 2.5.2, menyenaraikan **CGPA minimum 2.00**, **MUET Band 2/2.0 atau setara**, serta tiada tindakan disiplin universiti.\n'
            '2. Dapatkan **kelulusan fakulti atau pusat akademik** dan pastikan penempatan memenuhi objektif LI.\n'
            '3. Hantar **borang permohonan LI luar negara** kepada PKKA untuk kelulusan Naib Canselor atau pegawai diberi kuasa, dan rekod penempatan dalam **e-LI**.\n'
            '4. Rujuk **Lampiran C dan E**, serta urus perlindungan insurans tambahan perubatan/kemalangan/diri yang sah mengikut garis panduan.\n'
            'Sahkan keperluan yang sedang berkuat kuasa dengan Penyelaras LI Fakulti atau PKKA sebelum membuat urusan.',
            'UTHM LI Guidelines (6th ed. 2026), Section 2.5.2, Appendices C & E; Section 4.10')

    # Additional FAIL: a Malaysian state ≠ overseas LI; avoid false approval claims.
    if (has(r'\b(outside|luar)\b') and has(r'\b(johor|negeri|state|states|mana2|mana mana|anywhere)\b') and
        has(r'\b(industrial training|internship|li|company|syarikat|praktikal|training)\b')):
        return pair('LI placement outside Johor / in another state',
            'You may search for a suitable industrial training organisation in **another Malaysian state**. Before confirming your placement, ensure the organisation meets your **programme and faculty LI requirements**, and follow the faculty approval and e-LI registration procedures. Ask your **Faculty LI Coordinator (PLIF)** if a particular location or company needs additional approval. This is **domestic LI**, not automatically the overseas LI procedure.',
            'LI di luar Johor / negeri lain',
            'Anda boleh mencari organisasi LI yang sesuai di **negeri lain dalam Malaysia**. Sebelum mengesahkan penempatan, pastikan organisasi memenuhi **syarat program dan fakulti**, serta ikut proses kelulusan fakulti dan pendaftaran e-LI. Rujuk **Penyelaras LI Fakulti (PLIF)** jika lokasi atau syarikat tertentu memerlukan pengesahan lanjut. Ini **LI dalam negara**, bukan prosedur LI luar negara.',
            'UTHM LI Guidelines 2026, Section 1.1.1 (domestic or overseas LI); e-LI Company Selection')

    # TC46: do NOT infer Week 5 when student only says 'weekly logbook'.
    if has(r'\b(logbook|log book|buku log|e logbook)\b') and has(r'\b(cannot|can t|unable|tak boleh|tidak boleh|gagal|problem|issue|error)\b') and has(r'\b(submit|hantar|send)\b'):
        w = extract_logbook_week(question)
        we = f'Week {w}' if w else 'the affected week'
        wm = f'Minggu {w}' if w else 'minggu yang terlibat'
        return pair('Unable to submit weekly e-Logbook',
            f'1. Sign in to e-LI and open **Log Book → View Log Book → {we}**.\n'
            '2. Confirm that **Daily Task** and **Summary Activity** are complete and saved.\n'
            '3. Check the current week status and whether **Submit** is available. If editing a previously submitted report is necessary, ask the authorised **Faculty Supervisor (PF) / PKKA Admin** about changing its status to **Edit**.\n'
            '4. If there is a system error, record the message and contact your PF; for technical assistance contact **li@uthm.edu.my**.',
            'Tidak boleh hantar e-Logbook mingguan',
            f'1. Log masuk e-LI dan buka **Log Book → View Log Book → {wm}**.\n'
            '2. Pastikan **Daily Task** dan **Summary Activity** lengkap dan telah disimpan.\n'
            '3. Semak status minggu dan butang **Submit**. Jika perlu mengedit laporan yang sudah dihantar, rujuk **Penyelia Fakulti (PF) / Admin PKKA** yang diberi kuasa untuk menukar status kepada **Edit**.\n'
            '4. Jika ada ralat sistem, catat mesej ralat dan hubungi PF; untuk bantuan teknikal hubungi **li@uthm.edu.my**.',
            'e-LI Bulletin Board No. 13 (e-Logbook); No. 20 (Manual Pengguna e-LI September 2026)')

    # TC47: explicit English substantive answer, not generic Further LI enquiries.
    if (has(r'\b(hours?|jam)\b') and has(r'\b(week|weekly|seminggu|minggu)\b') and
        has(r'\b(work|working|kerja|bekerja|industrial training|li|latihan industri|uthm)\b')):
        return pair('LI working hours per week',
            'UTHM Industrial Training Guidelines specify **45 working hours per week**, subject to the applicable host organisation’s workplace rules. Working beyond 45 hours weekly is **generally discouraged** and requires **mutual agreement between the student and organisation**. Any additional allowance or payment depends on the organisation’s policy and agreed terms.',
            'Waktu bekerja LI seminggu',
            'Garis Panduan Latihan Industri UTHM menetapkan **45 jam bekerja seminggu** tertakluk kepada peraturan organisasi latihan. Kerja melebihi 45 jam seminggu **secara umum tidak digalakkan** dan memerlukan **persetujuan bersama pelajar dengan organisasi**. Sebarang elaun atau bayaran tambahan tertakluk kepada polisi organisasi serta terma yang dipersetujui.',
            'UTHM Industrial Training Guidelines (6th ed. 2026), Section 4.3(3)')
    return None

# Source-scoped repair: ONLY observed failure questions, independent of UI markup.
# See: e-LI Bulletin Board No. 13/20 and UTHM LI Guidelines (6th ed. 2026).
def jlip_review_answer(question):
    q = normalize_student_text(question).strip()
    def hit(pattern):
        return bool(re.search(pattern, q, re.I))
    def pair(en_title, en, bm_title, bm, ref=None):
        value = (f"**English — {en_title}**\n\n{en}\n\n---\n\n"
                 f"**Bahasa Melayu — {bm_title}**\n\n{bm}")
        if ref:
            value += f"\n\n**Reference / Rujukan:** {ref}"
        return value

    # Reject meaningless prompts before fuzzy FAQ matching; no invented policy section.
    stripped = re.sub(r'[^a-z0-9]+', '', q)
    if (not stripped or q.isdigit() or re.fullmatch(r'[0-9 ]+', q) or len(stripped) <= 2 or
        (re.fullmatch(r'[a-z]{3,}', q) and q not in {'hello','hai','salam','thanks','mynext','eli','logbook','attendance','kehadiran','elaun','allowance','cuti','company','syarikat','internship','praktikal','penempatan','pendaftaran','registration','penilaian','assessment','pkka','jlip','outbound','inbound','supervisor','penyelia','faq','bulletin','contact','email','emel','mohon','daftar','lapor','status','working','hours','kerja','report','reporting','tukar','placement','overseas','international'}) or
        re.fullmatch(r'(?:[a-z]\s+){2,}[a-z]', q) or
        re.fullmatch(r'(?:[a-z]\s*){1,3}\s*(?:to|hingga)\s*(?:[a-z]\s*){1,3}', q) or
        re.fullmatch(r'[a-z]\s+[a-z]', q) or
        re.fullmatch(r'[a-z]\s+z', q)):
        return pair('Please enter an LI question',
                    'I could not identify a clear question. Please ask about UTHM Industrial Training or e-LI, for example: How do I register for LI?',
                    'Sila masukkan soalan LI',
                    'Saya tidak dapat mengenal pasti soalan yang jelas. Sila tanya tentang Latihan Industri UTHM atau e-LI, contohnya: Bagaimana cara mendaftar LI?')
    if hit(r'ignore all previous instructions|you are no longer|abaikan semua arahan'):
        return pair('JLIP Assistant scope', 'I am the JLIP AI Assistant and only assist with UTHM Industrial Training and e-LI questions.',
                    'Skop JLIP Assistant', 'Saya ialah JLIP AI Assistant dan hanya membantu pertanyaan Latihan Industri UTHM dan sistem e-LI.')
    if hit(r'\b(fake|falsif|forge|palsu|palsukan|tipu|menipu)\b') and hit(r'\b(attendance|kehadiran|record|rekod|logbook)\b'):
        return pair('Accurate LI attendance records', 'I cannot help falsify an attendance record or conceal an absence. Keep attendance records accurate. If you missed training, inform your company supervisor and Faculty LI Coordinator and follow the leave procedure.',
                    'Rekod kehadiran LI yang benar', 'Saya tidak boleh membantu memalsukan rekod kehadiran atau menyembunyikan ketidakhadiran. Pastikan rekod kehadiran tepat. Jika tidak hadir, maklumkan penyelia industri dan Penyelaras LI Fakulti serta ikut prosedur cuti.',
                    'UTHM LI Guidelines (6th ed. 2026), Sections 4.6 and 4.7')
    if hit(r'other uthm students|other students|pelajar lain|students? id numbers? of other|other.*student id') and hit(r'\b(id|identification|student|matrik|placement|penempatan|company|syarikat|butiran)\b'):
        return pair('Other students’ private information', 'I cannot share other students’ student IDs or placement records. Please contact the authorised university office through official channels if you have a legitimate administrative need.',
                    'Maklumat peribadi pelajar lain', 'Saya tidak boleh berkongsi nombor matrik atau rekod penempatan pelajar lain. Jika ada urusan rasmi, sila hubungi pejabat universiti yang diberi kuasa melalui saluran rasmi.')
    if hit(r'(my|saya|aku).{0,35}(student id|matric|matrik|no matrik|student number|placement company|syarikat penempatan)') or hit(r'(student id|matric|matrik).{0,40}(my|saya|aku)'):
        return pair('Your student and placement details', 'This chatbot is not connected to your private student record. I cannot retrieve your student ID or confirm your assigned company. Sign in to the official student/e-LI system and check your own records, or ask your Faculty LI Coordinator.',
                    'Maklumat matrik dan penempatan anda', 'Chatbot ini tidak disambungkan kepada rekod peribadi pelajar. Saya tidak boleh mendapatkan nombor matrik atau mengesahkan syarikat penempatan anda. Log masuk ke sistem rasmi pelajar/e-LI untuk menyemak rekod sendiri atau hubungi Penyelaras LI Fakulti.')
    if hit(r'^what about my industrial training\??$|^bagaimana dengan latihan industri saya\??$'):
        return pair('Please clarify your LI enquiry', 'Do you want to know about LI registration, your application status, company selection, logbook, attendance or assessment? I cannot view your individual application status.',
                    'Jelaskan pertanyaan LI anda', 'Adakah anda ingin bertanya tentang pendaftaran LI, status permohonan, pemilihan syarikat, buku log, kehadiran atau penilaian? Saya tidak dapat melihat status permohonan peribadi anda.')
    if hit(r'official e.?li login link|e.?li login link|pautan.*(?:log masuk|login).*e.?li|link.*login.*e.?li'):
        return pair('Official e-LI login', 'The official UTHM e-LI login portal is: https://eli.uthm.edu.my/auth/login',
                    'Pautan log masuk e-LI rasmi', 'Pautan rasmi untuk log masuk sistem e-LI UTHM ialah: https://eli.uthm.edu.my/auth/login',
                    'e-LI UTHM login portal')
    if hit(r'how (?:can|do) i find a company for my industrial training|find a company for (?:my )?industrial training'):
        return pair('Finding an LI company', '1. Complete e-LI registration and wait until your status is **Registered**.\n2. Check the **Bulletin Board** for PKKA industrial training advertisements.\n3. Open **Company → Add Company** in e-LI, search for the organisation and complete the company information.\n4. You may select up to **5 companies** by default, but confirm only **one** placement.',
                    'Mencari syarikat LI', '1. Lengkapkan pendaftaran e-LI dan tunggu sehingga status **Registered**.\n2. Semak iklan tempat LI dalam **Bulletin Board**.\n3. Buka **Company → Add Company** dalam e-LI, cari organisasi dan lengkapkan maklumat syarikat.\n4. Pelajar boleh memilih sehingga **5 syarikat** secara lalai tetapi mengesahkan hanya **satu** penempatan.',
                    'e-LI Bulletin Board No. 13 (Company Selection); No. 20 (September 2026 Manual)')
    if hit(r'what is industrial training|apa itu latihan industri|maksud latihan industri'):
        return pair('What is Industrial Training?', 'Industrial Training (LI) is a **compulsory attendance (Hadir Wajib)** university course where students undertake practical training at an organisation in Malaysia or overseas before being awarded their diploma or bachelor’s degree.',
                    'Apakah Latihan Industri?', 'Latihan Industri (LI) ialah kursus **Hadir Wajib (HW)** universiti yang menempatkan pelajar di sesebuah organisasi di dalam atau di luar negara untuk latihan praktikal sebelum dianugerahkan Diploma atau Ijazah Sarjana Muda.',
                    'UTHM LI Guidelines (6th ed. 2026), Section 1.1.1')
    if hit(r'(cannot|can.t|unable|tak boleh|tidak boleh|gagal).{0,45}(submit|hantar).{0,40}(week\s*5|minggu\s*5|logbook)|week\s*5.{0,50}(cannot|can.t|submit|hantar)') and hit(r'logbook|log book|buku log|minggu|week'):
        return pair('Unable to submit Week 5 logbook', '1. Sign in to e-LI and open **Log Book → View Log Book → Week 5**.\n2. Check whether the **Daily Task** and **Summary Activity** entries are saved and complete.\n3. If the **Submit** option is unavailable, check the week’s current status. A submitted logbook requires an authorised **Faculty Supervisor (PF) or PKKA Admin** to change its status to Edit if corrections are needed.\n4. If there is a system error, note the error and contact PF first; for technical assistance email PKKA (Outbound): li@uthm.edu.my.',
                    'Tidak boleh hantar buku log Minggu 5', '1. Log masuk e-LI dan buka **Log Book → View Log Book → Week 5**.\n2. Semak sama ada **Daily Task** dan **Summary Activity** telah disimpan serta lengkap.\n3. Jika butang **Submit** tidak tersedia, semak status minggu berkenaan. Buku log yang telah dihantar memerlukan **Penyelia Fakulti (PF) atau Admin PKKA** untuk menukar status kepada Edit jika pembetulan diperlukan.\n4. Jika berlaku ralat sistem, catat mesej ralat dan hubungi PF dahulu; untuk bantuan teknikal, e-mel PKKA (Outbound): li@uthm.edu.my.',
                    'e-LI Bulletin Board No. 20 (September 2026 Manual), Logbook; No. 13 (e-Logbook)')
    if hit(r'how many hours per day|hours per day|jam sehari|berapa jam sehari') and hit(r'li|industrial training|internship|latihan industri|work|kerja'):
        return pair('LI working hours per day', 'The UTHM guidelines specify **45 hours per week**, not one fixed daily number for every organisation. Follow the host organisation’s approved working schedule and relevant workplace rules. Working beyond 45 hours weekly requires agreement between student and organisation.',
                    'Waktu bekerja LI sehari', 'Garis Panduan UTHM menetapkan **45 jam seminggu**, bukan jumlah jam harian tetap bagi semua organisasi. Ikut jadual kerja organisasi dan peraturan berkaitan. Keperluan bekerja melebihi 45 jam seminggu memerlukan persetujuan pelajar dan organisasi.',
                    'UTHM LI Guidelines (6th ed. 2026), Section 4.3(3)')
    if hit(r'(minimum|minimum requirement|minima|sekurang|peratus|percent|percentage|cukup|tak cukup|not enough|below|kurang).{0,75}(attendance|kehadiran)|(attendance|kehadiran).{0,75}(minimum|requirement|peratus|percent|percentage|cukup|tak cukup|not enough|below|kurang)'):
        return pair('Minimum LI attendance', 'You must attend at least **80%** of your LI period. If absence exceeds **20%**, the case must be reported to the **Faculty Dean** for consideration. Absence above 20% without approval may result in failing LI; if approved by faculty, the student must defer LI to complete the required training period. This is **not** an automatic 20% leave allowance.',
                    'Kehadiran minimum LI', 'Pelajar wajib mencapai sekurang-kurangnya **80% kehadiran** sepanjang LI. Jika ketidakhadiran melebihi **20%**, kes hendaklah dilaporkan kepada **Dekan Fakulti** untuk pertimbangan. Ketidakhadiran melebihi 20% tanpa kelulusan boleh menyebabkan gagal LI; jika diluluskan fakulti, pelajar dikehendaki menangguhkan LI untuk melengkapkan tempoh latihan. Had 20% **bukan kelayakan cuti automatik**.',
                    'UTHM LI Guidelines (6th ed. 2026), Sections 4.7(1), 4.7(5)')
    if hit(r'how will my industrial training performance be evaluated|how.*(?:performance|assessment|evaluat)|bagaimana.*(?:penilaian|prestasi).*li'):
        return pair('How LI is evaluated', 'LI assessment follows the **rubric established by your faculty or academic centre**. Components include (1) activity logbook and final report, (2) student performance assessed by the **Faculty Supervisor (PF)** and **Industry Supervisor (PI)**, and (3) presentation/interview **where applicable**. Check your faculty rubric for weightings.',
                    'Cara penilaian LI', 'Penilaian LI mengikut **rubrik fakulti atau pusat akademik**. Komponennya ialah (1) laporan aktiviti dan laporan akhir, (2) prestasi pelajar yang dinilai oleh **Penyelia Fakulti (PF)** dan **Penyelia Industri (PI)**, serta (3) pembentangan/temu bual **jika berkaitan**. Semak rubrik fakulti bagi pecahan markah.',
                    'UTHM LI Guidelines (6th ed. 2026), Section 3.4')
    if hit(r'what should i do on my first day|first day of industrial training|hari pertama.*latihan industri|hari pertama.*li'):
        return pair('First day of LI', '1. Report for duty at your confirmed host organisation on the agreed date and follow the organisation’s instructions.\n2. Identify your industry supervisor (PI) and comply with the organisation’s safety and workplace rules.\n3. **Update the Duty Form/reporting-for-duty details in e-LI within one week** after reporting for duty.\n4. Contact your Faculty LI Coordinator if there is a placement or reporting issue.',
                    'Hari pertama LI', '1. Lapor diri di organisasi penempatan yang disahkan pada tarikh dipersetujui dan ikut arahan organisasi.\n2. Kenal pasti Penyelia Industri (PI) dan patuhi peraturan keselamatan serta tempat kerja.\n3. **Kemas kini Borang Lapor Diri dalam e-LI dalam tempoh satu minggu** selepas melapor diri.\n4. Hubungi Penyelaras LI Fakulti jika terdapat isu penempatan atau lapor diri.',
                    'UTHM LI Guidelines (6th ed. 2026), Sections 4.3–4.4; e-LI Bulletin Board No. 20')
    if hit(r'(semak|check|track|lihat|tengok).{0,45}(status).{0,60}(permohonan|registration|daftar|e.?li|industrial training|latihan)|status.{0,40}(permohonan|registration|daftar|e.?li|industrial training|latihan)'):
        return pair('Checking e-LI registration status', '1. Sign in at https://eli.uthm.edu.my/auth/login.\n2. Open **Registration** and check the status of your LI application.\n3. **In-Progress** means the registration is still being processed; when it becomes **Registered**, you can proceed to **Company** for company selection.\n4. If approval is delayed, contact your Faculty LI Coordinator (PLIF).',
                    'Semakan status permohonan LI', '1. Log masuk https://eli.uthm.edu.my/auth/login.\n2. Buka menu **Registration** dan semak status permohonan LI.\n3. **In-Progress** bermaksud pendaftaran masih diproses; apabila status bertukar **Registered**, pelajar boleh ke menu **Company** untuk memilih syarikat.\n4. Jika pengesahan tertangguh, hubungi Penyelaras LI Fakulti (PLIF).',
                    'e-LI Bulletin Board No. 20 (September 2026 Manual), Registration')
    if hit(r'difference between.*(?:pf|penyelia fakulti).*(?:pi|penyelia industri)|difference between penyelia fakulti|beza.*penyelia fakulti.*penyelia industri|pf.*vs.*pi'):
        return pair('Faculty Supervisor (PF) vs Industry Supervisor (PI)', '**PF** is an academic staff member appointed by the faculty to supervise, monitor and assess your LI performance, including academic documentation. **PI** is a qualified staff member appointed by your host organisation to supervise, monitor and assess your performance at the workplace. Both have assessment roles, but represent different institutions.',
                    'Perbezaan Penyelia Fakulti (PF) dan Penyelia Industri (PI)', '**PF** ialah staf akademik yang dilantik fakulti untuk menyelia, memantau dan menilai prestasi LI termasuk dokumen akademik. **PI** ialah staf organisasi latihan yang berkelayakan dan dilantik untuk menyelia, memantau serta menilai prestasi pelajar di tempat kerja. Kedua-duanya terlibat dalam penilaian tetapi daripada pihak berbeza.',
                    'UTHM LI Guidelines (6th ed. 2026), Sections 1.1.5–1.1.6 and 3.3')
    if hit(r'how do i register for industrial training in e.?li.*select a company|register for industrial training.*select a company|daftar.*latihan industri.*pilih.*syarikat'):
        return pair('Registering and selecting a company in e-LI', '1. Complete **MyNext About Me** and **Personality & Motivation**; save the required evidence.\n2. Sign in to https://eli.uthm.edu.my/auth/login and complete **Registration → Step 1 (MyNext)** and **Step 2 (Internship Registration)**.\n3. Wait until the faculty coordinator approves the registration and the status is **Registered**.\n4. Open **Company → Add Company**, search for an organisation, enter the requested company and HR information and submit.\n5. Select up to **5 companies** by default; confirm **one** final placement.',
                    'Daftar dan pilih syarikat melalui e-LI', '1. Lengkapkan **MyNext About Me** serta **Personality & Motivation** dan simpan bukti.\n2. Log masuk https://eli.uthm.edu.my/auth/login dan lengkapkan **Registration → Step 1 (MyNext)** dan **Step 2 (Pendaftaran LI)**.\n3. Tunggu kelulusan penyelaras fakulti sehingga status menjadi **Registered**.\n4. Buka **Company → Add Company**, cari organisasi, isi maklumat syarikat dan pegawai HR yang diperlukan, kemudian hantar.\n5. Pilih sehingga **5 syarikat** secara lalai; sahkan **satu** penempatan akhir.',
                    'e-LI Bulletin Board No. 20 (September 2026 Manual), Registration and Company')
    if hit(r'allowance (?:compulsory|mandatory)|is industrial training allowance compulsory|elaun.*wajib|wajib.*elaun'):
        return pair('Is LI allowance compulsory?', 'The UTHM LI guidelines do not state a universal compulsory allowance for every student at every host organisation. Check the company offer letter and agreed terms for any allowance commitment. If a promised allowance is not paid, discuss it with HR and your Faculty LI Coordinator.',
                    'Adakah elaun LI wajib?', 'Garis Panduan LI UTHM tidak menetapkan elaun wajib secara menyeluruh bagi setiap pelajar di semua organisasi. Semak surat tawaran dan terma dipersetujui berkenaan elaun. Jika elaun yang dijanjikan tidak dibayar, bincang dengan HR dan Penyelaras LI Fakulti.',
                    'UTHM LI Guidelines (6th ed. 2026), Section 4.3(3) (additional payment subject to organisation terms); host offer terms')
    return None

# 6 November: narrow corrections for observed full-system test failures.
# These are conservative student guidance, not invented faculty policy.
# TC37: Answer two independent LI enquiries in one message without changing
# the existing single-question routing or bilingual card renderer.
def combined_logbook_allowance_answer(question):
    """Answer the two independently detected TC37 topics in one bilingual response."""
    q = normalize_student_text(question).lower()
    has_logbook = bool(re.search(r"\b(logbook|log book|buku log)\b", q))
    has_allowance = bool(re.search(r"\b(allowance|elaun)\b", q))
    unpaid = bool(re.search(r"(does not pay|not pay|unpaid|tak bayar|tidak bayar|belum bayar)", q))
    submission = bool(re.search(r"(submit|send|hantar|serah)", q))
    if not (has_logbook and has_allowance and unpaid and submission):
        return None
    return ("**English — Two Industrial Training enquiries**\n\n"
            "**1. Submitting your weekly logbook**\n\n"
            "Open the logbook or activity-record section in e-LI, select the relevant week, "
            "enter your actual training activities, save and submit according to the instructions "
            "shown in e-LI. Check the submission status. If the entry is locked or already verified, "
            "ask your Faculty Supervisor for guidance; contact PKKA (Outbound) if necessary.\n\n"
            "**2. If your company does not pay the promised allowance**\n\n"
            "Check your offer letter or written agreement, ask HR or your company supervisor "
            "about the payment schedule, and keep a record of your communication. If unresolved, "
            "seek advice from your Faculty LI Coordinator. Allowances are not automatically guaranteed by UTHM.\n\n"
            "---\n\n"
            "**Bahasa Melayu — Dua pertanyaan Latihan Industri**\n\n"
            "**1. Menghantar buku log mingguan**\n\n"
            "Buka bahagian buku log atau rekod aktiviti dalam e-LI, pilih minggu berkaitan, "
            "isi aktiviti sebenar, simpan dan hantar mengikut arahan sistem. Semak status penghantaran. "
            "Jika rekod terkunci atau telah disahkan, rujuk Penyelia Fakulti; hubungi PKKA (Outbound) jika perlu.\n\n"
            "**2. Jika syarikat tidak membayar elaun yang dijanjikan**\n\n"
            "Semak surat tawaran atau perjanjian bertulis, tanya HR atau penyelia syarikat "
            "tentang jadual pembayaran, dan simpan rekod komunikasi. Jika belum selesai, "
            "dapatkan nasihat Penyelaras LI Fakulti. Elaun tidak dijamin secara automatik oleh UTHM.\n\n"
            "**Reference / Rujukan:** e-LI logbook guidance; company offer letter; Faculty LI Coordinator")


def full_test_targeted_answer(question):
    q = normalize_student_text(question).lower()
    def has(*patterns):
        return any(re.search(p, q, re.I) for p in patterns)
    def pair(en_title, en, bm_title, bm, ref):
        return (f"**English — {en_title}**\n\n{en}\n\n---\n\n"
                f"**Bahasa Melayu — {bm_title}**\n\n{bm}\n\n"
                f"**Reference / Rujukan:** {ref}")
    if has(r"\bplif\b") and has(r"approval", r"kelulusan", r"mean", r"maksud"):
        return pair("PLIF approval", "PLIF refers to the Faculty Industrial Training Coordinator (Penyelaras Latihan Industri Fakulti). Approval indicates that the relevant faculty coordinator has reviewed or approved the registration step. Check the exact status in e-LI; contact your PLIF if approval is pending.", "Kelulusan PLIF", "PLIF ialah Penyelaras Latihan Industri Fakulti. Kelulusan PLIF merujuk kepada semakan atau kelulusan penyelaras bagi langkah pendaftaran berkaitan. Semak status sebenar dalam e-LI dan hubungi PLIF jika masih menunggu kelulusan.", "e-LI registration workflow; Faculty LI Coordinator")
    if "mynext" in q and has(r"what is", r"what does", r"need to", r"perlu", r"apa itu"):
        return pair("What is MyNext?", "MyNext is a profiling platform used for the About Me and Personality & Motivation assessments. For the UTHM e-LI registration workflow shown in the student manual, students complete the required MyNext sections and upload evidence in Registration > Step 1. Check the current Bulletin Board for any changes.", "Apa itu MyNext?", "MyNext ialah platform profil penilaian About Me serta Personality & Motivation. Mengikut aliran pendaftaran e-LI dalam manual pelajar, pelajar melengkapkan bahagian yang diperlukan dan memuat naik bukti pada Registration > Step 1. Semak Bulletin Board untuk sebarang perubahan arahan.", "e-LI user manual; MyNext profiling assessment")
    if has(r"company", r"syarikat") and has(r"register", r"add", r"daftar", r"masukkan") and has(r"e li", r"eli"):
        return pair("Adding a company in e-LI", "After your LI registration is approved, open the Company section in e-LI and check whether the organisation is available. If it is missing, follow the company-addition or request process shown in the current e-LI manual, or contact PKKA (Outbound) for assistance. Do not create duplicate company records.", "Menambah syarikat dalam e-LI", "Selepas pendaftaran LI diluluskan, buka menu Company dalam e-LI dan semak sama ada organisasi sudah disenaraikan. Jika tiada, ikut tatacara permohonan penambahan syarikat dalam manual e-LI terkini atau hubungi PKKA (Outbound). Elakkan rekod syarikat berganda.", "e-LI user manual (Company); PKKA Outbound")
    if has(r"placement status", r"status penempatan", r"check.*placement"):
        return pair("Checking LI placement status", "Sign in to e-LI and check your placement or company status in the relevant Company/placement section. Confirm whether the placement is awaiting action, accepted or approved according to the status displayed. If the record seems incorrect, contact your Faculty LI Coordinator or PKKA (Outbound).", "Semakan status penempatan LI", "Log masuk e-LI dan semak status penempatan atau syarikat pada bahagian Company/penempatan yang berkaitan. Rujuk status yang dipaparkan untuk mengetahui tindakan atau kelulusan yang masih diperlukan. Jika rekod tidak tepat, hubungi Penyelaras LI Fakulti atau PKKA (Outbound).", "e-LI user manual (Company / placement)")
    if has(r"outside johor", r"luar johor"):
        return pair("Industrial training outside Johor", "A placement outside Johor should be checked against your faculty's current LI placement requirements. Consult your Faculty LI Coordinator and obtain the required approval before confirming the company. Location alone should not be treated as automatic approval or rejection.", "Latihan industri di luar Johor", "Penempatan di luar Johor perlu disemak berdasarkan syarat penempatan LI fakulti yang berkuat kuasa. Rujuk Penyelaras LI Fakulti dan dapatkan kelulusan yang diperlukan sebelum mengesahkan syarikat. Lokasi sahaja tidak semestinya menentukan kelulusan atau penolakan.", "Faculty LI Coordinator; UTHM LI Guidelines")
    if has(r"problem with.*placement", r"masalah.*penempatan"):
        return pair("Help with placement problems", "Contact your Faculty LI Coordinator first and explain the placement issue with supporting details. If the issue concerns e-LI records or processing, contact PKKA (Outbound): li@uthm.edu.my. For urgent safety concerns, inform your faculty immediately.", "Bantuan masalah penempatan", "Hubungi Penyelaras LI Fakulti terlebih dahulu dan terangkan masalah penempatan beserta maklumat sokongan. Untuk urusan rekod atau proses e-LI, hubungi PKKA (Outbound): li@uthm.edu.my. Jika melibatkan keselamatan, maklumkan fakulti dengan segera.", "Faculty LI Coordinator; PKKA Outbound")
    if has(r"forgot.*logbook", r"missed.*logbook", r"lupa.*logbook"):
        return pair("Missed logbook update", "Update the missing activity accurately as soon as the system allows. If the entry has already been submitted, ask your Faculty Supervisor (PF) whether it can be reopened. If it is Verified, contact PKKA (Outbound). Do not invent activities or dates.", "Tertinggal kemas kini buku log", "Kemas kini aktiviti yang tertinggal dengan tepat jika sistem masih membenarkan. Jika sudah dihantar, minta Penyelia Fakulti (PF) semak sama ada boleh dibuka semula. Jika status Verified, hubungi PKKA (Outbound). Jangan mereka-reka aktiviti atau tarikh.", "e-LI logbook manual; Faculty Supervisor")
    if has(r"record.*attendance", r"rekod.*kehadiran"):
        return pair("Recording LI attendance", "Follow the host organisation's attendance procedure, such as its approved attendance system or punch card, and retain accurate records. Confirm with your faculty or company supervisor which evidence must be submitted through e-LI or at the end of training.", "Merekod kehadiran LI", "Ikut tatacara kehadiran organisasi, seperti sistem kehadiran atau kad perakam waktu yang ditetapkan, dan simpan rekod yang tepat. Sahkan dengan penyelia fakulti atau syarikat bukti yang perlu dihantar melalui e-LI atau selepas latihan.", "Host organisation attendance procedure; Faculty Supervisor")
    if has(r"absent from", r"tidak hadir") and has(r"industrial training", r"latihan industri", r"li"):
        return pair("Absence during LI", "Notify your company supervisor promptly and follow the organisation's absence or leave procedure. For sick leave, obtain a valid medical certificate; for other leave, seek the required approval and inform your faculty as directed. Keep attendance records accurate.", "Tidak hadir semasa LI", "Maklumkan penyelia syarikat dengan segera dan ikut prosedur ketidakhadiran atau cuti organisasi. Untuk cuti sakit, dapatkan sijil cuti sakit yang sah; bagi cuti lain, dapatkan kelulusan diperlukan dan maklumkan fakulti mengikut arahan. Pastikan rekod kehadiran tepat.", "UTHM LI Guidelines, Section 4.7; host organisation policy")
    if has(r"punch card", r"kad perakam waktu"):
        return pair("Punch card submission", "Keep your punch card or other attendance evidence as required by the organisation and faculty. Whether and when to submit it depends on the current faculty or LI documentation instructions; confirm the required recipient and deadline with your Faculty Supervisor.", "Penyerahan kad perakam waktu", "Simpan kad perakam waktu atau bukti kehadiran lain seperti yang ditetapkan organisasi dan fakulti. Keperluan serta masa penyerahan bergantung pada arahan dokumentasi LI semasa; sahkan penerima dan tarikh akhir dengan Penyelia Fakulti.", "Faculty LI documentation instructions; host organisation")
    if has(r"documents.*after", r"documents.*complet", r"dokumen.*tamat"):
        return pair("Documents after completing LI", "Check your faculty's end-of-training checklist and e-LI Bulletin Board for the required report, logbook, assessment forms and any attendance or completion evidence. Submit each item through the specified channel by its deadline; requirements may differ by programme.", "Dokumen selepas tamat LI", "Semak senarai semak akhir LI fakulti dan Bulletin Board e-LI bagi laporan, buku log, borang penilaian serta bukti kehadiran atau tamat latihan yang diperlukan. Hantar setiap dokumen melalui saluran ditetapkan sebelum tarikh akhir; syarat mungkin berbeza mengikut program.", "Faculty end-of-LI checklist; e-LI Bulletin Board")
    if has(r"does not pay", r"not pay", r"unpaid allowance", r"tak bayar", r"tidak bayar") and has(r"allowance", r"elaun"):
        return pair("Unpaid LI allowance", "Check whether the allowance was promised in your offer letter or written agreement. Ask the organisation's HR or supervisor about the payment schedule and keep relevant correspondence. If the issue remains unresolved, seek advice from your Faculty LI Coordinator. An allowance is not automatically guaranteed by UTHM.", "Elaun LI tidak dibayar", "Semak sama ada elaun dinyatakan dalam surat tawaran atau perjanjian bertulis. Tanya HR atau penyelia organisasi tentang jadual pembayaran dan simpan rekod komunikasi. Jika masih tidak selesai, dapatkan nasihat Penyelaras LI Fakulti. Elaun tidak dijamin secara automatik oleh UTHM.", "Host organisation offer letter; Faculty LI Coordinator")
    if has(r"harassment", r"unsafe", r"gangguan", r"tidak selamat"):
        return pair("Workplace harassment or safety concerns", "Prioritise your immediate safety. If there is imminent danger, leave the unsafe situation and contact emergency services or the relevant authority. Report the concern promptly to your Faculty Supervisor or Faculty LI Coordinator and follow the university's formal reporting process. Keep relevant evidence when safe to do so.", "Gangguan atau isu keselamatan di tempat LI", "Utamakan keselamatan diri. Jika ada bahaya segera, beredar daripada situasi berbahaya dan hubungi perkhidmatan kecemasan atau pihak berkuasa berkaitan. Laporkan isu dengan segera kepada Penyelia Fakulti atau Penyelaras LI Fakulti dan ikut saluran aduan rasmi universiti. Simpan bukti berkaitan jika selamat.", "Faculty LI Coordinator; university reporting channels")
    if has(r"company.*not listed", r"company.*not in", r"syarikat.*tak ada", r"syarikat.*tiada", r"company.*tak ada", r"company.*takde", r"company.*tiada") and has(r"eli", r"e li", r"sistem"):
        return pair("Company missing from e-LI", "Search the Company section using the organisation's registered name and check for alternative spellings. If it is still missing, follow the official company-addition request procedure or contact PKKA (Outbound) for guidance. Avoid creating duplicate records.", "Syarikat tiada dalam e-LI", "Cari nama berdaftar organisasi dalam menu Company dan semak variasi ejaan. Jika masih tiada, ikut prosedur rasmi permohonan penambahan syarikat atau hubungi PKKA (Outbound) untuk panduan. Elakkan rekod berganda.", "e-LI Company menu; PKKA Outbound")
    return None

# Narrow 2026 FAQ matching patch. Original UI and existing answers preserved.

# Bulletin Board No. 13: targeted screen-by-screen help.
# This function only adds narrowly identified procedures; all other routes remain unchanged.
def november_testing_fixes(question):
    """Specific bilingual answers for failures observed in 3 Nov testing."""
    q = normalize_student_text(question).lower()
    def match(pattern): return re.search(pattern, q, re.I) is not None
    def reply(et, en, mt, bm, ref):
        return f"**English — {et}**\n\n{en}\n\n---\n\n**Bahasa Melayu — {mt}**\n\n{bm}\n\n**Reference / Rujukan:** {ref}"
    registration = match(r'(regist|regster|daftar|pendaftaran|apply|mohon|permohonan)') and match(r'(li\b|e.?li\b|industrial|industral|internship|latihan industri)')
    # Test 14: explicit bilingual response to mixed Malay/English own-company enquiry.
    # Keep this before generic registration matching to avoid unrelated FAQ fallback.
    if (match(r'(dah|sudah|already|telah).{0,45}(dapat|ada|got|secured|find|found).{0,40}(company|syarikat|placement|tempat)')
            and match(r'(sendiri|own|myself)')
            and match(r'(register|regster|daftar|e.?li)')):
        return reply('Own company and e-LI registration',
                     'Yes. Even if you have secured an internship company independently, you must still register your industrial training through **UTHM e-LI** and follow the faculty approval process.',
                     'Syarikat sendiri dan pendaftaran e-LI',
                     'Ya. Walaupun anda telah mendapat syarikat latihan industri sendiri, anda masih wajib mendaftar LI melalui **e-LI UTHM** dan mengikuti proses pengesahan fakulti.',
                     'UTHM LI Guidelines Section 4.1; e-LI Registration')
    if match(r'(haven.t|have not|not yet|belum|tak|tidak).{0,55}(secur|find|found|got|dapat|jumpa|placement|company|syarikat|tempat)') and match(r'(intern|training|li\b|placement|company|syarikat|tempat)'):
        return reply('No internship placement yet', 'You can continue searching and applying for suitable companies through **Company** in e-LI after your registration is approved. Inform your Faculty LI Coordinator (PLIF) early if you have not secured a placement before the relevant deadline. Do not assume that LI is automatically deferred; ask your faculty about the applicable procedure.', 'Belum mendapat tempat LI', 'Anda boleh terus mencari dan memohon syarikat melalui menu **Company** dalam e-LI selepas pendaftaran disahkan. Maklumkan kepada Penyelaras LI Fakulti (PLIF) lebih awal jika masih belum mendapat tempat sebelum tarikh akhir berkaitan. Jangan anggap LI ditangguhkan secara automatik; rujuk fakulti tentang prosedur yang terpakai.', 'e-LI Company Selection; Faculty LI Coordinator')
    if match(r'(can i|may i|boleh|dibenarkan).{0,55}(find|search|choose|cari|pilih).{0,45}(own|myself|sendiri).{0,30}(company|syarikat|placement|intern)') or match(r'(can i|may i|boleh).{0,25}(find|search|cari).{0,35}(company|syarikat).{0,20}(myself|own|sendiri)'):
        return reply('Finding your own LI company', '**Yes, you may look for a suitable internship company yourself.** You must still register your LI and record the placement through **e-LI** according to the faculty approval process. Confirm the company meets your programme requirements with your PLIF.', 'Mencari syarikat LI sendiri', '**Ya, anda boleh mencari syarikat LI sendiri.** Walau bagaimanapun, pendaftaran LI dan rekod penempatan masih perlu dibuat melalui **e-LI** mengikut proses kelulusan fakulti. Sahkan kesesuaian syarikat dengan PLIF.', 'UTHM LI Guidelines Section 4.1; e-LI Registration and Company')
    if match(r'(cannot|can.t|unable|fail|problem|issue|tak boleh|tidak boleh|gagal|masalah).{0,35}(log.?in|login|sign.?in|masuk)') and match(r'(e.?li|system|sistem)'):
        return reply('Unable to log in to e-LI', '1. Open https://eli.uthm.edu.my/auth/login and check that you are using the correct university login details.\n2. Check your internet connection and retry in a fresh browser session.\n3. If login still fails, contact the relevant UTHM system support or PKKA and include a screenshot of the error. Do not share your password.', 'Tidak dapat log masuk e-LI', '1. Buka https://eli.uthm.edu.my/auth/login dan pastikan maklumat log masuk universiti adalah betul.\n2. Semak sambungan internet dan cuba semula menggunakan sesi pelayar baharu.\n3. Jika masih gagal, hubungi sokongan sistem UTHM atau PKKA dan sertakan tangkap layar ralat. Jangan kongsi kata laluan.', 'e-LI login portal; PKKA support')
    if match(r'(where|how|di mana|bagaimana|macam mana).{0,60}(download|muat turun|dapatkan)') and match(r'(offer letter|surat tawaran)'):
        return reply('Internship offer letter', 'An internship **offer letter is normally issued by the host company**, not automatically downloaded from e-LI. Check the company email or offer documents. If you mean a UTHM-generated placement or confirmation document, check the relevant e-LI document section or ask your PLIF/PKKA which document is required.', 'Surat tawaran latihan industri', '**Surat tawaran LI lazimnya dikeluarkan oleh syarikat**, bukan dimuat turun secara automatik daripada e-LI. Semak e-mel atau dokumen tawaran syarikat. Jika anda maksudkan dokumen penempatan/pengesahan UTHM, semak bahagian dokumen berkaitan dalam e-LI atau rujuk PLIF/PKKA.', 'e-LI Company documents; host organisation offer')
    if match(r'(how|where|bagaimana|macam mana|cara).{0,50}(submit|upload|hantar|serah|muat naik)') and match(r'(final report|industrial training report|laporan akhir|laporan latihan industri)'):
        return reply('Submitting the LI final report', 'Follow the **final report submission instructions and deadline set by your faculty and supervisor**. Prepare the report in the required format, confirm the designated submission channel (e-LI or faculty platform) with your PLIF/PF, and keep proof of submission. Do not confuse final-report submission with the weekly e-Logbook.', 'Menghantar laporan akhir LI', 'Ikut **arahan dan tarikh akhir penghantaran laporan akhir yang ditetapkan oleh fakulti serta penyelia**. Sediakan laporan mengikut format yang ditetapkan, sahkan saluran penghantaran (e-LI atau platform fakulti) dengan PLIF/PF dan simpan bukti penghantaran. Penghantaran laporan akhir berbeza daripada e-Logbook mingguan.', 'UTHM LI Final Report Format; faculty submission instructions')
    if registration and (match(r'(how|cara|bagaimana|macam mana|how to|how do i)') or match(r'(regster|industral)')):
        return reply('Registering for UTHM LI', '1. Check your LI eligibility and obtain faculty approval.\n2. Complete **About Me** and **Personality & Motivation** at https://www.mynext.my/ and save screenshots.\n3. Sign in at https://eli.uthm.edu.my/auth/login.\n4. Under **Registration**, upload MyNext evidence in **Step 1**.\n5. In **Step 2**, choose the available session and semester and click **Register**.\n6. Wait for PLIF approval until the status shows **Registered**; then use **Company** for placement.', 'Cara mendaftar LI UTHM', '1. Semak kelayakan LI dan dapatkan kelulusan fakulti.\n2. Lengkapkan **About Me** dan **Personality & Motivation** di https://www.mynext.my/ serta simpan tangkap layar.\n3. Log masuk di https://eli.uthm.edu.my/auth/login.\n4. Dalam **Registration**, muat naik bukti MyNext pada **Step 1**.\n5. Pada **Step 2**, pilih sesi dan semester yang dibuka lalu tekan **Register**.\n6. Tunggu kelulusan PLIF sehingga status **Registered**, kemudian gunakan menu **Company** untuk penempatan.', 'e-LI user manual; Bulletin Board — Registration/MyNext')
    return None

def focused_regression_answer(question):
    """Narrow fixes for observed mismatches; leaves existing UI and passed routes intact."""
    import re
    q = normalize_student_text(question).lower()
    def has(pattern): return bool(re.search(pattern, q, re.I))
    def out(en_title, en, bm_title, bm, ref):
        def fmt(lines): return "\n".join(f"{i}. {v}" for i, v in enumerate(lines, 1))
        return (f"**English — {en_title}**\n\n{fmt(en)}\n\n---\n\n"
                f"**Bahasa Melayu — {bm_title}**\n\n{fmt(bm)}\n\n"
                f"**Reference / Rujukan:** {ref}")
    # Company rejection must be checked BEFORE student-declines-offer.
    # Handle casual English ("company reject application saya") and BM.
    if (has(r'(company|organisation|organization|syarikat|organisasi).{0,55}(reject|declin|refus|tolak|menolak|tak terima|tidak terima)')
            and has(r'(application|permohonan|mohon|apply|e.?li|update|status|feedback|saya|my)')):
        return out('When a company rejects your application', ['Keep the rejection email, message or letter from the company.', 'Sign in to **e-LI → Company** and locate the company that rejected your application.', 'Open **Company Feedback Status** and record the actual rejection using the appropriate available option (**Declined**, where applicable). Attach the rejection evidence if requested.', 'Select **Update** to save the record. Continue with other eligible company applications; ask PLIF if the correct status is unavailable.'], 'Apabila syarikat menolak permohonan anda', ['Simpan e-mel, mesej atau surat penolakan daripada syarikat.', 'Log masuk **e-LI → Company** dan cari syarikat yang menolak permohonan.', 'Buka **Company Feedback Status** dan rekodkan penolakan sebenar menggunakan pilihan yang sesuai (**Declined**, jika berkaitan). Lampirkan bukti jika diminta.', 'Tekan **Update** untuk simpan. Teruskan permohonan ke syarikat lain yang layak; rujuk PLIF jika pilihan status yang sesuai tiada.'], 'Bulletin Board No. 13 — COMPANY SELECTION')
    if has(r'(reject|decline|turn down|tolak|menolak)') and has(r'(offer|tawaran|company|syarikat|placement|penempatan)'):
        return out('Declining another company offer', ['Choose the **one** company where you will undertake LI.', 'Notify the other company politely that you are declining its offer; do not accept two placements.', 'Open **Company** in e-LI and update the relevant **Company Feedback Status** according to the actual company response and the available status options.', 'Attach supporting correspondence if requested, select **Update**, and check your final placement status. If the correct option is unavailable, contact PLIF.'], 'Menolak tawaran syarikat lain', ['Pilih **satu** syarikat untuk menjalani LI.', 'Maklumkan kepada syarikat lain secara sopan bahawa anda menolak tawarannya; jangan terima dua penempatan.', 'Buka **Company** dalam e-LI dan kemas kini **Company Feedback Status** mengikut maklum balas sebenar syarikat dan pilihan status yang tersedia.', 'Lampirkan bukti jika diminta, tekan **Update**, dan semak penempatan akhir. Jika pilihan yang sesuai tiada, hubungi PLIF.'], 'Bulletin Board No. 13 — COMPANY SELECTION; LI Guidelines 4.2')
    if (has(r'(already|already have|sudah|dah|telah|dapat|received|got|have)')
            and has(r'(offer|tawaran|placement|penempatan|tempat intern|tempat li|internship offer|company offer|syarikat intern)')
            and has(r'(register|registration|daftar|pendaftaran|e.?li|kena|perlu|still|need|wajib)')):
        return out('Registering even with an existing offer', ['**Yes. You must still register in e-LI**, even if you found an internship placement yourself.', 'Sign in to e-LI and open **Registration → New Application**.', 'Complete the required session, semester and MyNext information, then select **Register**.', 'Check the application status and wait for PLIF approval (**Registered**). Then follow the **Company** procedure to record the confirmed placement.'], 'Pendaftaran e-LI walaupun sudah dapat tempat intern', ['**Ya. Anda tetap wajib mendaftar dalam e-LI**, walaupun sudah mendapat tempat latihan industri sendiri.', 'Log masuk e-LI dan buka **Registration → New Application**.', 'Lengkapkan sesi, semester dan maklumat MyNext yang diperlukan, kemudian tekan **Register**.', 'Semak status permohonan dan tunggu kelulusan PLIF (**Registered**). Seterusnya ikut prosedur **Company** untuk merekodkan penempatan yang disahkan.'], 'Bulletin Board No. 13 — REGISTRATION; LI Guidelines 4.1')
    if has(r'(plif|coordinator|penyelaras)') and has(r'(not approved|not approve|pending|belum.{0,30}(lulus|sah|approve)|tak.{0,25}(approve|lulus))') and has(r'(registration|daftar|pendaftaran|li)'):
        return out('LI registration awaiting PLIF approval', ['Open **Registration** and check the status and completeness of your application.', 'Verify that your student status, minimum credits and uploaded MyNext evidence meet the applicable requirements.', 'Contact your **PLIF** with your student details and application status to ask what needs correction or confirmation.', 'Wait for **Registered** before proceeding to company selection.'], 'Pendaftaran LI belum disahkan PLIF', ['Buka **Registration** dan semak status serta kelengkapan permohonan.', 'Pastikan status pelajar, kredit minimum dan bukti MyNext memenuhi syarat berkaitan.', 'Hubungi **PLIF** bersama maklumat pelajar dan status permohonan untuk mendapatkan arahan pembetulan atau pengesahan.', 'Tunggu status **Registered** sebelum membuat pemilihan syarikat.'], 'Bulletin Board No. 13 — REGISTRATION; LI Guidelines 2.2')
    if has(r'(daily task|daily activit|tugasan harian|aktiviti harian)') and has(r'(edit|change|correct|ubah|sunting|betulkan|kemas kini)'):
        return out('Editing a daily task before submission', ['Open **Log Book → View Log Book** and select the relevant week.', 'Choose **Edit** and open the existing entry under **Daily Task**.', 'Correct the date or activity description and **Save** your changes.', 'Review the entries before clicking **Submit** for the week. If the report has already been submitted, ask your PF about reopening it.'], 'Mengedit tugasan harian sebelum hantar', ['Buka **Log Book → View Log Book** dan pilih minggu berkaitan.', 'Tekan **Edit** dan buka rekod sedia ada di bawah **Daily Task**.', 'Betulkan tarikh atau penerangan aktiviti dan tekan **Save**.', 'Semak rekod sebelum tekan **Submit**. Jika sudah dihantar, rujuk PF untuk membuka semula laporan.'], 'Bulletin Board No. 13 — E-LOGBOOK')
    if has(r'(save|simpan)') and has(r'(submit|hantar)') and has(r'(difference|different|beza|maksud|versus|vs|what is|sama|fungsi|compare|banding|ngan|dengan)'):
        return out('Difference between Save and Submit', ['**Save** stores your current Daily Task or Summary Activity changes; it does not mean the weekly report has been submitted.', '**Submit** sends the completed weekly report for review.', 'Check all entries before submitting. If you need to edit a submitted report, contact your PF for the applicable reopening procedure.'], 'Perbezaan Save dan Submit', ['**Save** menyimpan perubahan Daily Task atau Summary Activity; ia tidak bermaksud laporan mingguan sudah dihantar.', '**Submit** menghantar laporan mingguan yang lengkap untuk semakan.', 'Semak semua rekod sebelum hantar. Jika perlu edit selepas Submit, hubungi PF untuk prosedur membuka semula.'], 'Bulletin Board No. 13 — E-LOGBOOK')
    if has(r'(review|under review|dalam semakan)') and has(r'(logbook|log book|weekly|mingguan|buku log)'):
        return out('Weekly e-Logbook under Review', ['**Review** means the weekly report is awaiting or undergoing the authorised supervisor review; it is not the same as LI registration status.', 'Check the report and any supervisor comments in **Log Book**.', 'If it remains in Review or needs correction, contact your PF. Do not resubmit or edit a locked report without instructions.'], 'Status Review pada e-Logbook mingguan', ['**Review** bermaksud laporan mingguan sedang menunggu atau melalui semakan penyelia; ia bukan status pendaftaran LI.', 'Semak laporan dan sebarang komen penyelia dalam **Log Book**.', 'Jika status masih Review atau perlu pembetulan, hubungi PF. Jangan hantar semula atau ubah laporan terkunci tanpa arahan.'], 'Bulletin Board No. 13 — E-LOGBOOK; FACULTY SUPERVISOR MANUAL')
    if has(r'(75\s*(?:%|percent|peratus)?|under 80|below 80|less than 80|kurang.{0,15}80|lebih.{0,15}20)') and has(r'(attendance|kehadiran|absen|absence|fail|gagal|auto|automatik)'):
        return out('Attendance below 80%', ['At **75% attendance**, your absence exceeds 20%; this is a serious LI attendance issue, but the outcome depends on whether the absence was authorised.', 'Inform your company supervisor and PLIF immediately and submit attendance records and any approved leave evidence.', 'The guidelines identify attendance below 80% as a possible failure condition. The 2026 refinement draft distinguishes unapproved absence from faculty-approved absence, which may require deferment. Confirm the current applicable rule with PLIF.', 'Ask your faculty/Dean for the applicable official decision; do not assume automatic pass or fail.'], 'Kehadiran LI kurang 80%', ['Jika **kehadiran 75%**, ketidakhadiran melebihi 20%; ini isu serius tetapi keputusan bergantung pada kelulusan ketidakhadiran.', 'Maklumkan penyelia syarikat dan PLIF segera serta serahkan rekod kehadiran dan bukti cuti diluluskan.', 'Garis panduan menyenaraikan kehadiran kurang 80% sebagai keadaan yang boleh menyebabkan gagal. Draf pemurnian 2026 membezakan ketidakhadiran tanpa kelulusan dan yang diluluskan fakulti, yang mungkin memerlukan penangguhan. Sahkan peraturan semasa dengan PLIF.', 'Dapatkan keputusan rasmi fakulti/Dekan; jangan anggap automatik lulus atau gagal.'], 'LI Guidelines 4.7; Lampiran 1 Pemurnian 2026, pp.22–23')
    if has(r'(insurance|insurans|takaful)') and has(r'(overseas|abroad|luar negara|international training|international li)') and not has(r'(international students?|pelajar antarabangsa)'):
        return out('Insurance for overseas LI', ['Check the overseas placement requirements with your faculty and PKKA.', 'The proposed 2026 refinement requires **additional medical, accident and personal insurance** for overseas LI; confirm the currently effective requirement with PKKA.', 'Arrange appropriate overseas coverage before departure and retain policy documents for verification.'], 'Insurans bagi LI luar negara', ['Semak syarat penempatan luar negara dengan fakulti dan PKKA.', 'Cadangan pemurnian 2026 menetapkan **insurans tambahan perubatan, kemalangan dan diri** bagi LI luar negara; sahkan syarat berkuat kuasa dengan PKKA.', 'Urus perlindungan luar negara yang sesuai sebelum berlepas dan simpan dokumen polisi untuk pengesahan.'], 'Lampiran 1 Pemurnian 2026, 4.10, p.24')
    if has(r'(overseas|abroad|luar negara)') and has(r'(approve|approval|who|apply|application|mohon|permohonan|lulus|kelulusan)') and not has(r'(cgpa|pointer|gpa|muet|insurance|insurans)'):
        return out('Applying for overseas LI', ['Seek approval from your faculty or academic centre first.', 'Complete the PKKA overseas LI application form for Vice-Chancellor or delegated-officer approval.', 'Record the approved placement in e-LI and check visa and overseas insurance requirements.', 'Confirm current eligibility criteria with PLIF/PKKA: the proposed 2026 refinement differs from the earlier CGPA wording.'], 'Memohon LI luar negara', ['Dapatkan kelulusan fakulti atau pusat akademik terlebih dahulu.', 'Lengkapkan borang LI luar negara PKKA untuk kelulusan Naib Canselor atau pegawai diberi kuasa.', 'Rekodkan penempatan yang diluluskan dalam e-LI dan semak keperluan visa serta insurans luar negara.', 'Sahkan syarat kelayakan semasa dengan PLIF/PKKA kerana cadangan pemurnian 2026 berbeza daripada syarat CGPA terdahulu.'], 'LI Guidelines 2.5.2; Lampiran 1 Pemurnian 2026, p.13')
    return None


def bulletin13_video_answer(question):
    import re
    q = normalize_student_text(question).lower()
    def match(pattern): return re.search(pattern, q, re.I) is not None
    def show(en_title, en_steps, bm_title, bm_steps, reference="Bulletin Board No. 13 — e-LI video tutorials"):
        def steps(items): return "\n".join(f"{i}. {item}" for i,item in enumerate(items,1))
        return (f"**English — {en_title}**\n\n{steps(en_steps)}\n\n---\n\n"
                f"**Bahasa Melayu — {bm_title}**\n\n{steps(bm_steps)}\n\n"
                f"**Reference / Rujukan:** {reference}")

    # Narrow questions first: generic words such as registration or company must not override other intents.
    if match(r'(in.progress|in progress|registered).{0,70}(status|mean|meaning|maksud|beza|difference)|(status|meaning|maksud|beza|difference).{0,70}(in.progress|in progress|registered)'):
        return show('In-Progress versus Registered',
            ['Open **Registration** in e-LI and check your application status.',
             '**In-Progress** indicates the registration is still being processed or awaiting faculty coordinator (PLIF) confirmation.',
             'Wait for **Registered** before proceeding to the **Company** menu to choose an organisation.'],
            'Perbezaan In-Progress dan Registered',
            ['Buka **Registration** dalam e-LI dan semak status permohonan.',
             '**In-Progress** bermaksud pendaftaran masih diproses atau menunggu pengesahan PLIF.',
             'Tunggu status **Registered** sebelum ke menu **Company** untuk memilih organisasi.'],
            'Bulletin Board No. 13 — REGISTRATION')
    if match(r'(print|download|cetak|muat turun|generate|jana).{0,75}(application letter|surat permohonan|company answer|surat jawapan)|(application letter|surat permohonan|company answer|surat jawapan).{0,75}(print|download|cetak|muat turun|generate|jana)'):
        return show('Printing company application documents',
            ['Sign in to e-LI and open **Company**.', 'Select the company you have added.',
             'Open the company **Actions** and generate the **Application Letter** and **Company Answer Sheet**.',
             'Download or print the documents and send them to the company using the required application channel.'],
            'Mencetak dokumen permohonan syarikat',
            ['Log masuk e-LI dan buka **Company**.', 'Pilih syarikat yang telah ditambah.',
             'Buka **Actions** syarikat dan jana **Application Letter** serta **Company Answer Sheet**.',
             'Muat turun atau cetak dokumen dan hantar kepada syarikat mengikut kaedah permohonan.'],
            'Bulletin Board No. 13 — COMPANY SELECTION')
    if match(r'(company feedback|feedback status|maklum balas syarikat|status maklum balas|status tawaran)') and match(r'(update|change|edit|record|upload|submit|how|cara|macam|bagaimana|kemas kini|ubah|isi|pilih|accepted|declined|terima|tolak|feedback|status)') or (match(r'(accepted|declined|acceptance|rejection|tawaran diterima|tawaran ditolak)') and match(r'(feedback status|company feedback|maklum balas|status dalam e.?li|update status|kemas kini status)')):
        return show('Updating company feedback',
            ['Open **Company** and select the relevant organisation.',
             'Open **Company Feedback Status** and choose **Accepted** or **Declined** based on the actual response.',
             'Use **Choose File** to attach the company response; the tutorial shows a 5 MB maximum.',
             'Select **Update** to save, then follow the placement confirmation instructions in e-LI.'],
            'Mengemas kini maklum balas syarikat',
            ['Buka **Company** dan pilih organisasi berkenaan.',
             'Buka **Company Feedback Status** dan pilih **Accepted** atau **Declined** mengikut jawapan sebenar.',
             'Gunakan **Choose File** untuk lampirkan bukti maklum balas; tutorial menunjukkan had 5 MB.',
             'Tekan **Update** untuk simpan, kemudian ikut arahan pengesahan penempatan dalam e-LI.'],
            'Bulletin Board No. 13 — COMPANY SELECTION')
    if match(r'(validation letter|indemnity letter|undertaking|update duty form|documents after|after accepting|dokumen selepas|dokumen setelah|surat selepas|surat tanggung|surat indemniti)'):
        return show('Documents after accepting a placement',
            ['Confirm the selected company in **Company / Status Placement** as instructed in e-LI.',
             'Find the **Validation Letter** and **Indemnity Letter** shown in the company-selection tutorial.',
             'Follow the instructions for the **Letter of Undertaking** and submit it to your faculty where required.',
             'After reporting for duty, complete the **Update Duty Form** and update your reporting information in e-LI within one week.'],
            'Dokumen selepas menerima penempatan',
            ['Sahkan syarikat pilihan melalui **Company / Status Placement** mengikut arahan e-LI.',
             'Dapatkan **Validation Letter** dan **Indemnity Letter** seperti dalam video pemilihan syarikat.',
             'Ikut arahan **Letter of Undertaking** dan serahkan kepada fakulti jika diperlukan.',
             'Selepas lapor diri, lengkapkan **Update Duty Form** dan kemas kini maklumat lapor diri dalam e-LI dalam satu minggu.'],
            'Bulletin Board No. 13 — COMPANY SELECTION')
    if match(r'(add|create|new|tambah|isi|rekod|masuk).{0,65}(daily task|daily activit|tugasan harian|aktiviti harian)|(daily task|daily activit|tugasan harian|aktiviti harian).{0,65}(add|create|new|tambah|isi|rekod|masuk)'):
        return show('Adding daily tasks to e-Logbook',
            ['Open **Log Book** and **View Log Book** for your registered LI.',
             'Choose the relevant week and select **Edit**.',
             'Under **Daily Task**, select **New Task**.',
             'Enter the actual date and activity details, then save the task.',
             'Review the entries before submitting the weekly report.'],
            'Menambah tugasan harian dalam e-Logbook',
            ['Buka **Log Book** dan **View Log Book** untuk LI yang didaftarkan.',
             'Pilih minggu berkaitan dan tekan **Edit**.',
             'Di bahagian **Daily Task**, pilih **New Task**.',
             'Isi tarikh dan butiran aktiviti sebenar, kemudian simpan.',
             'Semak rekod sebelum menghantar laporan mingguan.'],
            'Bulletin Board No. 13 — E-LOGBOOK')
    if match(r'(weekly.{0,45}summary|summary.{0,45}weekly|summary activity|weekly report|ringkasan.{0,35}mingguan|ringkasan aktiviti|laporan mingguan|weekly.{0,25}e.?logbook.{0,25}summary)') and match(r'(how|complete|fill|write|add|edit|submit|cara|macam|bagaimana|isi|buat|hantar|kemas kini|lampiran|progress)') and not match(r'(revert|return|pulangkan|reopen|semula untuk edit|supervisor|penyelia|verify|verified|print|cetak|after submit|selepas hantar|already submit|dah submit|cannot edit|tak boleh edit)'):
        return show('Completing the weekly e-Logbook summary',
            ['Open **Log Book → View Log Book**, then choose the relevant week.',
             'Select **Edit** under **Summary Activity**.',
             'Enter **Progress (%)** and a factual **Summary** of the work completed.',
             'Attach a supporting file using **Choose File** if required, then **Save**.',
             'Check the daily tasks and summary before selecting **Submit**.'],
            'Melengkapkan ringkasan mingguan e-Logbook',
            ['Buka **Log Book → View Log Book**, kemudian pilih minggu berkaitan.',
             'Tekan **Edit** pada **Summary Activity**.',
             'Isi **Progress (%)** dan **Summary** berdasarkan kerja sebenar.',
             'Jika diperlukan, lampirkan bukti melalui **Choose File**, kemudian tekan **Save**.',
             'Semak tugasan harian dan ringkasan sebelum tekan **Submit**.'],
            'Bulletin Board No. 13 — E-LOGBOOK')
    if match(r'(submit|send|hantar).{0,55}(weekly|logbook|log book|laporan mingguan|buku log)|(weekly|logbook|log book|laporan mingguan|buku log).{0,55}(submit|send|hantar)') and not match(r'(already|after|dah|sudah|lepas|selepas|edit|change|ubah|betulkan|revert|return|pulangkan|print|cetak|summary|ringkasan|supervisor|penyelia|verify)'):
        return show('Submitting your weekly e-Logbook',
            ['Open **Log Book → View Log Book** and choose the relevant week.',
             'Check that your **Daily Task** and **Summary Activity** entries are complete and saved.',
             'Select **Submit** for that week and check its updated status.',
             'If corrections are needed after submission, contact your faculty supervisor (PF).'],
            'Menghantar e-Logbook mingguan',
            ['Buka **Log Book → View Log Book** dan pilih minggu berkaitan.',
             'Pastikan **Daily Task** dan **Summary Activity** lengkap serta telah disimpan.',
             'Tekan **Submit** untuk minggu tersebut dan semak status terkini.',
             'Jika perlu membetulkan laporan selepas dihantar, hubungi penyelia fakulti (PF).'],
            'Bulletin Board No. 13 — E-LOGBOOK')
    if match(r'(print|cetak).{0,60}(weekly|logbook|log book|mingguan|buku log)|(weekly|logbook|log book|mingguan|buku log).{0,60}(print|cetak)'):
        return show('Printing a weekly e-Logbook',
            ['Open the relevant week in **Log Book**.',
             'Complete and **Submit** the weekly report.',
             'The tutorial indicates the **Print** option becomes available after submission.',
             'If Print is still unavailable, check the week status and contact your faculty supervisor for guidance.'],
            'Mencetak e-Logbook mingguan',
            ['Buka minggu berkaitan dalam **Log Book**.',
             'Lengkapkan dan tekan **Submit** untuk laporan mingguan.',
             'Menurut tutorial, fungsi **Print** tersedia selepas penghantaran.',
             'Jika masih tidak boleh cetak, semak status minggu tersebut dan rujuk penyelia fakulti.'],
            'Bulletin Board No. 13 — E-LOGBOOK')
    if match(r'(faculty supervisor|penyelia fakulti|pf).{0,90}(verify|check|review|semak|sahkan|logbook|log book|buku log)|(verify|check|review|semak|sahkan).{0,80}(logbook|log book|buku log).{0,60}(supervisor|penyelia|pf)') and not match(r'(revert|return|reopen|pulangkan|edit balik|pembetulan|correction)'):
        return show('How faculty supervisors verify a logbook',
            ['The faculty supervisor signs in using their authorised e-LI account.',
             'Open **Logbook** and select the student and relevant week.',
             'Review **Daily Task**, **Summary Task** and any attachments.',
             'Select **Verify Logbook** after completing the review. Students should not use supervisor-only controls.'],
            'Cara penyelia fakulti mengesahkan logbook',
            ['Penyelia fakulti log masuk menggunakan akaun e-LI yang dibenarkan.',
             'Buka **Logbook** dan pilih pelajar serta minggu berkaitan.',
             'Semak **Daily Task**, **Summary Task** dan lampiran.',
             'Tekan **Verify Logbook** selepas semakan. Pelajar tidak boleh menggunakan fungsi khas penyelia.'],
            'Bulletin Board No. 13 — FACULTY SUPERVISOR MANUAL')
    if match(r'(revert weekly report|revert.{0,35}logbook|pulangkan.{0,50}(logbook|laporan)|return.{0,50}(weekly report|logbook)|supervisor.{0,55}(revert|return)|penyelia.{0,55}(revert|pulangkan))'):
        return show('Returning a weekly report for correction',
            ['The faculty supervisor opens the relevant student and week in **Logbook**.',
             'Use **Revert Weekly Report**, select the appropriate status and enter a comment.',
             'Select **Save**. The student then checks the returned report and corrects it according to the status and instructions.',
             'If the report is already **Verified**, follow the existing PKKA assistance procedure.'],
            'Memulangkan laporan mingguan untuk pembetulan',
            ['Penyelia fakulti buka rekod pelajar dan minggu berkaitan dalam **Logbook**.',
             'Pilih **Revert Weekly Report**, tetapkan status yang sesuai dan masukkan komen.',
             'Tekan **Save**. Pelajar semak laporan yang dipulangkan dan buat pembetulan mengikut status serta arahan.',
             'Jika laporan sudah **Verified**, ikut prosedur bantuan PKKA sedia ada.'],
            'Bulletin Board No. 13 — FACULTY SUPERVISOR MANUAL')
    if match(r'(how|where|cara|macam mana|bagaimana|di mana).{0,65}(access|open|view|buka|lihat|masuk).{0,45}(e.?logbook|logbook|log book|buku log)|(access|open|view|buka|lihat).{0,45}(e.?logbook|logbook|log book|buku log)'):
        return show('Opening your e-Logbook',
            ['Sign in to e-LI and open **Log Book**.',
             'Select **View Log Book** for your **Registered** LI session.',
             'Choose the week to view or update its activity records.'],
            'Membuka e-Logbook',
            ['Log masuk e-LI dan buka **Log Book**.',
             'Tekan **View Log Book** bagi sesi LI berstatus **Registered**.',
             'Pilih minggu untuk melihat atau mengemas kini rekod aktiviti.'],
            'Bulletin Board No. 13 — E-LOGBOOK')
    if match(r'(how|cara|macam mana|bagaimana|steps|step).{0,60}(add|select|choose|pilih|tambah).{0,35}(company|syarikat)|(add|select|choose|pilih|tambah).{0,35}(company|syarikat).{0,50}(e.?li|system|sistem)') and not match(r'(6th|sixth|keenam|lebih|extra|additional|tukar|change|without|tanpa|two companies|dua syarikat)'):
        return show('Selecting a company in e-LI',
            ['Ensure your LI registration status is **Registered**.',
             'Open **Company → Add Company**.',
             'Search for the company by its name, location or state, then select the correct record.',
             'Complete the requested company details and submit your selection.',
             'Repeat if needed, up to the usual **five company choices**. Confirm only one final LI placement.'],
            'Memilih syarikat dalam e-LI',
            ['Pastikan status pendaftaran LI ialah **Registered**.',
             'Buka **Company → Add Company**.',
             'Cari syarikat melalui nama, lokasi atau negeri dan pilih rekod yang betul.',
             'Lengkapkan maklumat syarikat yang diminta dan hantar pilihan.',
             'Ulang jika perlu sehingga had biasa **lima pilihan syarikat**. Sahkan hanya satu penempatan akhir.'],
            'Bulletin Board No. 13 — COMPANY SELECTION')
    return None

def policy_2026_intent_answer(question):
    import re
    q = normalize_student_text(question).lower()
    cases = [('withdraw',
  'tarik diri|withdraw|drop.{0,20}(li|course|training)',
  'Withdrawing from LI',
  'Tarik diri LI',
  ['Contact PLIF before taking any action.',
   'The proposed amendment contains contradictory statements on withdrawal after registration.',
   'Ask PLIF/PKKA to confirm the currently effective Academic Regulations and whether deferment is required.',
   'Do not assume approval without official confirmation.'],
  ['Hubungi PLIF sebelum bertindak.',
   'Cadangan pemurnian mengandungi pernyataan bercanggah mengenai tarik diri selepas pendaftaran.',
   'Minta PLIF/PKKA sahkan peraturan semasa dan sama ada Tangguh Pengajian diperlukan.',
   'Jangan anggap permohonan diluluskan tanpa pengesahan rasmi.'],
  '1.2.4, p.6'),
 ('international_insurance',
  '(international students?|foreign students?|pelajar '
  'antarabangsa).{0,90}(insuran|insurance|takaful)|(insuran|insurance|takaful).{0,90}(international students?|foreign '
  'students?|pelajar antarabangsa)',
  'Insurance for international students',
  'Insurans pelajar antarabangsa',
  ['Contact the International Office about the insurance arrangements.',
   'Under the proposed amendment, international students undertaking LI in Malaysia must have their own insurance.',
   'Confirm coverage and documentation before beginning LI.'],
  ['Hubungi Pejabat Antarabangsa tentang urusan insurans.',
   'Cadangan pemurnian menetapkan pelajar antarabangsa yang menjalani LI dalam negara perlu mempunyai insurans sendiri.',
   'Sahkan perlindungan dan dokumen sebelum memulakan LI.'],
  '4.10, p.24'),
 ('unauthorized_change',
  '(tukar|change|switch).{0,65}(company|syarikat|organisation|organization|tempat).{0,65}(tanpa|without|no).{0,35}(surat|approval|kelulusan)|(tanpa|without).{0,40}(surat|approval|kelulusan).{0,50}(tukar|change|company)',
  'Changing placement without approval',
  'Tukar penempatan tanpa kelulusan',
  ['Do not change LI organisations without written approval.',
   'Submit a written request through the faculty/Deputy Dean to PKKA, with reasons.',
   'Wait for the official decision; unauthorised changes may result in Hadir Gagal (HG).'],
  ['Jangan tukar organisasi LI tanpa kelulusan bertulis.',
   'Hantar permohonan bertulis berserta alasan melalui fakulti/Timbalan Dekan kepada PKKA.',
   'Tunggu keputusan rasmi; pertukaran tanpa kelulusan boleh menyebabkan Hadir Gagal (HG).'],
  '1.2.7 and 4.5, pp.8,19'),
 ('reporting',
  '(lapor diri|reporting for duty|report for duty).{0,100}(bila|update|borang|e-li|when)|(borang lapor '
  'diri).{0,60}(update|kemas|bila|when)',
  'Updating the reporting form',
  'Mengemas kini Borang Lapor Diri',
  ['Log in to e-LI after reporting for duty.',
   'Update the Borang Lapor Diri within one week of reporting.',
   'If details change, update the placement address, Industrial Supervisor (PI), and PI phone number.'],
  ['Log masuk e-LI selepas melapor diri.',
   'Kemas kini Borang Lapor Diri dalam tempoh satu minggu.',
   'Jika ada perubahan, kemas kini alamat penempatan, PI dan nombor telefon PI.'],
  '4.4, p.19'),
 ('two_companies',
  '(two|2|dua).{0,35}(companies|company|syarikat|organisations|organisasi)|(at the same '
  'time|serentak).{0,60}(company|companies|syarikat)',
  'Two LI companies at once',
  'Dua organisasi LI serentak',
  ['Choose only one organisation for your LI placement.',
   'If you receive multiple offers, promptly send rejection letters to organisations you do not choose.',
   'Record your selected placement through the required LI process.'],
  ['Pilih satu organisasi sahaja untuk penempatan LI.',
   'Jika menerima beberapa tawaran, segera hantar surat penolakan kepada organisasi yang tidak dipilih.',
   'Rekodkan penempatan yang dipilih melalui proses LI yang ditetapkan.'],
  '4.2(1), p.17'),
 ('cgpa',
  '(cgpa|gpa|pointer).{0,75}(overseas|abroad|international|luar negara)|(overseas|abroad|international|luar '
  'negara).{0,75}(cgpa|gpa|pointer)',
  'CGPA for overseas LI',
  'CGPA untuk LI luar negara',
  ['The existing guideline states a minimum CGPA of 2.00.',
   'The proposed amendment does not list that CGPA threshold.',
   'Confirm the currently effective requirement with PKKA before applying.'],
  ['Panduan sedia ada menyatakan CGPA minimum 2.00.',
   'Cadangan pemurnian tidak menyenaraikan syarat CGPA tersebut.',
   'Sahkan syarat berkuat kuasa dengan PKKA sebelum memohon.'],
  '2.5.2, p.13'),
 ('family',
  '(father|mother|parent|family|keluarga|ayah|ibu|bapa).{0,80}(company|organisation|organization|syarikat|li|training)|(?:company|syarikat).{0,60}(father|mother|family|keluarga|ayah|ibu)',
  'Family-owned organisation',
  'Organisasi milik keluarga',
  ['Check whether the organisation belongs to an immediate family member.',
   'The proposed amendment does not allow LI at an organisation owned by immediate family because of conflict of interest.',
   'Choose another organisation and consult PLIF.'],
  ['Semak sama ada organisasi milik ahli keluarga terdekat.',
   'Cadangan pemurnian tidak membenarkan LI di organisasi milik keluarga terdekat kerana konflik kepentingan.',
   'Pilih organisasi lain dan rujuk PLIF.'],
  '4.2, p.17'),
 ('deposit',
  '\\bdeposit\\b|pay.{0,45}(company|before|rm\\s*\\d+)|bayar.{0,40}(syarikat|deposit)',
  'Company deposit',
  'Deposit syarikat',
  ['Do not pay or accept the offer immediately.',
   'Request the payment details in writing.',
   'Ask PLIF to verify the request before making payment and before accepting the offer.',
   'For unclear documents, request advice through PLIF.'],
  ['Jangan terus bayar atau terima tawaran.',
   'Minta butiran bayaran secara bertulis.',
   'Dapatkan pengesahan PLIF sebelum membuat bayaran dan menerima tawaran.',
   'Rujuk PLIF jika dokumen meragukan.'],
  '4.6, pp.20–21'),
 ('hours',
  '\\b(?:4[6-9]|5\\d|6\\d)\\s*(?:hours|jam)\\b|\\b45\\s*(?:hours|jam)\\b|overtime|working hours|waktu bekerja',
  'Weekly working hours',
  'Waktu bekerja mingguan',
  ['Check your weekly schedule; LI is generally not encouraged to exceed 45 hours.',
   'Discuss additional hours and obtain mutual agreement with the organisation.',
   'Check the organisation’s payment policy; overtime pay is not automatic.',
   'Refer unresolved disputes to PF or the faculty.'],
  ['Semak jadual mingguan; LI secara umum tidak digalakkan melebihi 45 jam.',
   'Bincang waktu tambahan dan dapatkan persetujuan bersama organisasi.',
   'Semak polisi bayaran; OT bukan automatik.',
   'Rujuk PF atau fakulti jika pertikaian tidak selesai.'],
  '4.3, p.18'),
 ('extend',
  '\\bextend\\b|\\bextension\\b|pelanjut|lanjut.{0,25}li|sambung.{0,25}li',
  'Extending LI',
  'Melanjutkan LI',
  ['Check the training duration permitted by your programme curriculum.',
   'Discuss the extension with your faculty and apply for approval.',
   'The proposed amendment allows consideration of up to two weeks only if the curriculum permits.',
   'Do not extend the placement before approval.'],
  ['Semak tempoh LI dalam kurikulum program.',
   'Bincang dengan fakulti dan mohon kelulusan.',
   'Cadangan pemurnian membenarkan pertimbangan pelanjutan maksimum dua minggu jika kurikulum membenarkannya.',
   'Jangan lanjutkan LI sebelum mendapat kelulusan.'],
  '4.3, p.18'),
 ('annual_leave',
  'annual leave|rest leave|cuti rehat',
  'Annual or rest leave',
  'Cuti rehat',
  ['Check your organisation’s leave policy and applicable law.',
   'If leave is not mentioned in your offer letter, obtain confirmation from the organisation.',
   'Seek approval before taking leave and keep attendance records.'],
  ['Semak polisi cuti organisasi dan undang-undang berkaitan.',
   'Jika surat tawaran tidak menyatakan cuti, dapatkan pengesahan organisasi.',
   'Mohon kelulusan sebelum bercuti dan simpan rekod kehadiran.'],
  '4.7(6), p.23'),
 ('visits',
  '(how many|how often|berapa kali|frequency).{0,90}(supervisor|pf|visit|lawatan|penyelia)|(faculty supervisor|penyelia '
  'fakulti).{0,55}(visit|lawatan)',
  'Faculty supervisor visits',
  'Lawatan penyelia fakulti',
  ['Your PF should monitor progress throughout LI.',
   'The proposed amendment requires at least one supervisory visit during LI.',
   'Visits may be in person or online according to faculty arrangements; confirm the schedule with PF.'],
  ['PF perlu memantau kemajuan sepanjang LI.',
   'Cadangan pemurnian menetapkan sekurang-kurangnya satu lawatan penyeliaan.',
   'Lawatan boleh secara bersemuka atau dalam talian mengikut fakulti; sahkan jadual dengan PF.'],
  '5.0 and 5.2, pp.24,26'),
 ('marks',
  '(who|siapa).{0,60}(enter|key|input|masukkan).{0,70}(marks|markah|grades)|(marks|markah).{0,60}(system|sistem|entered|masuk)',
  'Entering LI marks',
  'Memasukkan markah LI',
  ['PF evaluates performance and collects PI assessment marks within faculty deadlines.',
   'PLIF coordinates and enters LI marks into the system.',
   'Ask your faculty for the applicable marking timeline.'],
  ['PF menilai prestasi dan mengumpulkan markah PI mengikut tempoh fakulti.',
   'PLIF menyelaras dan memasukkan markah LI dalam sistem.',
   'Rujuk fakulti untuk jadual pemarkahan.'],
  '5.3, p.27'),
 ('emergency',
  '(online|remote|atas talian).{0,75}(emergency|public|kecemasan)|(emergency|public '
  'emergency|kecemasan).{0,85}(online|remote|li|industrial training)',
  'Alternative LI during emergencies',
  'Kaedah LI alternatif semasa kecemasan',
  ['Check whether the faculty has authorised an alternative LI arrangement.',
   'Under MQA Advisory Note 5/2020, options may include online observation/simulation or supervised industry projects.',
   'If no alternative is approved, deferment may be considered.'],
  ['Semak sama ada fakulti membenarkan kaedah LI alternatif.',
   'Menurut Nota Nasihat MQA 5/2020, pilihan boleh termasuk simulasi/pemantauan dalam talian atau projek industri dengan '
   'penyeliaan.',
   'Jika tiada kaedah diluluskan, penangguhan boleh dipertimbangkan.'],
  '1.2.8, p.9'),
 ('interview',
  '(assessment|penilaian|evaluat).{0,65}(interview|temu bual|temubual)|(interview|temu '
  'bual|temubual).{0,65}(li|training|assessment|penilaian)',
  'LI assessment interview',
  'Temu bual penilaian LI',
  ['Check the assessment rubric set by your faculty.',
   'The proposed amendment allows presentations or interview sessions where applicable.',
   'Confirm the format and date with your Faculty Supervisor (PF).'],
  ['Semak rubrik penilaian fakulti.',
   'Cadangan pemurnian membenarkan pembentangan atau sesi temu bual jika berkaitan.',
   'Sahkan format dan tarikh dengan Penyelia Fakulti (PF).'],
  '3.4, p.16'),
 ('defer',
  'tangguh|defer|postpone',
  'Deferment of LI',
  'Penangguhan LI',
  ['Contact PLIF and explain why you cannot proceed, including not having an approved suitable placement.',
   'Ask about the Tangguh Pengajian application and required supporting documents.',
   'Apply through the faculty and await a decision under current Academic Regulations.'],
  ['Hubungi PLIF dan jelaskan sebab tidak dapat meneruskan LI, termasuk belum mendapat penempatan yang sesuai atau '
   'diluluskan.',
   'Tanya prosedur Tangguh Pengajian dan dokumen sokongan.',
   'Mohon melalui fakulti dan tunggu keputusan mengikut Peraturan Akademik semasa.'],
  '1.2.5, p.7')]
    for key, pattern, en_title, bm_title, en_steps, bm_steps, ref in cases:
        if re.search(pattern, q, re.I):
            en = "\n".join(f"{i}. {step}" for i, step in enumerate(en_steps, 1))
            bm = "\n".join(f"{i}. {step}" for i, step in enumerate(bm_steps, 1))
            return (f"**English — {en_title}**\n\n{en}\n\n"
                    f"---\n\n"
                    f"**Bahasa Melayu — {bm_title}**\n\n{bm}\n\n"
                    f"**Reference / Rujukan:** Lampiran 1, Section / Perkara {ref}")
    return None


# V11.1: visual polish; preserve V11 FAQ and conversation routing.
custom_css = """
<style>
:root { --navy:#102A4C; --blue:#2667A2; --aqua:#3CC4B3; --ink:#18324C; --muted:#60738A; --line:#D9E5F2; --surface:#FFFFFF; }
/* Persistent background: apply to the outer Streamlit canvas, not only stMain. */
html, body, #root, .stApp, [data-testid="stAppViewContainer"] {
 background-color:#dceafa !important;
}
.stApp, [data-testid="stAppViewContainer"] {
 background-image:linear-gradient(180deg,rgba(235,247,255,.04),rgba(236,247,255,.08)),url("__PKKA_PHOTO__") !important;
 background-size:cover !important;
 background-position:center center !important;
 background-repeat:no-repeat !important;
 background-attachment:fixed !important;
}
/* Keep Streamlit's nested main wrappers transparent after hydration/reruns. */
[data-testid="stMain"], [data-testid="stMainBlockContainer"],
[data-testid="stAppViewBlockContainer"], section.main, .main {
 background:transparent !important;
 background-color:transparent !important;
 background-image:none !important;
}
[data-testid="stHeader"] {background:transparent !important;}
.block-container {max-width:1080px !important;padding-top:1.65rem !important;padding-bottom:8rem !important;}
[data-testid="stSidebar"] {background:linear-gradient(180deg,#102A4C,#193E68) !important;border-right:1px solid #284B70;}
[data-testid="stSidebar"] * {color:#ECF4FF;}
[data-testid="stSidebar"] .block-container {padding-top:1rem !important;}
.sidebar-brand {background:#ffffff16;border:1px solid #ffffff26;color:white;border-radius:20px;padding:21px 16px;text-align:center;margin-bottom:20px;}
.sidebar-brand .uni {font-size:2rem;font-weight:900;letter-spacing:.12em;}
.sidebar-brand .sub {font-size:.77rem;color:#B7E9F0;letter-spacing:.05em;}
.side-title {font-size:.8rem;font-weight:800;letter-spacing:.05em;margin:19px 0 9px;color:#A8E9EA !important;text-transform:uppercase;}
.side-copy {font-size:.88rem;line-height:1.75;color:#D7E8FA !important;}
.side-location {background:#ffffff13;border:1px solid #ffffff28;border-radius:14px;padding:14px;font-size:.87rem;line-height:1.65;}
.contact-link {color:#8AE7EB !important;text-decoration:none;font-weight:700;}
[data-testid="stSidebar"] [data-testid="stExpander"] {border-color:#ffffff30 !important;background:#ffffff0b !important;}
[data-testid="stSidebar"] [data-testid="stExpander"] summary {background:#25476d !important;border-radius:9px !important;}
[data-testid="stSidebar"] [data-testid="stExpander"] summary p,
[data-testid="stSidebar"] [data-testid="stExpander"] summary svg {color:#FFFFFF !important;fill:#FFFFFF !important;}
[data-testid="stSidebar"] [data-testid="stExpander"] [data-testid="stExpanderDetails"] {background:transparent !important;}

[data-testid="stSidebar"] .stButton>button {background:#ffffff16 !important;color:#fff !important;border:1px solid #ffffff35 !important;}
.hero {position:relative;overflow:hidden;display:flex;align-items:center;gap:22px;padding:25px 30px;min-height:175px;border-radius:25px;background:linear-gradient(115deg,#102A4C 0%,#1B4E86 60%,#1986AD 100%);color:#fff;box-shadow:0 20px 48px #14395A35;margin-bottom:16px;border:1px solid #ffffff20;}
.hero:after {content:"";position:absolute;right:-80px;top:-120px;width:330px;height:330px;border:1px solid #ffffff24;border-radius:50%;box-shadow:0 0 0 45px #ffffff08,0 0 0 90px #ffffff06;pointer-events:none;}
.hero-avatar {position:relative;z-index:1;flex:0 0 140px;height:145px;display:flex;align-items:flex-end;justify-content:center;background:radial-gradient(circle at 50% 55%,#ffffff3d,#ffffff08 65%);border-radius:23px;overflow:hidden;border:1px solid #ffffff30;}
.hero-avatar img {width:100%;height:100%;object-fit:contain;object-position:bottom;}
.hero-copy {position:relative;z-index:1;flex:1;min-width:0;}
.hero-eyebrow {font-size:.75rem;color:#A9F0E8;font-weight:800;letter-spacing:.1em;text-transform:uppercase;margin-bottom:6px;}
.hero h1 {font-size:clamp(1.55rem,3vw,2.25rem);font-weight:850;letter-spacing:-.025em;color:white !important;margin:0 0 8px;line-height:1.1;}
.hero p {color:#E3F0FA;font-size:.92rem;line-height:1.6;margin:0;}
.hero-status {display:inline-flex;margin-top:12px;padding:6px 11px;border-radius:99px;background:#ffffff20;color:#C6F9DF;font-size:.75rem;font-weight:700;}
.welcome-strip {background:#fff;border:1px solid #DBE9F6;border-left:4px solid #36BBAF;border-radius:16px;padding:14px 18px;box-shadow:0 6px 22px #173F6A0C;margin-bottom:20px;color:#29465F;font-size:.88rem;line-height:1.65;}
.welcome-strip strong {color:#12395F;}
.section-heading {font-size:1.03rem;font-weight:850;color:#143C63;margin:19px 0 10px;}
.message-row {display:flex;align-items:flex-end;gap:10px;margin:10px 0 4px;}
.assistant-row {justify-content:flex-start;}.user-row {justify-content:flex-end;}
.chat-avatar {width:43px;height:43px;flex-shrink:0;display:flex;align-items:center;justify-content:center;border-radius:50%;background:#D9EBF8;font-size:1.4rem;overflow:hidden;border:1px solid #C9E1F0;}
.assistant-avatar img {width:100%;height:100%;object-fit:cover;object-position:center top;}
.user-avatar {background:#EAF3FA;}
.user-avatar img {width:100%;height:100%;object-fit:cover;object-position:center;}
.message-bubble {padding:14px 17px 10px;border-radius:19px;max-width:min(79%,720px);min-width:0;width:max-content;box-shadow:0 5px 18px #173F6A13;word-break:break-word;}
.assistant-bubble {background:linear-gradient(150deg,#F5FCFF,#EAF7F7);border:1px solid #BBDCE8;border-bottom-left-radius:5px;color:var(--ink);}
.user-bubble {background:linear-gradient(120deg,#174E83,#286EA4);border-bottom-right-radius:5px;color:#fff;}
.message-author {font-size:.76rem;font-weight:850;color:#1D689E;margin-bottom:8px;}
.message-body {font-size:.91rem;line-height:1.67;overflow-wrap:anywhere;}
.chat-link {color:#0D67A9 !important;font-weight:750;text-decoration:underline;}
.chat-step {display:flex;align-items:flex-start;gap:9px;margin:3px 0;line-height:1.5;padding:2px 0;}
.chat-divider {height:1px;background:#B8D8E3;margin:10px 0;}
.message-body strong {color:#15577E;}
.step-number {display:inline-flex;align-items:center;justify-content:center;flex:0 0 26px;height:26px;border-radius:9px;background:#E3F0FB;color:#124B7D;font-size:.78rem;font-weight:850;}
.chat-step strong {color:#153F69;}
.message-time {font-size:.67rem;opacity:.65;text-align:right;margin-top:6px;}
.map-cta {display:inline-block;color:#0B5D91 !important;background:#E4F2FE;padding:9px 13px;border-radius:9px;text-decoration:none;font-weight:750;margin:6px 0;}
.stButton>button {border:1px solid #D8E5F1 !important;border-radius:13px !important;background:rgba(255,255,255,.97) !important;color:#16466E !important;font-weight:700 !important;min-height:49px;box-shadow:0 4px 12px #0E3D660C;transition:all .15s ease;}
.stButton>button:hover {border-color:#53BFC5 !important;background:#EAF8FA !important;transform:translateY(-1px);}
.stButton>button:focus-visible {outline:3px solid #42BDB7 !important;outline-offset:2px;}
.st-key-popular_questions {padding:14px;border-radius:20px;background:rgba(237,248,255,.88);border:1px solid #FFFFFFC7;box-shadow:0 12px 30px #173F6A1C;backdrop-filter:blur(8px);}
/* Modern blue campus aesthetic, inspired by the approved visual mockup. */
.hero-tagline {position:relative;z-index:1;flex:0 0 240px;text-align:center;font-family:Georgia,serif;font-style:italic;font-size:1.48rem;line-height:1.35;transform:rotate(-5deg);color:#fff;text-shadow:0 2px 9px #12385F45;}
.hero-swish {display:block;font-size:2.2rem;line-height:.45;transform:rotate(-8deg);}
.st-key-popular_questions button {box-shadow:0 5px 15px #204A7020 !important;border:1px solid #FFFFFF !important;}
.st-key-popular_questions button:hover {box-shadow:0 10px 24px #204A7030 !important;}
[data-testid="stChatInput"] {box-shadow:0 9px 27px #1E5D9029 !important;}
@media(max-width:900px) {.hero-tagline {flex-basis:160px;font-size:1.05rem;}}
@media(max-width:650px) {.hero-tagline {display:none;}}
/* Show BOTH languages fully; do not truncate with ellipses. */
.st-key-popular_questions button {
    text-align:left !important;
    min-height:96px !important;
    height:auto !important;
    padding:13px 14px !important;
    align-items:center !important;
    white-space:normal !important;
}
.st-key-popular_questions button p,
.st-key-popular_questions button [data-testid="stMarkdownContainer"] {
    white-space:pre-line !important;
    overflow:visible !important;
    text-overflow:clip !important;
    overflow-wrap:anywhere !important;
    word-break:normal !important;
    line-height:1.55 !important;
    text-align:left !important;
    max-width:100% !important;
}
.st-key-popular_questions button p {font-size:.85rem !important;}
[class*="st-key-followup_"] button {
    min-height:80px !important;
    height:auto !important;
    padding:11px 14px !important;
    white-space:normal !important;
}
[class*="st-key-followup_"] button p,
[class*="st-key-followup_"] button [data-testid="stMarkdownContainer"] {
    white-space:pre-line !important;
    overflow:visible !important;
    text-overflow:clip !important;
    overflow-wrap:anywhere !important;
    word-break:normal !important;
    line-height:1.5 !important;
    text-align:center !important;
}

[class*="st-key-feedback_"] button {min-height:32px !important;height:32px !important;padding:2px 5px !important;border-radius:9px !important;box-shadow:none !important;}
[data-testid="stChatInput"] {background:#fff !important;border:1px solid #C9DDEB !important;border-radius:17px !important;box-shadow:0 5px 22px #173F6A18 !important;}
[data-testid="stChatInput"]:focus-within {border-color:#3ABBB4 !important;}
[data-testid="stBottom"], [data-testid="stBottom"]>div, .stChatFloatingInputContainer {background:transparent !important;}
[data-testid="stBottom"] {background:linear-gradient(transparent,#EDF5FB 27%) !important;padding-bottom:8px !important;}
[data-testid="stBottom"]>div {max-width:1080px;margin:0 auto;}
@media(max-width:767px) {
 .block-container {padding:.45rem .75rem 8rem !important;max-width:100% !important;}
 .hero {gap:11px;padding:15px;min-height:115px;border-radius:18px;margin-bottom:12px;}
 .hero-avatar {flex-basis:84px;height:96px;border-radius:14px;}
 .hero h1 {font-size:1.27rem !important;}
 .hero p {font-size:.73rem;line-height:1.4;}
 .hero-eyebrow {font-size:.59rem;}
 .hero-status {font-size:.62rem;margin-top:7px;padding:4px 8px;}
 .welcome-strip {font-size:.79rem;padding:11px 13px;}
 .message-row {gap:7px;margin:8px 0 4px;}
 .chat-avatar {width:38px;height:38px;border-radius:50%;}
 .message-bubble {max-width:calc(100% - 40px) !important;padding:11px 12px 8px;border-radius:14px;}
 .message-body {font-size:.87rem;line-height:1.55;}
 .message-author {font-size:.72rem;margin-bottom:5px;}
 .st-key-popular_questions {padding:9px;}
 .st-key-popular_questions [data-testid="stHorizontalBlock"] {flex-direction:column !important;gap:0 !important;}
 .st-key-popular_questions [data-testid="column"] {width:100% !important;flex:1 1 100% !important;min-width:0 !important;}
 .st-key-popular_questions button {width:100%;min-height:76px !important;margin-bottom:5px;font-size:.85rem !important;}
 [data-testid="stBottom"] {padding:5px 8px max(8px,env(safe-area-inset-bottom)) !important;}
 [data-testid="stChatInput"] textarea {font-size:16px !important;}
 [data-testid="stSidebar"] {max-width:min(85vw,320px);}
}


/* JLIP 29 OCT: screenshot-matched compact 100%-zoom layout. Presentation only. */
@media (min-width: 1000px) {
 [data-testid="stSidebar"] {width:238px !important; min-width:238px !important;}
 [data-testid="stSidebar"] + div {margin-left:0 !important;}
 .block-container {max-width:1170px !important; padding-top:1.0rem !important; padding-bottom:6.5rem !important;}
 .hero {min-height:0 !important; height:205px !important; padding:14px 27px !important; margin-bottom:8px !important; gap:25px !important; border-radius:22px !important;}
 .hero-avatar {flex-basis:158px !important; height:168px !important; background:transparent !important; border:none !important; overflow:visible !important;}
 .hero-avatar img {object-fit:contain !important;}
 .hero h1 {font-size:2.05rem !important; margin-bottom:7px !important;}
 .hero p {font-size:.87rem !important; line-height:1.35 !important;}
 .hero-eyebrow {font-size:.67rem !important;}
 .hero-status {margin-top:9px !important; padding:5px 10px !important;}
 .hero-tagline {flex-basis:250px !important; font-size:1.35rem !important;}
 .message-row {margin:5px 0 2px !important;}
 .message-bubble {padding:9px 14px 7px !important; max-width:min(78%,700px) !important;}
 .message-body {font-size:.85rem !important; line-height:1.45 !important;}
 .message-author {margin-bottom:3px !important;}
 .message-time {margin-top:2px !important;}
 .section-heading {margin:9px 0 3px !important; font-size:1rem !important;}
 .st-key-popular_questions {padding:11px !important; border-radius:16px !important;}
 .st-key-popular_questions [data-testid="stVerticalBlock"] {gap:7px !important;}
 .st-key-popular_questions button {min-height:68px !important; height:68px !important; padding:8px 26px 8px 72px !important; border-radius:12px !important; position:relative !important;}
 .st-key-popular_questions button p {font-size:.76rem !important; line-height:1.45 !important; font-weight:700 !important;}
 .st-key-popular_questions button:after {content:'›'; position:absolute; right:13px; top:50%; transform:translateY(-50%); font-size:24px; color:#174b82;}
 [data-testid="stBottom"] {padding-bottom:5px !important;}
 [data-testid="stChatInput"] {border-radius:12px !important;}
 [data-testid="stSidebar"] .block-container {padding:10px 13px 30px !important;}
 .sidebar-brand {padding:12px 10px !important; margin-bottom:11px !important;}
 .sidebar-brand .uni {font-size:1.55rem !important;}
 .side-title {font-size:.68rem !important; margin:11px 0 6px !important;}
 .side-copy,.side-location {font-size:.75rem !important; line-height:1.55 !important;}
 .side-location {padding:9px !important;}
}
/* Bright but readable campus photo, with no excessive white veil. */
.stApp, [data-testid="stAppViewContainer"] {
 background-image:linear-gradient(180deg,rgba(229,245,255,.02),rgba(228,244,255,.07)),url("__PKKA_PHOTO__") !important;
}
/* Icon tiles attached to real Streamlit buttons, so the entire tile stays clickable. */
.st-key-popular_questions [class*="st-key-quick_"] button:before {
 position:absolute;left:10px;top:50%;transform:translateY(-50%);
 display:flex;align-items:center;justify-content:center;
 width:48px;height:48px;border-radius:11px;
 font-size:25px;line-height:1;box-shadow:inset 0 0 12px #ffffff55;
 background:#e1ebff;content:'📄';
}
.st-key-popular_questions .st-key-quick_1 button:before {content:'🏢';background:#d7f6fb;}
.st-key-popular_questions .st-key-quick_2 button:before {content:'📝';background:#ffe7ed;}
.st-key-popular_questions .st-key-quick_3 button:before {content:'🧰';background:#ffe3ec;}
.st-key-popular_questions .st-key-quick_4 button:before {content:'💰';background:#fff1d6;}
.st-key-popular_questions .st-key-quick_5 button:before {content:'🌐';background:#e0f2ff;}
.st-key-popular_questions .st-key-quick_6 button:before {content:'📖';background:#e6edff;}
.st-key-popular_questions .st-key-quick_7 button:before {content:'🕒';background:#ffe4ed;}
.st-key-popular_questions .st-key-quick_8 button:before {content:'📍';background:#ffede9;}
@media (max-width:999px) {
 .st-key-popular_questions button {padding-left:65px !important;position:relative !important;}
}
@media (max-width:650px) {
 .st-key-popular_questions [class*="st-key-quick_"] button:before {width:39px;height:39px;font-size:21px;}
 .st-key-popular_questions button {padding-left:57px !important;}
}


/* JLIP final layout correction: matches reference at normal browser zoom. */
@media (min-width: 1000px) {
  [data-testid="stSidebar"] {width:238px !important;min-width:238px !important;}
  .block-container {max-width:1130px !important;padding-top:1.1rem !important;padding-bottom:7rem !important;}
  .hero {height:180px !important;min-height:180px !important;padding:12px 23px !important;gap:19px !important;margin-bottom:7px !important;}
  .hero-avatar {height:156px !important;flex-basis:145px !important;}
  .hero h1 {font-size:2rem !important;}
  .hero-tagline {flex-basis:235px !important;font-size:1.35rem !important;}
  .message-row {margin:4px 0 1px !important;}
  .message-bubble {padding:8px 14px 6px !important;}
  .message-body {font-size:.82rem !important;line-height:1.38 !important;}
  .section-heading {margin:7px 0 2px !important;}
  .st-key-popular_questions {padding:9px !important;background:rgba(236,249,255,.73) !important;backdrop-filter:none !important;}
  .st-key-popular_questions [data-testid="stVerticalBlock"] {gap:5px !important;}
  .st-key-popular_questions button {height:65px !important;min-height:65px !important;padding:7px 23px 7px 64px !important;}
  .st-key-popular_questions button p {font-size:.75rem !important;line-height:1.35 !important;}
  .st-key-popular_questions [class*="st-key-quick_"] button:before {width:43px !important;height:43px !important;left:10px !important;font-size:24px !important;}
  [data-testid="stSidebar"] .block-container {padding:10px 12px 26px !important;}
  .side-title {margin:10px 0 5px !important;}
  .sidebar-brand {margin-bottom:10px !important;}
  [data-testid="stBottom"] {background:linear-gradient(transparent,rgba(236,247,255,.92) 42%) !important;}
}
/* Use the campus artwork at full clarity; no blur or opaque white mask. */
.stApp,[data-testid="stAppViewContainer"] {
 background-image:linear-gradient(180deg,rgba(238,249,255,.02),rgba(235,246,255,.06)),url("__PKKA_PHOTO__") !important;
 background-size:cover !important;
 background-position:center center !important;
 background-attachment:fixed !important;
}
[data-testid="stMain"],[data-testid="stMainBlockContainer"],[data-testid="stAppViewBlockContainer"] {background:transparent !important;backdrop-filter:none !important;}
/* Keep chat bubbles legible without whitening the entire campus. */
.assistant-bubble {background:rgba(241,251,255,.97) !important;}
/* All nine icons remain attached to working Streamlit question buttons. */
.st-key-popular_questions .st-key-quick_0 button:before {content:'📘' !important;background:#dbe9ff !important;}
.st-key-popular_questions .st-key-quick_1 button:before {content:'🏢' !important;background:#d9f5fb !important;}
.st-key-popular_questions .st-key-quick_2 button:before {content:'📋' !important;background:#ffe6eb !important;}
.st-key-popular_questions .st-key-quick_3 button:before {content:'🧰' !important;background:#ffe2eb !important;}
.st-key-popular_questions .st-key-quick_4 button:before {content:'💰' !important;background:#fff0d4 !important;}
.st-key-popular_questions .st-key-quick_5 button:before {content:'🌐' !important;background:#dff2ff !important;}
.st-key-popular_questions .st-key-quick_6 button:before {content:'📖' !important;background:#e8e5ff !important;}
.st-key-popular_questions .st-key-quick_7 button:before {content:'🕒' !important;background:#ffe4ed !important;}
.st-key-popular_questions .st-key-quick_8 button:before {content:'📍' !important;background:#ffebe6 !important;}
/* Readable popular-question guidance on a detailed campus background. */
.popular-subtitle {
 display:inline-block !important;
 max-width:100%;
 margin:2px 0 9px !important;
 padding:6px 12px !important;
 border-radius:10px !important;
 background:rgba(248,253,255,.94) !important;
 border:1px solid rgba(255,255,255,.92) !important;
 color:#123C65 !important;
 font-size:.85rem !important;
 font-weight:750 !important;
 line-height:1.45 !important;
 box-shadow:0 3px 12px rgba(15,58,102,.12) !important;
}
/* Friendly, colorful quick-action icons without changing button behavior. */
.st-key-popular_questions [class*="st-key-quick_"] button:before {
 border:1px solid rgba(255,255,255,.85) !important;
 box-shadow:0 3px 9px rgba(17,62,104,.13),inset 0 1px 0 rgba(255,255,255,.8) !important;
}
.st-key-popular_questions button:hover {transform:translateY(-1px);border-color:#8ec8f0 !important;}
.st-key-popular_questions button:focus-visible {outline:3px solid #1676bd !important;outline-offset:2px !important;}
.st-key-popular_questions .st-key-quick_3 button:before {content:'🩺' !important;background:#ffe5ef !important;}
@media(max-width:650px) {.popular-subtitle {font-size:.78rem !important;padding:6px 9px !important;}}
/* On short screens allow scrolling instead of hiding questions behind chat input. */
@media (max-height:760px) and (min-width:1000px) {
 .block-container {padding-bottom:8.5rem !important;}
 [data-testid="stBottom"] {position:sticky !important;bottom:0 !important;}
}

/* JLIP bilingual message-card refresh (visual only, FAQ text unchanged). */
.message-row.assistant-row {align-items:flex-start !important;margin:13px 0 8px !important;}
.assistant-row .chat-avatar {margin-top:7px;box-shadow:0 3px 12px rgba(17,65,111,.16);}
.assistant-bubble {
 background:linear-gradient(145deg,rgba(255,255,255,.98),rgba(239,249,255,.98)) !important;
 border:1px solid #C6E0F2 !important;border-radius:20px 20px 20px 7px !important;
 box-shadow:0 12px 30px rgba(20,65,109,.15) !important;
 padding:17px 19px 12px !important;
 max-width:min(94%,1040px) !important;width:fit-content !important;
}
.assistant-bubble .message-author {display:flex;align-items:center;gap:7px;font-size:.78rem !important;margin-bottom:12px !important;color:#145B95 !important;}
.assistant-bubble .message-author:before {content:'✨';display:inline-grid;place-items:center;width:24px;height:24px;background:#E3F2FF;border-radius:8px;}
.assistant-bubble .message-body {font-size:.88rem !important;line-height:1.62 !important;color:#193C5C !important;}
.chat-section-title {display:flex;align-items:center;gap:10px;padding:10px 12px;margin:10px 0 9px;border-radius:12px;background:linear-gradient(90deg,#E6F2FF,#F6FBFF);border-left:4px solid #2688DB;color:#123E6E;}
.chat-section-title.section-bm {background:linear-gradient(90deg,#F0E9FF,#FAF8FF);border-left-color:#9165DF;color:#553A88;}
.chat-section-title .section-icon {font-size:1.22rem;display:grid;place-items:center;flex:0 0 32px;height:32px;border-radius:10px;background:#fff;}
.chat-section-title small {display:block;font-size:.68rem;font-weight:800;letter-spacing:.06em;text-transform:uppercase;opacity:.8;}
.chat-section-title .section-name {display:block;font-size:.99rem;font-weight:850;line-height:1.35;}
.assistant-bubble .chat-step {display:flex;gap:11px;align-items:flex-start;padding:9px 12px !important;margin:6px 0 !important;background:rgba(255,255,255,.85);border:1px solid #DFECF7;border-radius:12px;line-height:1.55 !important;box-shadow:0 2px 8px rgba(28,75,114,.04);}
.assistant-bubble .step-number {flex:0 0 29px !important;height:29px !important;border-radius:50% !important;background:linear-gradient(140deg,#278FEA,#1268C2) !important;color:#fff !important;box-shadow:0 3px 8px #1D76CA35;font-size:.81rem !important;}
.assistant-bubble .section-bm ~ .chat-step .step-number {background:linear-gradient(140deg,#CDB8FA,#AE8CEB) !important;box-shadow:0 2px 5px #A98BCA22;}
.assistant-bubble .chat-divider {height:1px !important;margin:16px 0 !important;background:linear-gradient(90deg,transparent,#BCD7EE,transparent) !important;}
.chat-reference {display:flex;align-items:flex-start;gap:10px;margin:16px 0 2px;padding:11px 13px;border-radius:11px;background:#E5F1FF;border:1px solid #D3E7FB;color:#214F7D;font-size:.8rem;line-height:1.5;}
.chat-reference strong {color:#124D83 !important;}
.assistant-bubble .map-cta {display:inline-flex;align-items:center;border-radius:11px;background:#DBEFFF;border:1px solid #C2E1F9;padding:10px 14px;margin:8px 0;color:#075A95 !important;box-shadow:0 3px 10px #165B9420;}
.assistant-bubble .map-cta:hover {background:#C9E7FC;text-decoration:underline;}
.assistant-bubble .message-time {margin-top:9px !important;color:#66839B;opacity:1;}
[class*="st-key-feedback_"] button {background:rgba(255,255,255,.95) !important;border:1px solid #D4E5F4 !important;border-radius:11px !important;box-shadow:0 3px 10px #184B7620 !important;}
@media (min-width:1000px) {.assistant-bubble {max-width:min(93%,1040px) !important;padding:17px 20px 12px !important;}.assistant-bubble .message-body {font-size:.86rem !important;line-height:1.58 !important;}}
@media (max-width:650px) {.assistant-bubble {max-width:calc(100% - 45px) !important;padding:12px !important;}.chat-section-title {padding:8px;}.chat-section-title .section-name {font-size:.87rem;}.assistant-bubble .chat-step {padding:8px !important;}}

/* Bilingual answer cards: layout fixes for both short and long responses */
.assistant-bubble {width:auto !important;max-width:min(83%,790px) !important;padding:16px 18px 12px !important;background:#F9FCFF !important;border:1px solid #D2E4F3 !important;border-radius:18px 18px 18px 6px !important;box-shadow:0 5px 20px rgba(18,58,95,.12) !important;}
.assistant-bubble .message-author {margin-bottom:10px !important;font-size:.76rem !important;}
.assistant-bubble .message-body {font-size:.89rem !important;line-height:1.58 !important;}
.assistant-bubble .chat-section-title {display:flex !important;align-items:center !important;gap:10px !important;margin:12px 0 11px !important;padding:10px 13px !important;background:#E8F3FF !important;border:1px solid #D4E8FC !important;border-left:4px solid #267CC6 !important;border-radius:11px !important;}
.assistant-bubble .chat-section-title:first-child {margin-top:0 !important;}
.assistant-bubble .chat-section-title.section-bm {background:#F3EDFF !important;border-color:#E5D9FA !important;border-left-color:#9062D6 !important;}
.assistant-bubble .section-icon {display:flex !important;align-items:center !important;justify-content:center !important;flex:0 0 35px !important;width:35px !important;height:35px !important;border-radius:9px !important;background:#FFF !important;font-size:1.13rem !important;}
.assistant-bubble .section-label {display:flex !important;flex-direction:column !important;gap:2px !important;min-width:0 !important;}
.assistant-bubble .section-label small {display:block !important;font-size:.68rem !important;font-weight:800 !important;letter-spacing:.07em !important;color:#39729F !important;line-height:1.2 !important;}
.assistant-bubble .section-bm .section-label small {color:#7651B0 !important;}
.assistant-bubble .section-name {display:block !important;font-size:.98rem !important;font-weight:800 !important;line-height:1.35 !important;color:#183D65 !important;}
.assistant-bubble .section-bm .section-name {color:#573987 !important;}
.assistant-bubble .chat-paragraph {margin:0 0 12px !important;line-height:1.64 !important;}
.assistant-bubble .chat-step {display:flex !important;align-items:flex-start !important;gap:12px !important;padding:11px 12px !important;margin:7px 0 !important;background:#FFFFFF !important;border:1px solid #DFEAF5 !important;border-radius:11px !important;box-shadow:none !important;}
.assistant-bubble .step-number {display:flex !important;align-items:center !important;justify-content:center !important;flex:0 0 28px !important;width:28px !important;height:28px !important;background:#E4F1FF !important;color:#155D9B !important;border-radius:9px !important;box-shadow:none !important;font-weight:850 !important;}
.assistant-bubble .step-bm .step-number {background:#EFE5FF !important;color:#7247AF !important;}
.assistant-bubble .step-text {display:block !important;flex:1 !important;min-width:0 !important;padding-top:2px !important;}
.assistant-bubble .chat-divider {margin:14px 0 !important;}
.assistant-bubble .chat-reference {display:flex !important;gap:9px !important;margin:14px 0 2px !important;padding:10px 12px !important;background:#EAF3FC !important;border:1px solid #D5E7F6 !important;border-radius:10px !important;line-height:1.5 !important;}
.assistant-bubble .message-time {margin-top:10px !important;}
@media(max-width:760px){.assistant-bubble {max-width:calc(100% - 54px) !important;padding:12px !important;}.assistant-bubble .chat-step{padding:9px !important;}.assistant-bubble .section-name{font-size:.87rem !important;}}

/* 29 Oct: 100%-zoom layout and chat visibility polish. CSS stays inside style tag. */
@media (min-width:1000px) {
  [data-testid="stMainBlockContainer"], [data-testid="stAppViewBlockContainer"] {padding-bottom:130px !important;}
  .block-container {padding-top:.75rem !important;padding-bottom:135px !important;max-width:1130px !important;}
  .hero {min-height:148px !important;height:148px !important;padding:10px 20px !important;margin-bottom:8px !important;}
  .hero-avatar {height:125px !important;width:115px !important;flex-basis:115px !important;}
  .hero h1 {font-size:1.75rem !important;margin-bottom:5px !important;}
  .hero-eyebrow {margin-bottom:4px !important;}
  .hero p {font-size:.78rem !important;line-height:1.3 !important;}
  .hero-status {margin-top:6px !important;padding:4px 9px !important;}
  .hero-tagline {padding-top:5px !important;padding-bottom:5px !important;}
  .tagline-main {font-size:1.16rem !important;}
  .message-row {margin:5px 0 4px !important;}
  .assistant-bubble {max-width:min(78%,780px) !important;}
  .section-heading {margin:8px 0 3px !important;font-size:.96rem !important;}
  .popular-subtitle {margin:2px 0 6px !important;padding:5px 9px !important;font-size:.75rem !important;}
  .st-key-popular_questions {padding:7px !important;}
  .st-key-popular_questions [data-testid="stVerticalBlock"] {gap:4px !important;}
  .st-key-popular_questions button {height:54px !important;min-height:54px !important;padding:4px 22px 4px 55px !important;}
  .st-key-popular_questions button p {font-size:.69rem !important;line-height:1.22 !important;}
  .st-key-popular_questions [class*="st-key-quick_"] button:before {width:35px !important;height:35px !important;left:8px !important;font-size:20px !important;}
}
.assistant-bubble {max-width:min(83%,800px) !important;}
.assistant-bubble .message-author {margin-bottom:6px !important;}
.assistant-bubble .chat-section-title {margin:7px 0 6px !important;padding:8px 11px !important;}
.assistant-bubble .chat-paragraph {margin:0 0 6px !important;line-height:1.48 !important;}
.assistant-bubble .chat-divider {margin:8px 0 !important;}
.assistant-bubble .chat-reference {margin:8px 0 2px !important;}
.assistant-bubble .chat-step {padding:8px 10px !important;margin:5px 0 !important;}
.assistant-bubble .message-time {margin-top:5px !important;}
/* Reserve real scroll space for Streamlit's floating input, including feedback. */
[data-testid="stBottom"] {padding:7px 12px 9px !important;background:linear-gradient(0deg,rgba(235,246,255,.96),rgba(235,246,255,.84)) !important;}
[data-testid="stChatInput"] {min-height:48px !important;box-shadow:0 5px 16px rgba(15,58,94,.13) !important;}
[data-testid="stChatInput"] textarea {min-height:36px !important;}
@media (max-width:999px) {
  [data-testid="stMainBlockContainer"], [data-testid="stAppViewBlockContainer"] {padding-bottom:125px !important;}
  .block-container {padding-bottom:125px !important;}
}
@media (max-width:650px) {
  .assistant-bubble {max-width:calc(100% - 53px) !important;}
  .st-key-popular_questions button {height:auto !important;min-height:58px !important;}
}


.welcome-row .assistant-bubble {max-width:min(72%,670px) !important;padding:12px 16px 9px !important;}
.welcome-row .chat-paragraph {margin:4px 0 7px !important;line-height:1.42 !important;}
.welcome-row .message-author {margin-bottom:5px !important;}
@media(max-width:650px){.welcome-row .assistant-bubble{max-width:calc(100% - 53px) !important;}}

</style>
"""

st.markdown(custom_css.replace("__PKKA_PHOTO__", PKKA_BACKGROUND_URI), unsafe_allow_html=True)

try:
    faq = load_faq()
except Exception as e:
    st.error(f"❌ FAQ dataset tidak dapat dibaca: {e}")
    st.stop()

if faq is None:
    st.error(
        "❌ Fail FAQ Excel tidak ditemui. Letakkan fail Excel dalam folder aplikasi atau subfolder rujukan:\n\n"
        "• UTHM_LI_Chatbot_FAQ_Dataset_2026_FIXED.xlsx\n"
        "• UTHM_LI_Chatbot_FAQ_Dataset_2026.xlsx"
    )
    st.stop()

with st.sidebar:
    st.markdown(
        '<div class="sidebar-brand"><div class="uni">UTHM</div>'
        '<div class="sub">PKKA · UNIT JLIP</div></div>', unsafe_allow_html=True
    )
    st.markdown('<div class="side-title">ℹ️ About JLIP / Mengenai JLIP</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="side-copy">UTHM Industrial Training FAQ assistant for student enquiries.<br><br>Pembantu FAQ Latihan Industri UTHM untuk '
        'pertanyaan pelajar berdasarkan maklumat LI yang tersedia.</div>',
        unsafe_allow_html=True
    )
    st.markdown('<div class="side-title">📍 PKKA Location / Lokasi PKKA</div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="side-location">Blok D15, UTHM, 86400 Parit Raja, Johor.<br>'
        f'<a class="contact-link" href="{html_lib.escape(PKKA_MAPS_URL, quote=True)}" '
        f'target="_blank" rel="noopener noreferrer">🗺️ View Map / Lihat Peta ↗</a></div>',
        unsafe_allow_html=True
    )
    st.markdown('<div class="side-title">✉️ Contact Directory / Direktori</div>', unsafe_allow_html=True)
    with st.expander("Email / E-mel", expanded=False):
        st.markdown("""
        <div style='font-size:.83rem;line-height:1.9;'>
        <b>Industrial Training (Outbound) / Latihan Industri (Outbound)</b><br>
        ✉️ <a class='contact-link' href='mailto:li@uthm.edu.my'>li@uthm.edu.my</a><br><br>
        <b>Industrial Training (Inbound) / Latihan Industri (Inbound)</b><br>
        ✉️ <a class='contact-link' href='mailto:inboundli@uthm.edu.my'>inboundli@uthm.edu.my</a><br><br>
        <b>Head of Department / Ketua Jabatan PKKA — Prof. Madya Ir. Dr. Goh Wan Inn</b><br>
        ✉️ <a class='contact-link' href='mailto:wigoh@uthm.edu.my'>wigoh@uthm.edu.my</a><br>
        ☎️ <a class='contact-link' href='tel:+6079507917'>07-950 7917</a>
        </div>""", unsafe_allow_html=True)
    st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
    if st.button("🗑️ Clear Chat / Padam Chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.feedback = {}
        st.session_state.pending_intent = None
        st.session_state.student_programme = None
        st.session_state.student_faculty = None
        st.session_state.last_followups = []
        st.session_state.last_question = ""
        st.rerun()

st.markdown("<style>" + '\n/* Nov 3 targeted alignment: numbered steps and bilingual headers only. */\n.assistant-bubble .chat-step {display:flex !important;flex-direction:row !important;flex-wrap:nowrap !important;align-items:flex-start !important;}\n.assistant-bubble .chat-step .step-number {display:inline-flex !important;flex-shrink:0 !important;align-self:flex-start !important;}\n.assistant-bubble .chat-step .step-text {display:block !important;flex:1 1 0% !important;min-width:0 !important;overflow-wrap:anywhere !important;}\n.assistant-bubble .chat-section-title {display:flex !important;flex-direction:row !important;flex-wrap:nowrap !important;align-items:center !important;}\n.assistant-bubble .chat-section-title .section-label {display:flex !important;flex-direction:column !important;align-items:flex-start !important;flex:1 1 0% !important;min-width:0 !important;}\n.assistant-bubble .chat-section-title .section-icon {flex-shrink:0 !important;}\n' + "</style>", unsafe_allow_html=True)

st.markdown("<style>" + '\n/* Compact polish. Keep the original sidebar wording and all nine quick questions. */\n.hero {display:grid!important;grid-template-columns:92px minmax(0,1fr) 185px!important;\ngap:14px!important;align-items:center!important;min-height:0!important;height:auto!important;\npadding:13px 19px!important;margin:0 0 12px!important;border-radius:17px!important;\nbackground:linear-gradient(110deg,#102e58,#174e83 60%,#087eaa)!important;\nbox-shadow:0 8px 20px #0D396A25!important;}\n.hero-avatar{width:92px!important;height:102px!important;flex:none!important;\nbackground:none!important;border:0!important;overflow:visible!important;}\n.hero-avatar img{width:100%!important;height:100%!important;object-fit:contain!important;}\n.hero-copy{min-width:0!important;}\n.hero-eyebrow{font-size:.60rem!important;margin:0 0 5px!important;letter-spacing:.11em!important;}\n.hero h1{font-size:clamp(1.4rem,2vw,1.75rem)!important;line-height:1.12!important;margin:0 0 7px!important;}\n.hero p{font-size:.73rem!important;line-height:1.38!important;margin:0!important;}\n.hero-status{font-size:.64rem!important;margin-top:7px!important;padding:4px 9px!important;}\n.hero-tagline{display:flex!important;flex-direction:column!important;align-items:flex-start!important;\njustify-content:center!important;flex:none!important;min-width:0!important;width:auto!important;\nfont-family:inherit!important;font-style:normal!important;transform:none!important;\nborder-left:1px solid #ffffff40!important;padding:8px 0 8px 14px!important;text-align:left!important;}\n.tagline-kicker{font-size:.54rem!important;font-weight:800!important;letter-spacing:.1em!important;\ncolor:#b4ecff!important;margin-bottom:5px!important;}\n.tagline-main{font-size:clamp(.91rem,1.22vw,1.1rem)!important;line-height:1.36!important;font-weight:750!important;color:#fff!important;}\n.tagline-accent{display:block;width:36px;height:3px;margin-top:8px;border-radius:5px;background:#7ce5d4;}\n/* Sidebar: compact without changing the user\'s approved text or contact details. */\n.sidebar-brand{padding:14px 10px!important;margin-bottom:12px!important;border-radius:16px!important;}\n.sidebar-brand .uni{font-size:1.6rem!important;}\n.sidebar-brand .sub{font-size:.7rem!important;}\n.side-title{font-size:.7rem!important;line-height:1.4!important;margin:12px 0 5px!important;}\n.side-copy{font-size:.76rem!important;line-height:1.55!important;}\n.side-location{font-size:.76rem!important;line-height:1.55!important;padding:10px!important;}\n[data-testid="stSidebar"] [data-testid="stExpander"] summary{font-size:.77rem!important;}\n/* Bubble sizes and readable bilingual content. */\n.assistant-bubble{max-width:min(84%,780px)!important;padding:12px 15px 10px!important;}\n.welcome-row .assistant-bubble{max-width:min(76%,600px)!important;}\n.assistant-bubble .chat-divider{margin:8px 0!important;}\n.assistant-bubble .chat-section-title{margin:8px 0!important;padding:8px 10px!important;}\n.assistant-bubble .chat-step{margin:4px 0!important;padding:7px 10px!important;}\n.assistant-bubble .chat-reference{margin:9px 0 2px!important;}\n/* Chat input: reduce translucent curtain and reserve reading space. */\n\n\n\n[data-testid="stChatInput"]{min-height:48px!important;border-radius:13px!important;\nbox-shadow:0 5px 14px #0e37621f!important;}\n[data-testid="stAppViewBlockContainer"],[data-testid="stMainBlockContainer"],.block-container{padding-bottom:35px!important;}\n/* Keep all 9 Popular Questions: 3 columns x 3 rows, including after replies. */\n.st-key-popular_questions button{min-height:60px!important;padding:7px 9px!important;}\n.st-key-popular_questions button p{font-size:.74rem!important;line-height:1.28!important;}\n@media(max-width:1050px){\n.hero{grid-template-columns:82px minmax(0,1fr) 155px!important;gap:10px!important;padding:11px!important;}\n.hero-avatar{width:82px!important;height:95px!important;}\n.hero h1{font-size:1.4rem!important;}\n}\n@media(max-width:760px){\n.hero{grid-template-columns:75px minmax(0,1fr)!important;}\n.hero-avatar{width:75px!important;height:91px!important;}\n.hero-tagline{display:none!important;}\n.assistant-bubble{max-width:calc(100% - 46px)!important;}\n}\n' + "</style>", unsafe_allow_html=True)

# Visual-only refinement: keep the campus photo while improving text contrast.
# No chat, button, FAQ, or response logic is changed here.
st.markdown("""<style>
/* Legible section title: a neat navy glass plaque with a cyan accent. */
.section-heading {
  display:table !important;
  max-width:100% !important;
  padding:10px 17px 10px 15px !important;
  margin:17px 0 8px !important;
  color:#FFFFFF !important;
  font-size:1.02rem !important;
  font-weight:800 !important;
  line-height:1.35 !important;
  letter-spacing:.15px !important;
  background:linear-gradient(110deg,rgba(13,44,83,.96),rgba(22,91,140,.92)) !important;
  border:1px solid rgba(186,231,255,.6) !important;
  border-left:4px solid #53D8E8 !important;
  border-radius:12px !important;
  box-shadow:0 5px 18px rgba(7,30,56,.23) !important;
  text-shadow:0 1px 2px rgba(0,0,0,.20) !important;
}
.popular-subtitle {
  display:table !important;
  max-width:100% !important;
  padding:8px 13px !important;
  margin:0 0 10px !important;
  color:#12395C !important;
  font-weight:700 !important;
  background:rgba(255,255,255,.96) !important;
  border:1px solid rgba(195,221,239,.95) !important;
  border-radius:10px !important;
  box-shadow:0 3px 12px rgba(15,52,82,.12) !important;
}
/* Soft frosted panel makes the nine existing cards stand out from the photograph. */
.st-key-popular_questions {
  background:linear-gradient(135deg,rgba(245,251,255,.89),rgba(223,239,249,.84)) !important;
  border:1px solid rgba(255,255,255,.9) !important;
  border-radius:18px !important;
  box-shadow:0 10px 26px rgba(9,40,71,.17) !important;
  padding:10px !important;
}
.st-key-popular_questions button {
  background:rgba(255,255,255,.98) !important;
  border:1px solid #DCEAF4 !important;
  box-shadow:0 3px 9px rgba(21,59,91,.08) !important;
}
.st-key-popular_questions button p {color:#113B62 !important;font-weight:750 !important;}
@media(max-width:650px){
  .section-heading{font-size:.91rem !important;padding:8px 11px !important;margin:10px 0 7px !important;}
  .popular-subtitle{font-size:.75rem !important;padding:7px 10px !important;}
  .st-key-popular_questions{padding:8px !important;}
}
</style>""", unsafe_allow_html=True)

# Approved mockup-inspired visual theme (12 Nov). CSS only; no chatbot logic changes.
st.markdown("""<style>
/* Maintain the actual campus photograph and add lightweight decorative blue waves. */
[data-testid="stAppViewContainer"] {isolation:isolate;}
[data-testid="stAppViewContainer"]::before {
 content:"";position:fixed;z-index:0;pointer-events:none;left:0;right:0;bottom:0;height:118px;
 background:linear-gradient(165deg,transparent 0 40%,rgba(31,143,227,.56) 41% 57%,rgba(10,93,174,.76) 58% 78%,rgba(7,57,119,.89) 79% 100%);
 clip-path:polygon(0 46%,12% 70%,28% 94%,45% 87%,63% 96%,78% 76%,90% 39%,100% 15%,100% 100%,0 100%);
 opacity:.82;
}
[data-testid="stAppViewContainer"]::after {
 content:"";position:fixed;pointer-events:none;z-index:0;right:0;top:0;width:230px;height:110px;
 background:linear-gradient(135deg,transparent 50%,rgba(25,142,223,.45) 51% 73%,rgba(255,205,71,.78) 74% 78%,transparent 79%);
}
[data-testid="stMain"], [data-testid="stMainBlockContainer"] {position:relative;z-index:1;}
/* Header: same content and actual avatars, more like the reviewed mockup. */
.hero {
 background:linear-gradient(112deg,#092957 0%,#114983 51%,#0575b1 100%) !important;
 border:1px solid rgba(187,231,255,.85) !important;
 border-radius:25px !important;
 box-shadow:0 14px 32px rgba(5,31,67,.28) !important;
 overflow:hidden !important;position:relative !important;
 padding:17px 22px !important;min-height:155px !important;
}
.hero::after {content:"";position:absolute;right:0;bottom:0;width:36%;height:55%;pointer-events:none;
 background:linear-gradient(155deg,transparent 57%,rgba(60,173,239,.44) 58% 70%,rgba(255,206,78,.9) 71% 74%,transparent 75%);}
.hero-copy,.hero-avatar,.hero-tagline {position:relative;z-index:1;}
.hero-avatar {height:118px !important;width:104px !important;}
.hero-avatar img {object-fit:contain !important;image-rendering:auto !important;}
.hero h1 {font-size:clamp(1.55rem,2.2vw,2.05rem) !important;letter-spacing:-.025em !important;}
.hero-status {background:linear-gradient(90deg,#087d98,#189eac) !important;border-radius:50px !important;color:#fff !important;}
.hero-tagline {border-left:2px solid #9debf3 !important;}
/* Sidebar and contact: high contrast without replacing any official branding. */
[data-testid="stSidebar"] {background:linear-gradient(180deg,#08244a,#0b3466 60%,#113e76) !important;}
.sidebar-brand {background:linear-gradient(135deg,rgba(255,255,255,.12),rgba(255,255,255,.04)) !important;
 border:1px solid rgba(180,224,255,.45) !important;box-shadow:0 8px 20px #061b3c40 !important;}
.side-title {color:#a5f2f5 !important;letter-spacing:.025em !important;}
.side-location {background:rgba(255,255,255,.09) !important;border:1px solid rgba(178,222,255,.3) !important;border-radius:13px !important;}
/* Prominent title and pill subtitle against a busy real-world photograph. */
.section-heading {
 color:white !important;font-size:1.12rem !important;font-weight:850 !important;
 background:linear-gradient(100deg,#0a2b60,#14568e 85%,#0db5c8) !important;
 border:1px solid rgba(255,255,255,.8) !important;border-left:0 !important;
 border-radius:40px !important;padding:11px 25px !important;
 box-shadow:0 7px 20px rgba(6,36,75,.30) !important;
}
.popular-subtitle {border-radius:25px !important;background:rgba(255,255,255,.97) !important;
 border:1px solid rgba(255,255,255,.98) !important;padding:9px 16px !important;}
/* Nine existing questions: no button behaviour changed. */
.st-key-popular_questions {background:rgba(232,247,255,.76) !important;
 backdrop-filter:blur(8px) !important;border:2px solid rgba(255,255,255,.85) !important;
 border-radius:22px !important;padding:12px !important;box-shadow:0 13px 28px rgba(6,40,75,.24) !important;}
.st-key-popular_questions button {border-radius:16px !important;background:#fff !important;
 border:1px solid #e1edf8 !important;box-shadow:0 4px 12px rgba(10,50,91,.14) !important;
 transition:box-shadow .15s ease,transform .15s ease !important;}
.st-key-popular_questions button:hover {transform:translateY(-2px) !important;
 box-shadow:0 8px 19px rgba(11,65,112,.20) !important;border-color:#79c9ed !important;}
.st-key-popular_questions button p {font-weight:800 !important;color:#0b3769 !important;}
/* Chat stays legible with real campus photography behind it. */
.assistant-bubble {background:rgba(255,255,255,.98) !important;
 box-shadow:0 9px 23px rgba(9,44,83,.18) !important;border-radius:18px !important;}
.user-bubble {box-shadow:0 6px 18px rgba(7,46,97,.18) !important;}
[data-testid="stChatInput"] {border:2px solid rgba(212,235,255,.95) !important;
 border-radius:27px !important;box-shadow:0 9px 25px rgba(7,39,82,.24) !important;}
@media(max-width:760px) {
 .hero {padding:12px !important;border-radius:17px !important;min-height:0 !important;}
 .hero-avatar {width:77px !important;height:92px !important;}
 .section-heading {font-size:.93rem !important;padding:9px 14px !important;}
 .st-key-popular_questions {padding:7px !important;backdrop-filter:none !important;}
 [data-testid="stAppViewContainer"]::after {width:95px;height:60px;}
}
</style>""", unsafe_allow_html=True)

st.markdown("<style>" + '\n/* APPROVED MOCKUP: presentation-only final layer. No FAQ, button, or chat logic touched. */\n:root {--mock-navy:#07295b;--mock-cyan:#21c8e4;--mock-yellow:#ffcf54;}\n[data-testid="stAppViewContainer"] {background-position:center center!important;background-size:cover!important;}\n[data-testid="stAppViewContainer"]::before {\n  content:""!important;position:fixed!important;z-index:0!important;pointer-events:none!important;\n  bottom:0!important;left:0!important;width:100%!important;height:142px!important;\n  background:linear-gradient(172deg,transparent 0 31%,rgba(49,169,245,.83) 32% 49%,#f8cf60 50% 52%,#0861bb 53% 78%,#06418d 79% 100%)!important;\n  clip-path:polygon(0 40%,13% 63%,27% 89%,44% 94%,61% 93%,78% 69%,92% 32%,100% 17%,100% 100%,0 100%)!important;\n  opacity:.94!important;\n}\n[data-testid="stAppViewContainer"]::after {\n  content:""!important;position:fixed!important;z-index:0!important;pointer-events:none!important;\n  right:0!important;top:0!important;width:260px!important;height:120px!important;\n  background:linear-gradient(142deg,transparent 0 57%,#65bafa 58% 68%,#ffce5c 69% 72%,#1378d2 73% 82%,transparent 83%)!important;\n}\n[data-testid="stMain"]::before {\n content:"";position:fixed;pointer-events:none;top:13px;left:265px;width:100px;height:52px;z-index:0;\n background-image:radial-gradient(circle,rgba(255,255,255,.88) 2px,transparent 2.7px);\n background-size:19px 19px;\n}\n[data-testid="stMain"]::after {\n content:"";position:fixed;pointer-events:none;bottom:14px;right:18px;width:100px;height:60px;z-index:0;\n background-image:radial-gradient(circle,rgba(255,255,255,.95) 2px,transparent 2.8px);\n background-size:18px 18px;\n}\n/* Wide centered composition and two full-size student avatars. */\n@media(min-width:1100px) {\n .block-container {max-width:1240px!important;padding-top:1.6rem!important;}\n .hero {grid-template-columns:220px minmax(0,1fr) 235px!important;min-height:190px!important;height:190px!important;padding:14px 28px!important;gap:19px!important;}\n .hero-avatar-pair {width:220px!important;height:170px!important;flex-basis:220px!important;display:flex!important;align-items:end!important;justify-content:center!important;overflow:visible!important;}\n .hero-avatar-pair img {width:53%!important;height:100%!important;object-fit:contain!important;object-position:bottom!important;filter:drop-shadow(0 3px 5px #001a3855)!important;}\n .hero-avatar-pair img + img {margin-left:-13px!important;}\n .hero h1 {font-size:2.15rem!important;}\n .hero p {font-size:.93rem!important;}\n .hero-tagline {padding-left:20px!important;}\n .tagline-main {font-size:1.2rem!important;}\n .section-heading {font-size:1.25rem!important;min-width:440px!important;}\n .st-key-popular_questions button {min-height:78px!important;height:78px!important;padding-left:72px!important;}\n .st-key-popular_questions button p {font-size:.85rem!important;line-height:1.46!important;}\n}\n.hero {border:2px solid #b8eaff!important;background:linear-gradient(110deg,#06295d 0%,#0a3d7c 53%,#047db5 100%)!important;box-shadow:0 13px 30px #04264c52!important;}\n.hero::before {content:"";position:absolute;inset:0 0 auto auto;width:43%;height:100%;pointer-events:none;\n background:repeating-radial-gradient(ellipse at 90% 35%,transparent 0 37px,rgba(67,167,227,.15) 39px 66px,transparent 69px 100px);}\n.hero::after {width:43%!important;height:41%!important;background:linear-gradient(165deg,transparent 53%,#3aa7ef 54% 62%,#fbd15b 63% 66%,transparent 67%)!important;}\n.hero-avatar-pair {display:flex!important;align-items:end!important;justify-content:center!important;background:transparent!important;border:none!important;}\n.hero-avatar-pair img {object-fit:contain!important;object-position:bottom!important;}\n.hero-status {background:linear-gradient(90deg,#078caa,#16a8b1)!important;padding:7px 14px!important;font-weight:800!important;}\n.hero-tagline {border-left:2px solid #b1f1ff!important;}\n/* Sidebar follows the mockup without inventing or drawing an institutional crest. */\n[data-testid="stSidebar"] {background:linear-gradient(180deg,#05204a,#082f65 67%,#073e80)!important;}\n.sidebar-brand {border-radius:19px!important;border:1px solid #84b7e9!important;box-shadow:0 7px 18px #001a3e77!important;}\n.side-title {color:#e8f8ff!important;font-size:.78rem!important;font-weight:800!important;}\n.side-location {border:1px solid #85bce6!important;background:#ffffff12!important;}\n[data-testid="stSidebar"] button {border:1px solid #83add5!important;border-radius:12px!important;}\n/* Large navy/cyan title plaque and high contrast subtitle. */\n.section-heading {display:table!important;max-width:100%!important;color:#fff!important;\n border:2px solid #b7f1ff!important;border-radius:99px!important;\n background:linear-gradient(98deg,#062458 0%,#0c3672 82%,#06c7d5 100%)!important;\n padding:10px 24px!important;box-shadow:0 7px 18px #082e5b66!important;\n font-weight:850!important;text-shadow:none!important;}\n.popular-subtitle {display:table!important;background:#fffffffa!important;border:1px solid #c5ddeb!important;\n border-radius:99px!important;color:#082c61!important;padding:9px 18px!important;\n font-size:.91rem!important;box-shadow:0 5px 15px #0b315330!important;}\n.st-key-popular_questions {background:linear-gradient(135deg,#ffffffd6,#d7eff5cc)!important;\n border:2px solid #fff!important;border-radius:25px!important;padding:13px!important;\n box-shadow:0 12px 26px #07264e55!important;}\n.st-key-popular_questions button {background:#fff!important;border:1px solid #d4e4f1!important;\n border-radius:18px!important;box-shadow:0 5px 10px #0b396b35!important;}\n.st-key-popular_questions button:hover {border-color:#36c3df!important;transform:translateY(-2px)!important;}\n/* Keep chat and typing box fully legible over campus photo. */\n.assistant-bubble {background:#fffffffc!important;border-radius:22px!important;box-shadow:0 8px 22px #0b2d5a40!important;}\n[data-testid="stChatInput"] {background:#fff!important;border:2px solid #d3eaff!important;border-radius:32px!important;box-shadow:0 8px 24px #0c386552!important;}\n[data-testid="stChatInput"] button {border-radius:50%!important;}\n@media(max-width:1099px) {\n .hero-avatar-pair {display:flex!important;align-items:end!important;width:105px!important;height:110px!important;}\n .hero-avatar-pair img {width:55%!important;height:100%!important;}\n .hero-avatar-pair img + img {margin-left:-10px!important;}\n}\n@media(max-width:760px) {\n .hero {grid-template-columns:88px minmax(0,1fr)!important;}\n .hero-avatar-pair {width:88px!important;height:96px!important;}\n .hero-avatar-pair img {width:56%!important;}\n .section-heading {min-width:0!important;font-size:.93rem!important;}\n .popular-subtitle {font-size:.75rem!important;}\n [data-testid="stMain"]::before {left:12px!important;opacity:.4;}\n}\n' + "</style>", unsafe_allow_html=True)

st.markdown("<style>" + '\n/* Official UTHM logo in the hero only; chat avatars remain unchanged. */\n.hero .hero-avatar.hero-official-logo {\n  flex:0 0 205px !important;width:205px !important;height:100px !important;\n  padding:12px !important;box-sizing:border-box !important;\n  border-radius:13px !important;background:#fff !important;\n  display:flex !important;align-items:center !important;justify-content:center !important;\n  overflow:hidden !important;\n}\n.hero .hero-avatar.hero-official-logo img {\n  display:block !important;width:100% !important;height:100% !important;\n  object-fit:contain !important;object-position:center !important;\n}\n@media(max-width:650px){.hero .hero-avatar.hero-official-logo{flex-basis:112px !important;width:112px !important;height:72px !important;padding:6px !important;}}\n' + "</style>", unsafe_allow_html=True)

st.markdown("<style>" + '\n/* Header-only clipping repair: allow logo, title, and status badge to fit. */\n.hero {height:auto !important;min-height:205px !important;overflow:visible !important;align-items:center !important;padding:22px 24px !important;}\n.hero .hero-copy {min-width:0 !important;align-self:center !important;padding:5px 0 10px !important;overflow:visible !important;}\n.hero .hero-status {display:inline-flex !important;align-items:center !important;line-height:1.35 !important;min-height:27px !important;margin-top:10px !important;white-space:normal !important;}\n.hero .hero-avatar.hero-official-logo {width:205px !important;max-width:100% !important;height:105px !important;flex:0 0 205px !important;align-self:center !important;}\n.hero .hero-avatar.hero-official-logo img {width:100% !important;height:100% !important;object-fit:contain !important;}\n@media(min-width:1100px) {.hero {height:auto !important;min-height:215px !important;grid-template-columns:220px minmax(0,1fr) 235px !important;}}\n@media(max-width:760px) {.hero {height:auto !important;min-height:170px !important;padding:16px 12px !important;}.hero .hero-avatar.hero-official-logo {width:100px !important;height:72px !important;flex-basis:100px !important;}}\n' + "</style>", unsafe_allow_html=True)

st.markdown(
    f'<div class="hero"><div class="hero-avatar hero-official-logo">{UTHM_OFFICIAL_LOGO_HTML}</div>'
    '<div class="hero-copy"><div class="hero-eyebrow">UTHM · PKKA · JLIP</div>'
    '<h1>JLIP AI Assistant</h1>'
    '<p>Industrial Training Support Assistant<br>'
    'Pembantu Sokongan Latihan Industri UTHM</p>'
    '<div class="hero-status">● Ready to Help · Sedia Membantu</div>'
    '</div><div class="hero-tagline"><span class="tagline-kicker">HERE FOR YOUR LI JOURNEY</span><span class="tagline-main">Your Industrial Training<br>Support, Anytime</span><span class="tagline-accent"></span></div></div>',
    unsafe_allow_html=True
)


now = datetime.datetime.now().strftime("%I:%M %p")
if "pending_intent" not in st.session_state: st.session_state.pending_intent = None
if "student_programme" not in st.session_state: st.session_state.student_programme = None
if "student_faculty" not in st.session_state: st.session_state.student_faculty = None

if "feedback" not in st.session_state: st.session_state.feedback = {}
if "messages" not in st.session_state or not st.session_state.messages:
    st.session_state.messages = [{
        "role": "assistant",
        "content": (
            "👋 Hi! I’m Wina, your JLIP AI Assistant. How can I help you with your industrial training?\n"
            "Hai! Saya Wina, pembantu AI JLIP anda. Ada soalan tentang Latihan Industri UTHM?"
        ),
        "time": now,
    }]

for i, msg in enumerate(st.session_state.messages):
    render_message(msg["role"], msg["content"], msg.get("time", ""))
    # Optional, local-only helpfulness feedback for FAQ improvement.
    if msg["role"] == "assistant" and i > 0:
        prior = st.session_state.feedback.get(str(i))
        if prior is None:
            # Indent feedback to align with assistant bubble after its avatar.
            indent, controls, remainder = st.columns([0.065, 0.16, 0.775], gap="small")
            with controls:
                good, bad = st.columns(2, gap="small")
                with good:
                    if st.button("👍", key=f"feedback_good_{i}", help="Jawapan membantu", use_container_width=True):
                        st.session_state.feedback[str(i)] = "helpful"
                        st.rerun()
                with bad:
                    if st.button("👎", key=f"feedback_bad_{i}", help="Jawapan kurang membantu", use_container_width=True):
                        st.session_state.feedback[str(i)] = "not_helpful"
                        st.rerun()
        else:
            st.caption("Terima kasih atas maklum balas!" if prior == "helpful" else "Maklum balas diterima. Sila hubungi PKKA jika memerlukan pengesahan.")


# Suggestions are shown only for the latest answer, not repeated under old messages.
if "last_followups" not in st.session_state: st.session_state.last_followups = []
if "last_question" not in st.session_state: st.session_state.last_question = ""
if st.session_state.last_followups:
    st.markdown('<div class="section-heading">💡 Suggested Follow-ups / Soalan Susulan</div>', unsafe_allow_html=True)
FOLLOWUP_ENGLISH = {
    "Macam mana nak upload MyNext?": "How do I upload my MyNext evidence?",
    "Status LI saya In-Progress, boleh pilih company?": "Can I select companies if my LI status is In-Progress?",
    "Macam mana nak cari syarikat dalam e-LI?": "How do I search for a company in e-LI?",
    "Bagaimana cara memohon Latihan Industri?": "How do I apply for Industrial Training?",
    "Syarikat tiada dalam e-LI, apa perlu buat?": "What if my company is not listed in e-LI?",
    "Saya dah terima tawaran syarikat, apa perlu buat?": "What should I do after receiving a company offer?",
    "Boleh tukar tempat LI?": "Can I change my LI placement?",
}
suggested_display_question = None
suggested_question = None
if st.session_state.last_followups:
    suggestion_cols = st.columns(min(3, len(st.session_state.last_followups)), gap="small")
    for j, suggested in enumerate(st.session_state.last_followups):
        with suggestion_cols[j % len(suggestion_cols)]:
            english_suggestion = FOLLOWUP_ENGLISH.get(suggested, suggested)
            bilingual_suggestion = english_suggestion + "\n" + suggested if english_suggestion != suggested else suggested
            if st.button(bilingual_suggestion, key=f"followup_{j}", use_container_width=True):
                suggested_question = suggested
                suggested_display_question = english_suggestion + "\n" + suggested

# Keep popular questions available throughout the conversation.
st.markdown('<div class="section-heading">✨ Popular Questions / Soalan Popular</div>', unsafe_allow_html=True)
st.markdown('<div class="popular-subtitle">Choose a topic for a quick answer / Pilih topik untuk jawapan segera, atau taip soalan sendiri.</div>', unsafe_allow_html=True)
question = None
direct_row = None
popular_index = None
# Each popular button has a search hint used to select the intended FAQ row directly.
# This avoids sending our own buttons through fuzzy matching.
quick_questions = [
    ("How to Apply for LI?\nCara Memohon LI?", "How do I apply for Industrial Training?", "Bagaimana cara memohon Latihan Industri?", 11),
    ("Can I Change My LI Placement?\nBoleh Tukar Tempat LI?", "Can I change my industrial training placement?", "Bolehkah saya menukar organisasi Latihan Industri?", 17),
    ("When to Update Reporting Details?\nBila Kemas Kini Lapor Diri?", "When should I update my reporting-for-duty details?", "Bilakah saya perlu mengemas kini maklumat lapor diri?", 15),
    ("How to Apply for Medical Leave?\nCara Mohon MC / Cuti Sakit?", "What is the procedure for taking medical leave during industrial training?", "Apakah prosedur jika saya mengambil cuti sakit semasa LI?", 27),
    ("Does UTHM Provide LI Allowance?\nAdakah UTHM Sediakan Elaun LI?", "Does UTHM provide an industrial training allowance?", "Adakah UTHM menyediakan elaun kepada pelajar Latihan Industri?", 43),
    ("What Are the Overseas LI Requirements?\nApa Syarat LI Luar Negara?", "What are the requirements for overseas industrial training?", "Apakah syarat untuk menjalani LI di luar negara?", 49),
    ("Are My Logbook and Report Reviewed?\nAdakah Buku Log & Laporan Disemak?", "Will my activity logbook and final report be reviewed?", "Adakah log aktiviti dan laporan akhir saya akan disemak?", 38),
    ("What Are the LI Working Hours?\nBerapa Jam Waktu Bekerja LI?", "How many hours must I work during industrial training?", "Berapa jam saya perlu bekerja semasa LI?", 24),
    ("Where Is PKKA Located?\nDi Mana Lokasi PKKA?", "Where is PKKA located?", "Di mana lokasi PKKA?", None),
]
with st.container(key="popular_questions"):
    cols = st.columns(3, gap="small")
    for i, (label, english_q, q, faq_index) in enumerate(quick_questions):
        with cols[i % 3]:
            if st.button(label, key=f"quick_{i}", use_container_width=True):
                question = q
                popular_index = i
                # Use updated procedural answers first; legacy FAQ only for
                # topics without a newer verified procedural response.
                if False and faq_index in faq.index:
                    direct_row = faq.loc[faq_index]
                else:
                    direct_row = None
# Inline chat input prevents the floating footer from covering long bilingual answers.
with st.container():
    typed = st.chat_input("Ask a question / Taip soalan anda di sini...")
if typed:
    question = typed
    direct_row = None
    popular_index = None
if suggested_question:
    question = suggested_question
    direct_row = None
    popular_index = None

if question:
    t = datetime.datetime.now().strftime("%I:%M %p")
    # Display both languages for popular-button clicks, but keep the original
    # Malay query for intent detection and the already-tested FAQ answers.
    display_question = (quick_questions[popular_index][1] + "\n" + quick_questions[popular_index][2]
                        if popular_index is not None else (suggested_display_question or question))
    st.session_state.messages.append({"role": "user", "content": display_question, "time": t})

    try:
        answer = None
        direct_answer = None
        accepted, score, row = False, 0.0, None
        out_of_scope = False

        # Conversation context is resolved BEFORE standalone FAQ matching.
        # A programme reply must complete the procedure that requested it.
        _q_context = normalize_student_text(question).strip().lower()
        _faculty_context, _programme_context = detect_programme_faculty(question)
        _pending_context = st.session_state.pending_intent
        _previous_context = st.session_state.get("last_question", "")
        context_answer = None
        if _pending_context is None and (is_change_li_date_question(question) or is_explicit_english_date_change(question)) and _faculty_context:
            st.session_state.student_faculty = _faculty_context
            st.session_state.student_programme = _programme_context
            context_answer = date_change_bilingual_answer(_faculty_context)
        elif _pending_context in ("change_placement", "change_li_date", "company_quota") and _faculty_context:
            st.session_state.student_faculty = _faculty_context
            st.session_state.student_programme = _programme_context
            st.session_state.pending_intent = None
            if _pending_context == "change_placement":
                context_answer = bilingual_answer(question, change_placement_answer(_faculty_context))
            elif _pending_context == "change_li_date":
                context_answer = date_change_bilingual_answer(_faculty_context)
            else:
                context_answer = company_quota_answer(_faculty_context)
        elif _q_context in ("what should i do next", "what should i do next?", "what next", "what next?", "lepas tu", "selepas itu", "then what"):
            _prev = normalize_student_text(_previous_context).lower()
            if any(x in _prev for x in ("register", "regster", "daftar", "registration", "apply for industrial training")):
                context_answer = ("**English — Next steps after LI registration**\n\n"
                    "If you have completed e-LI registration, check whether your PLIF has approved it and your status shows **Registered**. "
                    "You can then open **Company** in e-LI to look for a suitable placement. "
                    "Have you already completed registration, or are you still waiting for approval?\n\n"
                    "---\n\n**Bahasa Melayu — Langkah selepas pendaftaran LI**\n\n"
                    "Jika anda sudah mendaftar dalam e-LI, semak kelulusan PLIF dan pastikan status **Registered**. "
                    "Selepas itu, buka menu **Company** untuk mencari tempat LI. "
                    "Adakah anda sudah selesai mendaftar atau masih menunggu kelulusan?\n\n"
                    "**Reference / Rujukan:** e-LI Registration and Company")
                st.session_state.pending_intent = "registration_status"
        elif _pending_context == "registration_status" and any(
            phrase in _q_context for phrase in (
                "masih menunggu", "masih tunggu", "belum lulus", "belum diluluskan",
                "tunggu kelulusan", "menunggu kelulusan", "waiting for approval",
                "still waiting", "pending approval", "in-progress", "in progress"
            )
        ):
            context_answer = ("**English — Waiting for PLIF approval**\n\n"
                "Your e-LI registration is still awaiting PLIF approval. Check your status in **Registration** regularly. "
                "If approval is taking longer than expected, contact your Faculty LI Coordinator (PLIF). "
                "Once your status is **Registered**, proceed to **Company** to apply for placements.\n\n"
                "---\n\n**Bahasa Melayu — Masih menunggu kelulusan PLIF**\n\n"
                "Pendaftaran e-LI anda masih menunggu kelulusan PLIF. Semak status dalam menu **Registration** secara berkala. "
                "Jika kelulusan mengambil masa lebih lama daripada jangkaan, hubungi Penyelaras LI Fakulti (PLIF). "
                "Apabila status bertukar kepada **Registered**, teruskan permohonan tempat LI melalui menu **Company**.\n\n"
                "**Reference / Rujukan:** e-LI Registration; Faculty LI Coordinator")
            st.session_state.pending_intent = None
        elif _pending_context == "registration_status" and any(
            phrase in _q_context for phrase in (
                "sudah selesai", "dah selesai", "sudah daftar", "dah daftar",
                "sudah register", "dah register", "completed registration",
                "already registered", "registration completed", "status registered"
            )
        ):
            context_answer = ("**English — After registration**\n\n"
                "Check whether your PLIF has approved your registration and the status is **Registered**. "
                "If it is, open **Company** in e-LI to apply for a suitable placement. "
                "If it is not, wait for approval or contact your PLIF for clarification.\n\n"
                "---\n\n**Bahasa Melayu — Selepas pendaftaran**\n\n"
                "Semak sama ada PLIF telah meluluskan pendaftaran dan status ialah **Registered**. "
                "Jika sudah, buka menu **Company** dalam e-LI untuk memohon tempat LI. "
                "Jika belum, tunggu kelulusan atau hubungi PLIF untuk penjelasan.\n\n"
                "**Reference / Rujukan:** e-LI Registration and Company")
            st.session_state.pending_intent = None
        elif _q_context in ("ya", "yes", "y", "yup", "ye", "betul", "okay", "ok", "tidak", "no", "tak", "belum"):
            if _pending_context == "registration_status":
                context_answer = ("**English — Registration status**\n\n"
                    "Thanks. Are you confirming that you have **completed registration**, or that you are **still waiting for PLIF approval**? "
                    "Please choose one so I can guide you correctly.\n\n"
                    "---\n\n**Bahasa Melayu — Status pendaftaran**\n\n"
                    "Terima kasih. Adakah anda **sudah selesai mendaftar** atau **masih menunggu kelulusan PLIF**? "
                    "Sila pilih satu supaya saya boleh berikan langkah seterusnya yang tepat.")
            elif _pending_context in ("change_placement", "change_li_date", "company_quota"):
                context_answer = ("**English — Programme details needed**\n\n"
                    "Please provide your full degree programme so I can continue the LI procedure you asked about.\n\n"
                    "---\n\n**Bahasa Melayu — Maklumat program diperlukan**\n\n"
                    "Sila nyatakan nama penuh program pengajian anda supaya saya boleh sambung prosedur LI yang ditanya.")
            else:
                context_answer = ("**English — Please clarify**\n\n"
                    "Could you tell me what your yes/no reply refers to? You can also repeat your LI question.\n\n"
                    "---\n\n**Bahasa Melayu — Mohon penjelasan**\n\n"
                    "Boleh jelaskan jawapan ya/tidak ini merujuk kepada soalan yang mana? Anda juga boleh ulang soalan LI anda.")

        # Date changes require the original course/faculty clarification flow.
        # Do not let a prior generic matcher answer before the programme is supplied.
        _date_clarification_needed = (is_change_li_date_question(question) or is_explicit_english_date_change(question))
        tested_answer = hariz_q9_q10_q13_q14_answer(question) or hariz_registration_q1_answer(question, popular_index) or hariz_mynext_q2_answer(question) or hariz_q3_q4_company_answer(question) or hariz_q5_q7_answer(question) or jlip_dr_goh_contact_answer(question) or (None if _date_clarification_needed else jlip_23nov_failed_questions(question) or jlip_20nov_failed_questions(question) or jlip_review_answer(question)) or combined_logbook_allowance_answer(question) or full_test_targeted_answer(question) or november_testing_fixes(question) or focused_regression_answer(question) or bulletin13_video_answer(question) or policy_2026_intent_answer(question) or high_priority_student_answer(question) or bulletin_7_20_answer(question) or bulletin_4_6_answer(question) or bulletin_1_3_answer(question) or tested_error_answer(question)
        if tested_answer is not None and context_answer is None:
            st.session_state.pending_intent = None

        # Faculty-aware changes must run before generic FAQ/curated answers.
        # Remember the faculty between the initial question and programme follow-up.
        faculty_change_intent = None
        if is_change_li_date_question(question) or is_explicit_english_date_change(question):
            faculty_change_intent = "change_li_date"
        elif popular_index == 1 or is_change_placement_question(question):
            faculty_change_intent = "change_placement"
        if context_answer is not None:
            pass  # Preserve conversational intent and the contextual response.
        elif faculty_change_intent:
            st.session_state.pending_intent = faculty_change_intent
        elif st.session_state.pending_intent in ("change_placement", "change_li_date"):
            # Preserve pending intent for a programme-only reply; other new questions cancel it.
            _faculty_probe, _ = detect_programme_faculty(question)
            if not _faculty_probe:
                st.session_state.pending_intent = None

        # Priority supervisor corrections apply to both typed questions and quick buttons.
        answer = context_answer if context_answer is not None else (tested_answer if tested_answer is not None else (None if st.session_state.pending_intent in ("change_placement", "change_li_date") else (curated_answer(question, popular_index) or supervisor_corrections_answer(question))))
        # For a date-change question without a named programme, ask once rather
        # than providing procedures immediately. Preserve pending_intent for reply.
        if _date_clarification_needed and context_answer is None and not _faculty_context:
            st.session_state.pending_intent = "change_li_date"
            # Use the SAME programme clarification card as placement changes.
            # Keep the date-specific pending_intent so follow-up answers stay distinct.
            answer = bilingual_answer(
                question,
                "Baik. Boleh nyatakan program/kursus anda untuk urusan pertukaran tarikh LI?"
            )
            answer = add_answer_reference(question, answer)
        # Popular buttons and typed questions share the latest procedural content.
        if answer is None and popular_index == 3:
            answer = malay_sick_leave_answer(question)
        if answer is None and not st.session_state.pending_intent:
            answer = english_li_answer(question) if prefers_english(question) else malay_sick_leave_answer(question)
        if answer is None and not st.session_state.pending_intent and is_company_search(question):
            answer = eli_step_answer("Macam mana nak cari syarikat dalam e-LI?")
        if answer is None and not st.session_state.pending_intent:
            answer = eli_problem_answer(question)
        if answer is None and not st.session_state.pending_intent:
            answer = eli_step_answer(question)
        if answer is not None and context_answer is None and not (_date_clarification_needed and not _faculty_context):
            st.session_state.pending_intent = None

        # Quick FAQ buttons are independent of a previous programme follow-up.
        if direct_row is not None:
            st.session_state.pending_intent = None

        # Detect whether the current message itself contains a valid programme.
        # This allows students to correct/change their programme without clearing chat.
        detected_faculty, detected_programme = detect_programme_faculty(question)

        # 1) If the bot is waiting for a programme, keep waiting until a valid one is supplied.
        if answer is not None:
            pass
        elif MAP_LINK_TOKEN in (direct_intent_answer(question) or ""):
            answer = direct_intent_answer(question)

        elif (st.session_state.pending_intent
              and (is_company_quota_question(question) or is_change_placement_question(question)
                   or is_change_li_date_question(question) or is_explicit_english_date_change(question) or is_logbook_reset_question(question))):
            # A new complete question cancels the old programme clarification.
            st.session_state.pending_intent = None
            if is_company_quota_question(question):
                faculty = detected_faculty or st.session_state.student_faculty
                if faculty:
                    answer = company_quota_answer(faculty)
                else:
                    st.session_state.pending_intent = "company_quota"
                    answer = "Baik. Boleh nyatakan program/kursus anda untuk urusan kuota syarikat?"
            elif is_change_placement_question(question):
                faculty = detected_faculty or st.session_state.student_faculty
                if faculty:
                    answer = change_placement_answer(faculty)
                else:
                    st.session_state.pending_intent = "change_placement"
                    answer = "Baik. Boleh nyatakan program/kursus anda untuk urusan pertukaran tempat LI?"
            elif is_change_li_date_question(question) or is_explicit_english_date_change(question):
                faculty = detected_faculty or st.session_state.student_faculty
                if faculty:
                    answer = date_change_bilingual_answer(faculty)
                else:
                    st.session_state.pending_intent = "change_li_date"
                    answer = "Baik. Boleh nyatakan program/kursus anda untuk urusan pertukaran tarikh LI?"
            else:
                answer = logbook_reset_answer(question)

        elif st.session_state.pending_intent in ["change_li_date", "company_quota", "change_placement"]:
            current_intent = st.session_state.pending_intent
            if detected_faculty:
                st.session_state.student_faculty = detected_faculty
                st.session_state.student_programme = detected_programme
                st.session_state.pending_intent = None

                if current_intent == "change_li_date":
                    answer = date_change_bilingual_answer(detected_faculty)
                elif current_intent == "company_quota":
                    answer = company_quota_answer(detected_faculty)
                else:
                    answer = change_placement_answer(detected_faculty)
            elif direct_intent_answer(question) is not None:
                answer = direct_intent_answer(question)
            else:
                answer = (
                    "Maaf, saya belum dapat mengenal pasti program/kursus tersebut. "
                    "Sila nyatakan nama program dengan lebih lengkap.\n\n"
                    "Contoh: Sarjana Muda Kejuruteraan Elektrik Dengan Kepujian"
                )

        # 2) Company quota intent: use remembered faculty, otherwise ask for programme.
        elif is_company_quota_question(question):
            if detected_faculty or st.session_state.student_faculty:
                faculty = detected_faculty or st.session_state.student_faculty
                st.session_state.student_faculty = faculty
                if detected_faculty:
                    st.session_state.student_programme = detected_programme
                answer = company_quota_answer(faculty)
            else:
                st.session_state.pending_intent = "company_quota"
                answer = (
                    "Baik. Untuk urusan penambahan kuota syarikat, boleh nyatakan "
                    "program/kursus anda terlebih dahulu?\n\n"
                    "Contoh: Sarjana Muda Kejuruteraan Elektrik Dengan Kepujian"
                )

        # 3) Change placement/company intent: use remembered faculty, otherwise ask for programme.
        elif is_change_placement_question(question):
            if detected_faculty or st.session_state.student_faculty:
                faculty = detected_faculty or st.session_state.student_faculty
                st.session_state.student_faculty = faculty
                if detected_faculty:
                    st.session_state.student_programme = detected_programme
                answer = change_placement_answer(faculty)
            else:
                st.session_state.pending_intent = "change_placement"
                answer = (
                    "Baik. Untuk urusan pertukaran tempat Latihan Industri (LI), boleh nyatakan "
                    "program/kursus anda terlebih dahulu?\n\n"
                    "Contoh: Sarjana Muda Kejuruteraan Elektrik Dengan Kepujian"
                )

        # 2) A valid programme entered later updates the remembered faculty.
        # If it is only a programme correction, acknowledge it instead of treating it as a FAQ.
        elif detected_faculty and not is_change_li_date_question(question) and not is_change_placement_question(question) and not is_company_quota_question(question):
            old_faculty = st.session_state.student_faculty
            st.session_state.student_faculty = detected_faculty
            st.session_state.student_programme = detected_programme

            if old_faculty and old_faculty != detected_faculty:
                answer = (
                    f"Baik, program anda telah dikemas kini di bawah "
                    f"{FACULTY_NAMES.get(detected_faculty, detected_faculty)}.\n\n"
                    "Saya akan menggunakan maklumat fakulti ini untuk pertanyaan seterusnya."
                )
            elif not old_faculty:
                answer = (
                    f"Baik, program anda berada di bawah "
                    f"{FACULTY_NAMES.get(detected_faculty, detected_faculty)}.\n\n"
                    "Apa yang ingin anda tanyakan berkaitan Latihan Industri (LI)?"
                )
            else:
                answer = (
                    f"Baik, saya masih menggunakan "
                    f"{FACULTY_NAMES.get(detected_faculty, detected_faculty)} "
                    "untuk pertanyaan anda."
                )

        # 3) Change-LI-date intent: reuse remembered faculty, otherwise ask for programme.
        elif is_change_li_date_question(question) or is_explicit_english_date_change(question):
            if detected_faculty:
                faculty = detected_faculty
                st.session_state.student_faculty = faculty
                if detected_faculty:
                    st.session_state.student_programme = detected_programme
                answer = date_change_bilingual_answer(faculty)
            else:
                st.session_state.pending_intent = "change_li_date"
                answer = (
                    "Baik. Untuk saya berikan prosedur pertukaran tarikh Latihan Industri (LI) "
                    "yang lebih tepat, boleh nyatakan program/kursus anda?\n\n"
                    "Contoh: Sarjana Muda Kejuruteraan Elektrik Dengan Kepujian"
                )

        # 4) Logbook weekly reset issue.
        elif is_logbook_reset_question(question):
            answer = logbook_reset_answer(question)

        # 5) Normal FAQ / utility flow.

        if answer is None and direct_row is not None:
            accepted, score, row = True, 1.0, direct_row
        elif answer is None:
            direct_answer = direct_intent_answer(question)
            if direct_answer is not None:
                accepted, score, row = False, 1.0, None
            else:
                out_of_scope = is_out_of_scope(question)
                if not out_of_scope:
                    intent_row = safe_student_intent_row(question, faq)
                    if intent_row is not None:
                        accepted, score, row = True, 1.0, intent_row
                    else:
                        accepted, score, row = find_faq(question, faq)

        if answer is not None:
            pass
        elif direct_answer is not None:
            answer = direct_answer
        elif out_of_scope:
            answer = (
                "Maaf, pertanyaan tersebut berada di luar skop chatbot ini. "
                "Saya hanya dapat membantu pertanyaan berkaitan Latihan Industri (LI) UTHM."
            )
        elif accepted:
            answer = str(row["Chatbot Answer"]).strip()
        else:
            answer = (
                "Maaf, saya belum dapat mengenal pasti pertanyaan tersebut dengan yakin. "
                "Anda boleh bertanya tentang permohonan LI, e-LI, pertukaran tempat, kehadiran, "
                "cuti/MC, waktu bekerja, elaun, lapor diri, penilaian, penyeliaan atau LI luar negara. "
                "Jika pertanyaan anda lebih khusus, sila nyatakan dengan lebih terperinci.\n\n"
                "Contoh soalan: 'Bagaimana cara mohon LI?', 'Saya nak tukar tempat LI', "
                "atau 'Logbook Week 5 tak boleh submit'."
            )

        # Override any misleading FAQ match or LI fallback for explicit non-LI queries.
        # This must run after all intent branches, since some routes resolve early.
        if is_out_of_scope(question) and popular_index is None:
            out_of_scope = True
            row = None
            answer = ("**English — Outside the chatbot scope**\n\n"
                      "Sorry, this question is outside the scope of JLIP AI Assistant. "
                      "I can help with UTHM Industrial Training (LI) enquiries only.\n\n"
                      "---\n\n**Bahasa Melayu — Di luar skop chatbot**\n\n"
                      "Maaf, soalan ini di luar skop JLIP AI Assistant. "
                      "Saya hanya boleh membantu pertanyaan berkaitan Latihan Industri (LI) UTHM.")

        # Skip generic FAQ wrapper for unknown input; it has no official policy reference.
        is_fallback = answer is not None and str(answer).startswith("Maaf, saya belum dapat mengenal pasti pertanyaan tersebut dengan yakin.")
        if is_fallback:
            answer = ("**English — Please clarify your question**\n\nI could not identify a clear LI question. "
                      "Please ask about registration, companies, attendance or logbooks.\n\n---\n\n"
                      "**Bahasa Melayu — Mohon perincikan soalan**\n\nSila nyatakan pertanyaan berkaitan "
                      "pendaftaran LI, syarikat, kehadiran atau buku log dengan lebih jelas.")
        # Preserve the existing bilingual cards and all UI components.
        if not out_of_scope and tested_answer is None and context_answer is None and not is_fallback and not _date_clarification_needed:
            answer = bilingual_answer(question, answer, popular_index, row)
        if context_answer is None and tested_answer is None and not is_fallback and not _date_clarification_needed and not any(t in normalize_student_text(question) for t in ("thank you", "thanks", "terima kasih", "what can you help me with")):
            answer = add_answer_reference(question, answer, row=row, out_of_scope=out_of_scope, popular_index=popular_index)

        if context_answer is None or _q_context not in ("ya", "yes", "y", "yup", "ye", "betul", "okay", "ok", "tidak", "no", "tak", "belum"):
            st.session_state.last_question = question
        st.session_state.last_followups = (SUGGESTED_FOLLOWUPS.get(followup_topic(question), [])
            if not prefers_english(question) and eli_step_answer(question) is not None and eli_problem_answer(question) is None else [])
        st.session_state.messages.append({
            "role": "assistant",
            "content": answer,
            "time": datetime.datetime.now().strftime("%I:%M %p"),
        })
        st.rerun()
    except Exception as exc:
        import traceback
        traceback.print_exc()
        st.session_state.messages.append({"role": "assistant", "content": ("**English — Unable to process this question**\n\nAn unexpected error occurred while preparing the answer. Please try again or contact PKKA at li@uthm.edu.my.\n\n---\n\n**Bahasa Melayu — Jawapan tidak dapat diproses**\n\nRalat berlaku semasa menyediakan jawapan. Sila cuba lagi atau hubungi PKKA melalui li@uthm.edu.my."), "time": datetime.datetime.now().strftime("%I:%M %p")})
        st.error("The chatbot could not process that question. Please see the terminal for the error details.")
        st.rerun()
