import html
import io
import os
import re
import smtplib
import time
from email.message import EmailMessage
from functools import lru_cache

import jwt
import pymupdf

from dotenv import load_dotenv
from flask import Flask, Response, g, jsonify, redirect, render_template, request, url_for
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_pinecone import PineconeVectorStore
from pypdf import PdfReader
import jwt

from src.auth import (
    JWT_ALGORITHM,
    ACCESS_TOKEN_EXPIRES_MINUTES,
    clear_auth_cookies,
    create_access_token,
    create_refresh_token,
    decode_token,
    extract_token_from_request,
    generate_reset_code,
    get_optional_current_user,
    hash_password,
    hash_reset_code,
    jwt_required,
    set_auth_cookies,
    validate_email,
    validate_password_strength,
    verify_password,
)
from src.db import (
    create_conversation,
    create_health_note,
    create_password_reset_entry,
    create_user,
    delete_conversation,
    delete_health_note,
    delete_last_assistant_message,
    ensure_db,
    get_conversation_for_user,
    get_conversations,
    get_health_notes,
    get_latest_assistant_message_meta,
    get_messages,
    get_user_by_email,
    get_user_by_id,
    get_user_stats,
    get_user_with_password_by_id,
    save_message,
    update_conversation_meta,
    update_message_feedback,
    update_title,
    update_user_password,
    update_user_profile,
    verify_and_consume_reset_code,
)
from src.helper import download_embedding_model
from src.prompts import (
    CONSULTATION_MODES,
    EMERGENCY_RESPONSE_TEXT,
    STRICT_DOCUMENT_ONLY_FALLBACK,
    build_followup_suggestions,
    build_profile_summary,
    detect_medical_emergency,
    get_mode_instruction,
    system_prompt,
)

load_dotenv()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024  # 6 MB upload cap
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL")

if not PINECONE_API_KEY:
    raise ValueError("PINECONE_API_KEY is not set.")
if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY is not set.")
if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not set.")

os.environ["PINECONE_API_KEY"] = PINECONE_API_KEY
os.environ["GOOGLE_API_KEY"] = GOOGLE_API_KEY

try:
    ensure_db()
except Exception as exc:
    print(f"Warning: deferred DB init ({exc})", flush=True)


@app.before_request
def before_request_ensure_db():
    """Ensure DB schema exists before handling non-static requests."""
    if request.endpoint and request.endpoint != "static":
        ensure_db()


# --------------------------------------------------
# Lazy AI Initialization
# --------------------------------------------------

_model = None


@lru_cache(maxsize=1)
def get_retriever():
    """Initialize and cache the Pinecone medical vector store retriever."""
    embeddings = download_embedding_model()
    index_name = os.getenv("PINECONE_INDEX_NAME", "medical-chatbot")
    docsearch = PineconeVectorStore.from_existing_index(
        index_name=index_name,
        embedding=embeddings,
    )
    return docsearch.as_retriever(
        search_type="similarity",
        search_kwargs={"k": 5},
    )


def get_model():
    """Initialize and cache the Gemini chat model."""
    global _model
    if _model is None:
        model_name = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
        _model = ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=GOOGLE_API_KEY,
            temperature=0,
        )
    return _model


def create_title(text: str) -> str:
    """Create a concise conversation title from the initial prompt."""
    cleaned = re.sub(r"\s+", " ", (text or "").replace("\n", " ")).strip()
    if not cleaned:
        return "New Consultation"
    if len(cleaned) > 48:
        return cleaned[:48].rstrip() + "..."
    return cleaned


def format_docs(docs) -> str:
    """Join retrieved document chunks for LLM grounding."""
    if not docs:
        return "No relevant medical information was found."
    return "\n\n".join(doc.page_content for doc in docs)


def extract_sources(docs) -> list[dict]:
    """Extract readable source citations and excerpts from retrieved documents."""
    sources = []
    seen_snippets = set()
    for idx, doc in enumerate(docs or [], start=1):
        raw_source = str(doc.metadata.get("source") or "Medical Knowledge Base")
        source_name = os.path.basename(raw_source)
        page = doc.metadata.get("page")
        snippet = re.sub(r"\s+", " ", (doc.page_content or "")).strip()
        if len(snippet) > 220:
            snippet = snippet[:220].rstrip() + "..."
        dedup_key = f"{source_name}:{snippet[:80]}"
        if dedup_key in seen_snippets:
            continue
        seen_snippets.add(dedup_key)
        sources.append(
            {
                "id": idx,
                "source": source_name,
                "page": int(page) + 1 if isinstance(page, (int, float)) else None,
                "excerpt": snippet,
            }
        )
    return sources


