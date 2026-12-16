"""Frozen DocILE ensemble for live Tesseract pages. No benchmark documents required."""
from io import BytesIO
import sys
from time import monotonic
from types import SimpleNamespace

from PIL import Image

from research.baseline.header_rules import extract_headers
from research.baseline.run_invoice_baseline import RULES_REVISION
from research.model.layoutlmv3_inputs import MODEL_DIR
from tools.prepare_app_ensemble import OUTPUT, WEIGHTS, check_assets
from .ocr import ExtractionDeadline, page_images
from .predictions import extraction_result


def fuse_page(words, primary, secondary):
    """Use the research post-processing on a single normalized page from both models."""
    from docile.evaluation.pcc import PCCSet, _calculate_pccs
    from tools.docile_boundary_rows import date_variants
    from tools.docile_ensemble_trial import ensemble, parse, split_units
    from tools.docile_schedule_dates import filter_dates, schedule_markers
    from tools.docile_within_row_merge_trial import repair_descriptions

    pcc = PCCSet([point for w in words for point in _calculate_pccs(w.bbox, w.text, 0)])
    tokens = [{'value': w.text, 'geometry': [w.bbox.to_tuple()[:2], w.bbox.to_tuple()[2:]]} for w in words]
    markers = [schedule_markers({'blocks': [{'lines': [{'words': tokens}]}]})]

    def clean(fields):
        joined, _ = repair_descriptions(fields, pcc, blocked=[])
        kept, _ = filter_dates(joined, markers)
        return parse(kept)

    agreed = ensemble(clean(primary), clean(secondary), pcc)
    spots, _ = split_units(agreed)
    return date_variants(spots, {0: words}, pcc)[2]


def append_rows(rows, fields, page):
    # The organizer numbers rows per input page. Allocate document-wide IDs for review.
    groups = {}
    for index, field in enumerate(fields):
        if field.line_item_id not in groups:
            row = {'line_item_id': len(rows), 'fields': []}
            rows.append(row)
            groups[field.line_item_id] = row
        groups[field.line_item_id]['fields'].append({
            'field_id': f'ens-{page}-{index}', 'fieldtype': field.fieldtype, 'text': field.text or '',
            'source': {'page_index': page, 'bbox': [float(v) for v in field.bbox.to_tuple()]},
            'confidence': {'value': float(field.score), 'score_type': 'probability'}
                          if field.score is not None else {'value': None, 'score_type': 'unavailable'},
            'use_only_for_ap': False, 'chunk_ids': [],
        })


class EnsembleExtractor:
    def __init__(self):
        import torch
        from transformers import AutoConfig, AutoTokenizer, LayoutLMv3Processor

        check_assets(OUTPUT)
        if str(OUTPUT.parent) not in sys.path:
            sys.path.append(str(OUTPUT.parent))
        from docile_app_v1 import docile_inference_NER_multilabel as roberta
        from docile_app_v1 import docile_inference_NER_multilabel_layoutLMv3 as layout

        torch.set_num_threads(4)
        self.roberta = roberta.MyXLMRobertaMLForTokenClassification.from_pretrained(
            OUTPUT / 'roberta', config=AutoConfig.from_pretrained(OUTPUT / 'roberta', local_files_only=True),
            local_files_only=True).eval()
        self.layout = layout.MyLayoutLMv3ForTokenClassification.from_pretrained(
            OUTPUT / 'layout', config=AutoConfig.from_pretrained(OUTPUT / 'layout', local_files_only=True),
            local_files_only=True).eval()
        self.tokenizer = AutoTokenizer.from_pretrained(OUTPUT / 'roberta', local_files_only=True,
                                                       add_prefix_space=True)
        self.processor = LayoutLMv3Processor.from_pretrained(MODEL_DIR, local_files_only=True, apply_ocr=False)
        self.primary = roberta.infer
        self.secondary = layout.infer

    def __call__(self, job, deadline, ocr_revision, *, ocr, layout_candidates=None):
        import torch
        from docile.dataset import BBox, Field

        rows = []
        with torch.inference_mode():
            images = page_images(job.content, job.media_type)
            for page, ((png, _, _), tokens) in enumerate(zip(images, ocr.pages, strict=True)):
                if monotonic() >= deadline:
                    raise ExtractionDeadline
                if not tokens:
                    continue
                words = [Field(text=t.text, bbox=BBox(*t.bbox), page=0) for t in tokens]
                with Image.open(BytesIO(png)) as source, source.convert('RGB') as image:
                    doc = SimpleNamespace(docid=job.id, page_count=1, page_image=lambda _: image,
                                          ocr=SimpleNamespace(get_all_words=lambda page, snapped: words))
                    primary = self.primary(doc, self.roberta, self.tokenizer)
                    if monotonic() >= deadline:
                        raise ExtractionDeadline
                    secondary = self.secondary(doc, self.layout, self.processor)
                if layout_candidates is not None and len(ocr.pages) == 1:
                    from tools.docile_ensemble_trial import parse
                    append_rows(layout_candidates, parse(secondary), page)
                append_rows(rows, fuse_page(words, primary, secondary), page)
        if monotonic() >= deadline:
            raise ExtractionDeadline
        return extraction_result(job, ocr_revision, ocr, extract_headers(ocr), rows, method={
            'name': 'ensemble', 'version': '1',
            'configuration_id': 'app06-tesseract-rules-headers-agreement099-spots-priced-v1',
            'rules_revision': None,
            'model_revision': (f"roberta:{WEIGHTS['roberta/pytorch_model.bin']};"
                               f"layout:{WEIGHTS['layout/pytorch_model.bin']};headers:{RULES_REVISION}"),
        })
