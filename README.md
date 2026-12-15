# Sri Lanka Holiday Calendar — Python Desktop App

This wraps your calendar in a native window using **pywebview**, then
packages it into a Windows `.exe` with **PyInstaller** — both pure
Python, no Node/Electron needed.

## 1. Install prerequisites (one-time)

1. Install **Python** (3.9+) from https://python.org — during install,
   tick "Add Python to PATH".
2. Open this folder in VS Code (or any terminal).

## 2. Install dependencies

```
pip install -r requirements.txt
```

On Windows, pywebview uses the **Microsoft Edge WebView2** runtime to
render the page. It's preinstalled on almost all Windows 10/11
machines; if it's missing, Windows will prompt you to install it (or
grab it from https://developer.microsoft.com/microsoft-edge/webview2).

## 3. Try it first

```
python app.py
```

A desktop window should open showing your calendar exactly as it
looks in the browser — same colors, same Monday-first week, same
click-to-add reminders, same light/dark toggle.

## 4. Build the .exe

```
pyinstaller --onefile --add-data "index.html;." --name "SriLankaHolidayCalendar" app.py
```

When it finishes, your app is at:

```
dist\SriLankaHolidayCalendar.exe
```

Double-click it to run — no Python installation needed on the machine
you copy it to (everything is bundled into that one file).

## Notes

- Your reminders are stored by the page itself (in the embedded
  browser's local storage), same as the web version — they persist
  between launches of this app, on this machine.
- To change the calendar's content, colors, or behavior later, just
  edit `index.html` in this folder and re-run the `pyinstaller`
  command — no changes to `app.py` needed.
- `--onefile` makes a single .exe but it's a bit slower to start
  (it unpacks to a temp folder each run). If you'd rather have a
  faster-starting folder of files instead, drop `--onefile`.
- To give it a custom icon, add an `.ico` file to this folder and
  add `--icon "youricon.ico"` to the pyinstaller command above.
