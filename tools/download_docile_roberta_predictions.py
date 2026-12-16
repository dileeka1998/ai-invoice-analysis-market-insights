"""Read one validation JSON from the official RoBERTa ZIP without fetching its weights."""
import argparse
import getpass
from hashlib import sha256
from io import SEEK_CUR, SEEK_END, SEEK_SET
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from urllib.parse import quote
from urllib.request import Request, build_opener
from zipfile import ZipFile

from research.data.download_docile import DEFAULT_DESTINATION, ORIGIN, NoRedirect, SafeError

NAME = 'baselines-roberta-base-with-synthetic-pretraining.zip'
MEMBER = 'predictions/roberta_base_with_synthetic_pretraining/val_predictions_LIR.json'
FOLDER = DEFAULT_DESTINATION / 'pretraining'
PREDICTIONS = FOLDER / 'roberta-base-with-synthetic-pretraining-val-lir.json'
MAX_BYTES = 32 * 1024**2


class RemoteZip:
    """Seekable read-only HTTP file for zipfile. Never fall back to a full GET."""

    def __init__(self, token, *, max_bytes=MAX_BYTES):
        self.max_bytes = max_bytes
        self.url = f"{ORIGIN}/{quote(token, safe='')}/{NAME}"
        self.opener = build_opener(NoRedirect())
        with self.opener.open(Request(self.url, method='HEAD'), timeout=20) as reply:
            self.size = int(reply.headers['Content-Length'])
            self.etag = reply.headers.get('ETag')
        self.pos = self.transferred = 0

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=SEEK_SET):
        position = {SEEK_SET: 0, SEEK_CUR: self.pos, SEEK_END: self.size}[whence] + offset
        if position < 0:
            raise OSError('Negative ZIP offset.')
        self.pos = position
        return position

    def read(self, n=-1):
        end = self.size if n < 0 else min(self.pos + n, self.size)
        size = end - self.pos
        if size <= 0:
            return b''
        if self.transferred + size > self.max_bytes:
            raise SafeError('ZIP range budget exceeded. Use an existing official archive instead.')
        headers = {'Range': f'bytes={self.pos}-{end - 1}'}
        if self.etag:
            headers['If-Match'] = self.etag
        with self.opener.open(Request(self.url, headers=headers), timeout=30) as reply:
            expected = f'bytes {self.pos}-{end - 1}/{self.size}'
            if reply.status != 206 or reply.headers.get('Content-Range') != expected:
                raise SafeError('The server did not honor the byte range. Stopped before reading weights.')
            data = reply.read(size + 1)
        if len(data) != size:
            raise SafeError('The ZIP range was incomplete.')
        self.pos = end
        self.transferred += size
        return data


def read_member(source, member=MEMBER):
    with ZipFile(source) as archive:
        matches = [info for info in archive.infolist() if info.filename == member]
        if len(matches) != 1 or not 0 < matches[0].file_size <= MAX_BYTES:
            raise SafeError('Missing, duplicate or oversized prediction member in the official archive.')
        return archive.read(matches[0])  # ZIP CRC checked on complete read


def verify(payload):
    with ZipFile(DEFAULT_DESTINATION / 'annotated-trainval.zip') as archive:
        ids = set(json.loads(archive.read('val.json')))
    records = json.loads(payload)
    if len(ids) != 500 or not isinstance(records, dict) or records.keys() != ids:
        raise SafeError('Predictions must cover the exact 500 validation IDs.')
    if not all(isinstance(fs, list) for fs in records.values()) or not any(records.values()):
        raise SafeError('Invalid validation prediction lists.')
    return sha256(payload).hexdigest()


def fetch(local=None):
    if PREDICTIONS.exists():
        return verify(PREDICTIONS.read_bytes())
    source = local or FOLDER / NAME
    if not source.is_file():
        if local:
            raise SafeError('The specified archive is missing.')
        if not sys.stdin.isatty():
            raise SafeError('Run from an interactive PowerShell terminal for the hidden prompt.')
        token = getpass.getpass('DocILE access token (hidden): ').strip()
        if not token or any(c.isspace() for c in token):
            raise SafeError('Enter a nonempty token without whitespace.')
        source = RemoteZip(token)
    payload = read_member(source)
    digest = verify(payload)
    FOLDER.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=FOLDER) as tmp:
        staged = Path(tmp) / PREDICTIONS.name
        staged.write_bytes(payload)
        staged.rename(PREDICTIONS)
    if isinstance(source, RemoteZip):
        print(f'Read {source.transferred:,} bytes from the official ZIP.')
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, help='Existing official RoBERTa-base synthetic ZIP.')
    args = parser.parse_args()
    try:
        digest = fetch(args.archive)
    except SafeError as error:
        parser.exit(1, f'{error}\n')
    except (Exception, KeyboardInterrupt):
        # Requests contain the credential in their URL. Do not print exceptions or tracebacks.
        parser.exit(1, 'Could not load predictions. Check DocILE access, network and local files.\n')
    print(f'Validated 500 documents. SHA-256 {digest}\n{PREDICTIONS}')


if __name__ == '__main__':
    main()
