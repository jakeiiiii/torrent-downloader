"""Make this app the handler for magnet: links and .torrent files (per user, no admin).

Windows: writes HKCU\\Software\\Classes entries plus a RegisteredApplications
entry, so the app also appears in Windows Settings -> Default apps. Windows
doesn't let programs set the user's choice directly: if another app (e.g.
BitTorrent) was chosen before, `make_default()` reports that, and the caller
opens the Default apps page so the user picks this app there.

macOS: the app bundle's Info.plist declares magnet: and .torrent (build.spec);
`make_default()` asks LaunchServices to make this bundle their default handler.
Only works from the built TorrentDownloader.app, not from source.
"""
import os
import sys

from app.constants import BUNDLE_ID, TORRENT_UTI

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
    if sys.platform == "darwin":
        return _mac_status()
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
    if sys.platform == "darwin":
        return _mac_make_default()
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
    if sys.platform == "win32":
        os.startfile(SETTINGS_URI)


# --- macOS (LaunchServices through ctypes; no extra packages) ---
_UTF8 = 0x08000100        # kCFStringEncodingUTF8
_ROLES_ALL = 0xFFFFFFFF   # kLSRolesAll


def _mac_libs():
    import ctypes
    from ctypes import c_void_p, c_char_p, c_uint32, c_long, c_int32, c_bool
    cf = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    ls = ctypes.cdll.LoadLibrary(
        "/System/Library/Frameworks/CoreServices.framework/CoreServices")
    cf.CFStringCreateWithCString.restype = c_void_p
    cf.CFStringCreateWithCString.argtypes = [c_void_p, c_char_p, c_uint32]
    cf.CFStringGetCString.restype = c_bool
    cf.CFStringGetCString.argtypes = [c_void_p, c_char_p, c_long, c_uint32]
    cf.CFRelease.argtypes = [c_void_p]
    ls.LSCopyDefaultHandlerForURLScheme.restype = c_void_p
    ls.LSCopyDefaultHandlerForURLScheme.argtypes = [c_void_p]
    ls.LSSetDefaultHandlerForURLScheme.restype = c_int32
    ls.LSSetDefaultHandlerForURLScheme.argtypes = [c_void_p, c_void_p]
    ls.LSCopyDefaultRoleHandlerForContentType.restype = c_void_p
    ls.LSCopyDefaultRoleHandlerForContentType.argtypes = [c_void_p, c_uint32]
    ls.LSSetDefaultRoleHandlerForContentType.restype = c_int32
    ls.LSSetDefaultRoleHandlerForContentType.argtypes = [c_void_p, c_uint32, c_void_p]
    return cf, ls


def _cfstr(cf, s: str):
    return cf.CFStringCreateWithCString(None, s.encode("utf-8"), _UTF8)


def _pystr(cf, ref) -> str | None:
    import ctypes
    if not ref:
        return None
    buf = ctypes.create_string_buffer(1024)
    ok = cf.CFStringGetCString(ref, buf, len(buf), _UTF8)
    cf.CFRelease(ref)
    return buf.value.decode("utf-8") if ok else None


def _mac_status() -> dict[str, bool]:
    try:
        cf, ls = _mac_libs()
        scheme, uti = _cfstr(cf, "magnet"), _cfstr(cf, TORRENT_UTI)
        magnet = _pystr(cf, ls.LSCopyDefaultHandlerForURLScheme(scheme))
        torrent = _pystr(cf, ls.LSCopyDefaultRoleHandlerForContentType(uti, _ROLES_ALL))
        cf.CFRelease(scheme)
        cf.CFRelease(uti)
    except (OSError, AttributeError):
        return {"magnet": False, ".torrent": False}
    ours = BUNDLE_ID.lower()
    return {"magnet": (magnet or "").lower() == ours,
            ".torrent": (torrent or "").lower() == ours}


def _mac_make_default() -> dict[str, bool]:
    if not getattr(sys, "frozen", False):
        raise OSError("run the built TorrentDownloader.app to make it the default "
                      "(macOS registers app bundles, not scripts)")
    cf, ls = _mac_libs()
    bundle, scheme, uti = _cfstr(cf, BUNDLE_ID), _cfstr(cf, "magnet"), _cfstr(cf, TORRENT_UTI)
    try:
        err1 = ls.LSSetDefaultHandlerForURLScheme(scheme, bundle)
        err2 = ls.LSSetDefaultRoleHandlerForContentType(uti, _ROLES_ALL, bundle)
    finally:
        for ref in (bundle, scheme, uti):
            cf.CFRelease(ref)
    if err1 or err2:
        raise OSError(f"LaunchServices refused (magnet {err1}, .torrent {err2})")
    return _mac_status()
