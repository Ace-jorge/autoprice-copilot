"""Streamlit demo: a chat in Spanish over the same agent as the API and ``scripts/ask.py``.

Run it with ``uv run --env-file .env streamlit run app/streamlit_app.py``. The agent is
built once per process and shared by every browser tab; each tab keeps its own
``session_id``, so conversations never mix. Startup errors are not caught: Streamlit shows
them, and their message already names the command to run.
"""

import uuid
from dataclasses import dataclass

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


@dataclass(frozen=True)
class Turn:
    question: str
    answer: AgentAnswer


@st.cache_resource(show_spinner=LOADING_MESSAGE)
def load_agent() -> CopilotAgent:
    """One agent per process (it holds every session's memory)."""
    return wiring.build_agent(Settings())


def main() -> None:
    """Draw the page: sidebar, the session's turns and the input box."""
    st.set_page_config(page_title=PAGE_TITLE, page_icon="🚗")
    st.title(PAGE_TITLE)
    st.caption(INTRO)
    agent = load_agent()
    if "session_id" not in st.session_state:
        start_new_conversation()
    with st.sidebar:
        st.markdown(f"**Proveedores, en orden:** {', '.join(agent.providers)}")
        if st.button("Nueva conversación"):
            start_new_conversation()
    for turn in st.session_state.turns:
        render_turn(turn)
    if question := st.chat_input(INPUT_PLACEHOLDER):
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
