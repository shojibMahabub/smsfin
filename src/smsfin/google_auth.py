from __future__ import annotations
from pathlib import Path

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]

def credentials(root: Path):
    """OAuth desktop flow; needs credentials.json (OAuth client) in the project folder."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    token = Path(root) / "token.json"
    creds = Credentials.from_authorized_user_file(str(token), SCOPES) if token.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not creds or not creds.valid:
        flow = InstalledAppFlow.from_client_secrets_file(str(Path(root) / "credentials.json"), SCOPES)
        creds = flow.run_local_server(port=0)
    token.write_text(creds.to_json())
    return creds

def services(creds):
    from googleapiclient.discovery import build
    return (build("drive", "v3", credentials=creds), build("sheets", "v4", credentials=creds),
            build("gmail", "v1", credentials=creds))
