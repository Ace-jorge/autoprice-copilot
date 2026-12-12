"""Streamlit demo: a chat in Spanish over the same agent as the API and ``scripts/ask.py``.

Run it with ``uv run --env-file .env streamlit run app/streamlit_app.py``. The agent is
built once per process and shared by every browser tab; each tab keeps its own
``session_id``, so conversations never mix. Startup errors are not caught: Streamlit shows
them, and their message already names the command to run.

On Streamlit Community Cloud, settings come from the app's secrets: each root-level
secret is copied into an environment variable, where ``Settings`` reads it.
``DEMO_BUILD_MISSING_DATA`` lets the demo build its data at startup with the same scripts
the Dockerfile runs, and ``DEMO_QUESTION_LIMIT`` caps the questions per session.
"""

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

PAGE_TITLE = "AutoPrice Copilot"
INTRO = (
    "Asistente para autos usados: precio justo, anuncios parecidos y dudas de compra en "
    "México. Los precios están en USD: los datos son de EE. UU. y sirven como referencia."
)
INPUT_PLACEHOLDER = "Pregunta sobre un auto usado"
LOADING_MESSAGE = "Cargando el modelo de precios, los anuncios y los documentos..."
BUILDING_MESSAGE = (
    "Preparando los datos por primera vez (anuncios, modelo de precios e índice de "
    "documentos). Tarda unos minutos y solo pasa al arrancar el servidor."
)
LIMIT_MESSAGE = (
    "Llegaste al límite de {limit} preguntas de esta demo. Gracias por probarla: "
    "el código completo está en GitHub."
)
REPO_ROOT = Path(__file__).resolve().parents[1]
# The same order as the Dockerfile: the model trains on the listings the first one saves.
DATA_SCRIPTS = (
    "scripts/download_data.py",
    "scripts/train_price_model.py",
    "scripts/build_index.py",
)


@dataclass(frozen=True)
class Turn:
    question: str
    answer: AgentAnswer


@st.cache_resource(show_spinner=LOADING_MESSAGE)
def load_agent() -> CopilotAgent:
    """One agent per process (it holds every session's memory)."""
    settings = load_settings()
    if settings.demo_build_missing_data and data_is_missing(settings):
        with st.spinner(BUILDING_MESSAGE):
            build_data()
    return wiring.build_agent(settings)


def load_settings() -> Settings:
    """Settings from the environment, plus the app's root-level secrets if it has any.

    A variable already in the environment wins over a secret. Booleans are copied too
    (Streamlit itself copies only strings and numbers), so ``DEMO_BUILD_MISSING_DATA =
    true`` works in the secrets file with or without quotes. With no secrets file, as in
    local runs, nothing is copied.
    """
    if st.secrets.load_if_toml_exists():
        for name, value in st.secrets.items():
            if isinstance(value, str | int | float):
                os.environ.setdefault(name, str(value))
    return Settings()


def data_is_missing(settings: Settings) -> bool:
    """``True`` if the listings, the price model or the document index are not on disk.

    Only paths are checked: app/ is an entry layer and never imports data, pricing or rag.
    """
    listings = settings.listings_dir.is_dir() and any(settings.listings_dir.glob("*.parquet"))
    index = settings.chroma_dir.is_dir() and any(settings.chroma_dir.iterdir())
    return not (listings and index and settings.price_model_path.is_file())


def build_data() -> None:
    """Run the data scripts in order; a failing script stops the startup with its error."""
    for script in DATA_SCRIPTS:
        subprocess.run([sys.executable, str(REPO_ROOT / script)], check=True)


def main() -> None:
    """Draw the page: sidebar, the session's turns and the input box."""
    st.set_page_config(page_title=PAGE_TITLE, page_icon="🚗")
    st.title(PAGE_TITLE)
    st.caption(INTRO)
    agent = load_agent()
    limit = load_settings().demo_question_limit
    if "session_id" not in st.session_state:
        start_new_conversation()
    if "questions_asked" not in st.session_state:
        # Kept across "Nueva conversación", so a new chat does not reset the limit.
        st.session_state.questions_asked = 0
    with st.sidebar:
        st.markdown(f"**Proveedores, en orden:** {', '.join(agent.providers)}")
        if st.button("Nueva conversación"):
            start_new_conversation()
    for turn in st.session_state.turns:
        render_turn(turn)
    limit_reached = st.session_state.questions_asked >= limit
    if limit_reached:
        st.info(LIMIT_MESSAGE.format(limit=limit))
    if question := st.chat_input(INPUT_PLACEHOLDER, disabled=limit_reached):
        st.session_state.questions_asked += 1
        with st.chat_message("user"):
            st.markdown(escape_markdown(question))
        with st.chat_message("assistant"), st.spinner("Pensando..."):
            answer = agent.ask(question, st.session_state.session_id)
        st.session_state.turns.append(Turn(question, answer))
        st.rerun()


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