def send_reset_email(recipient_email: str, code: str) -> bool:
    """Send password reset code via SMTP if configured; return True on delivery."""
    smtp_host = os.getenv("SMTP_HOST")
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASS")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_from = os.getenv("SMTP_FROM", smtp_user or "no-reply@medassist.local")

    if not (smtp_host and smtp_user and smtp_pass):
        return False

    msg = EmailMessage()
    msg["Subject"] = "MedAssist AI — Password Reset Verification Code"
    msg["From"] = smtp_from
    msg["To"] = recipient_email
    msg.set_content(
        f"Hello,\n\n"
        f"Your MedAssist AI password reset verification code is: {code}\n\n"
        f"This code expires in 15 minutes. If you did not request a password reset, "
        f"please ignore this email.\n"
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)
    return True


rag_prompt = ChatPromptTemplate.from_messages(
    [
        ("system", system_prompt),
        (
            "human",
            """{mode_instruction}

{profile_context}

{attachment_section}

Conversation History:
{history}

Current Question:
{input}

Medical Context:
{context}

STRICT GROUNDING & SAFETY RULES:
1. Answer ONLY using facts explicitly supported by the Medical Context above. Do NOT use outside medical knowledge, guesses, or assumptions.
2. If the answer cannot be directly verified from the Medical Context, reply ONLY that the information is not available in the provided medical documents and advise consulting a qualified doctor.
3. NEVER diagnose the user, prescribe medications, or calculate/recommend dosages.
4. If the user describes any possible urgent or emergency symptoms, immediately advise them to go to the nearest hospital emergency department or call emergency services and NOT rely on this chatbot.
5. Remind the user that this information supports—and never replaces—a licensed doctor.""",
        ),
    ]
)


# --------------------------------------------------
# Page Routes
# --------------------------------------------------


@app.route("/")
def landing_page():
    user_payload = get_optional_current_user()
    return render_template("landing.html", is_authenticated=bool(user_payload))


@app.route("/login")
def login_page():
    if get_optional_current_user():
        return redirect(url_for("dashboard_page"))
    return render_template("login.html")


@app.route("/signup")
def signup_page():
    if get_optional_current_user():
        return redirect(url_for("dashboard_page"))
    return render_template("signup.html")


@app.route("/forgot-password")
def forgot_password_page():
    return render_template("forgot_password.html")


@app.route("/dashboard")
@jwt_required
def dashboard_page():
    user = get_user_by_id(g.current_user["id"])
    if not user:
        resp = redirect(url_for("login_page"))
        return clear_auth_cookies(resp)

    conversations = get_conversations(user["id"])
    stats = get_user_stats(user["id"])
    notes = get_health_notes(user["id"])
    return render_template(
        "dashboard.html",
        user=user,
        conversations=conversations,
        modes=CONSULTATION_MODES,
        stats=stats,
        notes=notes,
        jwt_algorithm=JWT_ALGORITHM,
        jwt_expiry_minutes=ACCESS_TOKEN_EXPIRES_MINUTES,
    )


@app.route("/chat", methods=["GET"])
def legacy_chat_redirect():
    return redirect(url_for("dashboard_page"))


# --------------------------------------------------
# JWT Authentication API
# --------------------------------------------------


