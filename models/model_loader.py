from dataclasses import dataclass
from typing import Any
import os

import torch
import streamlit as st
from transformers import (
    pipeline,
    AutoTokenizer,
    AutoModelForSequenceClassification,
)

ROBERTA_SENTIMENT_MODEL = "cardiffnlp/twitter-roberta-base-sentiment-latest"
ROBERTA_EMOTION_MODEL = "j-hartmann/emotion-english-distilroberta-base"
DEBERTA_NLI_MODEL = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"

# Inference-only + CPU threading tuning (big win on Streamlit/CPU boxes).
torch.set_grad_enabled(False)
try:
    _threads = int(os.getenv("AUDIT_TORCH_THREADS", str(max(1, (os.cpu_count() or 4)))))
    torch.set_num_threads(_threads)
except Exception:
    pass


def _use_cuda() -> bool:
    return torch.cuda.is_available()


def _device() -> int:
    return 0 if _use_cuda() else -1


def _torch_device() -> torch.device:
    return torch.device("cuda" if _use_cuda() else "cpu")


@dataclass
class RobertaModels:
    sentiment: Any
    emotion: Any
    device: torch.device


@dataclass
class DebertaModels:
    tokenizer: Any
    model: Any
    zeroshot: Any
    device: torch.device


# Module-level caches so hot paths don't hit the Streamlit cache hashing
# machinery on every attribute access.
_ROBERTA: RobertaModels | None = None
_DEBERTA: DebertaModels | None = None


@st.cache_resource(show_spinner=False)
def load_roberta_models() -> RobertaModels:
    global _ROBERTA
    if _ROBERTA is not None:
        return _ROBERTA

    device = _device()
    sentiment = pipeline(
        "sentiment-analysis",
        model=ROBERTA_SENTIMENT_MODEL,
        tokenizer=ROBERTA_SENTIMENT_MODEL,
        device=device,
        truncation=True,
        max_length=512,
    )
    emotion = pipeline(
        "text-classification",
        model=ROBERTA_EMOTION_MODEL,
        tokenizer=ROBERTA_EMOTION_MODEL,
        top_k=None,
        device=device,
        truncation=True,
        max_length=512,
    )
    _ROBERTA = RobertaModels(sentiment=sentiment, emotion=emotion, device=_torch_device())
    return _ROBERTA


@st.cache_resource(show_spinner=False)
def load_deberta_models() -> DebertaModels:
    global _DEBERTA
    if _DEBERTA is not None:
        return _DEBERTA

    device = _device()
    tokenizer = AutoTokenizer.from_pretrained(DEBERTA_NLI_MODEL, use_fast=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        DEBERTA_NLI_MODEL,
        torch_dtype=torch.float16 if device == 0 else torch.float32,
        low_cpu_mem_usage=True,
    )
    model.eval()
    model.requires_grad_(False)

    if device == 0:
        torch.backends.cuda.matmul.allow_tf32 = True
        model = model.half().cuda()
    else:
        model = model.float()
        model = torch.ao.quantization.quantize_dynamic(
            model, {torch.nn.Linear}, dtype=torch.qint8
        )

    zeroshot = pipeline(
        "zero-shot-classification",
        model=model,
        tokenizer=tokenizer,
        device=device,
    )
    _DEBERTA = DebertaModels(
        tokenizer=tokenizer,
        model=model,
        zeroshot=zeroshot,
        device=_torch_device(),
    )
    return _DEBERTA


class AuditModels:
    """Lazy facade, same attribute names the engine already uses."""

    @property
    def device(self) -> int:
        return _device()

    @property
    def torch_device(self) -> torch.device:
        return _torch_device()

    @property
    def roberta_sentiment(self):
        return load_roberta_models().sentiment

    @property
    def roberta_emotion(self):
        return load_roberta_models().emotion

    @property
    def deberta_zeroshot(self):
        return load_deberta_models().zeroshot

    @property
    def deberta_nli_tokenizer(self):
        return load_deberta_models().tokenizer

    @property
    def deberta_nli_model(self):
        return load_deberta_models().model

    def warm_roberta(self) -> None:
        load_roberta_models()

    def warm_deberta(self) -> None:
        load_deberta_models()


def load_audit_models() -> AuditModels:
    return AuditModels()