"""Session memory: isolation, expiry, bounded size, one turn at a time."""

import asyncio

import pytest
from langgraph.graph import END, START, StateGraph

from app.core.exceptions import SessionNotFoundError
from app.orchestration.sessions import SessionStore
from app.orchestration.state import GuidanceState, new_situation, new_turn, to_observations


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


async def _use(store: SessionStore, session_id: str) -> None:
    async with store.use(session_id):
        pass


def _graph(store: SessionStore):
    graph = StateGraph(GuidanceState)
    graph.add_node("count", lambda s: {"step_count": s["step_count"] + 1})
    graph.add_edge(START, "count")
    graph.add_edge("count", END)
    return graph.compile(checkpointer=store.checkpointer)


async def test_state_is_remembered_between_turns_and_isolated_between_sessions():
    store = SessionStore(ttl_s=60, max_sessions=10)
    graph = _graph(store)
    first, second = store.create(), store.create()
    config = {"configurable": {"thread_id": first}}
    await graph.ainvoke({**new_situation(), **new_turn(text="a")}, config)
    state = await graph.ainvoke(new_turn(choice="yes"), config)
    assert state["step_count"] == 2
    assert (state["text"], state["choice"]) == (None, "yes")
    assert (await graph.aget_state({"configurable": {"thread_id": second}})).values == {}


async def test_session_expires_and_its_content_is_deleted():
    clock = Clock()
    store = SessionStore(ttl_s=60, max_sessions=10, clock=clock)
    session_id = store.create()
    config = {"configurable": {"thread_id": session_id}}
    await _graph(store).ainvoke({**new_situation(), **new_turn(text="secret")}, config)
    clock.now = 59
    await _use(store, session_id)
    clock.now = 118  # the last use renewed the session
    await _use(store, session_id)
    clock.now = 200
    with pytest.raises(SessionNotFoundError):
        await _use(store, session_id)
    assert store.checkpointer.get_tuple(config) is None


async def test_oldest_session_makes_room_but_never_a_running_one():
    store = SessionStore(ttl_s=60, max_sessions=2)
    running, idle = store.create(), store.create()
    async with store.use(running):
        newest = store.create()
    assert len(store) == 2
    await _use(store, running)
    await _use(store, newest)
    with pytest.raises(SessionNotFoundError):
        await _use(store, idle)


async def test_two_turns_of_a_session_never_overlap():
    store = SessionStore(ttl_s=60, max_sessions=2)
    session_id = store.create()
    log: list[str] = []

    async def turn(name: str) -> None:
        async with store.use(session_id):
            log.append(f"{name} in")
            await asyncio.sleep(0)
            log.append(f"{name} out")

    await asyncio.gather(turn("a"), turn("b"))
    assert log == ["a in", "a out", "b in", "b out"]


def test_state_converts_to_domain_observations():
    state = new_situation()
    state["observations"]["breathing"] = "absent"
    state["signs"] = ["fall"]
    observations = to_observations(state)
    assert observations.breathing.value == "absent"
    assert observations.reported_signs[0].sign.value == "fall"
    assert new_situation()["observations"]["breathing"] == "unknown"  # nothing shared
