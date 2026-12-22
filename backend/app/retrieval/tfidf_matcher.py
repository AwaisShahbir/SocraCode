from collections import Counter
import math
import os
import re
from typing import Dict, List
from app.categories import BugCategory
from app.retrieval.examples_library import WORKED_EXAMPLES, WorkedExample, get_examples_by_category

if os.getenv("SOCRA_DISABLE_ML", "").lower() in ("1", "true", "yes"):
    _HAS_SKLEARN = False
else:
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        _HAS_SKLEARN = True
    except (ImportError, OSError):
        _HAS_SKLEARN = False

_TOKEN_PATTERN = re.compile(r"\b\w+\b|[^\w\s]")


def _tokenize(text: str) -> List[str]:
    return _TOKEN_PATTERN.findall(text.lower())


def _compute_tfidf_vector(text: str, idf: Dict[str, float]) -> Dict[str, float]:
    counts = Counter(_tokenize(text))
    vec = {tok: count * idf.get(tok, 0.0) for tok, count in counts.items() if tok in idf}
    norm = math.sqrt(sum(v * v for v in vec.values()))
    if norm > 0.0:
        return {tok: v / norm for tok, v in vec.items()}
    return vec


class TFIDFExampleRetriever:
    """Retrieves relevant parallel worked examples for Level 4 hints using TF-IDF."""

    def __init__(self):
        self.examples = WORKED_EXAMPLES
        self.corpus = [
            f"{ex.title} {ex.problem_description} {ex.code} {ex.explanation}"
            for ex in self.examples
        ]
        if _HAS_SKLEARN:
            self.vectorizer = TfidfVectorizer(token_pattern=r"(?u)\b\w+\b|[^\w\s]")
            self.tfidf_matrix = self.vectorizer.fit_transform(self.corpus)
        else:
            doc_freq: Counter[str] = Counter()
            for doc in self.corpus:
                doc_freq.update(set(_tokenize(doc)))
            n_docs = len(self.corpus)
            self._idf = {
                tok: math.log((1 + n_docs) / (1 + df)) + 1.0
                for tok, df in doc_freq.items()
            }
            self._corpus_vectors = [
                _compute_tfidf_vector(doc, self._idf) for doc in self.corpus
            ]

    def retrieve(
        self,
        category: BugCategory,
        student_code: str,
        error_text: str = "",
        language: str = "python",
    ) -> WorkedExample:
        """Find the most similar worked example matching the bug category and language."""
        category_examples = get_examples_by_category(category, language=language)
        if not category_examples:
            # Fallback to first available example if category not found
            return self.examples[0]

        if len(category_examples) == 1:
            return category_examples[0]

        # If multiple examples exist for the category, use TF-IDF cosine similarity
        query_text = f"{student_code} {error_text}"
        best_score = -1.0
        best_example = category_examples[0]

        if _HAS_SKLEARN:
            query_vec = self.vectorizer.transform([query_text])
            for ex in category_examples:
                idx = self.examples.index(ex)
                sim = cosine_similarity(query_vec, self.tfidf_matrix[idx : idx + 1])[0][0]
                if sim > best_score:
                    best_score = sim
                    best_example = ex
        else:
            query_vec = _compute_tfidf_vector(query_text, self._idf)
            for ex in category_examples:
                idx = self.examples.index(ex)
                doc_vec = self._corpus_vectors[idx]
                sim = sum(val * doc_vec.get(tok, 0.0) for tok, val in query_vec.items())
                if sim > best_score:
                    best_score = sim
                    best_example = ex

        return best_example


_default_retriever = TFIDFExampleRetriever()

def retrieve_worked_example(
    category: BugCategory,
    student_code: str,
    error_text: str = "",
    language: str = "python",
) -> WorkedExample:
    return _default_retriever.retrieve(category, student_code, error_text, language=language)


def most_similar(query: str, documents: List[str]) -> int:
    """Index of the document closest to the query (own TF-IDF, no ML library needed)."""
    doc_freq = Counter(tok for doc in documents for tok in set(_tokenize(doc)))
    idf = {tok: math.log((1 + len(documents)) / (1 + df)) + 1.0 for tok, df in doc_freq.items()}
    wanted = _compute_tfidf_vector(query, idf)
    scores = [
        sum(v * wanted.get(tok, 0.0) for tok, v in _compute_tfidf_vector(doc, idf).items())
        for doc in documents
    ]
    return scores.index(max(scores))
