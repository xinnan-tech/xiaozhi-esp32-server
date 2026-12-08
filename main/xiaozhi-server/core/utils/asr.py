"""ASR 实例工厂与跨连接实例缓存（装配层）。"""

import importlib
import json
import os
import sys
import threading
from contextlib import contextmanager
from enum import Enum

import psutil

from core.providers.asr.base import ASRProviderBase
from config.logger import setup_logging

TAG = __name__
logger = setup_logging()

# 可共享实例的本地 ASR：每次调用自建 cache/流；vosk 的 recognizer 有跨调用状态。
LOCAL_ASR_TYPES = {"fun_local", "sherpa_onnx_local"}

# key -> 实例；同一 key 只加载一次，不淘汰
_LOCAL_ASR_CACHE: dict = {}
_LOCAL_ASR_CACHE_LOCK = threading.Lock()
_LOCAL_ASR_BUILD_LOCKS: dict = {}  # key -> [Lock, 引用计数]
_LOCAL_ASR_LOADS_IN_FLIGHT: dict = {}  # class_name -> 已拿到许可、正在构建的份数
_KEY_FAILURES: dict = {}  # class_name -> 生成 key 失败的累计次数
_KEY_FAILURE_LOCK = threading.Lock()
_KEY_FAILURE_WARN_EVERY = 100

_KEY_PARAM_NAMES = ("config", "delete_audio_file")

# 进入 key 的配置项：只放影响模型加载或推理的字段
_KEY_FIELDS = {
    "fun_local": ("model_dir", "language"),
    "sherpa_onnx_local": ("model_dir", "model_type"),
}

# provider 的默认值：字段缺失或留空等价；改 provider 默认值时同步
_KEY_DEFAULTS = {
    "fun_local": {"language": "auto"},
    "sherpa_onnx_local": {"model_type": "sense_voice"},
}


def _bind_args(args, kwargs) -> dict:
    """位置参数与关键字参数统一成 参数名 -> 值。"""
    bound = {}
    for index, value in enumerate(args):
        name = _KEY_PARAM_NAMES[index] if index < len(_KEY_PARAM_NAMES) else f"arg{index}"
        bound[name] = value
    for name, value in kwargs.items():
        bound.setdefault(name, value)
    return bound


