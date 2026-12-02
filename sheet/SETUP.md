# Setup — the popular-cards Google Sheet

Do this once. It is free and needs no Google Cloud project.

1. Go to https://sheets.new and name the sheet **Pokemon Popular**.
2. In that sheet: **Extensions -> Apps Script**.
3. Delete whatever is in `Code.gs` and paste in ALL of `sheet/Code.gs` from this
   repo. Save.
4. Left sidebar -> the gear (**Project Settings**) -> **Script Properties** ->
   **Add script property**. Name `SHEET_SECRET`. Value: any long random word you
   invent. Write it down.
5. Top right -> **Deploy -> New deployment**. Gear icon -> **Web app**.
   - Execute as: **Me**
   - Who has access: **Anyone**
   - Deploy. Grant the permissions it asks for.
6. Copy the **Web app URL**. It ends in `/exec`.
7. In GitHub -> repo **Settings -> Secrets and variables -> Actions**, add two:
   - `SHEET_URL` = that `/exec` URL
   - `SHEET_SECRET` = the word from step 4
   Optionally add `TELEGRAM_TOKEN` and `TELEGRAM_CHAT_ID` for notifications.
   Create your own bot and chat settings; no credentials are included.
8. GitHub -> **Actions -> daily popular -> Run workflow** to fire it once by hand.
   Check the sheet filled in, and check Telegram.

## Traps

- **"Who has access" must be "Anyone".** GitHub Actions is not signed into your
  Google account. The `SHEET_SECRET` is what keeps strangers out, not the login.
- **Editing `Code.gs` is not enough — you must Deploy again.** Deploy -> Manage
  deployments -> pencil -> Version: New version. The old code keeps serving
  otherwise, silently. 
- The web app is `Anyone`, so treat the URL as a password too. A bad secret gets
  `{"error":"bad secret"}` and writes nothing.
