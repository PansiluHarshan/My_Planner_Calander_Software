# My Planner — Personal calendar for you!

Python desktop app (with Sri Lanka holidays) + Gmail notifications.

Three pieces:

1. **`app.py`** — opens your calendar (`index.html`) as a desktop app.
2. **`notifier.py`** — a separate script that emails you (via Gmail,
   using OAuth — no password stored) a digest of holidays and your
   reminders. Runs on its own schedule, independent of whether the
   app is open.
3. **Windows Task Scheduler** — runs `notifier.py` automatically every
   day, even if you never open the app.

---

## Part A — Run the calendar app

### 1. Install prerequisites (one-time)

```
pip install -r requirements.txt
```

On Windows, pywebview uses the Microsoft Edge WebView2 runtime
(already on almost all Windows 10/11 machines).

### 2. Try it

```
python app.py
```

### 3. Build the .exe (optional, once you're happy with it)

```
pyinstaller MyPlanner.spec
```

Output: `dist\MyPlanner.exe`

### Reminder times, alarm pop-ups and My plans

- **Reminder time**: every task gets a time, **9:00 AM by default**.
  Change it per task (the time box next to it), or change the default
  under *Your tasks & reminders → Default reminder time*.
- **Alarm pop-up**: while the app is open, a pop-up appears at that
  time with a ringing tone. **Snooze** it (5 min to 1 hour) or
  **Dismiss** it. Reminders you missed while the app was closed pop up
  the next time you open it. Use *🔔 Test sound* to check your volume.
- **My plans**: click *📅 Select days* (or *＋ New plan*), then click
  days, drag across them, Shift+click for a range, or use ▸ to pick a
  whole week. Name it (e.g. "My Internship"), pick a colour and save.
  It shows as a coloured bar on the calendar and as a card under
  *My plans* with its progress. Each plan also has its own tasks and
  deadlines, which ring like normal reminders. Plans are also saved to
  `%USERPROFILE%\.sl_holiday_calendar\plans.json`.

Every reminder you add in the app is saved two places: your browser's
local storage (for the app itself) **and** a plain file at
`%USERPROFILE%\.sl_holiday_calendar\reminders.json` (for the notifier
below to read, even while the app is closed).

---

## Google sign-in & sync (one-time setup, ~15 minutes)

With this set up, the sidebar's **Sign in with Google** button:

- verifies your Gmail (Google's own sign-in page opens in your browser),
- saves your tasks, plans and settings online in **your** Firebase
  project, so signing in with the same Gmail on another PC shows the
  same data (sign out clears that PC's copy; your data stays online),
- optionally emails each reminder to your Gmail when it rings
  (*Settings → Email alerts to Gmail*). Signing in only shares your
  name and email address; Google asks for the extra "send email"
  permission **only** when you switch this on, once per PC. There's a
  **Send test** button.

Everything lives in one Google project that you own. It's free.

### 1. Create the Firebase project
1. Go to https://console.firebase.google.com → **Create a project**.
   If you already made a Google Cloud project for the Gmail notifier
   (Part B), pick **that** project from the list so it's all in one place.
   Google Analytics isn't needed.
2. **Build → Authentication → Get started → Sign-in method → Google →
   Enable**. Choose your email as the support email → **Save**.
3. **Build → Firestore Database → Create database** → *Standard* →
   location **asia-south1 (Mumbai)** → start in **production mode**.
   Open the **Rules** tab, replace everything with this, then **Publish**:

   ```
   rules_version = '2';
   service cloud.firestore {
     match /databases/{database}/documents {
       match /users/{uid} {
         allow read, create, delete: if request.auth != null && request.auth.uid == uid;
         // an old app version must not replace encrypted data with readable data
         allow update: if request.auth != null && request.auth.uid == uid
           && (!('enc' in resource.data)
               || 'enc' in request.resource.data
               || 'encOffAt' in request.resource.data);
       }
     }
   }
   ```
   (Each person can only read and write their own planner. The same rules are in `firestore.rules`.)
4. **⚙ Project settings → General**: copy the **Project ID** and the
   **Web API Key**. Copy `firebase_config.example.json` to
   **`firebase_config.json`** in this folder and paste them in.

### 2. Create the Google sign-in client (same project)
1. Open https://console.cloud.google.com and select the **same
   project** (top-left dropdown).
2. **APIs & Services → Library** → search **Gmail API** → **Enable**.
3. **APIs & Services → OAuth consent screen** (Google Auth Platform):
   app name **My Planner**, your email as support/contact, audience
   **External**. Add your Gmail under **Test users**.
   Then on the **Audience** page click **Publish app** (to "In
   production") so that **anyone** with a Google account can sign in,
   not just your test users. Plain sign-in (name + email) needs no
   Google review and has no user limit. Only people who switch on
   *Email alerts* will see a "Google hasn't verified this app" screen
   (click **Advanced → Go to My Planner**), and Google caps unverified
   apps at 100 such users. Publishing also stops Google asking people
   to sign in again every 7 days for email alerts.
4. **APIs & Services → Credentials → Create credentials → OAuth client
   ID** → type **Desktop app** → name "My Planner" → **Create →
   Download JSON**. Rename it to **`credentials.json`** and put it in
   this folder. (Ignore the "Web client (auto created by Google
   Service)" Firebase made. It must be the *Desktop app* one.)

### 3. Sign in
```
pip install -r requirements.txt
python app.py
```
Click **Sign in with Google** at the bottom of the sidebar. Your
browser opens. Pick your Gmail, allow access, then go back to the app.
If you already had tasks on this PC, they're uploaded to your account.

### 4. Share the app with other people
Every person who signs in with their own Google account gets their own
private planner (the Firestore rules in step 1.3 only let each person
read and write their own data), and it follows them to any PC.

1. Make sure `firebase_config.json` and `credentials.json` are in this
   folder, then build: `pyinstaller MyPlanner.spec`. Both files are
   packed inside `dist\MyPlanner.exe`.
2. Give people **only** `MyPlanner.exe` (or the .zip). They don't need
   Firebase, Google Cloud, Python or any setup. They open it and click
   **Sign in with Google**.
3. Don't share the project folder itself, `session.json`, or
   `token.json`; they belong to the person signed in on this PC.
4. Free-plan limits are generous for personal use. See the Firebase
   console → Usage if you share it widely.

**On another PC:** copy the app there (or the .exe; rebuilding with
`pyinstaller MyPlanner.spec` bundles `firebase_config.json` and
`credentials.json` inside it) and sign in with the same Gmail.

**Troubleshooting** (the message shows in *Settings → Google account*):
- *"Turn on Google in Firebase…"*: step 1.2 wasn't saved.
- *"Add your Desktop OAuth client ID … Safelist client IDs"*: in
  Firebase → Authentication → Sign-in method → Google, expand
  *Safelist client IDs from external projects*, paste the `client_id`
  from `credentials.json`, then **Save**.
- *"Cloud access denied"*: the Firestore rules in step 1.3 weren't published.
- *"Enable the Gmail API"*: step 2.2.

Emails are sent by the app when a reminder rings, so the app needs to
be open (it can be minimised). For a daily summary email even when the
app is closed, also set up the notifier (Parts C and D). It reuses the
permission you give when you switch on *Email alerts*, so you can skip
Part B.

---

## Release: installer + download website

**1. Build the app and installer**
```
.uild.ps1
```
This makes `dist\MyPlanner.exe` (and, if [Inno Setup](https://jrsoftware.org/isdl.php)
is installed, a normal Windows installer `installer_output\MyPlanner-Setup-1.3.0.exe`
that adds a Start-menu entry, an optional desktop shortcut, an optional
"start with Windows" and an uninstaller). Before building, put
`firebase_config.json` and `credentials.json` in this folder so sign-in
works in the build. To release a new version, change the version number in
`app.py` (`APP_VERSION`), `installer\MyPlanner.iss` and `website\index.html`.

**2. Publish the download page** (free, Firebase Hosting)
1. Replace `YOUR_CONTACT_EMAIL` in `website\privacy.html` and
   `website\delete-account.html`.
2. Install Node.js, then run `npm install -g firebase-tools`,
   `firebase login` and `firebase deploy --only hosting` in this folder
   (choose your project when asked). `firebase.json` already serves the
   `website` folder. Firebase's free plan doesn't allow .exe files, so the installer is **not** hosted there:
   upload it to GitHub Releases (`gh release create v1.0.1 installer_output\MyPlanner-Setup-1.0.1.exe
   --repo PansiluHarshan/My_Planner_Calander_Software`) and put that release link in `website\index.html`.
3. Your site is at `https://<project-id>.web.app`.

**3. Tell Google about the website** (Google Cloud → OAuth consent screen →
Branding): app name **My Planner**, the logo (`icon.png`), the home page
(your site), and the **privacy policy** link (`/privacy.html`).

**4. Windows "protected your PC" warning.** Unsigned apps show Windows
SmartScreen's blue warning until they build a reputation. Users click
**More info → Run anyway**. To remove it, sign the installer with a code-signing
certificate (about $10-30/month through Microsoft's Azure Trusted Signing, or
a paid certificate), or publish through the Microsoft Store.

---

## Part B — Set up Gmail (OAuth, one-time)

Since you asked for the full Gmail API with OAuth rather than a
simple app password, here's the Google Cloud Console setup. It takes
about 10 minutes and you only do it once.

1. Go to https://console.cloud.google.com/ and create a new project
   (top-left project dropdown → "New Project"). Any name is fine.
2. In the search bar, search **"Gmail API"** → open it → **Enable**.
3. Go to **APIs & Services → OAuth consent screen**.
   - User type: **External**.
   - Fill in app name (e.g. "Holiday Calendar Notifier"), your email
     as support/developer contact.
   - Scopes: you can skip adding any here — the app requests the
     specific scope itself.
   - Under **Test users**, add your own Gmail address. (While the app
     is "unverified," only test users you list can use it — that's
     fine for a personal script.)
4. Go to **APIs & Services → Credentials → Create Credentials → OAuth
   client ID**.
   - Application type: **Desktop app**.
   - Name anything, e.g. "Calendar Notifier Desktop".
   - Click **Create**, then **Download JSON**.
5. Rename the downloaded file to exactly **`credentials.json`** and
   put it in this same project folder, next to `notifier.py`.

That's it for Google Cloud. The actual Gmail login happens next, in
your browser, the first time you run the notifier.

---

## Part C — Configure and test the notifier

```
python notifier.py --configure
```

This asks you:

- Your Gmail address (used as both sender and recipient — it emails
  *you*).
- When to notify: daily digest, only on the day something's due, or
  both.
- What time you intend to run the daily check (this is just saved as
  a note to yourself — the actual time is set in Task Scheduler below).

Then test it immediately:

```
python notifier.py --send-now
```

The first time, a browser window will pop up asking you to log in to
Google and approve access (just the "send email" permission — it
never reads your inbox). After that, it won't ask again — your
session is cached in `%USERPROFILE%\.sl_holiday_calendar\token.json`
and refreshes itself automatically.

Check your inbox — you should get the digest email. Logs are written
to `%USERPROFILE%\.sl_holiday_calendar\notifier.log` if something goes
wrong.

---

## Part D — Run it automatically every day (Task Scheduler)

This makes it run even when the calendar app and VS Code are closed.

**Easiest: PowerShell (run once, as yourself, not as Administrator):**

```powershell
$action = New-ScheduledTaskAction -Execute "C:\Path\To\Python\python.exe" -Argument '"C:\Path\To\MyPlanner\notifier.py"'
$trigger = New-ScheduledTaskTrigger -Daily -At 8:00AM
Register-ScheduledTask -TaskName "SriLankaCalendarNotifier" -Action $action -Trigger $trigger -Description "Daily holiday/reminder email"
```

Adjust the two paths (`python.exe` and `notifier.py`) to match where
they actually are on your machine, and the time (`8:00AM`) to when
you want it to run.

To confirm it's registered: open **Task Scheduler** (search it in the
Start menu) → **Task Scheduler Library** → you should see
"SriLankaCalendarNotifier". Right-click → **Run** to test it fires
correctly outside of a terminal too.

**If you built the .exe version** of the notifier too (optional):

```
pyinstaller --onefile --name "SLCalendarNotifier" notifier.py
```

...then point the scheduled task's `-Execute` directly at
`dist\SLCalendarNotifier.exe` instead of `python.exe` + the `.py`
file, and drop the `-Argument`.

---

## Notes

- Nothing here stores your Gmail password — OAuth gives the script a
  token scoped only to *sending* mail, which you can revoke anytime
  at https://myaccount.google.com/permissions.
- If you ever want to change the notify mode or email address, just
  re-run `python notifier.py --configure`.
- Shared data (reminders.json, config.json, token.json,
  notifier.log) lives in `%USERPROFILE%\.sl_holiday_calendar\` — safe
  to delete if you want a clean slate (you'll just need to
  re-approve Gmail access and re-run `--configure` once). holidays.json
  itself stays in this project folder next to notifier.py.

---

## End-to-end encryption (optional, version 1.3 and newer)

**Settings → Encrypt my synced data → Turn on**, then choose a passphrase and save the recovery key.

- Tasks, plans and settings are encrypted on the PC (AES-256-GCM) before upload. The data key is
  stored online only wrapped by the passphrase (scrypt) and by the recovery key.
- On another PC: sign in with Google, then enter the passphrase or the recovery key once.
- The PC keeps the key protected by Windows (DPAPI), so it doesn't ask again.
- Lost both the passphrase and the recovery key, with no PC still unlocked: the online data cannot
  be recovered. **Delete account** and start again.
- Not covered: name, email, sync time and data size; reminder emails; files and backups on the PC.
- All of a user's PCs need 1.3 or newer. Publish `firestore.rules` so older versions can't
  overwrite encrypted data.
