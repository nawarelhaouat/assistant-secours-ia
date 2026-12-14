"""Future deterministic orchestration (LangGraph, Sprint 3).

Sprint 1 keeps the pipeline as plain async functions in ``app.nlp.service`` with
explicit inputs/outputs, so each step can later become a LangGraph node without
changing the domain or inference layers.
"""
