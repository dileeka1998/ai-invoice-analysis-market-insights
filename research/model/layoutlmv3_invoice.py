"""LayoutLMv3 encoder with independent BIO classifiers for the invoice fields."""
import torch
from torch import nn
from torch.nn import functional as F
from transformers import LayoutLMv3Config, LayoutLMv3Model

from research.model.layoutlmv3_inputs import MODEL_DIR
from research.model.layoutlmv3_targets import FIELD_TYPES, IGNORE, TAG_COUNT


class InvoiceLayoutLMv3(nn.Module):
    def __init__(self, backbone: LayoutLMv3Model):
        super().__init__()
        self.backbone = backbone
        config = backbone.config
        self.dropout = nn.Dropout(config.hidden_dropout_prob)
        self.classifier = nn.Linear(config.hidden_size, len(FIELD_TYPES) * TAG_COUNT)
        nn.init.normal_(self.classifier.weight, mean=0.0, std=config.initializer_range)
        nn.init.zeros_(self.classifier.bias)

    @classmethod
    def from_local_checkpoint(cls):
        backbone = LayoutLMv3Model.from_pretrained(MODEL_DIR, local_files_only=True, use_safetensors=True)
        return cls(backbone)

    @classmethod
    def from_finetuned_weights(cls, path):
        from safetensors.torch import load_model

        config = LayoutLMv3Config.from_pretrained(MODEL_DIR, local_files_only=True)
        model = cls(LayoutLMv3Model(config))
        load_model(model, path)
        return model

    def forward(self, input_ids: torch.Tensor, **inputs: torch.Tensor) -> torch.Tensor:
        sequence = self.backbone(input_ids=input_ids, **inputs).last_hidden_state
        text = sequence[:, :input_ids.size(1)]
        return self.classifier(self.dropout(text)).unflatten(-1, (len(FIELD_TYPES), TAG_COUNT))


def field_loss(logits: torch.Tensor, targets: torch.Tensor, weights: torch.Tensor | None = None) -> torch.Tensor:
    return F.cross_entropy(logits.reshape(-1, TAG_COUNT), targets.reshape(-1), ignore_index=IGNORE, weight=weights)
