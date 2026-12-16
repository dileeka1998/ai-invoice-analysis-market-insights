"""Select a worker pipeline before claiming any jobs."""
from pathlib import Path

from .predictions import extract


def configured_extractor(environment):
    name = environment.get('EXTRACTION_PIPELINE', 'ocr-rules')
    if name == 'ocr-rules':
        return extract
    if name != 'layoutlmv3':
        raise ValueError('EXTRACTION_PIPELINE must be ocr-rules or layoutlmv3.')

    root = Path('/opt/invoice-checkpoints')
    relative = Path(environment.get('LAYOUTLMV3_CHECKPOINT', ''))
    checkpoint = (root / relative).resolve()
    if (relative.is_absolute() or not checkpoint.is_relative_to(root.resolve())
            or checkpoint.suffix != '.safetensors' or not checkpoint.is_file()):
        raise ValueError('Set LAYOUTLMV3_CHECKPOINT to a local .safetensors file inside the mounted checkpoint directory.')

    from .layoutlmv3 import LayoutLMv3Extractor

    return LayoutLMv3Extractor(checkpoint)
