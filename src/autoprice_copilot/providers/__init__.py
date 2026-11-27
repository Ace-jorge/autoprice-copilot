"""LLM providers behind one factory (see ``providers.factory.get_chat_model``).

Nothing is re-exported here on purpose: each adapter imports its own SDK, and asking
for one provider must not load the SDKs of the others.
"""
