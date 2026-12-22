# ZipDoc
ZipDoc is a healthcare platform where hassle-free, you can book doctor appointments!

Step 1: You talk to the AI about your medical concerns
Step 2: Using Grex Lab's Free AI bots from OpenAI, it will dissect and narrow down to finalize it's recommendation
Note: Since AI can make mistakes, make sure to double check it with primary and secondary sources.
Step 3: Confirm your Doctor and book it on the ZipDoc App

## Authentication

ZipDoc keeps signup and login as separate flows:

- A new Google account can only create a ZipDoc account through the signup flow.
- An existing Google account can only enter through the login flow.
- A verified Google `sub` identifies the account; email addresses are not used as
  account identifiers.
- The `/zipdoc` page requires an authenticated session.

Set `FLASK_SECRET_KEY`, `GOOGLE_CLIENT_ID`, and `GOOGLE_CLIENT_SECRET` in your
environment. `ZIPDOC_DATABASE` can override the default SQLite database path.
Set `SESSION_COOKIE_SECURE=1` when the app is served over HTTPS.
