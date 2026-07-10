"""
Email alerts for PPE violations (non-blocking).
Configure SENDER_EMAIL, RECEIVER_EMAIL, EMAIL_PASSWORD in .env (same folder as this file).
Optional: SMTP_HOST, SMTP_PORT (auto-detected from sender domain if omitted).
"""
import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders

from paths import ENV_PATH

_ENV_PATH = ENV_PATH
_resolved_smtp_host = None


def _load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(_ENV_PATH)
    except ImportError:
        pass


def is_email_configured():
    """Return True if SMTP sender credentials are set in .env."""
    _load_env()
    return bool(os.getenv("SENDER_EMAIL") and os.getenv("EMAIL_PASSWORD"))


def _try_smtp_login(host, port, sender, passwords):
    """Return None on success, else the last login error."""
    try:
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            return _smtp_login(server, sender, passwords)
    except Exception as e:
        return e


def _resolve_smtp_host():
    """
    Pick SMTP server: .env SMTP_HOST, else probe Gmail then Office 365.
    Google Workspace uses @company.com addresses on smtp.gmail.com (not Office 365).
    """
    global _resolved_smtp_host
    if _resolved_smtp_host:
        return _resolved_smtp_host
    _load_env()
    explicit = (os.getenv("SMTP_HOST") or "").strip()
    if explicit:
        _resolved_smtp_host = explicit
        return _resolved_smtp_host
    sender = (os.getenv("SENDER_EMAIL") or "").lower()
    passwords = _password_candidates()
    if not sender or not passwords:
        _resolved_smtp_host = "smtp.gmail.com"
        return _resolved_smtp_host
    if "@gmail.com" in sender or "@googlemail.com" in sender:
        _resolved_smtp_host = "smtp.gmail.com"
        return _resolved_smtp_host
    # Custom domain: try Google Workspace first, then Microsoft 365
    for host in ("smtp.gmail.com", "smtp.office365.com"):
        if _try_smtp_login(host, 587, sender, passwords) is None:
            _resolved_smtp_host = host
            return _resolved_smtp_host
    _resolved_smtp_host = "smtp.gmail.com"
    return _resolved_smtp_host


def _smtp_settings():
    """Return (host, port) for SMTP."""
    _load_env()
    port_raw = (os.getenv("SMTP_PORT") or "").strip()
    port = int(port_raw) if port_raw.isdigit() else 587
    return _resolve_smtp_host(), port


def _password_candidates():
    """App passwords may be stored with or without spaces."""
    _load_env()
    raw = (os.getenv("EMAIL_PASSWORD") or "").strip()
    if not raw:
        return []
    candidates = [raw]
    compact = raw.replace(" ", "")
    if compact and compact != raw:
        candidates.append(compact)
    return candidates


def _smtp_login(server, sender, password_candidates):
    last_err = None
    for password in password_candidates:
        try:
            server.login(sender, password)
            return None
        except Exception as e:
            last_err = e
    return last_err


def verify_smtp_connection():
    """
    Test SMTP login once at startup.
    Returns (ok: bool, message: str).
    """
    _load_env()
    if not is_email_configured():
        return False, "Email not configured in .env (SENDER_EMAIL, EMAIL_PASSWORD)."
    sender = os.getenv("SENDER_EMAIL")
    passwords = _password_candidates()
    host = _resolve_smtp_host()
    port = int((os.getenv("SMTP_PORT") or "587").strip() or "587")
    err = _try_smtp_login(host, port, sender, passwords)
    if err is None:
        return True, f"SMTP OK ({host}:{port}, sender {sender})"
    err_text = str(err)
    hint = ""
    if host == "smtp.gmail.com":
        hint = " Use a Google App Password (2-Step Verification). For @company.com on Google Workspace, SMTP is still smtp.gmail.com."
    elif "office365" in host:
        hint = " For Microsoft 365, IT must enable Authenticated SMTP for this mailbox."
    return False, f"SMTP login failed ({host}:{port}): {err_text}.{hint}"


def _email_alert_camera_allowlist():
    """
    Return a set of lowercase camera names/ids allowed to send email, or None for all cameras.
    Reads EMAIL_ALERT_CAMERAS from .env (comma-separated) first, else config.py.
    """
    _load_env()
    raw = (os.getenv("EMAIL_ALERT_CAMERAS") or "").strip()
    if raw:
        items = [x.strip() for x in raw.split(",") if x.strip()]
    else:
        try:
            from config.settings import EMAIL_ALERT_CAMERAS
            items = list(EMAIL_ALERT_CAMERAS or [])
        except ImportError:
            items = []
    if not items:
        return None
    return {x.lower() for x in items}


