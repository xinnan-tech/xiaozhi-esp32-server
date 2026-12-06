import asyncio
from types import SimpleNamespace

import pytest

from core.providers.tools.server_plugins.plugin_executor import ServerPluginExecutor
from plugins_func.functions.random_joke import random_joke
from plugins_func.register import Action


def _connection(config):
    return SimpleNamespace(config={
        "selected_module": {"Intent": "function_call"},
        "Intent": {"function_call": {"functions": ["random_joke"]}},
        "plugins": {"random_joke": config},
    })


@pytest.mark.parametrize("presets", [
    [" ", " 第一个笑话 ", None, "第二个笑话"],
    "  \n 第一个笑话  \n 第二个笑话\n",
])
def test_enabled_plugin_plays_a_preset_directly(presets, monkeypatch):
    conn = _connection({"jokes": presets, "llm_probability": 0})
    executor = ServerPluginExecutor(conn)
    monkeypatch.setattr("plugins_func.functions.random_joke.random.choice", lambda jokes: jokes[1])

    assert "random_joke" in executor.get_tools()
    result = asyncio.run(executor.execute(conn, "random_joke", {"query": "讲个笑话"}))

    assert result.action == Action.RESPONSE
    assert result.response == result.result == "第二个笑话"


@pytest.mark.parametrize("presets, probability, draw, action", [
    (["预置"], 100, 0.99, Action.REQLLM),
    (["预置"], "25", 0.24, Action.REQLLM),
    (["预置"], 25, 0.25, Action.RESPONSE),
    (["预置"], "invalid", 0.19, Action.REQLLM),
    (["预置"], "NaN", 0.2, Action.RESPONSE),
    (["预置"], -1, 0, Action.RESPONSE),
    (["预置"], 101, 0.99, Action.REQLLM),
    ([], 0, 0.8, Action.REQLLM),
])
def test_generation_probability_and_empty_preset_fallback(presets, probability, draw, action, monkeypatch):
    conn = _connection({"jokes": presets, "llm_probability": probability})
    monkeypatch.setattr("plugins_func.functions.random_joke.random.random", lambda: draw)

    result = asyncio.run(random_joke(conn))

    assert result.action == action
    if action == Action.REQLLM:
        assert "使用用户本轮的语言" in result.result
