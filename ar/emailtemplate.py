"""The default email template: every email that leaves the desk goes out inside it.

ar.mailbox.send_email wraps the body in this template unless the caller supplies its own HTML (the payment
confirmation does, see ar.confirmation). So an email an agent writes, a document reply and an email a person
approved on the dashboard all share one look: the company header, the message, a signature and a footer.

The wrapping happens at the moment of sending, after ar.policy judged the message. The policy therefore only ever
sees the words the agent wrote, and the template adds nothing but fixed text. The agent's words are HTML-escaped
and never turned into links or markup.

The look lives in ar/templates/email_default.html and email_default.txt, with {{name}} placeholders. The
company name and department come from AR_COMPANY_NAME and AR_COMPANY_DEPARTMENT in .env.

  python -m ar.emailtemplate preview [file.html]     write a sample email to look at (default: email-preview.html)
"""

import html
import re
import sys
from pathlib import Path

from . import config

TEMPLATES = Path(__file__).resolve().parent / "templates"
PLACEHOLDER = re.compile(r"\{\{(\w+)\}\}")
PARAGRAPH = ("font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:22px;color:#1f1e1c;margin:0 0 14px 0;")
# The template adds its own sign-off, so one the agent already wrote is dropped (only a short closing paragraph
# that starts with a sign-off phrase, never a sentence that merely begins with "Thank you").
SIGN_OFF = re.compile(r"^(?:(?:kind|best|warm|many|with)\s+(?:regards|wishes|thanks)|regards|sincerely(?:\s+yours)?|yours\s+(?:sincerely|truly)"
                      r"|cheers|(?:thanks|thank\s+you)\s*,)\s*[,!.]?\s*$", re.I)
SAMPLE = ("Hello Summit Chemical,\n\nThank you for your email. We applied your payment of 22,400.00 to INV-1042, and the invoice is now "
          "paid in full.\n\nIf anything does not match your records, reply to this email and we will look into it.\n\nKind regards,\nAccounts Receivable")


def _fill(template: str, values: dict, escape: bool, raw: tuple[str, ...] = ()) -> str:
    """One pass, so a value that itself contains {{x}} is never filled again. For HTML (escape=True) every value
    is escaped except those in raw, which are already-built, already-escaped HTML."""
    def put(match: re.Match) -> str:
        value = str(values[match.group(1)])
        return html.escape(value) if escape and match.group(1) not in raw else value
    return PLACEHOLDER.sub(put, template)


def paragraphs(body: str) -> list[str]:
    """The message as paragraphs, with a closing sign-off the agent wrote itself removed."""
    parts = [p.strip() for p in re.split(r"\n\s*\n", body.replace("\r\n", "\n").strip()) if p.strip()]
    if len(parts) > 1:
        lines = parts[-1].split("\n")
        if len(lines) <= 4 and SIGN_OFF.match(lines[0].strip()):
            parts.pop()
    return parts


def wrap(body: str) -> tuple[str, str]:
    """(plain text, HTML) for an email whose message is body."""
    parts = paragraphs(body) or [body.strip()]
    values = {"company": config.get("AR_COMPANY_NAME", "Northstar Supply Co."),
              "department": config.get("AR_COMPANY_DEPARTMENT", "Accounts Receivable")}
    paragraph_html = "".join(f'<p style="{PARAGRAPH}">{"<br>".join(html.escape(line) for line in p.split(chr(10)))}</p>' for p in parts)
    preheader = " ".join(parts[0].split())[:90]
    text = _fill((TEMPLATES / "email_default.txt").read_text(encoding="utf-8"), {**values, "body": "\n\n".join(parts)}, escape=False)
    page = _fill((TEMPLATES / "email_default.html").read_text(encoding="utf-8"),
                 {**values, "body": paragraph_html, "preheader": preheader}, escape=True, raw=("body",))
    return text, page


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] != "preview":
        sys.exit(__doc__)
    target = Path(sys.argv[2] if len(sys.argv) > 2 else "email-preview.html")
    target.write_text(wrap(SAMPLE)[1], encoding="utf-8")
    print(f"wrote {target.resolve()}")


if __name__ == "__main__":
    main()
