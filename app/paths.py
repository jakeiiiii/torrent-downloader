"""Where the app keeps its data (settings.ini, cli.log, resume_data\\, ...).

Windows: %APPDATA%\\TorrentDownloader
macOS:   ~/Library/Application Support/TorrentDownloader
other:   $XDG_DATA_HOME/TorrentDownloader (~/.local/share)

Standard library only: cli_args imports this before anything slow loads.
"""
import os
import sys

APP_DIR_NAME = "TorrentDownloader"


def data_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(
            os.path.expanduser("~"), ".local", "share")
    # TORRENTDOWNLOADER_DATA=<folder> puts everything in another folder (tests).
    return os.environ.get("TORRENTDOWNLOADER_DATA") or os.path.join(base, APP_DIR_NAME)


def open_in_file_manager(folder: str):
    """Show a folder in Explorer / Finder / the desktop's file manager."""
    import subprocess
    folder = os.path.normpath(folder)
    if sys.platform == "win32":
        subprocess.Popen(["explorer", folder])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", folder])
    else:
        subprocess.Popen(["xdg-open", folder])
