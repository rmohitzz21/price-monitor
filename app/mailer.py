"""One recipient per pilot. SMTP acceptance is distinct from inbox delivery."""
from email.message import EmailMessage
from email.utils import formatdate
import os
import re
import smtplib
import ssl


def settings(path):
    values = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and not key.strip().startswith("#"):
                values[key.strip()] = value.strip().strip("\"'")
    values.update(os.environ)
    if values.get("SEND_EMAIL_REPORT", "").lower() != "true":
        return None
    for key in ("SMTP_USER", "REPORT_TO"):
        if not re.fullmatch(r"[^\s,;<>@]+@[^\s,;<>@]+\.[^\s,;<>@]+", values.get(key, "")):
            raise ValueError("Check " + key)
    if not values.get("SMTP_PASSWORD"):
        raise ValueError("Missing SMTP_PASSWORD")
    return values


def message(config, day, run, content):
    mail = EmailMessage()
    mail["From"] = config["SMTP_USER"]
    mail["To"] = config["REPORT_TO"]
    mail["Date"] = formatdate(localtime=True)
    domain = config["SMTP_USER"].split("@")[1]
    mail["Message-ID"] = f"<neo-macro.{day}.{run['id']}@{domain}>"
    mail["Subject"] = f"Neo Macro price review | {day} | {run['status']}"
    if not run["verified"]:
        mail.set_content("All 15 checks failed. Please use the previous dated report for reference. "
                         "No current prices could be verified.")
        return mail
    rows = run["rows"]
    reviews = sum("Price review" in r["flags"] for r in rows)
    restocks = sum("Restock" in r["flags"] for r in rows)
    mail.set_content(f"Daily VXE price review for {day} (India time)\n\n"
                     f"Verified listings: {run['verified']}/15\nPrice reviews: {reviews}\n"
                     f"Restock reviews: {restocks}\n\n"
                     "The workbook includes source links and check times. Missing checks are excluded "
                     "from the price comparison. Sold-out prices are restock references.")
    mail.add_attachment(content, maintype="application",
                        subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        filename=f"Neo-Macro-{day}.xlsx")
    return mail


def deliver(config, mail):
    """Only retry failures known to precede acceptance or explicitly rejected."""
    host = config.get("SMTP_HOST", "smtp.gmail.com")
    port = int(config.get("SMTP_PORT", "587"))
    context = ssl.create_default_context()
    submitting = False
    client = None
    try:
        if port == 465:
            client = smtplib.SMTP_SSL(host, port, timeout=20, context=context)
        else:
            client = smtplib.SMTP(host, port, timeout=20)
            client.starttls(context=context)
        client.login(config["SMTP_USER"], config["SMTP_PASSWORD"])
        submitting = True
        client.send_message(mail)
        return "accepted"
    except smtplib.SMTPRecipientsRefused as exc:
        code = next(iter(exc.recipients.values()))[0]
        return "retry" if 400 <= code < 500 else "rejected"
    except smtplib.SMTPResponseException as exc:
        return "retry" if 400 <= exc.smtp_code < 500 else "rejected"
    except (OSError, smtplib.SMTPException):
        return "uncertain" if submitting else "retry"
    finally:
        if client:
            client.close()