@app.route("/api/auth/signup", methods=["POST"])
def api_signup():
    data = request.get_json(silent=True) or {}
    full_name = (data.get("full_name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if len(full_name) < 2:
        return jsonify({"success": False, "error": "Please enter your full name (at least 2 characters)."}), 400

    if not validate_email(email):
        return jsonify({"success": False, "error": "Please enter a valid email address."}), 400

    valid_pw, pw_msg = validate_password_strength(password)
    if not valid_pw:
        return jsonify({"success": False, "error": pw_msg}), 400

    if get_user_by_email(email):
        return jsonify({"success": False, "error": "An account with this email already exists."}), 409

    user = create_user(full_name, email, hash_password(password))
    access_token = create_access_token(user)
    refresh_token = create_refresh_token(user)

    resp = jsonify(
        {
            "success": True,
            "message": "Account created successfully.",
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user": user,
        }
    )
    return set_auth_cookies(resp, access_token, refresh_token), 201


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify({"success": False, "error": "Email and password are required."}), 400

    user_row = get_user_by_email(email)
    if not user_row or not verify_password(password, user_row["password_hash"]):
        return jsonify({"success": False, "error": "Invalid email or password."}), 401

    user = get_user_by_id(str(user_row["id"]))
    access_token = create_access_token(user)
    refresh_token = create_refresh_token(user)

    resp = jsonify(
        {
            "success": True,
            "message": "Signed in successfully.",
            "access_token": access_token,
            "refresh_token": refresh_token,
            "user": user,
        }
    )
    return set_auth_cookies(resp, access_token, refresh_token), 200


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    resp = jsonify({"success": True, "message": "Signed out."})
    return clear_auth_cookies(resp), 200


@app.route("/api/auth/refresh", methods=["POST"])
def api_refresh():
    data = request.get_json(silent=True) or {}
    refresh_token = (data.get("refresh_token") or "").strip() or extract_token_from_request("refresh_token")
    if not refresh_token:
        return jsonify({"success": False, "error": "Refresh token missing."}), 401

    try:
        payload = decode_token(refresh_token, expected_type="refresh")
    except jwt.PyJWTError:
        return jsonify({"success": False, "error": "Invalid or expired refresh token."}), 401

    user = get_user_by_id(payload["sub"])
    if not user:
        return jsonify({"success": False, "error": "User not found."}), 401

    new_access_token = create_access_token(user)
    resp = jsonify({"success": True, "access_token": new_access_token, "user": user})
    return set_auth_cookies(resp, new_access_token), 200


@app.route("/api/auth/me", methods=["GET"])
@jwt_required
def api_me():
    user = get_user_by_id(g.current_user["id"])
    if not user:
        return jsonify({"success": False, "error": "User not found."}), 404
    stats = get_user_stats(user["id"])
    return jsonify({"success": True, "user": user, "stats": stats})


@app.route("/api/auth/forgot-password", methods=["POST"])
def api_forgot_password():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()

    if not validate_email(email):
        return jsonify({"success": False, "error": "Please enter a valid email address."}), 400

    user = get_user_by_email(email)
    if not user:
        return jsonify(
            {
                "success": True,
                "message": "If an account exists for that email, a 6-digit verification code has been issued.",
            }
        )

    code = generate_reset_code()
    create_password_reset_entry(str(user["id"]), hash_reset_code(code), ttl_minutes=15)

    email_sent = False
    try:
        email_sent = send_reset_email(email, code)
    except Exception as exc:
        print(f"SMTP reset email error: {exc}", flush=True)

    payload = {
        "success": True,
        "email_sent": email_sent,
        "message": (
            "A 6-digit verification code has been sent to your email."
            if email_sent
            else "Verification code generated (SMTP is not configured in this environment)."
        ),
    }
    if not email_sent:
        payload["dev_reset_code"] = code

    return jsonify(payload), 200


@app.route("/api/auth/reset-password", methods=["POST"])
def api_reset_password():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    code = (data.get("code") or "").strip()
    new_password = data.get("new_password") or ""

    if not validate_email(email):
        return jsonify({"success": False, "error": "Please enter a valid email address."}), 400
    if not code or len(code) != 6:
        return jsonify({"success": False, "error": "Please enter the 6-digit verification code."}), 400

    valid_pw, pw_msg = validate_password_strength(new_password)
    if not valid_pw:
        return jsonify({"success": False, "error": pw_msg}), 400

    user_id = verify_and_consume_reset_code(email, hash_reset_code(code))
    if not user_id:
        return jsonify({"success": False, "error": "Invalid or expired verification code."}), 400

    update_user_password(user_id, hash_password(new_password))
    return jsonify({"success": True, "message": "Password reset successfully. You can now sign in."}), 200


@app.route("/api/auth/change-password", methods=["POST"])
@jwt_required
def api_change_password():
    data = request.get_json(silent=True) or {}
    current_pw = data.get("current_password") or ""
    new_pw = data.get("new_password") or ""

    user_row = get_user_with_password_by_id(g.current_user["id"])
    if not user_row or not verify_password(current_pw, user_row["password_hash"]):
        return jsonify({"success": False, "error": "Current password is incorrect."}), 400

    valid_pw, pw_msg = validate_password_strength(new_pw)
    if not valid_pw:
        return jsonify({"success": False, "error": pw_msg}), 400

    update_user_password(g.current_user["id"], hash_password(new_pw))
    return jsonify({"success": True, "message": "Password updated successfully."}), 200


# --------------------------------------------------
# Profile & Saved Health Notes API
# --------------------------------------------------


@app.route("/api/profile", methods=["GET", "PUT"])
@jwt_required
def api_profile():
    user_id = g.current_user["id"]
    if request.method == "GET":
        user = get_user_by_id(user_id)
        return jsonify({"success": True, "user": user})

    data = request.get_json(silent=True) or {}
    updated = update_user_profile(user_id, data)
    if not updated:
        return jsonify({"success": False, "error": "Unable to update profile."}), 404
    return jsonify({"success": True, "user": updated, "message": "Health profile saved."})


@app.route("/api/notes", methods=["GET", "POST"])
@jwt_required
def api_notes():
    user_id = g.current_user["id"]
    if request.method == "GET":
        return jsonify({"success": True, "notes": get_health_notes(user_id)})

    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    content = (data.get("content") or "").strip()
    category = (data.get("category") or "Saved Answer").strip()

    if not content:
        return jsonify({"success": False, "error": "Note content cannot be empty."}), 400

    note = create_health_note(user_id, title or "Medical Reference", content, category)
    return jsonify({"success": True, "note": note}), 201


@app.route("/api/notes/<note_id>", methods=["DELETE"])
@jwt_required
def api_delete_note(note_id):
    deleted = delete_health_note(note_id, g.current_user["id"])
    if not deleted:
        return jsonify({"success": False, "error": "Note not found."}), 404
    return jsonify({"success": True})


# --------------------------------------------------
# Conversation & Document Upload API
# --------------------------------------------------


@app.route("/new_chat", methods=["POST"])
@jwt_required
def new_chat():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode", "general")
    if mode not in CONSULTATION_MODES:
        mode = "general"

    conversation_id = create_conversation(
        g.current_user["id"],
        title="New Consultation",
        mode=mode,
    )
    return jsonify(
        {
            "success": True,
            "conversation_id": conversation_id,
            "title": "New Consultation",
            "mode": mode,
        }
    )


@app.route("/conversations", methods=["GET"])
@jwt_required
def conversations():
    return jsonify(get_conversations(g.current_user["id"]))


@app.route("/conversation/<conversation_id>", methods=["GET"])
@jwt_required
def get_conversation_route(conversation_id):
    conv = get_conversation_for_user(conversation_id, g.current_user["id"])
    if not conv:
        return jsonify({"success": False, "error": "Conversation not found."}), 404
    messages = get_messages(conversation_id)
    return jsonify({"success": True, "conversation": conv, "messages": messages})


@app.route("/conversation/<conversation_id>", methods=["PATCH"])
@jwt_required
def update_conversation_route(conversation_id):
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    if mode is not None and mode not in CONSULTATION_MODES:
        mode = None

    ok = update_conversation_meta(
        conversation_id,
        g.current_user["id"],
        title=data.get("title"),
        is_pinned=data.get("is_pinned"),
        mode=mode,
    )
    if not ok:
        return jsonify({"success": False, "error": "Conversation not found or no changes provided."}), 404
    return jsonify({"success": True})


@app.route("/conversation/<conversation_id>", methods=["DELETE"])
@jwt_required
def delete_chat(conversation_id):
    deleted = delete_conversation(conversation_id, g.current_user["id"])
    if not deleted:
        return jsonify({"success": False, "error": "Conversation not found."}), 404
    return jsonify({"success": True})


def _markdown_to_pdf_html(text: str) -> str:
    """Convert basic assistant Markdown to safe HTML for PDF rendering."""
    escaped = html.escape(text or "").replace("\r\n", "\n").replace("\r", "\n")
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", escaped)

    html_parts = []
    in_list = False
    for raw_line in escaped.split("\n"):
        line = raw_line.strip()
        bullet = re.match(r"^[-*]\s+(.+)$", line)
        numbered = re.match(r"^\d+\.\s+(.+)$", line)
        if bullet or numbered:
            if not in_list:
                html_parts.append("<ul>")
                in_list = True
            item_text = bullet.group(1) if bullet else numbered.group(1)
            html_parts.append(f"<li>{item_text}</li>")
        else:
            if in_list:
                html_parts.append("</ul>")
                in_list = False
            if line.startswith("### "):
                html_parts.append(f"<h4>{line[4:]}</h4>")
            elif line.startswith("## ") or line.startswith("# "):
                heading_txt = line[3:] if line.startswith("## ") else line[2:]
                html_parts.append(f"<h3>{heading_txt}</h3>")
            elif line:
                html_parts.append(f"<p>{line}</p>")
    if in_list:
        html_parts.append("</ul>")
    return "\n".join(html_parts)


def build_consultation_pdf(conv: dict, messages: list[dict], user: dict | None) -> bytes:
    """Render a multi-page clinical consultation report as PDF bytes using PyMuPDF."""
    mode_label = CONSULTATION_MODES.get(conv.get("mode", "general"), CONSULTATION_MODES["general"])["label"]
    patient_name = html.escape((user or {}).get("full_name") or "Patient")
    title_html = html.escape(conv.get("title") or "Medical Consultation")
    exported_at = time.strftime("%Y-%m-%d %H:%M:%S")

    blocks = [
        """
        <style>
            body { font-family: sans-serif; color: #0f172a; font-size: 10.5pt; line-height: 1.5; }
            .header { border-bottom: 2px solid #1463ff; padding-bottom: 10px; margin-bottom: 14px; }
            .brand { color: #1463ff; font-size: 16pt; font-weight: bold; margin: 0 0 4px 0; }
            .meta { color: #475569; font-size: 9pt; margin: 2px 0; }
            .msg-user { background-color: #eaf1ff; border-left: 3px solid #1463ff; padding: 8px 10px; margin: 10px 0 6px 0; }
            .msg-bot { background-color: #f8fafd; border: 1px solid #cbd5e1; padding: 10px 12px; margin: 4px 0 12px 0; }
            .speaker { font-weight: bold; font-size: 9.5pt; color: #0a4fd8; margin-bottom: 4px; }
            .speaker-bot { font-weight: bold; font-size: 9.5pt; color: #0d9488; margin-bottom: 4px; }
            .sources { font-size: 8.5pt; color: #475569; margin-top: 8px; border-top: 1px solid #e2e8f0; padding-top: 5px; }
            .disclaimer { margin-top: 16px; padding: 9px 10px; background-color: #fef2f2; border: 1px solid #fecaca; color: #991b1b; font-size: 8.5pt; }
            h3, h4 { color: #0f172a; margin: 7px 0 3px 0; font-size: 10.5pt; }
            p { margin: 0 0 5px 0; }
            ul { margin: 3px 0 6px 16px; padding: 0; }
            li { margin-bottom: 3px; }
        </style>
        <div class="header">
            <div class="brand">MedAssist AI — Consultation Report</div>
            <div class="meta"><strong>Title:</strong> """ + title_html + """</div>
            <div class="meta"><strong>Patient:</strong> """ + patient_name + """ &nbsp;|&nbsp; <strong>Mode:</strong> """ + html.escape(mode_label) + """ &nbsp;|&nbsp; <strong>Exported:</strong> """ + html.escape(exported_at) + """</div>
        </div>
        """
    ]

    if not messages:
        blocks.append("<p>No messages recorded in this consultation yet.</p>")
    else:
        for msg in messages:
            if msg["role"] == "user":
                blocks.append(
                    f'<div class="msg-user"><div class="speaker">Patient / User</div>'
                    f'<p>{html.escape(msg["content"])}</p></div>'
                )
            else:
                src_html = ""
                if msg.get("sources"):
                    src_labels = ", ".join(
                        html.escape(s.get("source", "Medical Document"))
                        + (f" (p. {s['page']})" if s.get("page") else "")
                        for s in msg["sources"]
                    )
                    src_html = f'<div class="sources"><strong>Medical Sources:</strong> {src_labels}</div>'
                blocks.append(
                    f'<div class="msg-bot"><div class="speaker-bot">MedAssist AI</div>'
                    f'{_markdown_to_pdf_html(msg["content"])}{src_html}</div>'
                )

    blocks.append(
        '<div class="disclaimer">'
        '<strong>Clinical Disclaimer:</strong> MedAssist AI provides educational information strictly from the '
        'provided medical documents and does not diagnose, prescribe, or replace a qualified doctor. '
        'In any medical emergency, seek immediate hospital care.'
        '</div>'
    )

    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    story = pymupdf.Story(html="\n".join(blocks))
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (36, 36, -36, -36)
    more = True
    page_count = 0
    while more and page_count < 50:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev, None)
        writer.end_page()
        page_count += 1
    writer.close()
    return buf.getvalue()


@app.route("/conversation/<conversation_id>/export", methods=["GET"])
@app.route("/conversation/<conversation_id>/export.pdf", methods=["GET"])
@jwt_required
def export_conversation(conversation_id):
    user_id = g.current_user["id"]
    conv = get_conversation_for_user(conversation_id, user_id)
    if not conv:
        return jsonify({"success": False, "error": "Conversation not found."}), 404

    messages = get_messages(conversation_id)
    user = get_user_by_id(user_id)
    pdf_bytes = build_consultation_pdf(conv, messages, user)
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", conv["title"]).strip("-") or "consultation"

    return Response(
        pdf_bytes,
        mimetype="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_slug[:40]}.pdf"',
            "Cache-Control": "no-cache",
        },
    )


