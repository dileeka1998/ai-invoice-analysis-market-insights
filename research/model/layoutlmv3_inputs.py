"""Shared checkpoint and page input settings for the LayoutLMv3 pilots."""
from research.data.prepare_docile_pilot import ROOT

MODEL_ID = 'microsoft/layoutlmv3-base'
REVISION = 'cfbbbff0762e6aab37086fdd4739ad14fe7d5db4'
MODEL_DIR = ROOT / '.local-models' / REVISION
MAX_TOKENS = 512


def pdf_page_image(pdf: bytes, page_index: int, expected_pages: int):
    import pymupdf
    from PIL import Image

    if not 0 <= page_index < expected_pages:
        raise ValueError('Requested PDF page is outside the OCR page range.')
    with pymupdf.open(stream=pdf, filetype='pdf') as source:
        if len(source) != expected_pages:
            raise ValueError('PDF and OCR page counts disagree.')
        pixmap = source[page_index].get_pixmap(dpi=144, colorspace=pymupdf.csRGB, alpha=False)
        return Image.frombytes('RGB', (pixmap.width, pixmap.height), pixmap.samples)
