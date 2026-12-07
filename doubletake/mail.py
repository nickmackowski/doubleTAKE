"""Email photos: from the photographer's own account (Gmail, with an app password), to the
people in Contacts or any address typed in.

Nothing here talks to anything but the account's mail server. The account, the contacts and
the recent addresses live in the records folder (Documents/DoubleTake/mail), never in the NAS
share or the exports, and the app password never goes to the screens. An email is made and kept
in the outbox first: it goes as soon as the tablet is online, and waits there while it is not.
A big batch goes as several emails of at most about 17 MB of photos each (Gmail's limit is 25 MB,
counted after the photos are encoded for email, which adds a third).
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import smtplib
import socket
import ssl
import threading
import time
import uuid
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path

SERVER, PORT = "smtp.gmail.com", 587
BATCH_BYTES = 17 * 1000 * 1000
RECENT_MAX = 10
MESSAGE_MAX = 1000
DEFAULT_MESSAGE = "Hi,\n\nHere {are} {count} from {name}."
SIZES = ("2048", "1080")
RETRY = 60.0  # seconds between tries while the tablet is offline
EMAIL_RE = re.compile(r"^[^@\s,;<>\"']+@[^@\s,;<>\"']+\.[A-Za-z]{2,}$")


def valid_address(text: str) -> str:
    """The address cleaned up, or '' when it is not one."""
    text = (text or "").strip()
    return text if len(text) <= 254 and EMAIL_RE.match(text) else ""


def jpeg_shape(data: bytes) -> float:
    """A JPEG's height over its width (from its SOF header), or 1.5 when it cannot be read."""
    i = 2
    try:
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = int.from_bytes(data[i + 2:i + 4], "big")
            if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                h = int.from_bytes(data[i + 5:i + 7], "big")
                w = int.from_bytes(data[i + 7:i + 9], "big")
                return h / w if w and h else 1.5
            i += 2 + length
    except (IndexError, ValueError):
        pass
    return 1.5


_MARK = None


def _mark_png() -> bytes:
    """The DoubleTake mark (the ring and the icon, still) for the bottom of the email."""
    global _MARK
    if _MARK is None:
        try:
            _MARK = (Path(__file__).parent / "web" / "mail-mark.png").read_bytes()
        except OSError:
            _MARK = b""
    return _MARK


# The email as the phone page looks: built with tables and inline styles, the way Gmail,
# Outlook and Apple Mail all draw the same. Colours as the phone page (#333333, white text).
_FONT = "-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"


def _button(label: str, url: str) -> str:
    return ('<td style="padding:4px"><table role="presentation" cellpadding="0" cellspacing="0"><tr>'
            '<td style="border:1.5px solid #9a9a9a;border-radius:999px;padding:7px 16px">'
            f'<a href="{html.escape(url, True)}" style="color:#ffffff;font-size:15px;font-weight:600;'
            f'text-decoration:none;font-family:{_FONT}">{html.escape(label)}</a></td></tr></table></td>')


def _url(text: str) -> str:
    text = str(text or "").strip()
    return text if re.match(r"(?i)^https?://", text) else "https://" + text


