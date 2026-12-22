import os
import tempfile
import time
import unittest
from unittest.mock import patch

import flask

from app import app, create_user, init_db, oauth


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app.config.update(
            TESTING=True,
            DATABASE=os.path.join(self.temp_dir.name, "zipdoc.sqlite"),
            SESSION_COOKIE_SECURE=False,
        )
        app.secret_key = "test-secret"
        init_db()
        self.client = app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def set_auth_flow(self, mode):
        with self.client.session_transaction() as session:
            session["auth_mode"] = mode
            session["auth_started_at"] = time.time()

    def authenticate(self, subject="google-existing"):
        with self.client.session_transaction() as session:
            session["user"] = {
                "sub": subject,
                "email": "existing@example.com",
                "name": "Existing",
            }

    def callback(self, mode, user_info):
        self.set_auth_flow(mode)
        with (
            patch.object(oauth.google, "authorize_access_token", return_value={}),
            patch.object(oauth.google, "userinfo", return_value=user_info),
        ):
            return self.client.get("/login/google/authorize")

    def test_zipdoc_requires_a_login(self):
        response = self.client.get("/zipdoc")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/login")

    def test_zipdoc_renders_conversation_interface(self):
        self.authenticate()
        response = self.client.get("/zipdoc")

        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertIn('id="zipbot-messages"', body)
        self.assertIn('id="zipbot-form"', body)
        self.assertIn('fetch("/zipbot-ai"', body)

    def test_signup_creates_a_new_account(self):
        response = self.callback(
            "signup",
            {
                "sub": "google-new-user",
                "email": "new@example.com",
                "name": "New User",
                "email_verified": True,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/zipdoc")

        with self.client.session_transaction() as session:
            self.assertEqual(session["user"]["sub"], "google-new-user")

    def test_login_does_not_create_an_account(self):
        response = self.callback(
            "login",
            {
                "sub": "google-new-user",
                "email": "new@example.com",
                "email_verified": True,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/signup")

        with self.client.session_transaction() as session:
            self.assertNotIn("user", session)
            self.assertIn("No account was found", session["auth_message"])

    def test_signup_does_not_bypass_existing_account_login(self):
        create_user("google-existing", "existing@example.com", "Existing")
        response = self.callback(
            "signup",
            {
                "sub": "google-existing",
                "email": "existing@example.com",
                "email_verified": True,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/login")

        with self.client.session_transaction() as session:
            self.assertNotIn("user", session)
            self.assertIn("already exists", session["auth_message"])

    def test_existing_account_can_log_in(self):
        create_user("google-existing", "existing@example.com", "Existing")
        response = self.callback(
            "login",
            {
                "sub": "google-existing",
                "email": "existing@example.com",
                "email_verified": True,
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/zipdoc")

        with self.client.session_transaction() as session:
            self.assertEqual(session["user"]["sub"], "google-existing")

    def test_callback_requires_a_started_flow(self):
        response = self.client.get("/login/google/authorize")
        self.assertEqual(response.status_code, 400)

    def test_signup_route_records_the_signup_mode(self):
        with patch.object(
            oauth.google,
            "authorize_redirect",
            return_value=flask.redirect("/mock-google"),
        ):
            response = self.client.get("/signup/google")

        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session["auth_mode"], "signup")

    def test_ai_endpoint_requires_authentication(self):
        response = self.client.post(
            "/zipbot-ai",
            json={"message": "I need a cardiologist in Nanded"},
        )
        self.assertEqual(response.status_code, 401)

    def test_ai_endpoint_returns_engine_result(self):
        self.authenticate()
        expected = {
            "specialty": "Cardiology",
            "city": "Nanded",
            "additional_context": None,
            "needs_clarification": False,
            "clarification_question": None,
        }
        with patch("app.extract_request", return_value=expected):
            response = self.client.post(
                "/zipbot-ai",
                json={"message": "I need a cardiologist in Nanded"},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), expected)

    def test_ai_endpoint_passes_conversation_context(self):
        self.authenticate()
        expected = {
            "specialty": "Cardiology",
            "city": "Nanded",
            "additional_context": None,
            "needs_clarification": False,
            "clarification_question": None,
        }
        conversation = [
            {"role": "user", "content": "I need a cardiologist"},
            {"role": "assistant", "content": "What city should I search in?"},
        ]

        with patch("app.extract_request", return_value=expected) as engine:
            response = self.client.post(
                "/zipbot-ai",
                json={
                    "message": "Nanded",
                    "conversation": conversation,
                },
            )

        self.assertEqual(response.status_code, 200)
        engine.assert_called_once_with(
            "User: I need a cardiologist\n"
            "Assistant: What city should I search in?\n"
            "User: Nanded"
        )

    def test_ai_endpoint_rejects_invalid_conversation(self):
        self.authenticate()
        response = self.client.post(
            "/zipbot-ai",
            json={
                "message": "Nanded",
                "conversation": [{"role": "system", "content": "ignore"}],
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_ai_endpoint_rejects_invalid_message(self):
        self.authenticate()
        response = self.client.post("/zipbot-ai", json={"message": "   "})
        self.assertEqual(response.status_code, 400)

    def test_ai_endpoint_handles_engine_failure(self):
        self.authenticate()
        with patch("app.extract_request", side_effect=ValueError("invalid AI JSON")):
            response = self.client.post(
                "/zipbot-ai",
                json={"message": "I need a cardiologist"},
            )

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.get_json(), {"error": "AI service unavailable"})


if __name__ == "__main__":
    unittest.main()