@app.route("/conversation/<conversation_id>/doctor-summary", methods=["GET"])
@jwt_required
def doctor_summary(conversation_id):
    """Generate a structured clinical handoff summary to assist a doctor during a visit."""
    user_id = g.current_user["id"]
    conv = get_conversation_for_user(conversation_id, user_id)
    if not conv:
        return jsonify({"success": False, "error": "Conversation not found."}), 404

    user = get_user_by_id(user_id) or {}
    messages = get_messages(conversation_id)
    user_questions = [m["content"] for m in messages if m["role"] == "user"]
    all_sources = []
    seen_sources = set()
    for m in messages:
        for src in m.get("sources") or []:
            label = f"{src.get('source', 'Medical Document')}" + (
                f" (p. {src['page']})" if src.get("page") else ""
            )
            if label not in seen_sources:
                seen_sources.add(label)
                all_sources.append(label)

    lines = [
        "# CLINICAL VISIT HANDOFF SUMMARY (For Doctor Review)",
        f"Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Consultation Title: {conv['title']}",
        "",
        "## 1. Patient Self-Reported Profile",
        f"- Name: {user.get('full_name') or 'Not provided'}",
        f"- Age / Sex: {user.get('age') if user.get('age') is not None else 'N/A'} / {user.get('biological_sex') or 'N/A'}",
        f"- Blood Group: {user.get('blood_group') or 'N/A'}",
        f"- Known Allergies: {user.get('allergies') or 'None reported'}",
        f"- Chronic Conditions: {user.get('chronic_conditions') or 'None reported'}",
        f"- Current Medications: {user.get('medications') or 'None reported'}",
        "",
        "## 2. Patient Questions & Concerns Discussed",
    ]
    if user_questions:
        for idx, q in enumerate(user_questions, start=1):
            lines.append(f"{idx}. {q}")
    else:
        lines.append("No patient questions recorded yet.")

    lines.extend(["", "## 3. Educational Medical References Reviewed"])
    if all_sources:
        for src_label in all_sources:
            lines.append(f"- {src_label}")
    else:
        lines.append("- None")

    lines.extend(
        [
            "",
            "---",
            "*Note for Clinician: This summary organizes patient-submitted questions and educational medical book lookups. "
            "MedAssist AI does not diagnose or prescribe; clinical judgment rests solely with the attending physician.*",
        ]
    )

    body = "\n".join(lines)
    return jsonify({"success": True, "summary": body, "title": conv["title"]})


