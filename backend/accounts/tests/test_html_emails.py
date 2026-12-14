"""
The account e-mails come as plain text with an HTML version: the same
text, in the recipient's language, below the logo header of the frontend.
"""

from django.core import mail
from django.test import TestCase

from accounts import emails
from ref_sys.tests.factories import make_user

HEADER = '<img src="http://frontend.test/email/swissref-header@2x.png"'


class TestHtmlEmails(TestCase):
    def setUp(self):
        self.user = make_user(
            "jane", first_name="Jane", last_name="Roe", email="jane@example.com"
        )
        self.staff = make_user("carl", first_name="Carl", last_name="Creator")

    def sent(self, send, *args):
        """The plain text and the HTML of the one e-mail `send` queues."""
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            send(*args)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(len(message.alternatives), 1)
        html, mimetype = message.alternatives[0]
        self.assertEqual(mimetype, "text/html")
        return message.body, html

    def assert_matches(self, text, html, link_marker):
        """The HTML has the header, the greeting and the link of the text."""
        self.assertIn(HEADER, html)
        self.assertIn(text.splitlines()[0], html)
        link = next(line for line in text.splitlines() if link_marker in line)
        self.assertIn(f'<a href="{link.replace("&", "&amp;")}"', html)
        self.assertLess(html.index(HEADER), html.index(text.splitlines()[0]))

    def test_every_account_email_has_an_html_version(self):
        self.user.account.pending_email = "jane.new@example.com"
        self.user.account.save()
        cases = [
            (emails.confirm_registration, (self.user,), "confirm-email"),
            (emails.account_approved, (self.user,), "frontend.test"),
            (emails.already_registered, (self.user,), "/login"),
            (emails.invitation, (self.user, self.staff), "set-password"),
            (emails.password_link, (self.user, self.staff), "set-password"),
            (emails.confirm_email, (self.user,), "confirm-email"),
            (emails.confirm_email_change, (self.user,), "confirm-email"),
        ]
        for send, args, link_marker in cases:
            with self.subTest(send.__name__):
                text, html = self.sent(send, *args)
                self.assert_matches(text, html, link_marker)

    def test_pending_accounts(self):
        _text, html = self.sent(
            lambda: emails._queue(
                "pending_accounts",
                "Accounts awaiting approval",
                self.staff,
                count=2,
                url="http://frontend.test/users/pending",
            )
        )
        self.assertIn(HEADER, html)
        self.assertIn("2 accounts are awaiting approval:", html)
        self.assertIn('<a href="http://frontend.test/users/pending"', html)

    def test_in_the_language_of_the_recipient(self):
        self.user.account.language = "de"
        self.user.account.save()
        text, html = self.sent(emails.confirm_email, self.user)
        self.assertIn('<html lang="de">', html)
        self.assertIn("Hallo Jane Roe", text)
        self.assertIn("Hallo Jane Roe", html)

    def test_names_are_escaped_in_html(self):
        self.user.first_name = "<b>Jane</b>"
        self.user.save()
        text, html = self.sent(emails.confirm_email, self.user)
        self.assertIn("<b>Jane</b>", text)
        self.assertIn("&lt;b&gt;Jane&lt;/b&gt;", html)
        self.assertNotIn("<b>Jane</b>", html)