def camera_sends_email_alerts(camera_id=None, camera_name=None, camera_record=None):
    """True when this camera is allowed to trigger violation emails."""
    if camera_record is not None and camera_record.get("email_alerts") is False:
        return False
    if camera_id and camera_record is None:
        try:
            from services import camera_policies as cam_policies
            cam = cam_policies.get_camera(camera_id)
            if cam and cam.get("email_alerts") is False:
                return False
        except Exception:
            pass
    allowed = _email_alert_camera_allowlist()
    if allowed is None:
        return True
    cid = (camera_id or "").strip().lower()
    cname = (camera_name or "").strip().lower()
    return bool(cid and cid in allowed) or bool(cname and cname in allowed)


def email_alert_camera_filter_label():
    """Human-readable summary of which cameras receive emails."""
    allowed = _email_alert_camera_allowlist()
    if allowed is None:
        return "all cameras"
    return ", ".join(sorted(allowed))


def _resolve_attachment(image_path=None, image_basename=None):
    """
    Load snapshot bytes for email attachment.
    Returns (bytes, filename) or (None, None).
    """
    path = (image_path or "").strip()
    basename = (image_basename or "").strip() or (os.path.basename(path) if path else "")
    if path and os.path.isfile(path):
        with open(path, "rb") as f:
            return f.read(), basename or os.path.basename(path)
    if basename:
        try:
            from services import violations_log as vlog

            disk_path = os.path.join(vlog.VIOLATIONS_DIR, basename)
            if os.path.isfile(disk_path):
                with open(disk_path, "rb") as f:
                    return f.read(), basename
            blob, _mime = vlog.get_violation_image_blob(basename)
            if blob:
                return blob, basename
        except Exception:
            pass
    return None, None


