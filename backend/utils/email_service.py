import os
import smtplib
from email.mime.text      import MIMEText
from email.mime.multipart import MIMEMultipart

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

SMTP_HOST      = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT      = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER      = os.getenv("SMTP_USER", "")
SMTP_PASSWORD  = os.getenv("SMTP_PASSWORD", "")
SMTP_FROM_NAME = os.getenv("SMTP_FROM_NAME", "CareerPath AI")
FRONTEND_URL   = os.getenv("FRONTEND_URL", "http://localhost:5173")


def is_email_configured() -> bool:
    return bool(SMTP_USER and SMTP_PASSWORD)


# ── Email-safe logo block ─────────────────────────────────────────────────────
# Why table-based HTML instead of an image?
#
#   Inline SVG  → Gmail strips it entirely (security sandbox).
#   CID image   → Gmail webmail blocks CID attachments; shows broken icon.
#   data: URI   → Gmail also blocks these.
#   Hosted URL  → Most reliable, but requires a deployed public server.
#
# A <table>-based HTML block with inline styles is the only approach that
# renders correctly in every email client: Gmail webmail, Outlook 2007-2023
# (Word renderer), Apple Mail, Yahoo Mail, and all mobile clients.
# The logo mark is a blue rounded cell with a white "C" — visually consistent
# with the actual Logo.jsx monogram (gradient "C" + sparkle).
_LOGO_HTML = """
<table cellpadding="0" cellspacing="0" border="0" role="presentation"
       style="margin-bottom:24px;">
  <tr>
    <td width="38" height="38"
        style="width:38px;height:38px;background-color:#2563eb;
               border-radius:10px;text-align:center;vertical-align:middle;">
      <span style="display:block;font-family:Arial,Helvetica,sans-serif;
                   font-size:22px;font-weight:900;color:#ffffff;
                   line-height:38px;letter-spacing:-1px;">C</span>
    </td>
    <td style="padding-left:10px;vertical-align:middle;">
      <span style="font-family:Arial,Helvetica,sans-serif;font-size:16px;
                   font-weight:800;color:#1f2937;">CareerPath AI</span>
    </td>
  </tr>
</table>
"""

_FOOTER_HTML = """
<p style="font-family:Arial,Helvetica,sans-serif;color:#9ca3af;font-size:11px;
          margin:0;border-top:1px solid #e5e7eb;padding-top:16px;">
  CareerPath AI &mdash; Multi-Agent ICT Career Pathing System
</p>
"""

_WRAP_OPEN = """<!DOCTYPE html>
<html>
<body style="margin:0;padding:0;background-color:#f9fafb;">
<table cellpadding="0" cellspacing="0" border="0" width="100%"
       style="background-color:#f9fafb;">
  <tr>
    <td align="center" style="padding:32px 16px;">
      <table cellpadding="0" cellspacing="0" border="0" width="480"
             style="background-color:#ffffff;border-radius:16px;
                    border:1px solid #e5e7eb;padding:32px;">
        <tr><td style="font-family:Arial,Helvetica,sans-serif;color:#1f2937;">"""

_WRAP_CLOSE = """        </td></tr>
      </table>
    </td>
  </tr>
</table>
</body>
</html>"""


def _send(to_email: str, subject: str, text_body: str, html_body: str) -> bool:
    if not is_email_configured():
        print("[EMAIL] SMTP_USER/SMTP_PASSWORD not set — skipping send.")
        return False

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = f"{SMTP_FROM_NAME} <{SMTP_USER}>"
    msg["To"]      = to_email
    msg.attach(MIMEText(text_body, "plain"))
    msg.attach(MIMEText(html_body,  "html"))

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as srv:
            srv.starttls()
            srv.login(SMTP_USER, SMTP_PASSWORD)
            srv.sendmail(SMTP_USER, [to_email], msg.as_string())
        print(f"[EMAIL] Sent '{subject}' to {to_email}")
        return True
    except smtplib.SMTPAuthenticationError as e:
        print(f"[EMAIL] Auth failed (Gmail: use an App Password, not your real password): {e}")
        return False
    except Exception as e:
        print(f"[EMAIL] Send failed: {type(e).__name__}: {e}")
        return False