def _norm(value):
    """转成可稳定序列化的值；Path/Enum 按其真实值参与 key。"""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    if isinstance(value, Enum):
        return _norm(value.value)
    if isinstance(value, dict):
        return {str(k): _norm(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_norm(v) for v in value]
    return str(value)


def _key_config(class_name: str, config: dict) -> dict:
    """取参与 key 的字段值；缺省或空值都按 provider 默认值补齐。"""
    fields = _KEY_FIELDS.get(class_name)
    if fields is None:
        return config
    defaults = _KEY_DEFAULTS.get(class_name, {})
    picked = {}
    for name in fields:
        value = config.get(name)
        if name in defaults and not (isinstance(value, str) and value.strip()):
            picked[name] = defaults[name]
        elif value is not None:
            picked[name] = value
    return picked


def _cache_key(class_name: str, args, kwargs):
    try:
        bound = _bind_args(args, kwargs)
        config = bound.pop("config", None)
        if not isinstance(config, dict):
            raise TypeError(f"config 不是 dict: {type(config).__name__}")
        payload_config = _key_config(class_name, config)
        # 其余构造参数一并进 key（如热词表），配置不同不能共用实例
        payload = [_norm(payload_config), _norm(bound)]
        return f"{class_name}:{json.dumps(payload, sort_keys=True)}"
    except Exception as exc:
        with _KEY_FAILURE_LOCK:
            count = _KEY_FAILURES.get(class_name, 0) + 1
            _KEY_FAILURES[class_name] = count
        if count == 1 or count % _KEY_FAILURE_WARN_EVERY == 0:
            logger.bind(tag=TAG).warning(
                f"{class_name} 的配置无法生成缓存 key（累计 {count} 次），"
                f"该配置每条连接都会重新加载模型: {exc!r}"
            )
        return None


def _label(key: str) -> str:
    """把缓存 key 转成可读标识：类型(模型, 区分项)。"""
    name, _, payload = key.partition(":")
    try:
        config, extra = json.loads(payload)
    except Exception:
        return name

    marks = [
        value
        for field in ("language", "model_type")
        if (value := config.get(field)) and value != "auto"
    ]
    if extra.get("delete_audio_file") is False:
        marks.append("keep-audio")
    detail = config.get("model_dir") or name
    if not marks:
        return f"{name}({detail})"
    return f"{name}({detail}, {'/'.join(map(str, marks))})"


def _lookup(key: str):
    with _LOCAL_ASR_CACHE_LOCK:
        return _LOCAL_ASR_CACHE.get(key)


@contextmanager
def _build_guard(key: str):
    """同 key 串行加载；锁按引用计数回收。"""
    with _LOCAL_ASR_CACHE_LOCK:
        entry = _LOCAL_ASR_BUILD_LOCKS.get(key)
        if entry is None:
            entry = [threading.Lock(), 0]
            _LOCAL_ASR_BUILD_LOCKS[key] = entry
        entry[1] += 1
    try:
        with entry[0]:
            yield
    finally:
        with _LOCAL_ASR_CACHE_LOCK:
            entry[1] -= 1
            if entry[1] == 0:
                _LOCAL_ASR_BUILD_LOCKS.pop(key, None)


# 未知 provider 的兜底门槛
MIN_FREE_MEMORY_FOR_MODEL = 2 * 1024 * 1024 * 1024

# 各 provider 的加载参考值（权重 + 运行时，实测峰值）
_LOCAL_ASR_MEMORY_NEED = {
    "fun_local": 3584 * 1024 * 1024,
    "sherpa_onnx_local": 512 * 1024 * 1024,
}

# 首份也拒绝的下限（fun_local 实测峰值 3.0GB）
_LOCAL_ASR_MIN_FREE = {
    "fun_local": 3072 * 1024 * 1024,
    "sherpa_onnx_local": 256 * 1024 * 1024,
}


def memory_need_for(class_name: str) -> int:
    """该 provider 加载时大致需要的可用内存。"""
    return _LOCAL_ASR_MEMORY_NEED.get(class_name, MIN_FREE_MEMORY_FOR_MODEL)


def min_free_for(class_name: str) -> int:
    """首份也拒绝的固定下限。"""
    return _LOCAL_ASR_MIN_FREE.get(class_name, MIN_FREE_MEMORY_FOR_MODEL)


def available_memory():
    """当前可用内存（available，而非 total）；读不到返回 None。"""
    try:
        return psutil.virtual_memory().available
    except Exception as exc:
        logger.bind(tag=TAG).warning(f"获取系统内存信息失败，跳过内存预检: {exc}")
        return None


def _pending_need() -> int:
    """在途构建尚未体现在 available 上的内存需求（调用方持有缓存锁）。"""
    return sum(
        memory_need_for(name) * count for name, count in _LOCAL_ASR_LOADS_IN_FLIGHT.items()
    )


def _try_reserve_load(class_name: str, label: str) -> bool:
    """判定与占位在同一把锁内完成；首份按下限，追加份按需求叠加在途预留。"""
    need = memory_need_for(class_name)
    free = available_memory()
    with _LOCAL_ASR_CACHE_LOCK:
        if free is None:
            required = None
        elif _LOCAL_ASR_CACHE or _LOCAL_ASR_LOADS_IN_FLIGHT:
            # 已有实例的占用已反映在 available 下降里，只需再扣在途构建
            required = need + _pending_need()
        else:
            required = min_free_for(class_name)
        allowed = required is None or free >= required
        if allowed:
            _LOCAL_ASR_LOADS_IN_FLIGHT[class_name] = (
                _LOCAL_ASR_LOADS_IN_FLIGHT.get(class_name, 0) + 1
            )

    if not allowed:
        logger.bind(tag=TAG).error(
            f"拒绝加载 {label}：可用内存 {free / 1024**2:.0f} MB 低于所需 "
            f"{required / 1024**2:.0f} MB"
        )
        return False
    if required is not None and free < need:
        logger.bind(tag=TAG).warning(
            f"可用内存仅 {free / 1024**2:.0f} MB，低于 {need / 1024**2:.0f} MB 参考值，"
            f"加载 {label} 可能失败或触发 OOM"
        )
    return True


def _release_load_slot(class_name: str):
    with _LOCAL_ASR_CACHE_LOCK:
        remaining = _LOCAL_ASR_LOADS_IN_FLIGHT.get(class_name, 0) - 1
        if remaining > 0:
            _LOCAL_ASR_LOADS_IN_FLIGHT[class_name] = remaining
        else:
            _LOCAL_ASR_LOADS_IN_FLIGHT.pop(class_name, None)


def cached_local_instance(class_name: str, factory, args, kwargs):
    """按「类型 + 模型配置」复用本地 ASR 实例；非本地类型直接新建。"""
    key = _cache_key(class_name, args, kwargs)
    if key is None:
        return factory()

    label = _label(key)
    instance = _lookup(key)
    if instance is not None:
        logger.bind(tag=TAG).info(f"复用已加载的本地 ASR 实例: {label}")
        return instance

    with _build_guard(key):
        # 同 key 仅一个线程加载，其余在此等待后命中
        instance = _lookup(key)
        if instance is not None:
            logger.bind(tag=TAG).info(f"复用已加载的本地 ASR 实例: {label}")
            return instance
        if not _try_reserve_load(class_name, label):
            return None
        try:
            instance = factory()
            with _LOCAL_ASR_CACHE_LOCK:
                _LOCAL_ASR_CACHE[key] = instance
        finally:
            _release_load_slot(class_name)
        logger.bind(tag=TAG).info(f"本地 ASR 已加载，后续连接共享: {label}")
        return instance


def clear_local_cache():
    """清空缓存（仅测试用）；仍被等待的构建锁保留。"""
    with _LOCAL_ASR_CACHE_LOCK:
        _LOCAL_ASR_CACHE.clear()
        _LOCAL_ASR_LOADS_IN_FLIGHT.clear()
        for key in [k for k, e in _LOCAL_ASR_BUILD_LOCKS.items() if e[1] == 0]:
            _LOCAL_ASR_BUILD_LOCKS.pop(key, None)
    with _KEY_FAILURE_LOCK:
        _KEY_FAILURES.clear()


def create_instance(class_name: str, *args, **kwargs) -> ASRProviderBase:
    """工厂方法创建ASR实例"""
    if os.path.exists(os.path.join('core', 'providers', 'asr', f'{class_name}.py')):
        lib_name = f'core.providers.asr.{class_name}'
        if lib_name not in sys.modules:
            sys.modules[lib_name] = importlib.import_module(f'{lib_name}')

        def _build():
            return sys.modules[lib_name].ASRProvider(*args, **kwargs)

        if class_name in LOCAL_ASR_TYPES:
            return cached_local_instance(class_name, _build, args, kwargs)
        return _build()

    raise ValueError(f"不支持的ASR类型: {class_name}，请检查该配置的type是否设置正确")
