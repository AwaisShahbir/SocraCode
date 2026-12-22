import ast
import re
from typing import Any, List, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.categories import BugCategory

KNOWN_ERROR_TYPES = [
    "SyntaxError", "IndentationError", "NameError", "UnboundLocalError", "TypeError", "AttributeError",
    "IndexError", "KeyError", "ValueError", "RecursionError", "ArrayIndexOutOfBoundsException",
    "NullPointerException", "SegmentationFault", "ReturnError", "TimeoutError", "ZeroDivisionError", "WrongOutput",
]
# Words between quotes that say something about the kind of mistake; other quoted text is the student's own name
_TELLING = {"int", "str", "float", "list", "dict", "tuple", "NoneType", "None", "return", ":", ";", ")", "(", "}", "{", "]", "==", "="}
_JAVA = re.compile(r"\bpublic\s+(static|class)\b|\bSystem\.out\b")
_CPP = re.compile(r"#include|\bstd::|\bcout\b")


def _language(code: str) -> str:
    return "java" if _JAVA.search(code) else "cpp" if _CPP.search(code) else "python"


def clean_message(message: str) -> str:
    """The error message without the student's own names, so the model learns the message and not the program."""
    return re.sub(r"['\"‘’`]([^'\"‘’`]*)['\"‘’`]", lambda m: m.group(0) if m.group(1) in _TELLING else " NAME ", message)


class CodeFeatureExtractor:
    """
    Turns a program and its error into numbers: the error type, the message, the structure of the
    program and, for a wrong result, what our own repair ranker suspects. No pretrained embeddings.
    """

    def __init__(self, max_token_features: int = 160):
        self.max_token_features = max_token_features
        self.text_vectorizer = TfidfVectorizer(
            max_features=max_token_features, ngram_range=(1, 2), token_pattern=r"(?u)\b\w+\b|[^\w\s]", sublinear_tf=True
        )
        self.is_fitted = False

    def fit(self, messages: List[str]) -> "CodeFeatureExtractor":
        self.text_vectorizer.fit([clean_message(m) for m in messages])
        self.is_fitted = True
        return self

    def extract_single(self, code: str, error_type: str, message: str, ranker: Optional[Any] = None) -> np.ndarray:
        language = _language(code)
        kind = [float(error_type == t) for t in KNOWN_ERROR_TYPES] + [float(error_type not in KNOWN_ERROR_TYPES)]
        spoken = [float(language == name) for name in ("python", "java", "cpp")]
        words = self.words([message])[0]
        suspects = self._suspects(code, language, ranker) if error_type == "WrongOutput" else [0.0] * len(BugCategory)
        return np.concatenate([kind, spoken, self._structure(code), suspects, words]).astype(np.float32)

    def extract_batch(self, codes: List[str], error_types: List[str], messages: List[str], ranker: Optional[Any] = None) -> np.ndarray:
        return np.vstack([self.extract_single(c, t, m, ranker) for c, t, m in zip(codes, error_types, messages)])

    def words(self, messages: List[str]) -> np.ndarray:
        """The words of the messages as numbers, always the same width."""
        found = np.zeros((len(messages), self.max_token_features))
        if self.is_fitted:
            known = self.text_vectorizer.transform([clean_message(m) for m in messages]).toarray()
            found[:, : known.shape[1]] = known
        return found

    @staticmethod
    def _structure(code: str) -> List[float]:
        has = lambda pattern: float(bool(re.search(pattern, code)))
        silent = used_silent = 0.0
        try:
            tree = ast.parse(code)
            functions = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
            no_value = {name for name, f in functions.items() if not any(isinstance(n, ast.Return) and n.value for n in ast.walk(f))}
            bare = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
            calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in no_value]
            silent, used_silent = float(bool(no_value)), float(any(id(c) not in bare for c in calls))
        except (SyntaxError, ValueError):
            pass
        return [
            has(r"\bfor\b"), has(r"\bwhile\b"), has(r"\bif\b"), has(r"\breturn\b"), has(r"\[[^\]]+\]"), has(r"\binput\(|\bScanner\b|\bcin\b"),
            has(r"\bclass\b"), has(r"\+ 1\)|<="), has(r"[+\-*/]="), silent, used_silent, min(code.count("\n") / 30.0, 1.0),
        ]

    @staticmethod
    def _suspects(code: str, language: str, ranker: Optional[Any]) -> List[float]:
        """How much of the ranker's belief falls on each category."""
        from app.diagnosis.c_family_candidates import list_c_family_candidates
        from app.diagnosis.candidates import list_candidates
        from app.diagnosis.catalogue import MISTAKES
        from app.diagnosis.ranking import ranker as trained

        edits = list_candidates(code) if language == "python" else list_c_family_candidates(code, language)
        share = dict.fromkeys(BugCategory, 0.0)
        for chance, edit in (ranker or trained).rank(code, edits):
            share[MISTAKES[edit.mistake].category] += chance
        return [share[c] for c in BugCategory]
