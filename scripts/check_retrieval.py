"""Calibrate RAG_MIN_SCORE and compare two document indexes, with fixed questions.

Usage: uv run python scripts/check_retrieval.py   (after scripts/build_index.py)
No LLM is involved. It prints:

1. The environment (platform, Python, the packages that affect the vectors, the embedding
   model with its query and document prefixes, and top_k), one kind of field per line.
2. For each fixed question, the best fragment and its score, whether it passes the current
   RAG_MIN_SCORE, and the threshold that separates the two groups best. On a tie it picks
   the higher threshold: "I don't know" beats a wrong source.
3. The full top-k of each question, one line per question. Run the script against two
   indexes (for example on the host and inside the Docker image) and ``diff`` the outputs:
   see "Reproducibility of the index" in docs/DATOS.md.

This is a calibration aid, not the phase 4 evaluation (no metrics by category, no LLM).
"""

import logging
import platform
import sys
from dataclasses import dataclass
from importlib import metadata

from autoprice_copilot.config import Settings
from autoprice_copilot.rag.base import RetrievedChunk
from autoprice_copilot.wiring import build_retriever

THRESHOLD_STEP = 0.005
# The packages that tokenize, embed and store the fragments: a different version of any of
# them can change the vectors or the ranking.
REPORTED_PACKAGES = (
    "chromadb",
    "numpy",
    "sentence-transformers",
    "tokenizers",
    "torch",
    "transformers",
)
NOT_INSTALLED = "not installed"
TOP_K_HEADING = "## Top-k per question"
TOP_K_SEPARATOR = " | "


@dataclass(frozen=True)
class CalibrationQuestion:
    text: str
    covered: bool  # True when the documents answer it


QuestionResult = tuple[CalibrationQuestion, list[RetrievedChunk]]

QUESTIONS = (
    CalibrationQuestion("¿Qué debo revisar en el REPUVE antes de comprar un auto usado?", True),
    CalibrationQuestion("¿Qué documentos debe tener un auto seminuevo?", True),
    CalibrationQuestion("¿Qué es un endoso en la factura de un auto?", True),
    CalibrationQuestion("¿Cómo sé si un auto estuvo inundado?", True),
    CalibrationQuestion("¿Cómo detecto si le bajaron el kilometraje a un auto?", True),
    CalibrationQuestion("¿Qué diferencia hay entre una transmisión CVT y una automática?", True),
    CalibrationQuestion("¿Qué significa que las llantas se gasten de un solo lado?", True),
    CalibrationQuestion("¿Para qué sirve un escáner OBD-II al comprar un auto?", True),
    CalibrationQuestion("¿Cómo pago de forma segura al comprarle un auto a un particular?", True),
    CalibrationQuestion("¿Qué debe incluir un contrato de compraventa de un auto?", True),
    CalibrationQuestion("¿Qué es la tracción integral?", True),
    CalibrationQuestion("¿Qué reviso en una pickup usada que se usó para trabajo?", True),
    CalibrationQuestion("¿Cuántos caballos de fuerza tiene un Lamborghini Countach 1985?", False),
    CalibrationQuestion("¿Cuántos kilómetros por litro rinde un Nissan Versa 2020?", False),
    CalibrationQuestion("¿De cuántos litros es el tanque de una Toyota Hilux?", False),
    CalibrationQuestion("¿Qué motor trae el Ford Mustang 1967?", False),
    CalibrationQuestion("¿Cuál es la capital de Francia?", False),
    CalibrationQuestion("¿Quién ganó el mundial de futbol de 2010?", False),
    CalibrationQuestion("Dame una receta de enchiladas verdes.", False),
    CalibrationQuestion("¿Cómo instalo Python en Windows?", False),
)


def main() -> None:
    """Print the environment, the calibration table and the full top-k of every question."""
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    retriever = build_retriever(settings)
    # One search per question, shared by both sections: they cannot disagree.
    results = [(question, retriever.search(question.text)) for question in QUESTIONS]
    _print_environment(settings)
    _print_calibration(results, settings.rag_min_score)
    _print_top_k(results)


def _print_environment(settings: Settings) -> None:
    """One line per kind of field, so a diff shows which kind changed."""
    versions = " | ".join(f"{package} {_version(package)}" for package in REPORTED_PACKAGES)
    print(f"Platform: {platform.platform()}")
    print(f"Python: {platform.python_version()}")
    print(f"Packages: {versions}")
    # repr shows the prefixes' trailing space, and any stray quote (issue #13).
    print(
        f"Embedding model: {settings.embedding_model_id}@{settings.embedding_model_revision}"
        f" | query prefix: {settings.embedding_query_prefix!r}"
        f" | document prefix: {settings.embedding_document_prefix!r}"
        f" | top_k: {settings.rag_top_k}\n"
    )


def _version(package: str) -> str:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return NOT_INSTALLED


def _print_calibration(results: list[QuestionResult], min_score: float) -> None:
    print(f"Current RAG_MIN_SCORE: {min_score:.3f}\n")
    print("| # | Pregunta | Grupo | Mejor puntuación | Mejor fragmento | Pasa |")
    print("|---|---|---|---|---|---|")
    scores: list[tuple[float, bool]] = []
    for number, (question, chunks) in enumerate(results, start=1):
        best = chunks[0]
        scores.append((best.score, question.covered))
        group = "con respuesta" if question.covered else "sin respuesta"
        passes = "sí" if best.score >= min_score else "no"
        source = f"{best.document_id}:{best.chunk_index}"
        print(f"| {number} | {question.text} | {group} | {best.score:.3f} | {source} | {passes} |")
    _print_best_threshold(scores)


def _print_top_k(results: list[QuestionResult]) -> None:
    """Every fragment returned, one line per question, meant for ``diff`` between indexes.

    Four decimals: near-ties in the lower-ranked fragments are what issue #13 was about.
    """
    print(f"\n{TOP_K_HEADING}")
    for number, (_question, chunks) in enumerate(results, start=1):
        fragments = TOP_K_SEPARATOR.join(
            f"{chunk.document_id}:{chunk.chunk_index} {chunk.score:.4f}" for chunk in chunks
        )
        print(f"{number:02d} {fragments}")


def _print_best_threshold(scores: list[tuple[float, bool]]) -> None:
    covered = [score for score, is_covered in scores if is_covered]
    uncovered = [score for score, is_covered in scores if not is_covered]
    lowest_covered, highest_uncovered = min(covered), max(uncovered)
    print(f"\nCovered: min {lowest_covered:.3f}, max {max(covered):.3f}")
    print(f"Not covered: min {min(uncovered):.3f}, max {highest_uncovered:.3f}")
    if highest_uncovered < lowest_covered:
        # Separated: the middle of the gap leaves the same margin on both sides.
        # 3 decimals, like the scores: with 2, a gap under 0.01 could round below the
        # highest uncovered score and let it pass.
        threshold = round((highest_uncovered + lowest_covered) / 2, 3)
        print(f"Groups separated. Suggested threshold (middle of the gap): {threshold:.3f}")
    else:
        # Overlap: reject every uncovered question, even if some covered ones are lost.
        threshold = round(highest_uncovered + THRESHOLD_STEP, 3)
        print(f"Groups overlap. Suggested threshold (no uncovered question passes): {threshold}")
    rejected = sum(score < threshold for score in covered)
    print(f"With it: {rejected} of {len(covered)} covered questions would get 'no sé'.")


if __name__ == "__main__":
    main()
