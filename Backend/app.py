import os
import random
import smtplib
import socket
import urllib.error
import urllib.request
import json
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

# Load .env for local testing; Render automatically injects Dashboard Environment Variables
load_dotenv()

# Resolve paths reliably on Render regardless of working directory
BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
STATIC_FOLDER = str(PUBLIC_DIR) if PUBLIC_DIR.exists() else str(BASE_DIR)

app = Flask(__name__, static_folder=STATIC_FOLDER, static_url_path="")
CORS(app, resources={r"/api/*": {"origins": "*"}})

def get_mail_config() -> tuple[str, str, str, str]:
    """Fetches email credentials from Render Environment Variables or .env."""
    sender_gmail = os.getenv("SENDER_GMAIL", "").strip()
    gmail_app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip().replace(" ", "")
    recipient_email = os.getenv("RECIPIENT_EMAIL", "laluprasad7373@gmail.com").strip()
    resend_api_key = os.getenv("RESEND_API_KEY", "").strip()
    return sender_gmail, gmail_app_password, recipient_email, resend_api_key


def generate_reference_number() -> str:
    """Generates a unique reference ID like HR-20261204-4821."""
    now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
    date_part = now_ist.strftime("%Y%m%d")
    rand_part = random.randint(1000, 9999)
    return f"HR-{date_part}-{rand_part}"


def deliver_via_resend_https(
    resend_api_key: str,
    recipient_email: str,
    subject: str,
    html_body: str,
    plain_body: str,
    reply_to: str = "",
) -> None:
    """
    Sends email over HTTPS (port 443) via Resend API.
    Works 100% on Render Free Tier where outbound SMTP ports 465/587 are blocked.
    """
    payload = {
        "from": "Hamza Rehab Portal <onboarding@resend.dev>",
        "to": [recipient_email],
        "subject": subject,
        "html": html_body,
        "text": plain_body,
    }
    if reply_to and "@" in reply_to:
        payload["reply_to"] = reply_to

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {resend_api_key}",
            "Content-Type": "application/json",
            "User-Agent": "HamzaRehabPortal/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            if resp.status not in (200, 201):
                raise RuntimeError(f"Resend API returned HTTP {resp.status}")
    except urllib.error.HTTPError as e:
        err_detail = e.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Resend HTTP {e.code}: {err_detail}") from e


def deliver_via_gmail_ipv4(msg: EmailMessage, sender_gmail: str, gmail_app_password: str) -> None:
    """
    Sends email via Gmail SMTP forcing IPv4 resolution to prevent [Errno 101] IPv6 errors.
    """
    ipv4_addr = socket.gethostbyname("smtp.gmail.com")
    try:
        with smtplib.SMTP_SSL(ipv4_addr, 465, timeout=15) as smtp:
            smtp.ehlo("smtp.gmail.com")
            smtp.login(sender_gmail, gmail_app_password)
            smtp.send_message(msg)
    except (socket.timeout, OSError, smtplib.SMTPServerDisconnected):
        with smtplib.SMTP(ipv4_addr, 587, timeout=15) as smtp:
            smtp.ehlo("smtp.gmail.com")
            smtp.starttls()
            smtp.ehlo("smtp.gmail.com")
            smtp.login(sender_gmail, gmail_app_password)
            smtp.send_message(msg)


