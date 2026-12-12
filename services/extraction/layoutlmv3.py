"""Use the local fine-tuned LayoutLMv3 checkpoint with the app's OCR inputs."""
from io import BytesIO
from pathlib import Path
from time import monotonic

from PIL import Image

from contracts.validate import validate_extraction
from research.model.layoutlmv3_inputs import tokenize_text_page
from research.model.layoutlmv3_output import assemble_predictions, model_record
from research.model.layoutlmv3_reconcile import reconcile_rows
from research.model.layoutlmv3_windows import DEFAULT_OVERLAP, predict_page
from research.model.train_invoice_model import processors, sha256_file

from .ocr import ExtractionDeadline, page_images


class LayoutLMv3Extractor:
    def __init__(self, checkpoint: Path):
        import torch

        from research.model.layoutlmv3_invoice import InvoiceLayoutLMv3

        self.inference_mode = torch.inference_mode
        torch.set_num_threads(4)
        self.tokenizer, self.processor = processors()
        self.model = InvoiceLayoutLMv3.from_finetuned_weights(checkpoint).eval()
        self.revision = f'sha256:{sha256_file(checkpoint)}'

    def __call__(self, job, deadline, ocr_revision, *, ocr):
        spans = []
        with self.inference_mode():
            images = page_images(job.content, job.media_type)
            for page_index, ((png, _, _), words) in enumerate(zip(images, ocr.pages, strict=True)):
                if monotonic() >= deadline:
                    raise ExtractionDeadline
                if not words:
                    continue
                encoding = tokenize_text_page(self.tokenizer, words)
                with Image.open(BytesIO(png)) as image:
                    pixels = self.processor(image, return_tensors='pt')['pixel_values']
                predicted, _ = predict_page(self.model, encoding, words, pixels, page_index, DEFAULT_OVERLAP)
                spans.extend(predicted)
        if monotonic() >= deadline:
            raise ExtractionDeadline
        predictions = assemble_predictions(spans)
        predictions['line_items'] = reconcile_rows(predictions['line_items'])
        raw = model_record(job.id, job.id, job.content, ocr, predictions, 'app-layoutlmv3-tesseract-v1',
                           'Experimental LayoutLMv3 extraction. Check the values against the source.',
                           'No supported invoice fields were found.', model_revision=self.revision)
        raw['data_origin'] = 'user_upload'
        raw['document']['media_type'] = job.media_type
        raw['method']['ocr'].update(engine='Tesseract (eng)', revision=ocr_revision)
        return validate_extraction(raw)
