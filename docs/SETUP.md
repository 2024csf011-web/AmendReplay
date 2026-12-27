# Optional local feedback and retraining

For a quick demo, open dashboard-preview.html. Only the live research workflow needs MySQL. Keep the servers on localhost and use synthetic messages. Feedback is saved as plain text. The demo has no multi-user authentication.

## Windows setup

Use Python 3.12 and MySQL 8. Open PowerShell in the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If the database is missing, create it once in MySQL Workbench with a local administrator account.

```sql
CREATE DATABASE IF NOT EXISTS amendreplay_db CHARACTER SET utf8mb4;
```

The supplied research scripts default to local root and prompt for the password. Prefer a dedicated development account. Set the user argument in feedback_v2.py and experiment34.py to that account. It needs CREATE, SELECT, INSERT and UPDATE on the development schema. Keep passwords out of the source and terminal commands.

## Terminal one

```powershell
.\.venv\Scripts\python.exe -B feedback_v2.py
```

Open http://127.0.0.1:8010/ and choose Roman Urdu. On first use the server creates v2_feedback. For each missing example choose the label, click Save feedback, then Verify label. Use Edit correction followed by verification for a wrong label. Existing verified examples can be reused.

| Message | Label |
|---|---|
| Kal 5 bajay mulaqat rakhna | Change |
| Aaj ki meeting 3 ki jagah 5 bajay kar do | Change |
| Meri ijazat tak booking hold par rakho | Withdraw |
| Ruko abhi paise transfer mat karo | Withdraw |
| Ji haan nayi tareekh manzoor hai | Confirm |
| Haan order ki yahi details final hain | Confirm |

## Terminal two

Leave the first terminal running. From the same directory run

```powershell
.\.venv\Scripts\python.exe -B experiment34.py
```

Open http://127.0.0.1:8015/ after Uvicorn starts listening. The evaluation page reads six verified labels at startup and compares 45 with 51 training references. Feedback writes stay on 8010. Restart 8015 after changing training data. Stop each server with Ctrl+C in its own terminal.

## Troubleshooting

- Error 10048 means the port is occupied. Close the earlier instance in its terminal before restarting.
- Error 1045 means MySQL rejected the login. Verify the local user, password and host in Workbench.
- For an integrity mismatch, restore the exact bundled HTML from a clean extraction. Avoid editing it or converting its line endings.
- For missing verified feedback, check the label and locale against the table above.
- The legacy experiment15.py and historical analytics scripts are separate experiments. They are unnecessary for this workflow. No database dump, historical output or trained joblib file is included.