def compose_and_send_email(data: dict, reference_number: str, submitted_at: str) -> None:
    """Composes plain-text + HTML complaint report and sends it via HTTPS API or Gmail SMTP."""
    sender_gmail, gmail_app_password, recipient_email, resend_api_key = get_mail_config()

    if not resend_api_key and (not sender_gmail or not gmail_app_password):
        raise RuntimeError(
            "Missing email credentials in Render Environment Variables (set RESEND_API_KEY or SENDER_GMAIL + GMAIL_APP_PASSWORD)."
        )

    patient_name = str(data["patientName"]).strip()
    room_number = str(data["roomNumber"]).strip()
    patient_phone = str(data.get("patientPhone", "")).strip() or "Not provided"
    patient_email = str(data.get("patientEmail", "")).strip()
    display_email = patient_email if patient_email else "Not provided"
    category = str(data["category"]).strip()
    specific_complaint = str(data["specificComplaint"]).strip()
    description = str(data.get("description", "")).strip() or "No additional description provided."
    priority = str(data.get("priority", "")).strip() or "Not specified"

    subject = f"New Hospital Patient Complaint – {room_number}"

    plain_body = f"""HAMZA REHAB - NEW PATIENT COMPLAINT REPORT
==================================================
Reference Number  : {reference_number}
Patient Name      : {patient_name}
Room Number       : {room_number}
Phone Number      : {patient_phone}
Email Address     : {display_email}
Complaint Category: {category}
Specific Issue    : {specific_complaint}
Priority Level    : {priority}
Date & Time       : {submitted_at}

Complaint Description:
--------------------------------------------------
{description}
==================================================
"""

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 620px; margin: 0 auto; border: 1px solid #c5dcf8; border-radius: 12px; overflow: hidden;">
      <div style="background-color: #0b3d91; color: #ffffff; padding: 20px 24px;">
        <h2 style="margin: 0; font-size: 20px;">Hamza Rehab – Patient Complaint Report</h2>
        <p style="margin: 6px 0 0; font-size: 13px; color: #cfe2ff;">Reference ID: <strong>{reference_number}</strong></p>
      </div>
      <div style="padding: 24px; background-color: #ffffff; color: #0f172a;">
        <table style="width: 100%; border-collapse: collapse; font-size: 15px;">
          <tr><td style="padding: 8px 0; font-weight: bold; width: 175px;">Patient Name:</td><td>{patient_name}</td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Room Number:</td><td>{room_number}</td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Phone Number:</td><td>{patient_phone}</td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Email Address:</td><td>{display_email}</td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Category:</td><td>{category}</td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Specific Issue:</td><td>{specific_complaint}</td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Priority Level:</td><td>{priority}</td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Submitted At:</td><td>{submitted_at}</td></tr>
        </table>
        <div style="margin-top: 18px; padding: 14px; background-color: #f3f8ff; border-left: 4px solid #1d63dc; border-radius: 6px;">
          <p style="margin: 0 0 6px; font-weight: bold; color: #0b3d91;">Complaint Description:</p>
          <p style="margin: 0; white-space: pre-wrap;">{description}</p>
        </div>
      </div>
    </div>
    """

    # Prefer HTTPS API on Render Free Tier (bypasses Render's outbound SMTP block)
    if resend_api_key:
        deliver_via_resend_https(
            resend_api_key=resend_api_key,
            recipient_email=recipient_email,
            subject=subject,
            html_body=html_body,
            plain_body=plain_body,
            reply_to=patient_email,
        )
        return

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Hamza Rehab Portal <{sender_gmail}>"
    msg["To"] = recipient_email
    if patient_email and "@" in patient_email:
        msg["Reply-To"] = patient_email
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    deliver_via_gmail_ipv4(msg, sender_gmail, gmail_app_password)


@app.errorhandler(Exception)
def handle_unexpected_error(err):
    """Guarantees JSON responses on all server errors so frontend JSON parsing never fails."""
    return jsonify({
        "success": False,
        "message": f"Server error: {str(err)}",
    }), 500


@app.route("/")
def serve_index():
    """Serves index.html from public/ or the root project directory."""
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    """Render health check endpoint."""
    sender_gmail, gmail_app_password, recipient_email, resend_api_key = get_mail_config()
    return jsonify({
        "status": "ok",
        "emailConfigured": bool(resend_api_key or (sender_gmail and gmail_app_password)),
        "method": "resend-https" if resend_api_key else "gmail-smtp",
        "recipient": recipient_email,
    }), 200


@app.route("/api/submit-complaint", methods=["POST"])
def submit_complaint():
    """Validates only the 4 required fields, composes email, and sends via Gmail."""
    data = request.get_json(silent=True) or {}

    required_fields = [
        "patientName",
        "roomNumber",
        "category",
        "specificComplaint",
    ]

    for field in required_fields:
        if not str(data.get(field, "")).strip():
            return jsonify({"success": False, "message": f"Missing required field: {field}"}), 400

    reference_number = generate_reference_number()
    submitted_at = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %I:%M:%S %p IST")

    try:
        compose_and_send_email(data, reference_number, submitted_at)
        return jsonify({
            "success": True,
            "referenceNumber": reference_number,
            "submittedAt": submitted_at,
            "message": "Your complaint has been submitted successfully. Thank you for your feedback.",
        }), 200
    except smtplib.SMTPAuthenticationError:
        return jsonify({
            "success": False,
            "message": "Gmail authentication failed. Check SENDER_GMAIL and 16-character GMAIL_APP_PASSWORD in Render.",
        }), 500
    except Exception as exc:
        print(f"Email delivery failed: {exc}", flush=True)
        return jsonify({
            "success": False,
            "message": f"Failed to send complaint email: {str(exc)}",
        }), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
