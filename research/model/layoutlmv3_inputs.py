"""Shared checkpoint and page input settings for the LayoutLMv3 pilots."""
from research.data.prepare_docile_pilot import ROOT
from research.model.layoutlmv3_targets import first_subword_positions

MODEL_ID = 'microsoft/layoutlmv3-base'
REVISION = 'cfbbbff0762e6aab37086fdd4739ad14fe7d5db4'
MODEL_DIR = ROOT / '.local-models' / REVISION
MAX_TOKENS = 512


def tokenize_text_page(tokenizer, words):
    if not words:
        return None
    encoding = tokenizer(
        [word.text for word in words], boxes=[word.layoutlm_box for word in words],
        truncation=False, return_tensors='pt', verbose=False,
    )
    word_ids = encoding.word_ids()
    first_subword_positions(word_ids, len(words))
    for word_index, box in zip(word_ids, encoding.bbox[0].tolist()):
        if word_index is not None and box != words[word_index].layoutlm_box:
            raise ValueError('Tokenizer changed the aligned OCR positions.')
    return encoding


def encode_text_page(tokenizer, words):
    encoding = tokenize_text_page(tokenizer, words)
    if encoding is None or encoding.input_ids.size(1) > MAX_TOKENS:
        return None
    return encoding


def pdf_page_image(pdf: bytes, page_index: int, expected_pages: int):
    import pymupdf

    if not 0 <= page_index < expected_pages:
        raise ValueError('Requested PDF page is outside the OCR page range.')
    with pymupdf.open(stream=pdf, filetype='pdf') as source:
        if len(source) != expected_pages:
            raise ValueError('PDF and OCR page counts disagree.')
        return render_pdf_page(source[page_index])


def render_pdf_page(page):
    import pymupdf
    from PIL import Image

    pixmap = page.get_pixmap(dpi=144, colorspace=pymupdf.csRGB, alpha=False)
    return Image.frombytes('RGB', (pixmap.width, pixmap.height), pixmap.samples)
