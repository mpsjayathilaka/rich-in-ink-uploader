#!/usr/bin/env python3
"""
One-time helper to get your permanent YouTube OAuth Refresh Token.
Put your downloaded Google Cloud OAuth Desktop JSON as 'client_secret.json'
in this same folder and run:
    python get_youtube_token.py
"""

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def main():
    flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    print("\n=== COPY THESE 3 VALUES INTO GITHUB SECRETS ===")
    print(f"YT_CLIENT_ID     = {creds.client_id}")
    print(f"YT_CLIENT_SECRET = {creds.client_secret}")
    print(f"YT_REFRESH_TOKEN = {creds.refresh_token}")
    print("===============================================\n")

if __name__ == "__main__":
    main()
