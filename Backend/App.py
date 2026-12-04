import os
import random
import smtplib
from datetime import datetime
from email.message import EmailMessage
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

# Load environment variables from .env file (for local development)
# On Render, environment variables set in the dashboard are automatically loaded
load_dotenv()

# Serve static frontend files from the "public" directory
app = Flask(__name__, static_folder="public", static_url_path="")
CORS(app)


def get_mail_config() -> tuple[str, str, str]:
    """Fetches and validates Gmail SMTP settings from environment variables."""
    sender_gmail = os.getenv("SENDER_GMAIL", "").strip()
    gmail_app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip().replace(" ", "")
    recipient_email = os.getenv("RECIPIENT_EMAIL", "laluprasad7373@gmail.com").strip()
    return sender_gmail, gmail_app_password, recipient_email


def generate_reference_number() -> str:
    """Generates a unique Hamza Rehab complaint reference ID."""
    date_part = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d")
    random_part = random.randint(1000, 9999)
    return f"HR-{date_part}-{random_part}"


def compose_and_send_email(data: dict, reference_number: str, submitted_at: str) -> None:
    """Composes plain-text + HTML complaint report and sends via Gmail SMTP."""
    sender_gmail, gmail_app_password, recipient_email = get_mail_config()

    if not sender_gmail or not gmail_app_password:
        raise RuntimeError(
            "Missing SENDER_GMAIL or GMAIL_APP_PASSWORD in .env / Render Environment Variables."
        )

    patient_name = data["patientName"]
    room_number = data["roomNumber"]
    patient_phone = str(data.get("patientPhone", "")).strip() or "Not provided"
    patient_email = str(data.get("patientEmail", "")).strip()
    display_email = patient_email if patient_email else "Not provided"
    category = data["category"]
    specific_complaint = data["specificComplaint"]
    description = str(data.get("description", "")).strip() or "No additional description provided."
    priority = str(data.get("priority", "")).strip() or "Not specified"

    subject = f"New Hospital Patient Complaint – {room_number}"

    # Plain-text email body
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

    # Clean, structured HTML email body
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
          <tr><td style="padding: 8px 0; font-weight: bold;">Priority Level:</td><td><strong>{priority}</strong></td></tr>
          <tr><td style="padding: 8px 0; font-weight: bold;">Submitted On:</td><td>{submitted_at}</td></tr>
        </table>
        <div style="margin-top: 18px; padding: 14px 16px; background-color: #f3f8ff; border-left: 4px solid #0b3d91; border-radius: 6px;">
          <strong style="color: #0b3d91;">Complaint Description:</strong>
          <p style="margin: 8px 0 0; white-space: pre-wrap; line-height: 1.5;">{description}</p>
        </div>
      </div>
    </div>
    """

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Hamza Rehab Portal <{sender_gmail}>"
    msg["To"] = recipient_email
    if patient_email and "@" in patient_email:
        msg["Reply-To"] = patient_email
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    # Connect to Gmail SMTP over SSL (port 465) with a 15s timeout so Render workers don't hang
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
        smtp.login(sender_gmail, gmail_app_password)
        smtp.send_message(msg)


@app.errorhandler(Exception)
def handle_unexpected_error(err):
    """Ensures Flask always returns JSON instead of an HTML error page."""
    return jsonify({
        "success": False,
        "message": f"Server error: {str(err)}",
    }), 500


@app.route("/")
def serve_index():
    """Serves the Hamza Rehab frontend."""
    return send_from_directory(app.static_folder, "index.html")


@app.route("/api/health", methods=["GET"])
def health_check():
    """Health check endpoint for Render."""
    sender_gmail, gmail_app_password, recipient_email = get_mail_config()
    return jsonify({
        "status": "ok",
        "emailConfigured": bool(sender_gmail and gmail_app_password),
        "recipient": recipient_email,
    }), 200


@app.route("/api/submit-complaint", methods=["POST"])
def submit_complaint():
    """Validates complaint payload, composes email, and delivers to recipient."""
    data = request.get_json(silent=True) or {}

    # Only these 4 fields are required; patientPhone, patientEmail, description, and priority are optional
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
            "message": "Gmail authentication failed. Verify SENDER_GMAIL and your 16-character GMAIL_APP_PASSWORD in .env.",
        }), 500
    except Exception as exc:
        print(f"Email delivery failed: {exc}")
        return jsonify({
            "success": False,
            "message": f"Failed to send complaint email: {str(exc)}",
        }), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    app.run(host="0.0.0.0", port=port)