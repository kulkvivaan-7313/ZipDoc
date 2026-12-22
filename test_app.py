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


if __name__ == "__main__":
    unittest.main()
