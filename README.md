# 🤖 JLIP AI Assistant | UTHM Industrial Training FAQ

**Industrial Training Support Assistant** for the **Students Industrial Training Department (JLIP)**, **Career Advancement and Alumni Centre (PKKA)**, **Universiti Tun Hussein Onn Malaysia (UTHM)**.

> 🧪 **Internal Review / User Acceptance Testing (UAT)**  
> This deployment is for PKKA reviewers to verify the accuracy of responses against official sources. It is **not yet an officially approved public information service**.

## 🚀 Live Application

**[Open JLIP AI Assistant](https://jlip-uthm-review.streamlit.app/)**


## 📌 Project Overview

**Problem:** Students often ask repeated questions about industrial training registration, placement, attendance, leave, logbooks and the e-LI system.

**Objective:** Provide accessible bilingual (English / Bahasa Melayu) guidance based on UTHM industrial training information, with references to relevant documents where available.

**Intended users:** UTHM students and PKKA reviewers.

### Key Features

- 🇲🇾 🌐 Bilingual English and Bahasa Melayu responses
- 📚 Frequently asked questions about LI and the e-LI portal
- 🏢 Company selection, placement changes and faculty-specific follow-up
- 📝 MyNext, attendance, leave/MC, e-Logbook and LI documentation
- 🌏 Domestic and overseas LI guidance
- 🔎 Source references and guidance to official e-LI materials
- 📱 Desktop-optimised Streamlit interface; mobile users may need **Desktop Site** for the best layout during review

## 🛠️ System Architecture & Technology

| Component | Technology / Approach |
|---|---|
| Web interface | Python + Streamlit |
| FAQ data | Local Excel workbook (`.xlsx`) |
| Data processing | pandas + openpyxl |
| Answer routing | Python intent rules, programme/faculty matching and FAQ similarity matching |
| Visual assets | Local images in `images/` |
| Hosting | Streamlit Community Cloud |

**Important:** The current deployed version uses local rule-based and FAQ matching. It **does not depend on Gemini API, FAISS, or a live PDF retrieval pipeline** for normal responses. PDF materials included for review are not automatically read at runtime.

## 📁 Repository Structure

```text
jlip-ai-assistant/
├── appmobile.py                       # Streamlit application and answer logic
├── requirements.txt                   # Python dependencies
├── images/
│   ├── avatar.png
│   ├── student_avatar.png
│   ├── jlip_modern_campus_bg.jpg
│   └── uthm_official_header_logo.png
└── rujukan/
    ├── UTHM_LI_Chatbot_FAQ_Dataset_2026_FIXED.xlsx
    └── Lampiran 1 Jadual Pemurnian Garis Panduan 2026.pdf  # Review reference
```

## ▶️ Run Locally

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

Launch the chatbot:

```bash
python -m streamlit run appmobile.py
```

Keep the `images/` and `rujukan/` folders beside `appmobile.py`.

## ✅ Testing & Review

- **92 checklist questions** were reported as passing during local user testing.
- This is a **test result**, not a guarantee that every policy answer is approved or that every possible question is supported.
- PKKA reviewers should check content accuracy, references, bilingual consistency, programme-specific procedures and link validity.
- Any policy updates must be verified against the latest official sources before changing the answer logic.

### Source Priority

1. Official **e-LI Bulletin Board** information
2. Applicable **UTHM Industrial Training Guidelines** and confirmed policy amendments
3. Supplementary **FAQ Excel** entries when the primary sources do not provide a specific answer

**Note:** Items labelled as *cadangan pemurnian* (proposed amendments) must not be presented as already effective policy without confirmation.

## 🔧 Maintenance & Updates

1. Edit the source file `appmobile.py` for approved answer corrections.
2. Check the relevant official reference, and update the FAQ workbook only if needed.
3. Run local regression tests before uploading changes.
4. Commit the approved changes to the `main` branch in GitHub.
5. Streamlit Community Cloud generally redeploys the app when connected repository files change; verify the live result after deployment.

Do **not** upload passwords, API keys, tokens, `.env` files, or personal student records to the repository.

## 📬 Contact

- **PKKA / LI Outbound:** li@uthm.edu.my
- **PKKA / LI Inbound:** inboundli@uthm.edu.my
- **Head of Department, PKKA — Dr. Goh:** wigoh@uthm.edu.my | 07-950 7917

---

*JLIP AI Assistant — UTHM · PKKA · JLIP. Content pending final PKKA review and approval.*
