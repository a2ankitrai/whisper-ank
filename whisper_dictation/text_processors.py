"""Text processing pipeline: filler removal and snippet expansion."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod


class TextProcessor(ABC):
    """Abstract base class for text processors."""

    @abstractmethod
    def process(self, text: str) -> str:
        """Process the text and return the result."""
        pass


class FillerRemover(TextProcessor):
    """Removes hesitation sounds ("um", "uh", "hmm") from transcribed text.

    Only pure hesitation sounds are removed. Words that are *sometimes*
    fillers ("like", "right", "well", "actually", "you know") carry meaning
    far too often ("I like it", "turn right") to strip blindly.
    """

    # A hesitation sound plus the punctuation that usually trails it.
    _FILLER = re.compile(
        r"(?<![\w'-])(?:um+|uh+|uhm+|erm+|ah+|eh+|hm+|mm+)(?![\w'-])"
        r"(\s*(?:\.\.\.|…|[,.!?]))?",
        re.IGNORECASE,
    )
    _SENTENCE_START = re.compile(r"(?:^|[.!?…])\s*$")

    def process(self, text: str) -> str:
        """Remove hesitation sounds and tidy the punctuation they leave behind."""
        if not text:
            return text

        out = ""
        pos = 0
        capitalize_next = False
        for match in self._FILLER.finditer(text):
            out += self._segment(text[pos:match.start()], capitalize_next)
            if text[pos:match.start()].strip():
                capitalize_next = False
            pos = match.end()
            trailing = (match.group(1) or "").strip()
            if self._SENTENCE_START.search(out):
                # "Hmm. Okay" / "Um, so": drop it with its punctuation, and
                # keep that sentence capitalised if the filler started it.
                capitalize_next = capitalize_next or match.group(0)[:1].isupper()
            elif trailing in (".", "!", "?", "...", "…"):
                # "I said um." keeps its full stop; "Hello, um." loses the comma.
                out = out.rstrip().rstrip(",") + trailing + " "
            else:
                out += " "
        out += self._segment(text[pos:], capitalize_next)

        result = re.sub(r"\s+", " ", out)
        result = re.sub(r"\s+([,.!?;:])", r"\1", result)  # "so ," -> "so,"
        result = re.sub(r",(?:\s*,)+", ",", result)  # ", ," -> ","
        return result.strip(" ,")

    @staticmethod
    def _segment(segment: str, capitalize: bool) -> str:
        """The text between fillers, its first letter capitalised if asked."""
        if not capitalize:
            return segment
        return re.sub(r"^(\W*)([a-z])", lambda m: m.group(1) + m.group(2).upper(), segment)


class SnippetExpander(TextProcessor):
    """Expands voice command snippets to predefined text."""

    def __init__(self, snippets: dict[str, str]):
        self.snippets = {k.lower(): v for k, v in snippets.items()}

    def process(self, text: str) -> str:
        """Check if text matches a snippet trigger and expand it."""
        if not text:
            return text

        # Check for exact match (case-insensitive)
        lower_text = text.lower().strip()
        if lower_text in self.snippets:
            return self.snippets[lower_text]

        # Check for "insert X" pattern
        if lower_text.startswith("insert "):
            snippet_name = lower_text[7:].strip()
            if snippet_name in self.snippets:
                return self.snippets[snippet_name]

        return text


class WordCorrector(TextProcessor):
    """Replaces commonly mis-transcribed words with their correct spelling.

    `corrections` maps what Whisper wrote ("kraxam") to what you meant
    ("Kragzam"). Matching is case-insensitive on whole words; the longest
    variants are tried first so multi-word entries beat their parts.
    """

    def __init__(self, corrections: dict[str, str]):
        variants = sorted(
            (k.strip() for k in corrections if k.strip()), key=len, reverse=True
        )
        self.corrections = {k.strip().lower(): v for k, v in corrections.items()}
        self._pattern = (
            re.compile(
                r"(?<!\w)(" + "|".join(re.escape(v) for v in variants) + r")(?!\w)",
                re.IGNORECASE,
            )
            if variants
            else None
        )

    def process(self, text: str) -> str:
        if not text or self._pattern is None:
            return text
        return self._pattern.sub(
            lambda m: self.corrections[m.group(1).lower()], text
        )