def send_milestone_email(to_email: str, to_name: str, phase_name: str,
                         phase_number: int, total_phases: int, target_role: str) -> bool:

    subject   = f"You completed Phase {phase_number}: {phase_name}!"
    text_body = (
        f"Great progress, {to_name}!\n\n"
        f"You've completed Phase {phase_number} of {total_phases}: {phase_name} "
        f"on your path to becoming a {target_role}.\n\n"
        f"Log back in to CareerPath AI to see what's next on your roadmap.\n\n"
        f"— CareerPath AI"
    )
    html_body = (
        _WRAP_OPEN
        + _LOGO_HTML
        + f'<h2 style="font-family:Arial,Helvetica,sans-serif;color:#2563eb;'
        +  'margin:0 0 12px 0;font-size:20px;">'
        + f'Great progress, {to_name}! &#127881;</h2>'
        + f'<p style="font-family:Arial,Helvetica,sans-serif;font-size:14px;'
        +  'line-height:1.7;margin:0 0 12px 0;">'
        + f'You\'ve just completed <strong>Phase {phase_number} of '
        + f'{total_phases}: {phase_name}</strong> on your path to becoming '
        + f'a <strong>{target_role}</strong>.</p>'
        + '<p style="font-family:Arial,Helvetica,sans-serif;font-size:14px;'
        +  'line-height:1.7;margin:0 0 24px 0;">'
        + 'Keep up the momentum &mdash; log back in to see what\'s next on your roadmap.</p>'
        + _FOOTER_HTML
        + _WRAP_CLOSE
    )
    return _send(to_email, subject, text_body, html_body)


def send_password_reset_email(to_email: str, token: str) -> bool:
    """
    Sends a password reset link valid for 1 hour (single-use).
    Set FRONTEND_URL in .env for non-localhost deployments.
    """
    reset_link = f"{FRONTEND_URL}/reset-password?token={token}"
    subject    = "Reset your CareerPath AI password"
    text_body  = (
        f"You requested a password reset for your CareerPath AI account.\n\n"
        f"Reset link (valid 1 hour, single-use):\n{reset_link}\n\n"
        f"If you did not request this, ignore this email — "
        f"your password has not changed.\n\n"
        f"— CareerPath AI"
    )
    html_body = (
        _WRAP_OPEN
        + _LOGO_HTML
        + '<h2 style="font-family:Arial,Helvetica,sans-serif;color:#1f2937;'
        +  'margin:0 0 12px 0;font-size:20px;">Reset your password</h2>'
        + '<p style="font-family:Arial,Helvetica,sans-serif;font-size:14px;'
        +  'line-height:1.7;color:#4b5563;margin:0 0 24px 0;">'
        + 'We received a request to reset the password for your account. '
        + 'Click the button below to choose a new password. '
        + 'This link expires in <strong>1 hour</strong> and can only be used once.</p>'
        + '<table cellpadding="0" cellspacing="0" border="0" width="100%"'
        +  ' style="margin:0 0 24px 0;"><tr><td align="center">'
        + f'<a href="{reset_link}"'
        +  ' style="background-color:#2563eb;color:#ffffff;font-family:Arial,Helvetica,sans-serif;'
        +  'font-weight:700;font-size:14px;text-decoration:none;'
        +  'padding:14px 36px;border-radius:10px;display:inline-block;">'
        +  'Reset password</a>'
        + '</td></tr></table>'
        + f'<p style="font-family:Arial,Helvetica,sans-serif;font-size:12px;'
        +  'line-height:1.6;color:#6b7280;margin:0 0 16px 0;">'
        + f'Or copy this link into your browser:<br/>'
        + f'<a href="{reset_link}" style="color:#2563eb;word-break:break-all;">'
        + f'{reset_link}</a></p>'
        + '<p style="font-family:Arial,Helvetica,sans-serif;font-size:12px;'
        +  'color:#9ca3af;margin:0 0 16px 0;">'
        + 'If you did not request a password reset, you can safely ignore this email.</p>'
        + _FOOTER_HTML
        + _WRAP_CLOSE
    )
    return _send(to_email, subject, text_body, html_body)