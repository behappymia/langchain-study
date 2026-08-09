"""Application resource lifecycle and checkpoint integration tests."""

from pathlib import Path
from typing import TypedDict

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from app.core.config import Settings
from app.infrastructure.resources import create_resources


class CounterState(TypedDict):
    value: int


def increment(state: CounterState) -> CounterState:
    return {"value": state["value"] + 1}


@pytest.mark.asyncio
async def test_resources_initialize_and_checkpoint_graph(tmp_path: Path) -> None:
    settings = Settings.model_validate(
        {
            "app_env": "test",
            "app_data_dir": tmp_path,
            "app_database_path": tmp_path / "app.db",
            "app_checkpoint_database_path": tmp_path / "checkpoints.db",
            "chroma_persist_directory": tmp_path / "chroma",
            "chroma_collection": "test_resources",
        }
    )

    async with create_resources(settings) as resources:
        assert await resources.database.ping() is True
        assert await resources.chroma.heartbeat() > 0
        await resources.documents.create(
            document_id="doc-1",
            name="persisted.txt",
            media_type="text/plain",
            size_bytes=9,
            sha256="c" * 64,
            storage_path="uploads/doc-1.txt",
        )

        builder = StateGraph(CounterState)
        builder.add_node("increment", increment)
        builder.add_edge(START, "increment")
        builder.add_edge("increment", END)
        graph = builder.compile(checkpointer=resources.checkpointer)
        config: RunnableConfig = {"configurable": {"thread_id": "thread-1"}}

        result = await graph.ainvoke(CounterState(value=1), config)
        snapshot = await graph.aget_state(config)

        assert result == {"value": 2}
        assert snapshot.values == {"value": 2}

    assert resources.database.is_connected is False
    assert settings.app_database_path.exists()
    assert settings.app_checkpoint_database_path.exists()

    async with create_resources(settings) as restored_resources:
        restored_document = await restored_resources.documents.require("doc-1")
        restored_graph = builder.compile(checkpointer=restored_resources.checkpointer)
        restored_snapshot = await restored_graph.aget_state(config)

        assert restored_document.name == "persisted.txt"
        assert restored_snapshot.values == {"value": 2}