def send_email_alert(
    image_path=None,
    violation_tags=None,
    location=None,
    datetime_str=None,
    camera_name=None,
    camera_id=None,
    area_names=None,
    recipient_name=None,
    company_name=None,
    video_source=None,
    image_basename=None,
    attachment_bytes=None,
    attachment_filename=None,
    to_email=None,
    alert_level=None,
    recipient_role_label=None,
    escalation_note=None,
    ack_url=None,
):
    """
    Send an email with the violation image attached.
    violation_tags: list of strings e.g. ["No Helmet", "No Vest"]
    location: site/location name from Camera Setup.
    datetime_str: violation date & time e.g. "2025-02-12 14:30:45"
    camera_name: display name from Camera Setup.
    camera_id: internal camera id (e.g. cam_f0bc52f9).
    area_names: zone/area label(s) where the violation occurred.
    video_source: optional; kept for backward compatibility, not shown in body by default.
    """
    _load_env()
    sender = os.getenv("SENDER_EMAIL")
    receiver = (to_email or os.getenv("RECEIVER_EMAIL") or "").strip()
    if not sender or not receiver or not _password_candidates():
        if not receiver and to_email is None:
            print("Email skipped: no recipient — assign users in User Assignment")
        else:
            print("Email skipped: missing SENDER_EMAIL, recipient, or EMAIL_PASSWORD in .env")
        return False
    violation_tags = violation_tags or ["PPE violation"]
    category_str = violation_tags[0] if violation_tags else "PPE violation"
    tags_str = ", ".join(violation_tags)
    location_str = (location or "").strip() or "Not specified"
    datetime_display = (datetime_str or "").strip() or "N/A"
    camera_display = (camera_name or "").strip() or (camera_id or "").strip() or "Not specified"
    camera_id_str = (camera_id or "").strip() or "N/A"
    area_str = (area_names or "").strip() or "Not specified"
    recipient = (recipient_name or os.getenv("RECIPIENT_NAME") or "Recipient").strip()
    company = (company_name or os.getenv("COMPANY_NAME") or "Company").strip()
    role_label = (recipient_role_label or "").strip()
    level = int(alert_level) if alert_level else 0
    _ = video_source

    if level > 0 and role_label:
        subject = (
            f"Level {level} — {role_label} | PPE Violation — {category_str} | "
            f"{location_str} | {camera_display}"
        )
    else:
        subject = f"🚨 PPE Violation Alert – {category_str} | {location_str} | {camera_display}"

    escalation_block = ""
    if role_label:
        if level > 0:
            escalation_block = (
                f"You are receiving this alert as the assigned {role_label} "
                f"(Level {level}) for this violation.\n"
            )
        else:
            escalation_block = f"You are receiving this alert as: {role_label}.\n"
        if escalation_note:
            escalation_block += f"{escalation_note}\n"
        escalation_block += "\n"

    message = MIMEMultipart()
    message["From"] = sender
    message["To"] = receiver
    message["Subject"] = subject

    body = (
        f"Dear {recipient},\n\n"
        f"{escalation_block}"
        "A safety violation has been detected by the monitoring system. "
        "Please find the details below:\n\n"
        "Violation Details:\n\n"
        f"Violation type: {tags_str}\n"
        f"Location: {location_str}\n"
        f"Camera: {camera_display}\n"
        f"Camera ID: {camera_id_str}\n"
        f"Area / Zone: {area_str}\n"
        f"Date & Time: {datetime_display}\n"
    )
    if role_label:
        body += f"Alert recipient role: {role_label}\n"
        if level > 0:
            body += f"Escalation level: {level} of 3\n"
    ack_link = (ack_url or "").strip()
    if ack_link:
        body += (
            "\nOpen this violation in the dashboard "
            "(view details and record your response):\n"
            f"{ack_link}\n"
        )
    body += (
        "\nAn image capturing the violation is attached for your reference.\n\n"
        "Kindly review and take necessary corrective action.\n\n"
        "If this alert appears to be incorrect, please inform the system administrator.\n\n"
        "Regards,\n"
        "Safety Monitoring System\n"
        f"{company}"
    )
    message.attach(MIMEText(body, "plain"))
    if attachment_bytes is None:
        attachment_bytes, attachment_filename = _resolve_attachment(
            image_path, image_basename or attachment_filename
        )
    attach_name = (attachment_filename or image_basename or "").strip()
    if not attach_name and image_path:
        attach_name = os.path.basename(image_path)
    if attachment_bytes and attach_name:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(attachment_bytes)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", "attachment", filename=attach_name)
        message.attach(part)
    elif attachment_bytes:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(attachment_bytes)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", "attachment", filename="violation.jpg")
        message.attach(part)
    else:
        print(
            f"WARNING: Email has no snapshot attachment "
            f"(path={image_path!r}, basename={image_basename or attach_name!r})."
        )
    host, port = _smtp_settings()
    try:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            err = _smtp_login(server, sender, _password_candidates())
            if err:
                raise err
            server.sendmail(sender, receiver, message.as_string())
        attach_note = (
            f", attachment {attach_name} ({len(attachment_bytes)} bytes)"
            if attachment_bytes
            else ", no attachment"
        )
        print(
            f"Email alert sent to {receiver} "
            f"({role_label + ', ' if role_label else ''}{camera_display}, "
            f"{datetime_display}{attach_note})."
        )
        return True
    except Exception as e:
        print(f"Failed to send email via {host}:{port}: {e}")
        ok, detail = verify_smtp_connection()
        if not ok:
            print(f"SMTP check: {detail}")
        return False


def is_email_configured():
    """True when SMTP sender credentials are present in .env."""
    _load_env()
    sender = (os.getenv("SENDER_EMAIL") or "").strip()
    password = (os.getenv("EMAIL_PASSWORD") or "").strip()
    return bool(sender and password)


def send_html_email(receiver, subject, html_body, text_body=None):
    """Send a plain HTML email (no violation attachment). Returns (ok, error_message)."""
    _load_env()
    sender = (os.getenv("SENDER_EMAIL") or "").strip()
    if not sender:
        msg = "SENDER_EMAIL not set in .env"
        print(f"WARNING: {msg}")
        return False, msg
    receiver = (receiver or "").strip()
    if not receiver:
        return False, "Recipient email is empty"
    message = MIMEMultipart("alternative")
    message["From"] = sender
    message["To"] = receiver
    message["Subject"] = subject or "PPE Detection"
    plain = text_body or "Please view this message in an HTML-capable email client."
    message.attach(MIMEText(plain, "plain", "utf-8"))
    message.attach(MIMEText(html_body or "", "html", "utf-8"))
    host, port = _smtp_settings()
    try:
        with smtplib.SMTP(host, port, timeout=30) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            err = _smtp_login(server, sender, _password_candidates())
            if err:
                raise err
            server.sendmail(sender, receiver, message.as_string())
        print(f"Email sent to {receiver}: {subject}")
        return True, ""
    except Exception as e:
        msg = f"Failed to send email via {host}:{port}: {e}"
        print(msg)
        return False, str(e)
