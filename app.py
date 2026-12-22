import os
import sqlite3
import time
from contextlib import closing

import flask
from authlib.integrations.flask_client import OAuth
from authlib.integrations.base_client.errors import OAuthError
from dotenv import load_dotenv
from requests.exceptions import RequestException
from ai_engine import extract_request


load_dotenv()

app = flask.Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is required")

app.config.update(
    DATABASE=os.getenv(
        "ZIPDOC_DATABASE",
        os.path.join(app.instance_path, "zipdoc.sqlite"),
    ),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("SESSION_COOKIE_SECURE", "0") == "1",
    MAX_AI_MESSAGE_LENGTH=4000,
    MAX_AI_CONVERSATION_MESSAGES=20,
)

oauth = OAuth(app)
oauth.register(
    "google",
    client_id=os.getenv("GOOGLE_CLIENT_ID"),
    client_secret=os.getenv("GOOGLE_CLIENT_SECRET"),
    server_metadata_url=(
        "https://accounts.google.com/.well-known/openid-configuration"
    ),
    client_kwargs={"scope": "openid email profile"},
)


def init_db():
    os.makedirs(os.path.dirname(app.config["DATABASE"]), exist_ok=True)
    with closing(sqlite3.connect(app.config["DATABASE"])) as database:
        with database:
            database.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    provider TEXT NOT NULL,
                    provider_subject TEXT NOT NULL,
                    email TEXT NOT NULL,
                    name TEXT,
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (provider, provider_subject)
                )
                """
            )


def find_user(provider_subject):
    with closing(sqlite3.connect(app.config["DATABASE"])) as database:
        with database:
            row = database.execute(
                """
                SELECT provider_subject, email, name
                FROM users
                WHERE provider = 'google' AND provider_subject = ?
                """,
                (provider_subject,),
            ).fetchone()

    if row is None:
        return None
    return {"sub": row[0], "email": row[1], "name": row[2]}


def create_user(provider_subject, email, name):
    with closing(sqlite3.connect(app.config["DATABASE"])) as database:
        with database:
            cursor = database.execute(
                """
                INSERT OR IGNORE INTO users (
                    provider, provider_subject, email, name, created_at
                ) VALUES ('google', ?, ?, ?, ?)
                """,
                (provider_subject, email, name, int(time.time())),
            )
    return cursor.rowcount == 1


def start_google_flow(mode):
    if mode not in ("signup", "login"):
        flask.abort(400)

    flask.session["auth_mode"] = mode
    flask.session["auth_started_at"] = time.time()
    redirect_uri = flask.url_for("google_authorize", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


def authenticated_user():
    user = flask.session.get("user")
    if not isinstance(user, dict) or not isinstance(user.get("sub"), str):
        return None
    return user


def auth_message():
    return flask.session.pop("auth_message", None)


def build_ai_prompt(data):
    user_message = data["message"]
    conversation = data.get("conversation", [])

    if not isinstance(conversation, list):
        raise ValueError("Invalid conversation")
    if len(conversation) > app.config["MAX_AI_CONVERSATION_MESSAGES"]:
        raise ValueError("Conversation is too long")

    prompt_lines = []
    for entry in conversation:
        if not isinstance(entry, dict):
            raise ValueError("Invalid conversation entry")

        role = entry.get("role")
        content = entry.get("content")
        if role not in ("user", "assistant"):
            raise ValueError("Invalid conversation role")
        if (
            not isinstance(content, str)
            or not content.strip()
            or len(content) > app.config["MAX_AI_MESSAGE_LENGTH"]
        ):
            raise ValueError("Invalid conversation content")

        speaker = "User" if role == "user" else "Assistant"
        prompt_lines.append(f"{speaker}: {content}")

    prompt_lines.append(f"User: {user_message}")
    return "\n".join(prompt_lines)


@app.route("/")
def home():
    return flask.render_template("index.html")


@app.route("/signup")
def signup():
    return flask.render_template("signup.html", auth_message=auth_message())


@app.route("/login")
def login():
    return flask.render_template("login.html", auth_message=auth_message())


@app.route("/signup/google")
def google_signup():
    return start_google_flow("signup")


@app.route("/login/google")
def google_login():
    return start_google_flow("login")


@app.route("/login/google/authorize")
def google_authorize():
    mode = flask.session.get("auth_mode")
    started_at = flask.session.get("auth_started_at")
    if mode not in ("signup", "login") or not isinstance(started_at, (int, float)):
        flask.abort(400, "Authentication flow is missing or invalid")
    if time.time() - started_at > 600:
        flask.session.pop("auth_mode", None)
        flask.session.pop("auth_started_at", None)
        flask.abort(400, "Authentication flow has expired")

    try:
        oauth.google.authorize_access_token()
        user_info = oauth.google.userinfo()
    except OAuthError:
        flask.abort(400, "Google authentication failed")

    provider_subject = user_info.get("sub")
    email = user_info.get("email")
    name = user_info.get("name")
    if (
        not isinstance(provider_subject, str)
        or not provider_subject
        or not isinstance(email, str)
        or not email
        or user_info.get("email_verified") is not True
    ):
        flask.abort(400, "Google account does not provide a verified email")

    existing_user = find_user(provider_subject)
    if mode == "signup":
        if existing_user is not None:
            flask.session.clear()
            flask.session["auth_message"] = (
                "This account already exists. Please log in."
            )
            return flask.redirect(flask.url_for("login"))
        if not create_user(provider_subject, email, name):
            flask.session.clear()
            flask.session["auth_message"] = (
                "This account already exists. Please log in."
            )
            return flask.redirect(flask.url_for("login"))
    elif existing_user is None:
        flask.session.clear()
        flask.session["auth_message"] = (
            "No account was found. Please sign up first."
        )
        return flask.redirect(flask.url_for("signup"))

    flask.session.clear()
    flask.session["user"] = existing_user or {
        "sub": provider_subject,
        "email": email,
        "name": name,
    }
    return flask.redirect(flask.url_for("zipdoc"))


@app.route("/zipdoc")
def zipdoc():
    if authenticated_user() is None:
        return flask.redirect(flask.url_for("login"))
    return flask.render_template("zipdoc.html", user=authenticated_user())


@app.route("/logout", methods=["POST"])
def logout():
    flask.session.clear()
    return flask.redirect(flask.url_for("home"))


init_db()

@app.route("/zipbot-ai", methods=["POST"])
def zipbot_ai():
    if authenticated_user() is None:
        return flask.jsonify({"error": "Unauthorized"}), 401

    data = flask.request.get_json(silent=True)
    if not isinstance(data, dict) or "message" not in data:
        return flask.jsonify({"error": "Invalid request"}), 400

    user_message = data["message"]
    if (
        not isinstance(user_message, str)
        or not user_message.strip()
        or len(user_message) > app.config["MAX_AI_MESSAGE_LENGTH"]
    ):
        return flask.jsonify({"error": "Invalid message"}), 400

    try:
        prompt = build_ai_prompt(data)
    except ValueError:
        return flask.jsonify({"error": "Invalid conversation"}), 400

    try:
        result = extract_request(prompt)
    except (ConnectionError, RequestException, ValueError):
        app.logger.exception("AI request failed")
        return flask.jsonify({"error": "AI service unavailable"}), 502

    return flask.jsonify(result)


if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1")
