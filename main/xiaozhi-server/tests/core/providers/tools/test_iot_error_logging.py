"""IoT 工具执行失败时必须留下服务端日志，不能把异常静默吞掉。

背景：`DeviceIoTExecutor.execute` 的异常分支原本只返回 `response_failure`，
异常对象既不使用也不记录 —— 设备端只看到「操作失败」，服务端日志里也查不到
任何线索，IoT 侧的问题无法定位。

注意区分两条路径：
- **异常路径**（如设备描述符缺失导致发送命令抛异常）→ 必须记 ERROR 日志；
- **非异常路径**（如查询的设备不存在，只是取不到值）→ 不该产生错误日志，
  否则日志里全是噪音。
"""
import pytest

from core.providers.tools.device_iot import iot_executor as iot_executor_mod
from core.providers.tools.device_iot.iot_executor import DeviceIoTExecutor
from plugins_func.register import Action


class _Conn:
    """最小连接 stub：只提供 IoT 描述符，异常路径不会碰 websocket。"""

    iot_descriptors = {}


class _FakeLogger:
    """收集 loguru 风格的 bind().error() 调用。"""

    def __init__(self):
        self.errors = []

    def bind(self, **kwargs):
        return self

    def error(self, message, **kwargs):
        self.errors.append((message, kwargs))


@pytest.fixture
def fake_logger(monkeypatch):
    fake = _FakeLogger()
    monkeypatch.setattr(iot_executor_mod, "logger", fake, raising=False)
    return fake


def _executor_with_tools():
    """注册一个带方法与属性的虚拟设备。"""
    executor = DeviceIoTExecutor(_Conn())
    executor.register_iot_tools(
        [
            {
                "name": "灯",
                "description": "台灯",
                "methods": {"开关": {"description": "开关灯"}},
                "properties": {"开关": {"description": "台灯开关状态"}},
            }
        ]
    )
    return executor


async def test_exception_path_is_logged_with_tool_name(fake_logger):
    """设备描述符缺失导致发送命令抛异常时，日志里要有工具名与堆栈。"""
    executor = _executor_with_tools()

    # conn.iot_descriptors 为空 → _send_iot_command 抛异常
    result = await executor.execute(
        _Conn(), "灯_开关", {"response_failure": "打不开灯"}
    )

    assert result.action == Action.ERROR
    assert result.response == "打不开灯"

    assert fake_logger.errors, "异常路径必须记录日志"
    message, kwargs = fake_logger.errors[0]
    assert "灯_开关" in message
    assert kwargs.get("exc_info") is True


async def test_exception_path_uses_default_message_when_not_configured(fake_logger):
    """没配 response_failure 时退回默认文案，且仍然记日志。"""
    executor = _executor_with_tools()

    result = await executor.execute(_Conn(), "灯_开关", {})

    assert result.action == Action.ERROR
    assert result.response == "操作失败"
    assert fake_logger.errors


async def test_query_without_device_is_not_an_error_log(fake_logger):
    """查询类工具取不到值属于正常分支，不应产生错误日志。"""
    executor = _executor_with_tools()

    result = await executor.execute(
        _Conn(), "get_灯_开关", {"response_failure": "查不到灯"}
    )

    assert result.action == Action.ERROR
    assert result.response == "查不到灯"
    assert fake_logger.errors == []
