"""The stateless /api/assist pipeline is a LangGraph workflow."""

from app.orchestration.assistance import AssistanceService


def test_graph_connects_classification_then_retrieval():
    graph = AssistanceService(classification=None, retriever=None).graph.get_graph()  # type: ignore[arg-type]
    edges = {(e.source, e.target) for e in graph.edges}
    assert edges == {
        ("__start__", "classify"),
        ("classify", "retrieve"),
        ("classify", "__end__"),
        ("retrieve", "__end__"),
    }
