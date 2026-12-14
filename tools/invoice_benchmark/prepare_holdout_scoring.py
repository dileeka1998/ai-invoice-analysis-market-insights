"""Supply the pinned IPP scorer's report metadata without altering frozen answers."""
from argparse import ArgumentParser
import json
from pathlib import Path


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output_dir', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_bytes())
    if manifest['split'] != 'holdout':
        parser.error('Expected the frozen holdout manifest.')
    for document in manifest['documents']:
        expected = document['expected']
        if 'flag' in expected['scored']:
            parser.error('The pilot projection only supports invoices with flag scoring disabled.')
        document.setdefault('kind', expected['document_type'])
        expected.setdefault('should_flag', False)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    output = args.output_dir / 'manifest.json'
    payload = (json.dumps(manifest, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    if output.exists():
        if output.read_bytes() != payload:
            parser.error('The existing scorer input differs from the frozen manifest projection.')
    else:
        with output.open('xb') as stream:
            stream.write(payload)


if __name__ == '__main__':
    main()
