"""Deterministic orchestration with LangGraph.

The graphs only connect Python functions that already exist (classification,
rules, retrieval): each node is a plain function and each branch is a rule in
code. The LLM never chooses the next node.
"""
