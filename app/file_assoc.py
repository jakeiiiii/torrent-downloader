"""Make this app the handler for magnet: links and .torrent files (per user, no admin).

Writes HKCU\\Software\\Classes entries plus a RegisteredApplications entry, so
the app also appears in Windows Settings -> Default apps. Windows doesn't let
programs set the user's choice directly: if another app (e.g. BitTorrent) was
chosen before, `make_default()` reports that, and the caller opens the Default
apps page so the user picks this app there.
"""
import os
import sys

APP_LABEL = "Torrent Downloader"
MAGNET_PROGID = "TorrentDownloader.Magnet"
TORRENT_PROGID = "TorrentDownloader.Torrent"
CAPABILITIES = r"Software\TorrentDownloader\Capabilities"
REG_APP_NAME = "TorrentDownloader"
SETTINGS_URI = f"ms-settings:defaultapps?registeredAppUser={REG_APP_NAME}"

_CLASSES = r"Software\Classes"


def launch_command() -> tuple[str, str]:
    """(command line with "%1", icon path) for the running copy of the app."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return f'"{exe}" "%1"', exe
    exe = sys.executable
    pyw = os.path.join(os.path.dirname(exe), "pythonw.exe")
    if os.path.exists(pyw):
        exe = pyw   # no console window
    main = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "main.py"))
    return f'"{exe}" "{main}" "%1"', exe


def _set(path: str, name: str, value: str):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)


def _get(path: str, name: str = "") -> str | None:
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as k:
            return str(winreg.QueryValueEx(k, name)[0])
    except OSError:
        return None


def _write_progid(progid: str, description: str, command: str, icon: str, url: bool):
    base = rf"{_CLASSES}\{progid}"
    _set(base, "", description)
    if url:
        _set(base, "URL Protocol", "")
    _set(rf"{base}\DefaultIcon", "", f'"{icon}",0')
    _set(rf"{base}\shell\open\command", "", command)


def _user_choice(kind: str, key: str) -> str | None:
    """ProgId the user picked in Windows for a scheme (kind='url') or extension ('file')."""
    if kind == "url":
        path = rf"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\{key}\UserChoice"
    else:
        path = rf"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{key}\UserChoice"
    return _get(path, "ProgId")


def _notify_shell():
    try:
        import ctypes
        SHCNE_ASSOCCHANGED, SHCNF_IDLIST = 0x08000000, 0
        ctypes.windll.shell32.SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None)
    except (OSError, AttributeError):
        pass


def status() -> dict[str, bool]:
    """{'magnet': bool, '.torrent': bool}: True when this copy of the app opens them."""
    if sys.platform != "win32":
        return {"magnet": False, ".torrent": False}
    command, _ = launch_command()
    ours = {
        MAGNET_PROGID: _get(rf"{_CLASSES}\{MAGNET_PROGID}\shell\open\command") == command,
        TORRENT_PROGID: _get(rf"{_CLASSES}\{TORRENT_PROGID}\shell\open\command") == command,
    }

    def check(kind, key, progid):
        choice = _user_choice(kind, key)
        if choice is not None:
            return choice == progid and ours[progid]
        # No choice made in Windows: the plain Classes entry decides.
        if kind == "url":
            return _get(rf"{_CLASSES}\{key}\shell\open\command") == command
        return _get(rf"{_CLASSES}\{key}") == progid and ours[progid]

    return {"magnet": check("url", "magnet", MAGNET_PROGID),
            ".torrent": check("file", ".torrent", TORRENT_PROGID)}


def make_default() -> dict[str, bool]:
    """Register the app for magnet: and .torrent and return status() afterwards.
    A False in the result means another app is still the user's choice in Windows."""
    command, icon = launch_command()
    _write_progid(MAGNET_PROGID, "Magnet link", command, icon, url=True)
    _write_progid(TORRENT_PROGID, "Torrent file", command, icon, url=False)

    # Plain entries, used when the user hasn't picked an app in Windows.
    magnet = rf"{_CLASSES}\magnet"
    _set(magnet, "", "URL:Magnet Protocol")
    _set(magnet, "URL Protocol", "")
    _set(rf"{magnet}\DefaultIcon", "", f'"{icon}",0')
    _set(rf"{magnet}\shell\open\command", "", command)
    _set(rf"{_CLASSES}\.torrent", "", TORRENT_PROGID)
    _set(rf"{_CLASSES}\.torrent\OpenWithProgids", TORRENT_PROGID, "")

    # Shows the app in Settings -> Default apps.
    _set(CAPABILITIES, "ApplicationName", APP_LABEL)
    _set(CAPABILITIES, "ApplicationDescription", "BitTorrent client")
    _set(rf"{CAPABILITIES}\URLAssociations", "magnet", MAGNET_PROGID)
    _set(rf"{CAPABILITIES}\FileAssociations", ".torrent", TORRENT_PROGID)
    _set(r"Software\RegisteredApplications", REG_APP_NAME, CAPABILITIES)

    _notify_shell()
    return status()


def open_default_apps_settings():
    os.startfile(SETTINGS_URI)
