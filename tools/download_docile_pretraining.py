"""Download the two official DocILE checkpoint archives with a hidden token prompt."""
import argparse
import getpass
from shutil import copyfileobj, disk_usage
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, build_opener

from research.data.download_docile import DEFAULT_DESTINATION, NoRedirect, ORIGIN, SafeError, check_archive


ARCHIVES = {
    'unsupervised': 'baselines-layoutlmv3-pretraining.zip',
    'synthetic': 'baselines-layoutlmv3-ours-with-synthetic-pretraining.zip',
}
DESTINATION = DEFAULT_DESTINATION / 'pretraining'


def run(check):
    missing = [name for name in ARCHIVES.values() if check or not (DESTINATION / name).is_file()]
    if not missing:
        print(f'Both archives already exist in {DESTINATION}.')
        return
    if not sys.stdin.isatty():
        raise SafeError('Run this in an interactive PowerShell terminal.')
    token = getpass.getpass('DocILE access token (hidden): ').strip()
    if not token or any(char.isspace() for char in token):
        raise SafeError('Enter a nonempty token without whitespace.')
    opener = build_opener(NoRedirect())
    if not check:
        DESTINATION.mkdir(parents=True, exist_ok=True)
    for name in missing:
        url = f"{ORIGIN}/{quote(token, safe='')}/{name}"
        with opener.open(Request(url, method='HEAD'), timeout=60) as response:
            size = int(response.headers.get('Content-Length', 0))
        print(f'{name}: access confirmed' + (f', {size / 1024**3:.2f} GiB' if size else ''), flush=True)
        if check:
            continue
        if size and disk_usage(DESTINATION).free < size + 256 * 1024**2:
            raise SafeError('Insufficient space for the archive.')
        target = DESTINATION / name
        partial = target.with_suffix('.zip.part')
        print(f'Downloading {name}.', flush=True)
        with opener.open(url, timeout=120) as response, partial.open('wb') as stream:
            copyfileobj(response, stream, length=4 * 1024**2)
        if size and partial.stat().st_size != size:
            raise SafeError('Downloaded size differs from the advertised size.')
        check_archive(partial)
        partial.rename(target)
        print(f'Saved {target}.', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    try:
        run(args.check)
    except HTTPError as error:
        parser.exit(1, f'DocILE returned HTTP {error.code}. Check access to the checkpoint archives.\n')
    except SafeError as error:
        parser.exit(1, f'{error}\n')
    except (URLError, OSError, ValueError):
        parser.exit(1, 'Checkpoint download failed. Check the connection and available disk space.\n')