@app.route("/api/conversation/<conversation_id>/latest-meta", methods=["GET"])
@jwt_required
def latest_message_meta(conversation_id):
    conv = get_conversation_for_user(conversation_id, g.current_user["id"])
    if not conv:
        return jsonify({"success": False, "error": "Conversation not found."}), 404
    meta = get_latest_assistant_message_meta(conversation_id, g.current_user["id"])
    if not meta:
        return jsonify({"success": True, "meta": None})

    messages = get_messages(conversation_id)
    last_user_q = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
    meta["follow_ups"] = build_followup_suggestions(last_user_q, meta["response_mode"])
    return jsonify({"success": True, "meta": meta})


@app.route("/api/message/<int:message_id>/feedback", methods=["POST"])
@jwt_required
def message_feedback(message_id):
    data = request.get_json(silent=True) or {}
    fb = data.get("feedback")
    if fb not in ("helpful", "not_helpful", None):
        return jsonify({"success": False, "error": "Invalid feedback value."}), 400
    ok = update_message_feedback(message_id, g.current_user["id"], fb)
    if not ok:
        return jsonify({"success": False, "error": "Message not found."}), 404
    return jsonify({"success": True})


@app.route("/api/upload-context", methods=["POST"])
@jwt_required
def upload_context():
    """Extract readable text from an uploaded PDF or TXT file in memory."""
    if "file" not in request.files:
        return jsonify({"success": False, "error": "No file uploaded."}), 400

    uploaded = request.files["file"]
    filename = (uploaded.filename or "").strip()
    if not filename:
        return jsonify({"success": False, "error": "Empty filename."}), 400

    ext = os.path.splitext(filename)[1].lower()
    raw_bytes = uploaded.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        return jsonify({"success": False, "error": "File exceeds 5 MB limit."}), 400

    extracted_text = ""
    try:
        if ext == ".pdf":
            reader = PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages[:15]]
            extracted_text = "\n\n".join(pages).strip()
        elif ext in (".txt", ".md", ".csv", ".log"):
            extracted_text = raw_bytes.decode("utf-8", errors="ignore").strip()
        else:
            return jsonify(
                {"success": False, "error": "Unsupported file type. Upload a PDF, TXT, MD, or CSV file."}
            ), 400
    except Exception as exc:
        return jsonify({"success": False, "error": f"Failed to read file: {exc}"}), 400

    if not extracted_text:
        return jsonify({"success": False, "error": "No readable text found in the uploaded file."}), 400

    max_chars = 12000
    truncated = len(extracted_text) > max_chars
    clean_text = extracted_text[:max_chars]

    return jsonify(
        {
            "success": True,
            "filename": filename,
            "char_count": len(clean_text),
            "truncated": truncated,
            "text": clean_text,
        }
    )


