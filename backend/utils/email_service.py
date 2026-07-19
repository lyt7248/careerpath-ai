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
        style="width:38px;height:38px;background-color:#e0e7ff;
               border-radius:10px;text-align:center;vertical-align:middle;">
      <span style="display:block;font-family:Arial,Helvetica,sans-serif;
                   font-size:22px;font-weight:900;color:#4338ca;
                   line-height:38px;letter-spacing:-1px;">C</span>
    </td>
    <td width="12" style="width:12px;vertical-align:top;padding-top:2px;">
      <!-- Sparkle accent, matching Logo.jsx's real design. #e0e7ff/#4338ca
           are chosen to match the actual component's lighter, softer
           palette (pale lavender background, indigo/purple toned mark) as
           closely as a solid color can. True CSS gradients and inline SVG
           aren't reliably supported across Gmail/Outlook/Apple Mail, so a
           solid indigo tone and bold letter "C" stand in for the real
           gradient stroke and bracket-shaped path. -->
      <span style="font-family:Arial,Helvetica,sans-serif;font-size:14px;
                   color:#7c3aed;line-height:1;">&#10022;</span>
    </td>
    <td style="padding-left:6px;vertical-align:middle;">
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


def send_password_reset_tac_email(to_email: str, tac: str) -> bool:
    """
    Sends a 6-digit TAC (numeric code) for password reset, valid 1 hour,
    single-use. The user reads this code from the email and types it in
    manually on the ResetPassword page — no link, no dependency on
    FRONTEND_URL being a real, publicly reachable deployment.

    The code is shown large and letter-spaced for easy manual reading/
    typing, deliberately not inside a clickable button/link, since there
    is nothing to click in this flow.
    """
    subject   = "Your CareerPath AI password reset code"
    text_body = (
        f"You requested a password reset for your CareerPath AI account.\n\n"
        f"Your one-time code (valid 1 hour, single-use):\n\n"
        f"    {tac}\n\n"
        f"Enter this code on the Reset Password page to choose a new password.\n\n"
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
        +  'line-height:1.7;color:#4b5563;margin:0 0 20px 0;">'
        + 'We received a request to reset the password for your account. '
        + 'Enter the code below on the Reset Password page to choose a new password. '
        + 'This code expires in <strong>1 hour</strong> and can only be used once.</p>'
        + '<table cellpadding="0" cellspacing="0" border="0" width="100%"'
        +  ' style="margin:0 0 24px 0;"><tr><td align="center">'
        + '<div style="background-color:#eff6ff;border:1px solid #bfdbfe;'
        +  'border-radius:12px;padding:20px 32px;display:inline-block;">'
        + f'<span style="font-family:Arial,Helvetica,sans-serif;font-size:32px;'
        +  f'font-weight:800;color:#2563eb;letter-spacing:8px;">{tac}</span>'
        + '</div>'
        + '</td></tr></table>'
        + '<p style="font-family:Arial,Helvetica,sans-serif;font-size:12px;'
        +  'color:#9ca3af;margin:0 0 16px 0;">'
        + 'If you did not request a password reset, you can safely ignore this email.</p>'
        + _FOOTER_HTML
        + _WRAP_CLOSE
    )
    return _send(to_email, subject, text_body, html_body)