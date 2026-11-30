"""Download the official annotated train/validation archive without logging its token.

Uses only the Python standard library. Run from an interactive local terminal.
Source: https://github.com/rossumai/docile/blob/main/download_dataset.sh
This downloads an archive; it does not inspect evaluation annotations or extract it.
"""

from __future__ import annotations

import argparse
import getpass
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path


ARCHIVE = "annotated-trainval.zip"
ORIGIN = "https://docile-dataset-rossum.s3.eu-west-1.amazonaws.com"
PROJECT = Path(__file__).resolve().parents[2]
DEFAULT_DESTINATION = PROJECT / ".local-data" / "docile"


class SafeError(Exception):
    """An error whose message contains no credentials, URL or document contents."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SafeError("Unexpected redirect. Check the current official download instructions.")


def check_archive(path: Path) -> None:
    try:
        with zipfile.ZipFile(path) as archive:
            if not archive.infolist():
                raise SafeError("The archive is empty.")
            if archive.testzip() is not None:
                raise SafeError("Archive integrity check failed. Keep the file for diagnosis and retry.")
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise SafeError("The file is not a readable, intact ZIP archive.") from None


def run(check_only: bool, destination: Path) -> None:
    destination = destination.resolve()
    final = destination / ARCHIVE
    if final.exists() and not check_only:
        print("An archive already exists. Checking its ZIP integrity without using a token...")
        check_archive(final)
        print(f"Archive check passed: {final}")
        return
    if not sys.stdin.isatty():
        raise SafeError("Run this command in your own interactive terminal for the hidden token prompt.")
    token = getpass.getpass("DocILE access token (hidden; press Enter after pasting): ").strip()
    if not token or any(char.isspace() for char in token):
        raise SafeError("Enter a nonempty token without spaces or line breaks.")
    url = f"{ORIGIN}/{urllib.parse.quote(token, safe='')}/{ARCHIVE}"
    opener = urllib.request.build_opener(NoRedirect())
    request = urllib.request.Request(url, method="HEAD")
    with opener.open(request, timeout=60) as response:
        length_header = response.headers.get("Content-Length")
        expected = int(length_header) if length_header else None
    print("Access check passed for the annotated train/validation archive.")
    if expected is not None:
        print(f"Compressed archive size: {expected / (1024 ** 3):.2f} GiB")
    if check_only:
        print("No data was downloaded. Run without --check to download the archive.")
        return
    destination.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(destination).free
    if expected is not None and free < expected + 256 * 1024 ** 2:
        raise SafeError("Insufficient free disk space for the archive and a small safety margin.")
    print(f"Saving {ARCHIVE} under {destination}")
    print("The token and token-bearing URL will not be printed or saved.")
    partial = destination / (ARCHIVE + ".part")
    if partial.exists():
        print("A previous partial download exists; restarting that partial file from the beginning.")
    total = 0
    last_notice = time.monotonic()
    with opener.open(url, timeout=120) as response, partial.open("wb") as target:
        while True:
            chunk = response.read(4 * 1024 ** 2)
            if not chunk:
                break
            target.write(chunk)
            total += len(chunk)
            if time.monotonic() - last_notice >= 10:
                progress = f" ({total * 100 / expected:.1f}%)" if expected else ""
                print(f"Downloaded {total / (1024 ** 2):.0f} MiB{progress}")
                last_notice = time.monotonic()
    if expected is not None and total != expected:
        raise SafeError("Download length does not match the advertised archive size. Retry the command.")
    print("Download finished. Checking ZIP integrity; this may take several minutes...")
    check_archive(partial)
    partial.rename(final)
    print(f"Archive check passed: {final}")
    print("No files were extracted. Next: inspect training metadata and reserve evaluation data.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check token access and archive size only.")
    parser.add_argument("--destination", type=Path, default=DEFAULT_DESTINATION,
                        help="Local private archive directory (default: repository-root/.local-data/docile).")
    args = parser.parse_args()
    try:
        run(args.check, args.destination)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            print("Access was denied. Check the token and access to this archive.", file=sys.stderr)
        elif error.code == 404:
            print("Archive not found. Check the access details and current DocILE instructions.", file=sys.stderr)
        else:
            print(f"Download service returned HTTP {error.code}. Retry later.", file=sys.stderr)
        return 1
    except SafeError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (urllib.error.URLError, OSError, ValueError, EOFError):
        print("Network, local-file or input error. Check your connection, disk and terminal, then retry.",
              file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nCancelled. A partial download, if present, will be restarted on the next run.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