# --------------------------------------------------
# Streaming Medical RAG Chat Endpoint
# --------------------------------------------------


@app.route("/chat", methods=["POST"])
@jwt_required
def chat():
    user_id = g.current_user["id"]
    user_msg = request.form.get("msg", "").strip()
    conversation_id = request.form.get("conversation_id", "").strip()
    mode = request.form.get("mode", "general").strip()
    use_profile = request.form.get("use_profile", "false").lower() == "true"
    attachment_text = request.form.get("attachment_text", "").strip()[:12000]
    attachment_name = request.form.get("attachment_name", "").strip()[:120]
    regenerate = request.form.get("regenerate", "false").lower() == "true"

    if mode not in CONSULTATION_MODES:
        mode = "general"

    if regenerate and conversation_id:
        conv = get_conversation_for_user(conversation_id, user_id)
        if not conv:
            return jsonify({"success": False, "error": "Conversation not found."}), 404
        last_q = delete_last_assistant_message(conversation_id, user_id)
        if not last_q:
            return Response("Nothing to regenerate.", mimetype="text/plain")
        user_msg = last_q
    else:
        if not user_msg:
            return Response("Please enter a question.", mimetype="text/plain")

        if not conversation_id or not get_conversation_for_user(conversation_id, user_id):
            conversation_id = create_conversation(user_id, title="New Consultation", mode=mode)
        else:
            update_conversation_meta(conversation_id, user_id, mode=mode)

        existing_messages = get_messages(conversation_id)
        if len(existing_messages) == 0:
            update_title(conversation_id, create_title(user_msg), user_id=user_id)

        saved_user_content = user_msg
        if attachment_name:
            saved_user_content = f"[Attached: {attachment_name}]\n{user_msg}"
        save_message(conversation_id, "user", saved_user_content, response_mode=mode)

    # 1. Deterministic life-saving emergency triage check BEFORE retrieval or LLM
    emergency_match = detect_medical_emergency(user_msg)
    if emergency_match:
        def generate_emergency():
            yield EMERGENCY_RESPONSE_TEXT
            try:
                save_message(
                    conversation_id,
                    "assistant",
                    EMERGENCY_RESPONSE_TEXT,
                    sources=[],
                    response_mode="emergency",
                )
            except Exception as save_exc:
                print(f"Save emergency message error: {save_exc}", flush=True)

        return Response(
            generate_emergency(),
            mimetype="text/plain; charset=utf-8",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "X-Conversation-Id": conversation_id,
                "X-Emergency-Detected": "true",
            },
        )

    history_messages = get_messages(conversation_id)
    previous_messages = history_messages[:-1]

    history_lines = []
    for msg in previous_messages[-10:]:
        history_lines.append(f"{msg['role'].upper()}: {msg['content']}")
    history_text = "\n".join(history_lines) if history_lines else "No previous conversation."

    # Enrich short follow-up queries with the previous user message for better Pinecone retrieval
    retrieval_query = user_msg
    if len(user_msg.split()) < 6 and previous_messages:
        prev_user_msgs = [m["content"] for m in previous_messages if m["role"] == "user"]
        if prev_user_msgs:
            retrieval_query = f"{prev_user_msgs[-1]} {user_msg}"

    sources = []
    docs = []
    retrieval_failed = False
    min_score = float(os.getenv("MIN_RAG_SIMILARITY", "0.25"))
    try:
        retriever = get_retriever()
        if hasattr(retriever, "vectorstore") and hasattr(retriever.vectorstore, "similarity_search_with_score"):
            scored_docs = retriever.vectorstore.similarity_search_with_score(retrieval_query, k=5)
            docs = [doc for doc, score in scored_docs if score is None or score >= min_score]
        else:
            docs = retriever.invoke(retrieval_query)
        context = format_docs(docs)
        sources = extract_sources(docs)
    except Exception as exc:
        print(f"Pinecone retrieval error: {exc}", flush=True)
        retrieval_failed = True
        context = "No relevant medical information was found."

    # 2. Strict document-only gate: never let the LLM invent answers when documents lack evidence
    if (retrieval_failed or not docs) and not attachment_text:
        def generate_strict_fallback():
            yield STRICT_DOCUMENT_ONLY_FALLBACK
            try:
                save_message(
                    conversation_id,
                    "assistant",
                    STRICT_DOCUMENT_ONLY_FALLBACK,
                    sources=[],
                    response_mode=mode,
                )
            except Exception as save_exc:
                print(f"Save fallback message error: {save_exc}", flush=True)

        return Response(
            generate_strict_fallback(),
            mimetype="text/plain; charset=utf-8",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "X-Conversation-Id": conversation_id,
            },
        )

    mode_instruction = get_mode_instruction(mode)
    profile_context = (
        build_profile_summary(get_user_by_id(user_id))
        if use_profile
        else "Personal health profile context is not enabled for this query."
    )
    attachment_section = (
        f"Attached Patient Document ({attachment_name or 'Clinical Note'}):\n{attachment_text}"
        if attachment_text
        else "No external document attached."
    )

    def generate():
        full_response = ""
        try:
            llm = get_model()
            chain = (
                {
                    "context": lambda _: context,
                    "input": RunnablePassthrough(),
                    "history": lambda _: history_text,
                    "mode_instruction": lambda _: mode_instruction,
                    "profile_context": lambda _: profile_context,
                    "attachment_section": lambda _: attachment_section,
                }
                | rag_prompt
                | llm
                | StrOutputParser()
            )

            for chunk in chain.stream(user_msg):
                if chunk:
                    full_response += chunk
                    yield chunk
                    time.sleep(0.02)

            try:
                save_message(
                    conversation_id,
                    "assistant",
                    full_response,
                    sources=sources,
                    response_mode=mode,
                )
            except Exception as save_exc:
                print(f"Save assistant message error: {save_exc}", flush=True)
        except Exception as exc:
            print(f"Generation error: {exc}", flush=True)
            yield f"Sorry, an error occurred while generating the response: {exc}"

    return Response(
        generate(),
        mimetype="text/plain; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Conversation-Id": conversation_id,
        },
    )


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=False,
        threaded=True,
    )
