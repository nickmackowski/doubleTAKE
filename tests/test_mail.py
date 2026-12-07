"""Email: the account, Contacts, recent addresses, the outbox (waits offline, sends once online,
splits big batches), and the password never shown to the screens."""

from __future__ import annotations

import os
import shutil
import smtplib
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from doubletake import mail  # noqa: E402


def photos_in(msg):
    """The photos in an email: inside the designed part (cid images), as the mail apps show them."""
    return [p.get_filename() for p in msg.walk() if p.get_content_type() == "image/jpeg"]


class FakeServer:
    def __init__(self, sent):
        self.sent = sent

    def send_message(self, msg):
        self.sent.append(msg)

    def quit(self):
        pass


class MailTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="doubletake-mail-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.sent = []
        self.online = True
        self.rendered = []

        def connect(account):
            if not self.online:
                raise OSError("no network")
            if account["password"] != "abcdefghijklmnop":
                raise smtplib.SMTPAuthenticationError(535, b"bad")
            return FakeServer(self.sent)

        def render(item, size):
            self.rendered.append((item, size))
            if item.get("missing"):
                return None
            return (f"{item['name']}.jpg", b"\xff\xd8" + b"x" * item.get("bytes", 1000))

        self.m = mail.Mailer(self.root / "mail", render=render, connect=connect,
                             brand=lambda: {"name": "Nick Mackowski", "website": "https://example.com",
                                            "links": [{"label": "Gallery", "url": "https://example.com/g"}]})
        self.addCleanup(self.m.stop)

    def wait_empty(self, seconds=5):
        end = time.time() + seconds
        while time.time() < end:
            if not self.m.jobs():
                return
            time.sleep(0.02)
        self.fail(f"the outbox did not empty: {self.m.jobs()}")

    def test_the_account_and_the_password_kept_private(self):
        self.assertIn("email address", self.m.set_account("not an address"))
        self.assertEqual(self.m.set_account("info@example.com", "abcd efgh ijkl mnop"), "")
        self.assertEqual(self.m.account()["password"], "abcdefghijklmnop")  # Google's groups of four, joined
        view = self.m.view()
        self.assertEqual(view["from"], "info@example.com")
        self.assertTrue(view["password_set"])
        self.assertNotIn("abcdefghijklmnop", str(view))
        self.assertEqual(os.stat(self.m.account_file).st_mode & 0o777, 0o600)
        self.m.set_account("info2@example.com")  # no password given: the old one stays
        self.assertEqual(self.m.account()["password"], "abcdefghijklmnop")

    def test_contacts(self):
        a = self.m.save_contact("Coach Smith", "coach@school.org")
        self.assertIn("id", a)
        self.assertIn("already", self.m.save_contact("Coach", "COACH@school.org")["error"])
        self.assertIn("error", self.m.save_contact("Nobody", "nobody"))
        self.m.save_contact("Athletics", "athletics@school.org")
        self.assertEqual([c["name"] for c in self.m.contacts()], ["Athletics", "Coach Smith"])
        self.m.save_contact("Coach Jones", "coach.jones@school.org", a["id"])
        self.assertEqual([c["email"] for c in self.m.contacts()], ["athletics@school.org", "coach.jones@school.org"])
        self.m.delete_contact(a["id"])
        self.assertEqual(len(self.m.contacts()), 1)

    def test_send_then_recent_addresses(self):
        self.m.set_account("info@example.com", "abcdefghijklmnop")
        self.m.save_contact("Coach Smith", "coach@school.org")
        done = self.m.queue(["coach@school.org", "jen@mail.com", "bad"], [{"name": "DSC_1"}, {"name": "DSC_2"}], "1080")
        self.assertIn("id", done)
        self.wait_empty()
        self.assertEqual(len(self.sent), 1)
        msg = self.sent[0]
        self.assertEqual(msg["Subject"], "Photos from Nick Mackowski")
        self.assertIn("info@example.com", msg["From"])
        self.assertEqual(msg["To"], "coach@school.org, jen@mail.com")
        self.assertEqual(photos_in(msg), ["DSC_1.jpg", "DSC_2.jpg"])
        body = msg.get_body(("plain",)).get_content()
        self.assertIn("Here are 2 photos from Nick Mackowski.", body)
        self.assertIn("Gallery: https://example.com/g", body)
        self.assertEqual({s for _, s in self.rendered}, {"1080"})
        # The typed-in address is remembered; the contact is not repeated there.
        self.assertEqual([r["email"] for r in self.m.recent()], ["jen@mail.com"])
        self.m.save_contact("Jen", "jen@mail.com")  # saved to Contacts: no longer recent
        self.assertEqual(self.m.recent(), [])
        self.assertEqual(self.m.view()["last_sent"]["to"], ["coach@school.org", "jen@mail.com"])

    def test_waits_offline_then_goes(self):
        self.m.set_account("info@example.com", "abcdefghijklmnop")
        self.online = False
        with unittest.mock.patch.object(mail, "RETRY", 0.05):
            self.m.queue(["jen@mail.com"], [{"name": "DSC_1"}])
            end = time.time() + 3
            while time.time() < end and self.m.summary()["note"] != "Waiting to go online.":
                time.sleep(0.02)
            summary = self.m.summary()
            self.assertEqual(summary["waiting"], 1)
            self.assertEqual(summary["note"], "Waiting to go online.")
            self.assertEqual(summary["first_to"], ["jen@mail.com"])
            self.online = True
            self.m.wake.set()
            self.wait_empty()
        self.assertEqual(len(self.sent), 1)

    def test_a_wrong_password_waits_with_a_note(self):
        self.m.set_account("info@example.com", "wrong")
        self.m.queue(["jen@mail.com"], [{"name": "DSC_1"}])
        end = time.time() + 3
        while time.time() < end and "app password" not in self.m.summary()["note"]:
            time.sleep(0.02)
        self.assertIn("app password", self.m.summary()["note"])
        self.assertEqual(self.m.summary()["waiting"], 1)
        self.assertIn("app password", self.m.send_test())

    def test_big_batches_split_and_missing_photos_skipped(self):
        self.m.set_account("info@example.com", "abcdefghijklmnop")
        with unittest.mock.patch.object(mail, "BATCH_BYTES", 2500):
            self.m.queue(["jen@mail.com"], [{"name": "A"}, {"name": "B"}, {"name": "gone", "missing": True},
                                            {"name": "C"}])
            self.wait_empty()
        self.assertEqual([m["Subject"] for m in self.sent], ["Photos from Nick Mackowski (1 of 2)",
                                                             "Photos from Nick Mackowski (2 of 2)"])
        self.assertEqual(sum(len(photos_in(m)) for m in self.sent), 3)

    def test_cancel_and_nothing_to_send(self):
        self.online = False
        self.m.set_account("info@example.com", "abcdefghijklmnop")
        job = self.m.queue(["jen@mail.com"], [{"name": "A"}])
        self.assertTrue(self.m.cancel(job["id"]))
        self.assertEqual(self.m.jobs(), [])
        self.assertFalse(self.m.cancel("../../etc"))
        self.assertIn("error", self.m.queue([], [{"name": "A"}]))
        self.assertIn("error", self.m.queue(["jen@mail.com"], []))

    def test_a_refused_sign_in_is_never_called_offline(self):
        """Reached the server but the sign-in failed, for any reason: the account, with the
        server's own words. Not reached at all: offline."""
        class Fake:
            fail_login = None
            fail_connect = None

            def __init__(self, host, port, timeout=0):
                if Fake.fail_connect:
                    raise Fake.fail_connect

            def starttls(self, context=None):
                pass

            def login(self, user, password):
                if Fake.fail_login:
                    raise Fake.fail_login

            def close(self):
                pass

        acc = {"from": "info@example.com", "password": "x", "server": "s", "port": 587}
        with unittest.mock.patch.object(mail.smtplib, "SMTP", Fake):
            Fake.fail_login = smtplib.SMTPAuthenticationError(
                535, b"5.7.8 Username and Password not accepted. For more information, go to\n"
                     b"5.7.8  https://support.google.com/mail/?p=BadCredentials x")
            with self.assertRaises(mail.SignInError) as caught:
                self.m._smtp(acc)
            self.assertEqual(mail.server_reason(caught.exception), "Username and Password not accepted. For more information, go to")
            note = mail.sign_in_note(caught.exception)
            self.assertIn("did not accept the sign-in", note)
            self.assertIn("Username and Password not accepted", note)
            self.assertNotIn("online", note)
            for odd in (smtplib.SMTPServerDisconnected("Connection unexpectedly closed"),
                        smtplib.SMTPNotSupportedError("no AUTH"), UnicodeEncodeError("ascii", "\xe9", 0, 1, "x")):
                Fake.fail_login = odd
                with self.assertRaises(mail.SignInError):
                    self.m._smtp(acc)
            Fake.fail_login, Fake.fail_connect = None, OSError("Network is unreachable")
            with self.assertRaises(OSError):
                self.m._smtp(acc)

        # Through the test email and the outbox: the sign-in note, never "Waiting to go online".
        def refused(account):
            raise mail.SignInError("Username and Password not accepted.")
        self.m.connect = refused
        self.m.set_account("info@example.com", "abcdefghijklmnop")
        self.assertIn("Username and Password not accepted", self.m.send_test())
        self.m.queue(["jen@mail.com"], [{"name": "DSC_1"}])
        end = time.time() + 3
        while time.time() < end and "sign-in" not in self.m.summary()["note"]:
            time.sleep(0.02)
        self.assertIn("sign-in", self.m.summary()["note"])
        self.assertNotIn("online", self.m.summary()["note"])

    def test_an_app_password_with_odd_letters_is_refused(self):
        self.assertIn("16 plain letters", self.m.set_account("info@example.com", "abcd\u00e9fghijklmnop"))

    def test_your_own_message_and_most_used(self):
        self.m.set_account("info@example.com", "abcdefghijklmnop")
        coach = self.m.save_contact("Coach Smith", "coach@school.org")["id"]
        self.m.save_contact("Athletics", "athletics@school.org")
        self.assertIn("Here are 3 photos from Nick Mackowski.", self.m.view()["standard_message"])
        self.assertEqual(self.m.set_message("  Great game tonight!\r\n\nThe {count} from the gym.  "), "")
        self.assertEqual(self.m.view()["message"], "Great game tonight!\n\nThe {count} from the gym.")
        self.assertIn("At most", self.m.set_message("x" * 1001))
        self.m.queue(["coach@school.org"], [{"name": "DSC_1"}, {"name": "DSC_2"}])
        self.wait_empty()
        body = self.sent[-1].get_body(("plain",)).get_content()
        self.assertTrue(body.startswith("Great game tonight!\n\nThe 2 photos from the gym."))
        self.assertIn("Gallery: https://example.com/g", body)  # the links still follow
        self.assertNotIn("Here are", body)
        sent = {c["id"]: c.get("sent", 0) for c in self.m.contacts()}
        self.assertEqual(sent[coach], 1)
        self.m.set_message("")  # the standard words come back
        self.m.queue(["coach@school.org"], [{"name": "DSC_1"}])
        self.wait_empty()
        self.assertIn("Here is 1 photo from Nick Mackowski.", self.sent[-1].get_body(("plain",)).get_content())
        self.m.queue(["jen@mail.com"], [{"name": "DSC_1"}])
        self.wait_empty()
        self.m.forget_recent("JEN@mail.com")
        self.assertEqual(self.m.recent(), [])

    def test_the_designed_email(self):
        """Like the phone page: logo, name, website, buttons (top and bottom), the message, the
        photos in two columns inside the email, the DoubleTake mark and the details."""
        import io
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")

        def jpeg(w, h):
            out = io.BytesIO()
            Image.new("RGB", (w, h), (90, 90, 90)).save(out, "JPEG")
            return out.getvalue()
        shapes = {"A": (300, 200), "B": (200, 300), "C": (300, 200), "D": (300, 200)}
        self.assertAlmostEqual(mail.jpeg_shape(jpeg(300, 200)), 200 / 300)
        self.assertEqual(mail.jpeg_shape(b"not a jpeg"), 1.5)
        folder = self.root / "made"
        folder.mkdir()
        for k, (w, h) in shapes.items():
            (folder / f"x-{k}.jpg").write_bytes(jpeg(w, h))
        self.m.brand = lambda: {"name": "Nick Mackowski", "website": "www.example.com", "watermark": True,
                                "logo": b"\x89PNG fake", "links": [{"label": "Instagram", "url": "instagram.com/x"}]}
        msg = self.m.message({"from": "info@example.com", "message": "Great game!"}, ["jen@mail.com"], folder,
                             [f"x-{k}.jpg" for k in shapes], 1, 1, size="2048")
        page = msg.get_body(("html",)).get_content()
        self.assertIn("cid:logo@doubletake", page)
        self.assertIn("Nick Mackowski", page)
        self.assertIn('href="https://www.example.com"', page)
        self.assertEqual(page.count('href="https://instagram.com/x"'), 2)  # top and bottom
        self.assertIn("Great game!", page)
        self.assertEqual(page.count('<td width="50%" valign="top"'), 2)  # two columns
        self.assertIn("cid:mark@doubletake", page)
        self.assertIn("4 photos, 2048 px, with the watermark. Sent with DoubleTake.", page)
        # Each photo under the shorter column: A (0.67) left; B (1.5) right; C left (0.67 < 1.5);
        # D left again (1.33 < 1.5).
        left, right = page.split('<td width="50%" valign="top"')[1:3]
        self.assertEqual([k for k in "ABCD" if f'alt="{k}.jpg"' in left], ["A", "C", "D"])
        self.assertEqual([k for k in "ABCD" if f'alt="{k}.jpg"' in right], ["B"])
        self.assertEqual(photos_in(msg), ["A.jpg", "B.jpg", "C.jpg", "D.jpg"])
        self.assertIn("Great game!", msg.get_body(("plain",)).get_content())  # the plain part stays
        # Names from outside are made safe in the page.
        self.m.brand = lambda: {"name": "<b>Nick</b>", "links": []}
        page = self.m.message({"from": "info@example.com", "message": ""}, ["jen@mail.com"], folder,
                              ["x-A.jpg"], 1, 1).get_body(("html",)).get_content()
        self.assertNotIn("<b>Nick</b>", page)

    def test_test_email(self):
        self.assertIn("first", self.m.send_test())
        self.m.set_account("info@example.com", "abcdefghijklmnop")
        self.assertEqual(self.m.send_test(), "")
        self.assertEqual(self.sent[-1]["To"], "info@example.com")
        self.online = False
        self.assertIn("online", self.m.send_test())


import unittest.mock  # noqa: E402

if __name__ == "__main__":
    unittest.main()
