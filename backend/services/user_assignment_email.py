"""Welcome / assignment email when a user is added in User Assignment."""
import html
import os

from paths import ENV_PATH
from services import email_alert
from services.user_scope import ROLE_LABELS


def _load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_PATH)
    except ImportError:
        pass


def dashboard_base_url():
    _load_env()
    return (os.getenv("DASHBOARD_BASE_URL") or "http://127.0.0.1:5000").rstrip("/")


def _scope_description(user):
    role = (user.get("role") or "").strip()
    label = ROLE_LABELS.get(role, role.replace("_", " ").title())
    scope_label = (user.get("scope_label") or "").strip()
    if user.get("full_access") or role == "system_admin":
        return f"You're assigned as <strong>{html.escape(label)}</strong> with access to <strong>all sites</strong>."
    if scope_label and scope_label != "—":
        return (
            f"You're assigned as <strong>{html.escape(label)}</strong>. "
            f"Assigned scope: <strong>{html.escape(scope_label)}</strong>."
        )
    return f"You're assigned as <strong>{html.escape(label)}</strong>."


def build_assignment_email_html(user, temporary_password):
    name = html.escape((user.get("name") or user.get("username") or "User").strip())
    email = html.escape((user.get("email") or "").strip())
    login_url = html.escape(dashboard_base_url() + "/login")
    temp = html.escape(temporary_password or "")
    body_intro = _scope_description(user)

    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:24px;background:#f3f4f6;font-family:Segoe UI,system-ui,sans-serif;color:#111827;">
  <div style="max-width:640px;margin:0 auto;background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;overflow:hidden;">
    <div style="background:#0f172a;color:#ffffff;padding:18px 24px;font-size:20px;font-weight:700;">
      PPE Detection
    </div>
    <div style="padding:24px;font-size:15px;line-height:1.6;">
      <p style="margin:0 0 16px;">Hello {name},</p>
      <p style="margin:0 0 20px;">{body_intro}</p>
      <div style="background:#f3f4f6;border-radius:10px;padding:16px 18px;margin:0 0 20px;">
        <div style="font-size:13px;color:#6b7280;margin-bottom:8px;">This is your temporary password</div>
        <div style="font-size:22px;font-weight:700;letter-spacing:0.04em;color:#111827;word-break:break-all;">{temp}</div>
      </div>
      <p style="margin:0 0 12px;">Login link: <a href="{login_url}" style="color:#2563eb;">{login_url}</a></p>
      <p style="margin:0 0 20px;">After logging in, you must set a strong new password (8+ characters with uppercase, lowercase, a number, and a special character) before you can access the dashboard.</p>
      <p style="margin:0;color:#374151;">Registered email: <a href="mailto:{email}" style="color:#2563eb;">{email}</a></p>
    </div>
  </div>
</body>
</html>"""


def send_user_assignment_email(user, temporary_password):
    """Send assignment welcome email. Returns (sent, error_message)."""
    to_email = (user.get("email") or "").strip()
    if not to_email:
        return False, "User has no email address"
    if not email_alert.is_email_configured():
        msg = "SENDER_EMAIL or EMAIL_PASSWORD missing in .env"
        print(f"Assignment email skipped: {msg}")
        return False, msg
    name = (user.get("name") or user.get("username") or "User").strip()
    subject = f"PPE Detection - account assigned for {name}"
    html_body = build_assignment_email_html(user, temporary_password)
    text_body = (
        f"Hello {name},\n\n"
        f"You have been assigned to the PPE Detection system.\n\n"
        f"Temporary password: {temporary_password}\n"
        f"Login: {dashboard_base_url()}/login\n\n"
        "After your first login you must set a new password.\n"
        f"Registered email: {to_email}\n"
    )
    return email_alert.send_html_email(to_email, subject, html_body, text_body)
