"""Streamlit demo: a chat in Spanish over the same agent as the API and ``scripts/ask.py``.

Run it with ``uv run --env-file .env streamlit run app/streamlit_app.py``. The agent is
built once per process and shared by every browser tab; each tab keeps its own
``session_id``, so conversations never mix. Startup errors are not caught: Streamlit shows
them, and their message already names the command to run.

On a public host (Streamlit Community Cloud, phase 12) settings come from the app's
secrets: root-level secrets **overwrite** environment variables, as Streamlit itself does
(locally and in Docker there is no secrets file). ``DEMO_BUILD_MISSING_DATA`` builds the
missing data with the Dockerfile's scripts, and ``DEMO_QUESTION_LIMIT`` caps the questions
per browser session.
"""

import logging
import os
import subprocess
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

import streamlit as st

from autoprice_copilot import wiring
from autoprice_copilot.agent.copilot import AgentAnswer, CopilotAgent
from autoprice_copilot.config import Settings

logger = logging.getLogger(__name__)

PAGE_TITLE = "AutoPrice Copilot"
INTRO = (
    "Asistente para autos usados: precio justo, anuncios parecidos y dudas de compra en "
    "México. Los precios están en USD: los datos son de EE. UU. y sirven como referencia."
)
INPUT_PLACEHOLDER = "Pregunta sobre un auto usado"
LOADING_MESSAGE = (
    "Cargando el modelo de precios, los anuncios y los documentos... En un servidor nuevo "
    "también se preparan los datos por primera vez, y eso tarda unos minutos."
)
BUILD_FAILED_MESSAGE = (
    "No se pudieron preparar los datos de la demo: falló `{script}`. Los detalles están en "
    "el registro del servidor. Recarga la página para intentarlo de nuevo."
)
LIMIT_MESSAGE = (
    "Llegaste al límite de {limit} preguntas de esta demo. Gracias por probarla: el código "
    "está en GitHub."
)
REPO_ROOT = Path(__file__).resolve().parents[1]
# The Dockerfile's order: the price model trains on the listings the first script saves.
DATA_SCRIPTS = (
    "scripts/download_data.py",
    "scripts/train_price_model.py",
    "scripts/build_index.py",
)


class DemoDataBuildError(Exception):
    """A data script failed while the demo built its data at startup."""

    def __init__(self, script: str) -> None:
        super().__init__(f"{script} failed while building the demo data")
        self.script = script


@dataclass(frozen=True)
class Turn:
    question: str
    answer: AgentAnswer


def copy_secrets_to_environment() -> None:
    """Copy the app's root-level scalar secrets into ``os.environ``, overwriting.

    Streamlit promotes strings and numbers itself but not booleans; copying every scalar
    here keeps one explicit rule. Booleans are checked first because ``bool`` is an ``int``.
    TOML sections are skipped. With no secrets file, as in local runs, nothing is copied.
    """
    if not st.secrets.load_if_toml_exists():
        return
    for name, value in st.secrets.items():
        if isinstance(value, bool):
            os.environ[name] = "true" if value else "false"
        elif isinstance(value, str | int | float):
            os.environ[name] = str(value)


@st.cache_resource(show_spinner=LOADING_MESSAGE)
def load_agent() -> CopilotAgent:
    """One agent per process (it holds every session's memory).

    A raised error is not cached, so a failed data build is tried again on the next load.
    """
    settings = Settings()
    if settings.demo_build_missing_data and data_is_missing(settings):
        build_data()
    return wiring.build_agent(settings)


def data_is_missing(settings: Settings) -> bool:
    """``True`` if the listings, the price model or the document index are not on disk.

    Only paths are checked: app/ is an entry layer and never imports data, pricing or rag.
    """
    listings = settings.listings_dir.is_dir() and any(settings.listings_dir.glob("*.parquet"))
    index = settings.chroma_dir.is_dir() and any(settings.chroma_dir.iterdir())
    return not (listings and index and settings.price_model_path.is_file())


def build_data() -> None:
    """Run every data script in order; each one overwrites what a partial run left."""
    for script in DATA_SCRIPTS:
        logger.info("Building the demo data: %s", script)
        try:
            subprocess.run([sys.executable, script], check=True, cwd=REPO_ROOT)
        except (subprocess.CalledProcessError, OSError) as error:
            logger.error("Building the demo data failed at %s: %s", script, error)
            raise DemoDataBuildError(script) from error


def main() -> None:
    """Draw the page: sidebar, the session's turns and the input box."""
    st.set_page_config(page_title=PAGE_TITLE, page_icon="🚗")
    copy_secrets_to_environment()
    st.title(PAGE_TITLE)
    st.caption(INTRO)
    question_limit = Settings().demo_question_limit
    try:
        agent = load_agent()
    except DemoDataBuildError as error:
        st.error(BUILD_FAILED_MESSAGE.format(script=error.script))
        st.stop()
    if "session_id" not in st.session_state:
        start_new_conversation()
    with st.sidebar:
        st.markdown(f"**Proveedores, en orden:** {', '.join(agent.providers)}")
        if st.button("Nueva conversación"):
            start_new_conversation()
    for turn in st.session_state.turns:
        render_turn(turn)
    limit_reached = question_limit_reached(question_limit)
    if question := st.chat_input(INPUT_PLACEHOLDER, disabled=limit_reached):
        st.session_state.questions_asked += 1
        with st.chat_message("user"):
            st.markdown(escape_markdown(question))
        with st.chat_message("assistant"), st.spinner("Pensando..."):
            answer = agent.ask(question, st.session_state.session_id)
        st.session_state.turns.append(Turn(question, answer))
        st.rerun()


def question_limit_reached(limit: int | None) -> bool:
    """Show the limit message once the session has used its questions (``None``: no limit).

    The count lives in the browser session and survives "Nueva conversación"; reloading the
    page starts a new session, so it slows casual use down but is not a security control.
    """
    if "questions_asked" not in st.session_state:
        st.session_state.questions_asked = 0
    if limit is None or st.session_state.questions_asked < limit:
        return False
    st.info(LIMIT_MESSAGE.format(limit=limit))
    return True


def start_new_conversation() -> None:
    """A new ``session_id`` means a new memory in the agent."""
    st.session_state.session_id = uuid.uuid4().hex
    st.session_state.turns = []


def render_turn(turn: Turn) -> None:
    with st.chat_message("user"):
        st.markdown(escape_markdown(turn.question))
    with st.chat_message("assistant"):
        st.markdown(escape_markdown(turn.answer.answer))
        render_details(turn.answer)


def render_details(answer: AgentAnswer) -> None:
    """Provider, status and tool calls; never provider errors or raw tool outputs."""
    with st.expander("Detalles"):
        st.markdown(f"Proveedor: `{answer.provider or 'ninguno'}` · Estado: `{answer.status}`")
        if not answer.tool_calls:
            st.markdown("Sin herramientas.")
        for call in answer.tool_calls:
            st.markdown(f"Herramienta: `{call.name or 'sin nombre'}`")
            if call.arguments is None:
                st.markdown("Argumentos no válidos.")
            else:
                st.json(call.arguments)


def escape_markdown(text: str) -> str:
    """Streamlit renders ``$...$`` as LaTeX; a price like "$20,000" must stay text."""
    return text.replace("$", r"\$")


main()
