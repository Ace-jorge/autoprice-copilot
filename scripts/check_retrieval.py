"""Calibrate RAG_MIN_SCORE: best retrieval score of questions the documents do and do not cover.

Usage: uv run python scripts/check_retrieval.py   (after scripts/build_index.py)
No LLM is involved. It prints, for each fixed question, the best fragment and its score,
whether it passes the current RAG_MIN_SCORE, and the threshold that separates the two
groups best. On a tie it picks the higher threshold: "I don't know" beats a wrong source.

This is a calibration aid, not the phase 4 evaluation (no metrics by category, no LLM).
"""

import logging
import sys
from dataclasses import dataclass

from autoprice_copilot.config import Settings
from autoprice_copilot.wiring import build_retriever

THRESHOLD_STEP = 0.005


@dataclass(frozen=True)
class CalibrationQuestion:
    text: str
    covered: bool  # True when the documents answer it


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
    """Print the best score of every question and the threshold that separates them best."""
    sys.stdout.reconfigure(encoding="utf-8")  # Windows consoles default to cp1252.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    settings = Settings()
    retriever = build_retriever(settings)
    print(f"Current RAG_MIN_SCORE: {settings.rag_min_score:.3f}\n")
    print("| # | Pregunta | Grupo | Mejor puntuación | Mejor fragmento | Pasa |")
    print("|---|---|---|---|---|---|")
    scores: list[tuple[float, bool]] = []
    for number, question in enumerate(QUESTIONS, start=1):
        best = retriever.search(question.text)[0]
        scores.append((best.score, question.covered))
        group = "con respuesta" if question.covered else "sin respuesta"
        passes = "sí" if best.score >= settings.rag_min_score else "no"
        source = f"{best.document_id}:{best.chunk_index}"
        print(f"| {number} | {question.text} | {group} | {best.score:.3f} | {source} | {passes} |")
    _print_best_threshold(scores)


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
