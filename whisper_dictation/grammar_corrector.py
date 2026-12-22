"""Grammar correction: LanguageTool (rule-based) or Gramformer (AI-based)."""

from __future__ import annotations

import re
import sys
import threading
from abc import abstractmethod

from .text_processors import TextProcessor


class GrammarCorrector(TextProcessor):
    """Abstract base class for grammar correctors."""

    @abstractmethod
    def correct(self, text: str) -> str:
        """Apply grammar corrections to text."""
        pass

    def process(self, text: str) -> str:
        """TextProcessor interface - delegates to correct()."""
        return self.correct(text)

    def warm_up(self) -> None:
        """Load the checker ahead of time so the first dictation isn't slow."""


class LanguageToolCorrector(GrammarCorrector):
    """Corrects grammar using LanguageTool (rule-based, lazy-loaded)."""

    def __init__(self, language: str = "en-US"):
        self.language = language
        self._tool = None

    def warm_up(self) -> None:
        self._load_tool()

    def _load_tool(self):
        """Lazy-load LanguageTool on first use."""
        if self._tool is None:
            import language_tool_python
            print("⏳ Loading LanguageTool grammar checker...")
            self._tool = language_tool_python.LanguageTool(self.language)
            print("✅ Grammar checker loaded!")
        return self._tool

    def correct(self, text: str) -> str:
        """Apply grammar corrections to text."""
        if not text:
            return text
        tool = self._load_tool()
        corrected = tool.correct(text)
        return corrected


class GramformerCorrector(GrammarCorrector):
    """Corrects grammar using Gramformer (AI-based transformer model, lazy-loaded)."""

    def __init__(self):
        self._model = None
        self._load_lock = threading.Lock()

    def warm_up(self) -> None:
        self._load_model()

    def _load_model(self):
        """Lazy-load Gramformer on first use (or from warm_up)."""
        with self._load_lock:
            return self._load_model_locked()

    def _load_model_locked(self):
        if self._model is None:
            try:
                # Patch for transformers>=4.40 compatibility (use_auth_token -> token)
                import transformers
                original_from_pretrained = transformers.T5ForConditionalGeneration.from_pretrained
                def patched_from_pretrained(*args, **kwargs):
                    kwargs.pop('use_auth_token', None)
                    return original_from_pretrained(*args, **kwargs)
                transformers.T5ForConditionalGeneration.from_pretrained = patched_from_pretrained

                from gramformer import Gramformer
                import torch

                print("⏳ Loading Gramformer AI grammar checker...")
                torch.manual_seed(1212)
                # models=1 is the corrector model
                self._model = Gramformer(models=1, use_gpu=False)
                print("✅ Gramformer loaded!")
            except ImportError as e:
                print(f"⚠️  Gramformer not available: {e}", file=sys.stderr)
                print(
                    "   Install with: pip install torch "
                    "git+https://github.com/PrithivirajDamodaran/Gramformer.git "
                    "&& python -m spacy download en_core_web_sm"
                )
                # Fall back to pass-through
                self._model = "unavailable"
        return self._model

    def correct(self, text: str) -> str:
        """Apply AI-based grammar corrections to text."""
        if not text:
            return text

        model = self._load_model()
        if model == "unavailable":
            return text

        # The model writes at most ~128 tokens, so a whole dictation sent at
        # once loses everything past that point. Correct one sentence at a time.
        pieces = re.split(r"(?<=[.!?…])(\s+)", text)
        return "".join(
            piece if not piece.strip() else self._correct_sentence(model, piece)
            for piece in pieces
        )

    # A correction this much shorter than its input was cut off, not fixed.
    MIN_LENGTH_RATIO = 0.8
    # Longer runs can exceed the model's output limit, so leave them as spoken.
    MAX_WORDS = 60

    @staticmethod
    def _run_model(model, sentence: str) -> str:
        """Correct one sentence with greedy decoding.

        Gramformer's own correct() runs a 7-beam search with random sampling:
        about 3x slower, not deterministic, and no better on dictation.
        """
        if not hasattr(model, "correction_model"):
            return next(iter(model.correct(sentence, max_candidates=1)), "").strip()
        import torch

        tokenizer = model.correction_tokenizer
        input_ids = tokenizer.encode("gec: " + sentence, return_tensors="pt")
        with torch.inference_mode():
            output = model.correction_model.generate(
                input_ids.to(model.device), max_length=256, num_beams=1, do_sample=False
            )
        return tokenizer.decode(output[0], skip_special_tokens=True).strip()

    def _correct_sentence(self, model, sentence: str) -> str:
        if len(sentence.split()) > self.MAX_WORDS:
            return sentence
        try:
            corrected = self._run_model(model, sentence)
        except Exception as e:
            print(f"⚠️  Gramformer error: {e}", file=sys.stderr)
            return sentence
        if not corrected:
            return sentence
        if len(corrected) < len(sentence.strip()) * self.MIN_LENGTH_RATIO:
            return sentence
        return corrected


def create_grammar_corrector(engine: str | None, language: str = "en") -> GrammarCorrector | None:
    """Factory function to create the appropriate grammar corrector."""
    if engine is None:
        return None

    engine = engine.lower()
    if engine == "languagetool":
        # Map short language codes to LanguageTool format
        lt_lang = f"{language}-US" if language == "en" else language
        return LanguageToolCorrector(language=lt_lang)
    elif engine == "gramformer":
        return GramformerCorrector()
    else:
        print(f"⚠️  Unknown grammar engine: {engine}", file=sys.stderr)
        return None
