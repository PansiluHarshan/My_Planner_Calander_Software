"""
Sri Lanka Holiday Calendar — desktop app.

Wraps the calendar (index.html) in a native window using pywebview,
so it runs as a standalone Windows app instead of a browser tab.
Your reminders are still saved with the page's own localStorage,
inside the native window, so they persist between launches.
"""
import os
import sys
import webview


def resource_path(relative_path: str) -> str:
    """Resolve a bundled file's path, whether running from source or
    from a PyInstaller-built .exe (which unpacks to a temp folder)."""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)


def main():
    html_file = resource_path("index.html")
    webview.create_window(
        "Sri Lanka Holiday Calendar",
        html_file,
        width=1200,
        height=820,
        min_size=(480, 600),
    )
    webview.start()


if __name__ == "__main__":
    main()