def mail_html(brand: dict, words: str, photos: list, size: str = "", marked: bool = False,
              logo: bool = False, mark: bool = True) -> str:
    """The designed email: logo, name, website and link buttons; the message; the photos in two
    columns, each under the shorter one, uncropped; the buttons again; the DoubleTake mark."""
    who = clean_name(brand.get("name") or "")
    site = str(brand.get("website") or "").strip()
    links = [l for l in brand.get("links") or [] if isinstance(l, dict) and l.get("url") and l.get("label")][:4]
    buttons = "".join(_button(str(l["label"]), _url(l["url"])) for l in links)
    row = (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 auto"><tr>{buttons}</tr></table>'
           if buttons else "")
    head = []
    if logo:
        head.append(f'<img src="cid:logo@doubletake" alt="{html.escape(who or "Logo")}" width="260" '
                    'style="display:block;margin:0 auto 12px;width:260px;max-width:80%;height:auto;border:0">')
    if who:
        head.append(f'<div style="font-size:24px;font-weight:700;line-height:1.25">{html.escape(who)}</div>')
    if site:
        head.append(f'<a href="{html.escape(_url(site), True)}" style="display:inline-block;margin-top:6px;color:#4ea1ff;'
                    f'font-size:16px;text-decoration:underline">{html.escape(site)}</a>')
    if row:
        head.append(f'<div style="margin-top:14px">{row}</div>')
    # Each photo goes under the shorter column, as on the phone page.
    cols, heights = ([], []), [0.0, 0.0]
    for ph in photos:
        c = 0 if heights[0] <= heights[1] else 1
        cols[c].append(ph)
        heights[c] += ph.get("shape") or 1.5

    def column(items):
        return "".join(
            f'<tr><td style="padding:0 0 12px 0"><img src="cid:{ph["cid"]}" alt="{html.escape(ph["name"])}" width="290" '
            'style="display:block;width:100%;max-width:100%;height:auto;border:0;border-radius:4px"></td></tr>'
            for ph in items)
    if len(photos) == 1:
        grid = column(photos).replace('width="290"', 'width="600"')
        grid = f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{grid}</table>'
    else:
        grid = ('<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
                '<td width="50%" valign="top" style="padding-right:6px"><table role="presentation" width="100%" '
                f'cellpadding="0" cellspacing="0">{column(cols[0])}</table></td>'
                '<td width="50%" valign="top" style="padding-left:6px"><table role="presentation" width="100%" '
                f'cellpadding="0" cellspacing="0">{column(cols[1])}</table></td></tr></table>')
    count = len(photos)
    detail = f"{count} photo{'' if count == 1 else 's'}" + (f", {size} px" if size else "") + (", with the watermark" if marked else "")
    message = "<br>".join(html.escape(line) for line in words.split("\n"))
    mark_img = ('<img src="cid:mark@doubletake" alt="DoubleTake" width="88" height="88" '
                'style="display:block;margin:0 auto 10px;border:0">') if mark else ""
    return f"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="dark"><meta name="supported-color-schemes" content="dark">
<title>{html.escape("Photos from " + who if who else "Photos")}</title></head>
<body style="margin:0;padding:0;background:#333333">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#333333"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:640px;background:#333333;font-family:{_FONT};color:#ffffff">
<tr><td align="center" style="padding:30px 18px 4px;color:#ffffff">{''.join(head)}</td></tr>
<tr><td style="padding:16px 22px 4px;font-size:16px;line-height:1.5;color:#ffffff">{message}</td></tr>
<tr><td style="padding:16px 16px 4px">{grid}</td></tr>
{f'<tr><td align="center" style="padding:14px 18px 6px">{row}</td></tr>' if row else ''}
<tr><td align="center" style="padding:18px 18px 34px;font-size:13px;color:#a8a8a8">{mark_img}{html.escape(detail)}. Sent with DoubleTake.</td></tr>
</table></td></tr></table></body></html>"""


class SignInError(Exception):
    """The mail server was reached but would not sign in: the address or the app password (not
    being offline). str() is the server's own reason, made short, or ''."""


def server_reason(exc) -> str:
    """The mail server's own words from an error, on one short line (Google adds a "Learn
    more" link, left out), or ''."""
    raw = getattr(exc, "smtp_error", None)
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    if not raw:
        raw = str(exc) if not isinstance(exc, SignInError) else (exc.args[0] if exc.args else "")
    lines = [l.strip() for l in str(raw).splitlines() if l.strip() and "http" not in l and "Learn more" not in l]
    text = " ".join(lines)
    text = re.sub(r"^\d\.\d\.\d+\s*", "", text).strip()
    return text[:160]


def sign_in_note(exc) -> str:
    why = server_reason(exc)
    return ("The email account did not accept the sign-in" + (f" (\u201c{why}\u201d)" if why else "") +
            ". Check the address and the app password in Settings, Email.")


def clean_name(text: str) -> str:
    return " ".join(str(text or "").split())[:60]


def _write_json(path: Path, data, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, indent=1))
    if private:
        os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _read_json(path: Path, default):
    try:
        found = json.loads(path.read_text())
        return found if isinstance(found, type(default)) else default
    except (OSError, ValueError):
        return default


