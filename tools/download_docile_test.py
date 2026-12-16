"""Check or download DocILE's official blind test ZIP using a hidden token prompt."""
import argparse
import getpass
from shutil import copyfileobj, disk_usage
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, build_opener

from research.data.download_docile import DEFAULT_DESTINATION, NoRedirect, ORIGIN, SafeError, check_archive


def run(check_only):
    final = DEFAULT_DESTINATION / 'test.zip'
    if final.exists() and not check_only:
        check_archive(final)
        print('Existing test ZIP passed its integrity check.')
        return
    if not sys.stdin.isatty():
        raise SafeError('Use an interactive local terminal for the hidden token prompt.')
    token = getpass.getpass('DocILE access token (hidden): ').strip()
    if not token or any(char.isspace() for char in token):
        raise SafeError('Enter a nonempty token without spaces or line breaks.')
    url = f"{ORIGIN}/{quote(token, safe='')}/test.zip"
    opener = build_opener(NoRedirect())
    with opener.open(Request(url, method='HEAD'), timeout=60) as response:
        length = response.headers.get('Content-Length')
        expected = int(length) if length else None
    print('Access confirmed for the official DocILE test ZIP.')
    if expected:
        print(f'Compressed archive size: {expected / 1024**3:.2f} GiB')
    if check_only:
        return

    final.parent.mkdir(parents=True, exist_ok=True)
    if expected and disk_usage(final.parent).free < expected + 256 * 1024**2:
        raise SafeError('Insufficient free space for the test ZIP.')
    partial = final.with_suffix('.zip.part')
    print('Downloading the test ZIP to the private data folder.', flush=True)
    with opener.open(url, timeout=120) as response, partial.open('wb') as destination:
        copyfileobj(response, destination, length=4 * 1024**2)
    if expected and partial.stat().st_size != expected:
        raise SafeError('The download size differs from the server response.')
    print('Checking ZIP integrity.', flush=True)
    check_archive(partial)
    partial.rename(final)
    print('Official test ZIP saved to .local-data/docile/test.zip.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Check access and size without downloading.')
    args = parser.parse_args()
    try:
        run(args.check)
    except HTTPError as error:
        parser.exit(1, f'DocILE returned HTTP {error.code}. Check access to the official test archive.\n')
    except SafeError as error:
        parser.exit(1, f'{error}\n')
    except (URLError, OSError, ValueError, EOFError):
        parser.exit(1, 'Check your connection, disk space, and terminal, then retry.\n')
    except KeyboardInterrupt:
        parser.exit(130, '\nDownload cancelled.\n')
