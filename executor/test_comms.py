#!/usr/bin/env python3
import unittest
from unittest.mock import Mock

from commands import execute_command


def runner(stdout="", code=0):
    return Mock(return_value=Mock(returncode=code, stdout=stdout, stderr=""))


class ContactTests(unittest.TestCase):
    def test_find_contact(self):
        result = execute_command("FIND_CONTACT Sam", run=runner("Sam Lee: +4915112345678\nSam Ray: sam@ray.io\n"))
        self.assertEqual(result, {"ok": True, "status": "Sam Lee: +4915112345678; Sam Ray: sam@ray.io"})

    def test_no_match(self):
        self.assertEqual(
            execute_command("FIND_CONTACT Zed", run=runner("")),
            {"ok": True, "status": "no contact matches Zed"},
        )

    def test_failure(self):
        self.assertFalse(execute_command("FIND_CONTACT Sam", run=runner(code=1))["ok"])


class MessageTests(unittest.TestCase):
    def test_sends_to_a_name_through_contacts(self):
        run = runner("sent\n")
        result = execute_command("SEND_MESSAGE Sam | Running late", run=run)
        self.assertEqual(result, {"ok": True, "status": "message sent to Sam"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["Sam", "Running late", "name"])
        self.assertFalse(run.call_args.kwargs.get("shell", False))

    def test_sends_to_a_number_directly(self):
        run = runner("sent\n")
        execute_command("SEND_MESSAGE +4915112345678 | Hi", run=run)
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["+4915112345678", "Hi", "handle"])

    def test_unknown_contact(self):
        result = execute_command("SEND_MESSAGE Zed | Hi", run=runner("nocontact\n"))
        self.assertEqual(result, {"ok": False, "status": "no contact or number found for Zed"})

    def test_messages_failure_is_not_reported_as_sent(self):
        self.assertEqual(
            execute_command("SEND_MESSAGE Sam | Hi", run=runner("", code=1)),
            {"ok": False, "status": "the message was not sent"},
        )

    def test_injection_never_reaches_the_script(self):
        run = Mock()
        for line in (
            "SEND_MESSAGE Sam; id | hi",
            "SEND_MESSAGE Sam | $(id)",
            "SEND_MESSAGE Sam | <b>x</b>",
            "SEND_MESSAGE Sam",
            "SEND_MESSAGE | hi",
        ):
            with self.subTest(line=line):
                self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()


class MailTests(unittest.TestCase):
    def test_unread_count(self):
        self.assertEqual(
            execute_command("COUNT_UNREAD_MAIL", run=runner("7\n")), {"ok": True, "status": "7 unread emails"}
        )
        self.assertFalse(execute_command("COUNT_UNREAD_MAIL", run=runner("error")) ["ok"])

    def test_list_mail(self):
        result = execute_command("LIST_MAIL", run=runner("Ann <a@b.c> - Hello\nBob <b@c.d> - Invoice\n"))
        self.assertEqual(result, {"ok": True, "status": "latest mail: Ann <a@b.c> - Hello; Bob <b@c.d> - Invoice"})

    def test_empty_inbox(self):
        self.assertEqual(execute_command("LIST_MAIL", run=runner("")), {"ok": True, "status": "the inbox is empty"})

    def test_draft_is_never_sent(self):
        run = runner("drafted\n")
        result = execute_command("DRAFT_MAIL sam@example.com | Lunch | Are you free?", run=run)
        self.assertEqual(result, {"ok": True, "status": "draft to sam@example.com is open in Mail, not sent"})
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("--") + 1 :], ["sam@example.com", "Lunch", "Are you free?"])
        self.assertNotIn("send", argv[argv.index("-e") + 1].lower().replace("sender", ""))

    def test_draft_needs_an_email(self):
        self.assertFalse(execute_command("DRAFT_MAIL Sam | Lunch | Hi", run=Mock())["ok"])


class CallTests(unittest.TestCase):
    def test_call_uses_open_with_a_facetime_address(self):
        run = runner()
        result = execute_command("START_CALL +4915112345678", run=run)
        self.assertEqual(result, {"ok": True, "status": "FaceTime is calling +4915112345678"})
        self.assertEqual(run.call_args.args[0], ["open", "facetime://+4915112345678"])

    def test_call_rejects_names_and_junk(self):
        run = Mock()
        for line in ("START_CALL Sam", "START_CALL 123", "START_CALL facetime://x", "START_CALL +49 1; id"):
            self.assertFalse(execute_command(line, run=run)["ok"])
        run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