class Mailer:
    """The account, Contacts, recent addresses and the outbox, with one worker that makes and
    sends the emails.

    render(item, size) -> (file name, JPEG bytes) or None: makes one photo for an email (the
    station does it: exports, or a photo straight from the viewer with its edits and turn,
    marked with the watermark when it is on).
    brand() -> {"name", "website", "links"}: who the photos are from, for the subject and text.
    """

    def __init__(self, folder: Path, render=None, brand=None, connect=None):
        self.folder = Path(folder)
        self.render = render or (lambda item, size: None)
        self.brand = brand or (lambda: {})
        self.connect = connect or self._smtp  # replaced in the tests
        self.lock = threading.RLock()
        self.wake = threading.Event()
        self.stopping = threading.Event()
        self.thread = None
        self.note = ""          # why the outbox is waiting, for the screens
        self.last_sent = {}     # {"at", "to"}: the last email that went

    # ----- where things live ----------------------------------------------------------

    @property
    def account_file(self) -> Path:
        return self.folder / "account.json"

    @property
    def contacts_file(self) -> Path:
        return self.folder / "contacts.json"

    @property
    def recent_file(self) -> Path:
        return self.folder / "recent.json"

    @property
    def outbox(self) -> Path:
        return self.folder / "outbox"

    # ----- the account ----------------------------------------------------------------

    def account(self) -> dict:
        found = _read_json(self.account_file, {})
        return {"from": str(found.get("from") or ""), "password": str(found.get("password") or ""),
                "server": str(found.get("server") or SERVER), "port": int(found.get("port") or PORT),
                "last_sent": found.get("last_sent") or {}, "message": str(found.get("message") or "")}

    def set_account(self, address: str, password: str | None = None) -> str:
        address = valid_address(address)
        if not address:
            return "That does not look like an email address."
        with self.lock:
            current = self.account()
            current["from"] = address
            if password is not None:
                password = "".join(str(password).split())  # Google shows it in groups of four
                if password and (len(password) > 64 or not password.isprintable() or not password.isascii()):
                    return "That does not look like an app password: Google's are 16 plain letters."
                current["password"] = password
            _write_json(self.account_file, current, private=True)
        self.wake.set()
        return ""

    def set_message(self, text: str) -> str:
        """The email's own words, written by the user ('' puts the standard ones back)."""
        text = "\n".join(line.rstrip() for line in str(text or "").replace("\r", "").split("\n")).strip()
        if len(text) > MESSAGE_MAX:
            return f"At most {MESSAGE_MAX} letters."
        if any(not (ch.isprintable() or ch == "\n") for ch in text):
            return "That has a character an email cannot carry."
        with self.lock:
            current = self.account()
            current["message"] = text
            _write_json(self.account_file, current, private=True)
        return ""

    def view(self) -> dict:
        """What the screens may see: never the password itself."""
        acc = self.account()
        return {"from": acc["from"], "password_set": bool(acc["password"]), "last_sent": acc["last_sent"],
                "message": acc["message"], "standard_message": self.standard_message(),
                "contacts": self.contacts(), "recent": self.recent(), "outbox": self.outbox_view(),
                "note": self.note}

    # ----- Contacts and recent addresses ----------------------------------------------

    def contacts(self) -> list:
        found = [c for c in _read_json(self.contacts_file, []) if isinstance(c, dict) and c.get("email")]
        return sorted(found, key=lambda c: (c.get("name") or c["email"]).lower())

    def save_contact(self, name: str, email: str, contact_id: str = "") -> dict:
        email = valid_address(email)
        if not email:
            return {"error": "That does not look like an email address."}
        name = clean_name(name) or email.split("@")[0]
        with self.lock:
            people = self.contacts()
            if any(c["email"].lower() == email.lower() and c.get("id") != contact_id for c in people):
                return {"error": "That address is already in Contacts."}
            for c in people:
                if contact_id and c.get("id") == contact_id:
                    c.update(name=name, email=email)
                    break
            else:
                contact_id = uuid.uuid4().hex[:10]
                people.append({"id": contact_id, "name": name, "email": email})
            _write_json(self.contacts_file, people)
            # An address saved to Contacts is no longer a recent one.
            _write_json(self.recent_file, [r for r in self._recent_all() if r["email"].lower() != email.lower()])
        return {"id": contact_id}

    def delete_contact(self, contact_id: str) -> None:
        with self.lock:
            _write_json(self.contacts_file, [c for c in self.contacts() if c.get("id") != contact_id])

    def _recent_all(self) -> list:
        return [r for r in _read_json(self.recent_file, []) if isinstance(r, dict) and valid_address(r.get("email", ""))]

    def recent(self) -> list:
        """The last addresses typed in that are not in Contacts, newest first."""
        known = {c["email"].lower() for c in self.contacts()}
        return [r for r in self._recent_all() if r["email"].lower() not in known][:RECENT_MAX]

    def clear_recent(self) -> None:
        with self.lock:
            _write_json(self.recent_file, [])

    def forget_recent(self, address: str) -> None:
        with self.lock:
            _write_json(self.recent_file, [r for r in self._recent_all() if r["email"].lower() != str(address).lower()])

    def _remember(self, addresses: list) -> None:
        """After an email went: typed-in addresses become recent ones; contacts count one more
        send (the Email box shows the most used first)."""
        lowered = {a.lower() for a in addresses}
        with self.lock:
            people = self.contacts()
            if any(c["email"].lower() in lowered for c in people):
                for c in people:
                    if c["email"].lower() in lowered:
                        c["sent"] = int(c.get("sent") or 0) + 1
                        c["last"] = time.time()
                _write_json(self.contacts_file, people)
        known = {c["email"].lower() for c in self.contacts()}
        with self.lock:
            found = self._recent_all()
            for a in addresses:
                if a.lower() in known:
                    continue
                found = [r for r in found if r["email"].lower() != a.lower()]
                found.insert(0, {"email": a, "at": time.time()})
            _write_json(self.recent_file, found[:RECENT_MAX])

    # ----- the outbox -----------------------------------------------------------------

    def queue(self, to: list, items: list, size: str = "2048") -> dict:
        """Put an email in the outbox. to: addresses; items: what to send (the station's
        render() knows them). Returns {"id"} or {"error"}."""
        addresses = []
        for a in to if isinstance(to, list) else []:
            a = valid_address(str(a))
            if a and a.lower() not in [x.lower() for x in addresses]:
                addresses.append(a)
        if not addresses:
            return {"error": "Choose who it goes to."}
        if len(addresses) > 20:
            return {"error": "Twenty people at most in one email."}
        if not items:
            return {"error": "Nothing to send."}
        if size not in SIZES:
            size = "2048"
        job_id = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6]
        job = {"id": job_id, "to": addresses, "items": list(items)[:500], "size": size,
               "state": "preparing", "error": "", "made": time.time(), "files": []}
        _write_json(self.outbox / job_id / "job.json", job)
        self.start()
        self.wake.set()
        return {"id": job_id}

    def jobs(self) -> list:
        found = []
        try:
            folders = sorted(p for p in self.outbox.iterdir() if p.is_dir())
        except OSError:
            return []
        for folder in folders:
            job = _read_json(folder / "job.json", {})
            if job.get("id"):
                found.append(job)
        return found

    def _save(self, job: dict) -> bool:
        """Keep a job's state; False when it was cancelled meanwhile (then nothing is written)."""
        with self.lock:
            target = self.outbox / job["id"] / "job.json"
            if not target.is_file():
                return False
            _write_json(target, job)
            return True

    def outbox_view(self) -> list:
        names = {c["email"].lower(): c["name"] for c in self.contacts()}
        return [{"id": j["id"], "to": [names.get(a.lower(), a) for a in j["to"]], "photos": len(j["items"]),
                 "state": j["state"], "error": j.get("error", ""), "made": j.get("made", 0)} for j in self.jobs()]

    def summary(self) -> dict:
        """For the screens' state: the outbox at a glance."""
        jobs = self.jobs()
        waiting = [j for j in jobs if j["state"] in ("preparing", "ready", "sending")]
        names = {c["email"].lower(): c["name"] for c in self.contacts()} if jobs else {}
        first = waiting[0] if waiting else (jobs[0] if jobs else None)
        return {"waiting": len(waiting), "failed": sum(1 for j in jobs if j["state"] == "failed"),
                "sending": any(j["state"] in ("preparing", "sending") for j in jobs),
                "first_to": [names.get(a.lower(), a) for a in first["to"]] if first else [],
                "first_photos": len(first["items"]) if first else 0,
                "first_id": first["id"] if first else "", "first_error": first.get("error", "") if first else "",
                "note": self.note, "last_sent": self.last_sent}

    def cancel(self, job_id: str) -> bool:
        target = self.outbox / Path(str(job_id)).name
        if not (target / "job.json").is_file():
            return False
        with self.lock:
            shutil.rmtree(target, ignore_errors=True)
        return True

    def retry(self) -> None:
        """Try the waiting and failed emails again now."""
        with self.lock:
            for job in self.jobs():
                if job["state"] == "failed":
                    job.update(state="ready" if job.get("files") else "preparing", error="")
                    self._save(job)
        self.note = ""
        self.start()
        self.wake.set()

    # ----- the worker -----------------------------------------------------------------

    def start(self) -> None:
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                return
            self.stopping.clear()
            self.thread = threading.Thread(target=self._work, name="mail", daemon=True)
            self.thread.start()

    def stop(self) -> None:
        self.stopping.set()
        self.wake.set()

    def _work(self) -> None:
        while not self.stopping.is_set():
            pending = [j for j in self.jobs() if j["state"] in ("preparing", "ready", "sending")]
            if not pending:
                self.note = ""
                return  # started again by the next email
            waiting = False
            for job in pending:
                if self.stopping.is_set():
                    return
                if job["state"] == "preparing":
                    self._prepare(job)
                if job["state"] in ("ready", "sending"):
                    if not self._send_job(job):
                        waiting = True
                        break  # offline, or the account needs a look: try the rest later
            if waiting:
                self.wake.wait(RETRY)
                self.wake.clear()

    def _prepare(self, job: dict) -> None:
        folder = self.outbox / job["id"]
        files = []
        for n, item in enumerate(job["items"]):
            if self.stopping.is_set() or not (folder / "job.json").is_file():
                return  # stopped, or cancelled while it was being made
            try:
                made = self.render(item, job["size"])
            except Exception:
                made = None
            if not made:
                continue  # deleted meanwhile, or no picture in it
            name, body = made
            stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem)[:80] or "photo"
            target = folder / f"{n:04d}-{stem}.jpg"
            with self.lock:
                if not (folder / "job.json").is_file():
                    return  # cancelled while it was being made
                target.write_bytes(body)
            files.append(target.name)
        job.update(files=files, state="ready" if files else "failed",
                   error="" if files else "None of the photos could be made (deleted since?).")
        if not self._save(job):
            job["state"] = "cancelled"

    def batches(self, folder: Path, files: list) -> list:
        """The photos in groups of at most BATCH_BYTES (a photo bigger than that goes alone)."""
        groups, current, size = [], [], 0
        for name in files:
            try:
                n = (folder / name).stat().st_size
            except OSError:
                continue
            if current and size + n > BATCH_BYTES:
                groups.append(current)
                current, size = [], 0
            current.append(name)
            size += n
        if current:
            groups.append(current)
        return groups

    def message(self, account: dict, to: list, folder: Path, names: list, part: int, parts: int,
                size: str = "") -> EmailMessage:
        brand = self.brand() or {}
        who = clean_name(brand.get("name") or "")
        msg = EmailMessage()
        subject = f"Photos from {who}" if who else "Photos"
        if parts > 1:
            subject += f" ({part} of {parts})"
        msg["Subject"] = subject
        msg["From"] = formataddr((who, account["from"])) if who else account["from"]
        msg["To"] = ", ".join(to)
        count = len(names)
        lines = self.words(account.get("message") or "", count, who).split("\n")
        extra = [brand.get("website") or ""] + [f"{l.get('label')}: {l.get('url')}" for l in brand.get("links") or []
                                                 if isinstance(l, dict) and l.get("url")]
        extra = [x for x in extra if x]
        if extra:
            lines += [""] + extra
        lines += ["", "Sent with DoubleTake"]
        msg.set_content("\n".join(lines))
        # The designed email, like the phone page, beside the plain one: the photos inside it
        # (no separate attachments; mail apps still offer each one to save).
        photos = []
        for i, name in enumerate(names):
            data = (folder / name).read_bytes()
            photos.append({"cid": f"photo{i}.{part}@doubletake", "name": name.split("-", 1)[-1], "data": data,
                           "shape": jpeg_shape(data)})
        logo = brand.get("logo") or None
        mark = _mark_png()
        msg.add_alternative(mail_html(brand, self.words(account.get("message") or "", count, who), photos,
                                      size=size, marked=bool(brand.get("watermark")), logo=bool(logo), mark=bool(mark)),
                            subtype="html")
        page = msg.get_payload()[1]
        if logo:
            page.add_related(logo, maintype="image", subtype="png", cid="<logo@doubletake>", disposition="inline")
        for ph in photos:
            page.add_related(ph["data"], maintype="image", subtype="jpeg", cid=f"<{ph['cid']}>", disposition="inline",
                             filename=ph["name"])
        if mark:
            page.add_related(mark, maintype="image", subtype="png", cid="<mark@doubletake>", disposition="inline")
        return msg

    @staticmethod
    def words(message: str, count: int, who: str) -> str:
        """The email's text: the user's own message, or the standard one. {count} and {name}
        in it become "3 photos" and the name from Settings, Send to phone."""
        text = message.strip() or DEFAULT_MESSAGE
        if not message.strip() and not who:
            text = text.replace(" from {name}", "")
        return (text.replace("{are}", "is" if count == 1 else "are")
                    .replace("{count}", f"{count} photo{'' if count == 1 else 's'}")
                    .replace("{name}", who or "me"))

    def standard_message(self) -> str:
        who = clean_name((self.brand() or {}).get("name") or "")
        return self.words("", 3, who)

    def _smtp(self, account: dict):
        """Reach the server (failing here is being offline), then sign in (failing there, for any
        reason, is the account: SignInError, with the server's own words)."""
        server = smtplib.SMTP(account["server"], account["port"], timeout=60)
        server.starttls(context=ssl.create_default_context())
        try:
            server.login(account["from"], account["password"])
        except smtplib.SMTPAuthenticationError as exc:
            raise SignInError(server_reason(exc)) from exc
        except (smtplib.SMTPException, UnicodeError, ValueError) as exc:
            try:
                server.close()
            except Exception:
                pass
            raise SignInError(server_reason(exc)) from exc
        return server

    def _send_job(self, job: dict) -> bool:
        """Send one email (or its parts). False when it must wait (offline, or the account)."""
        account = self.account()
        if not account["from"] or not account["password"]:
            self.note = "Set up the email account in Settings, Email."
            return False
        folder = self.outbox / job["id"]
        groups = self.batches(folder, job.get("files") or [])
        done = int(job.get("parts_sent") or 0)
        job.update(state="sending")
        if not self._save(job):
            return True  # cancelled
        try:
            server = self.connect(account)
        except (SignInError, smtplib.SMTPAuthenticationError) as exc:
            self.note = sign_in_note(exc)
            job.update(state="ready")
            self._save(job)
            return False
        except (OSError, smtplib.SMTPException):
            self.note = "Waiting to go online."
            job.update(state="ready")
            self._save(job)
            return False
        try:
            for i, names in enumerate(groups):
                if i < done:
                    continue  # sent before a break: not twice
                server.send_message(self.message(account, job["to"], folder, names, i + 1, len(groups),
                                                 size=str(job.get("size") or "")))
                job["parts_sent"] = i + 1
                self._save(job)
        except smtplib.SMTPRecipientsRefused:
            job.update(state="failed", error="The mail server refused one of the addresses.")
            self._save(job)
            return True
        except smtplib.SMTPDataError as exc:
            job.update(state="failed", error=f"The mail server would not take it: {exc.smtp_code}.")
            self._save(job)
            return True
        except (OSError, smtplib.SMTPException):
            self.note = "Waiting to go online."
            job.update(state="ready")
            self._save(job)
            return False
        finally:
            try:
                server.quit()
            except Exception:
                pass
        self.note = ""
        self._remember(job["to"])
        sent = {"at": time.time(), "to": job["to"], "photos": len(job.get("files") or [])}
        self.last_sent = sent
        with self.lock:
            acc = self.account()
            if acc["from"]:
                acc["last_sent"] = sent
                _write_json(self.account_file, acc, private=True)
            shutil.rmtree(folder, ignore_errors=True)
        return True

    # ----- the test -------------------------------------------------------------------

    def send_test(self) -> str:
        """An email to the account itself, now. Returns an error, or ''."""
        account = self.account()
        if not account["from"] or not account["password"]:
            return "Enter the address and the app password first."
        msg = EmailMessage()
        msg["Subject"] = "DoubleTake: email works"
        msg["From"] = account["from"]
        msg["To"] = account["from"]
        msg.set_content("This came from DoubleTake. Photos emailed from the tablet will come from this address.")
        try:
            server = self.connect(account)
        except (SignInError, smtplib.SMTPAuthenticationError) as exc:
            return sign_in_note(exc)
        except (OSError, smtplib.SMTPException, socket.timeout):
            return "Could not reach the mail server. Is the tablet online?"
        try:
            server.send_message(msg)
        except (OSError, smtplib.SMTPException) as exc:
            return f"The mail server would not take it: {exc}"
        finally:
            try:
                server.quit()
            except Exception:
                pass
        return ""
