<div align="center">

# 🇱🇰 My Planner

**Personal calendar for you! A Sri Lankan holiday calendar and planner for Windows.**

[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](https://calandy-6aedb.web.app)
[![Built with Python](https://img.shields.io/badge/built%20with-Python-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/PansiluHarshan/My_Planner_Calander_Software?color=c98a4c)](https://github.com/PansiluHarshan/My_Planner_Calander_Software/releases/latest)

**[🌐 Website](https://calandy-6aedb.web.app)** · **[⬇ Download for Windows](https://github.com/PansiluHarshan/My_Planner_Calander_Software/releases/download/v1.3.0/MyPlanner-Setup-1.3.0.exe)** · **[📖 Setup guide](SETUP.md)**

</div>

---

My Planner shows Sri Lanka's public holidays in one clean calendar, with reminders that ring and named plans on top. Sign in with Google to find your data on any PC.

## ✨ Features

| | |
|---|---|
| 🌕 **Sri Lanka holidays** | Poya, national and religious days, color-coded |
| 🔔 **Reminders that ring** | A time for each task (default 9:00 AM) with Snooze / Mark done / Dismiss |
| 🎯 **Named plans** | Group days or weeks under a name such as "My Internship", with deadlines and tasks |
| ☁️ **Google sign-in and sync** | Sign in on another PC with the same Gmail and your data is there |
| 🔒 **End-to-end encryption (optional)** | Only your passphrase can open your synced planner |
| 📧 **Email alerts (optional)** | Reminders sent to your own Gmail |
| 🖥️ **System tray** | Closing the window keeps reminders running; can start with Windows |
| 🌗 **Light and dark themes** | Follows your system, with a manual switch |
| 💾 **Backup and control** | Export and restore your data, or delete your account |

## 🚀 Install

1. Download **[MyPlanner-Setup-1.3.0.exe](https://github.com/PansiluHarshan/My_Planner_Calander_Software/releases/download/v1.3.0/MyPlanner-Setup-1.3.0.exe)**.
2. If your browser says it "isn't commonly downloaded", choose **⋯ → Keep → Show more → Keep anyway**.
3. Run it. If Windows shows **"Windows protected your PC"**, click **More info → Run anyway**. The app is new and not code-signed.
4. Open My Planner and click **Sign in with Google**.

`MyPlanner.exe` on the release page is the same app without an installer.

## 🔒 Privacy

- Each user signs in with their own Google account. Database rules let a signed-in user read and write only their own record.
- Sign-in asks for name and email. Gmail "send" permission is asked only if you turn on Email alerts; it cannot read your mail.
- By default data is **not** end-to-end encrypted, so the app owner could technically view it.
- Turn on **Settings → Encrypt my synced data** and it is encrypted on your PC (AES-256-GCM) before upload. Lose both the passphrase and the recovery key and the online data cannot be recovered. Name, email, sync time and data size stay visible; reminder emails and files on your PC are not end-to-end encrypted.
- [Privacy policy](https://calandy-6aedb.web.app/privacy.html) · [Delete your account](https://calandy-6aedb.web.app/delete-account.html)

## 🛠️ Tech stack and architecture

`HTML/CSS/JavaScript` · `Python` · `pywebview (WebView2)` · `pystray` · `PyInstaller` · `Inno Setup` · `Firebase Authentication` · `Cloud Firestore` · `Gmail API` · `Firebase Hosting`

```
 index.html (screens + logic)  <--->  app.py (window, tray)  --->  cloud.py
      local copy on your PC                                         |
                                     Google sign-in · Firestore sync · Gmail alerts
```

| File | Role |
|---|---|
| `index.html` | Interface, reminders, plans, sync logic |
| `app.py` | Desktop window, tray, preferences |
| `cloud.py` | Google sign-in, Firestore, Gmail |
| `e2e.py` | End-to-end encryption |
| `firestore.rules` | Database access rules |
| `notifier.py` | Email reminders |
| `holidays.json` | Holiday data |
| `installer/`, `build.ps1`, `MyPlanner.spec` | Build the app and installer |
| `website/` | Download and privacy pages |

## 🧑‍💻 Build it yourself

Google sign-in needs your own `credentials.json` and `firebase_config.json`, which are not in this repository. Follow the [setup guide](SETUP.md), then run:

```powershell
.\build.ps1
```

## 🗺️ Roadmap

- [x] Google sign-in and cloud sync
- [x] In-app email alert switch
- [x] Optional end-to-end encryption
- [ ] Auto-update checker
- [ ] Code signing
- [ ] Android version

---

<div align="center">

**My Planner** · Latest release: **v1.3.0** · MIT License

</div>
