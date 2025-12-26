import sys
import traceback
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build

KEY_FILE = sys.argv[1] if len(sys.argv) > 1 else "service_account.json"

try:
    creds = Credentials.from_service_account_file(KEY_FILE, scopes=["https://www.googleapis.com/auth/drive"])
    drive = build('drive', 'v3', credentials=creds)
    res = drive.files().list(pageSize=5, includeItemsFromAllDrives=True, supportsAllDrives=True).execute()
    print('SUCCESS')
    print(res.get('files', []))
except Exception:
    print('ERROR')
    traceback.print_exc()
