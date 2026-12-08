import sys
import threading
import time
import types
from pathlib import Path

import pytest

from core.utils import asr

_SERVER_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(autouse=True)
def _clean_cache():
    asr.clear_local_cache()
    yield
    asr.clear_local_cache()
    # clear_local_cache 会保留 refcount>0 的构建锁（模拟并发在用），测试间要彻底清掉
    with asr._LOCAL_ASR_CACHE_LOCK:
        asr._LOCAL_ASR_BUILD_LOCKS.clear()


@pytest.fixture(autouse=True)
def _no_memory_gate(monkeypatch):
    """缓存与 key 语义的用例不看宿主内存；阈值行为由显式打桩的用例覆盖。"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: 8 * 1024**3)


class _Instance:
    pass


def _factory(store, cls=object):
    def build():
        store.append(cls())
        return store[-1]

    return build


def _get(cls, factory, config, delete_audio=True):
    return asr.cached_local_instance(cls, factory, (config, delete_audio), {})


def test_same_config_reuses_instance():
    created = []
    factory = _factory(created)
    config = {"model_dir": "/a"}
    assert _get("fun_local", factory, config) is _get("fun_local", factory, config)
    assert len(created) == 1


def test_key_covers_behavior_fields():
    """影响模型行为的字段必须分 key"""
    created = []
    factory = _factory(created)
    base = _get("fun_local", factory, {"model_dir": "/a", "language": "auto"})
    assert _get("fun_local", factory, {"model_dir": "/b", "language": "auto"}) is not base
    assert _get("fun_local", factory, {"model_dir": "/a", "language": "zh"}) is not base
    assert _get("fun_local", factory, {"model_dir": "/a", "language": "auto"}, False) is not base
    assert (
        _get("sherpa_onnx_local", factory, {"model_dir": "/a", "language": "auto"})
        is not base
    )
    sherpa = _get("sherpa_onnx_local", factory, {"model_dir": "/a", "model_type": "sense_voice"})
    assert (
        _get("sherpa_onnx_local", factory, {"model_dir": "/a", "model_type": "paraformer"})
        is not sherpa
    )


def test_omitted_default_matches_explicit_default():
    """省略默认值与显式写默认值，provider 行为一致，只能加载一份"""
    created = []
    factory = _factory(created)
    omitted = _get("fun_local", factory, {"model_dir": "/a"})
    explicit = _get("fun_local", factory, {"model_dir": "/a", "language": "auto"})
    assert omitted is explicit

    sherpa_omitted = _get("sherpa_onnx_local", factory, {"model_dir": "/s"})
    sherpa_explicit = _get(
        "sherpa_onnx_local", factory, {"model_dir": "/s", "model_type": "sense_voice"}
    )
    assert sherpa_omitted is sherpa_explicit
    assert len(created) == 2  # fun_local 一份 + sherpa 一份


@pytest.mark.parametrize("blank", [None, "", "  "])
def test_blank_value_matches_omitted(blank):
    """YAML 留空与省略等价，共用一次加载"""
    created = []
    factory = _factory(created)
    omitted = _get("fun_local", factory, {"model_dir": "/a"})
    assert _get("fun_local", factory, {"model_dir": "/a", "language": blank}) is omitted

    sherpa = _get("sherpa_onnx_local", factory, {"model_dir": "/s"})
    assert (
        _get("sherpa_onnx_local", factory, {"model_dir": "/s", "model_type": blank})
        is sherpa
    )
    assert len(created) == 2


def test_extra_constructor_args_participate_in_key():
    """构造参数不同不能共用实例"""
    created = []
    factory = _factory(created)
    base = asr.cached_local_instance("fun_local", factory, ({"model_dir": "/a"}, True), {})
    third = asr.cached_local_instance(
        "fun_local", factory, ({"model_dir": "/a"}, True, ["热词"]), {}
    )
    kwarg = asr.cached_local_instance(
        "fun_local", factory, ({"model_dir": "/a"}, True), {"hot_words": ["热词"]}
    )
    assert base is not third
    assert base is not kwarg


def test_key_ignores_fields_that_do_not_affect_the_model():
    """output_dir / api_key 不影响模型，不该触发重载"""
    created = []
    factory = _factory(created)
    a = _get("fun_local", factory, {"model_dir": "/a", "output_dir": "tmp/a"})
    b = _get("fun_local", factory, {"model_dir": "/a", "output_dir": "/data/b"})
    c = _get("fun_local", factory, {"model_dir": "/a", "api_key": "sk-x"})
    assert a is b is c
    assert len(created) == 1


def test_path_config_is_stable_across_calls():
    created = []
    factory = _factory(created)
    a = _get("fun_local", factory, {"model_dir": Path("/a")})
    b = _get("fun_local", factory, {"model_dir": Path("/a")})
    assert a is b
    assert len(created) == 1


class _BadStr:
    def __str__(self):
        raise ValueError("cannot stringify")


def test_unserializable_config_falls_back_to_new_instance():
    factory = _factory([])
    args = ({"model_dir": _BadStr()}, True)
    a = asr.cached_local_instance("fun_local", factory, args, {})
    b = asr.cached_local_instance("fun_local", factory, args, {})
    assert a is not b


def test_each_config_is_loaded_once_and_kept():
    """多份配置各常驻一份，交替建连不重载"""
    created = []
    factory = _factory(created, _Instance)
    first = {c: _get("fun_local", factory, {"model_dir": c}) for c in ("/a", "/b", "/c")}
    for c in ("/a", "/b", "/c", "/a", "/b"):
        assert _get("fun_local", factory, {"model_dir": c}) is first[c]
    assert len(created) == 3
    assert len(asr._LOCAL_ASR_CACHE) == 3


def test_low_memory_still_loads_first_instance(monkeypatch):
    """首份模型没有替代品：内存低于参考值仍尝试加载"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: int(3.2 * 1024**3))
    created = []
    factory = _factory(created, _Instance)
    assert _get("fun_local", factory, {"model_dir": "/a"}) is created[0]
    assert len(asr._LOCAL_ASR_CACHE) == 1


def test_low_memory_refuses_second_instance(monkeypatch):
    """已有实例时拒绝第二份，避免叠加 OOM；内存恢复后可再加载"""
    created = []
    factory = _factory(created, _Instance)
    assert _get("fun_local", factory, {"model_dir": "/a"}) is created[0]

    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: int(3.2 * 1024**3))
    assert _get("fun_local", factory, {"model_dir": "/b"}) is None
    assert len(created) == 1
    assert len(asr._LOCAL_ASR_CACHE) == 1
    assert asr._LOCAL_ASR_BUILD_LOCKS == {}

    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: 8 * 1024**3)
    assert _get("fun_local", factory, {"model_dir": "/b"}) is created[1]


def test_far_below_need_refuses_even_first_instance(monkeypatch):
    """低于固定下限：首份也不尝试，避免加载期被 OOM 打断"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: 300 * 1024**2)
    created = []
    factory = _factory(created, _Instance)
    assert _get("fun_local", factory, {"model_dir": "/a"}) is None
    assert created == []
    assert asr._LOCAL_ASR_CACHE == {}


def test_failed_build_releases_slot(monkeypatch):
    """构建抛异常也要释放额度，否则后续一直被当成「正在加载」"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: int(3.2 * 1024**3))

    def boom():
        raise RuntimeError("桩：加载失败")

    with pytest.raises(RuntimeError):
        _get("fun_local", boom, {"model_dir": "/a"})
    assert asr._LOCAL_ASR_LOADS_IN_FLIGHT == {}

    created = []
    assert _get("fun_local", _factory(created, _Instance), {"model_dir": "/b"}) is created[0]


def test_concurrent_keys_count_in_flight_build(monkeypatch):
    """不同配置并发冷启动：在途构建要占额度，否则两份 3.5GB 会同时进入工厂"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: int(6.5 * 1024**3))
    loading = threading.Event()
    release = threading.Event()
    created = []

    def slow_factory():
        created.append(_Instance())
        loading.set()
        release.wait(5)
        return created[-1]

    results = {}

    def get(model_dir):
        results[model_dir] = _get(
            "fun_local", slow_factory, {"model_dir": model_dir}
        )

    first = threading.Thread(target=get, args=("/a",), daemon=True)
    first.start()
    assert loading.wait(5), "第一个构建没进入工厂"

    second = threading.Thread(target=get, args=("/b",), daemon=True)
    second.start()
    second.join(5)
    release.set()
    first.join(5)

    assert results["/b"] is None, "第二份应被内存门拒绝"
    assert len(created) == 1, f"两份模型同时加载了：{len(created)} 份"
    assert len(asr._LOCAL_ASR_CACHE) == 1


def test_concurrent_keys_respect_each_provider_need(monkeypatch):
    """在途预扣按各自 provider 的需求算：6.5GB 下两份 sherpa 不应被当成两份大模型"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: int(6.5 * 1024**3))
    barrier = threading.Barrier(2)
    created = []
    lock = threading.Lock()

    def factory(model_dir):
        with lock:
            created.append(model_dir)
        time.sleep(0.2)  # 让两份构建真正重叠
        return _Instance()

    def get(model_dir):
        barrier.wait(5)
        _get("sherpa_onnx_local", lambda: factory(model_dir), {"model_dir": model_dir})

    threads = [
        threading.Thread(target=get, args=(d,), daemon=True) for d in ("/s0", "/s1")
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)

    assert sorted(created) == ["/s0", "/s1"]


def test_first_instance_floor_is_fixed_not_derived(monkeypatch):
    """2GB 可用：按下限判定必须拒绝（按「参考值一半」的 1.75GB 就会放行 3.0GB 模型）"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: 2 * 1024**3)
    created = []
    factory = _factory(created, _Instance)
    assert _get("fun_local", factory, {"model_dir": "/a"}) is None
    assert created == []
    assert asr._LOCAL_ASR_LOADS_IN_FLIGHT == {}


def test_sherpa_keeps_its_own_low_floor(monkeypatch):
    """sherpa 权重小，400MB 仍放行首份；同一条件下 fun_local 拒绝"""
    monkeypatch.setattr(asr, "available_memory", lambda *a, **k: 400 * 1024**2)
    created = []
    factory = _factory(created, _Instance)
    assert _get("fun_local", factory, {"model_dir": "/a"}) is None
    assert _get("sherpa_onnx_local", factory, {"model_dir": "/s"}) is created[0]


def test_unknown_provider_uses_fallback():
    """分档表里没有的 provider 走同一个兜底值，不因查表失败而崩"""
    assert asr.memory_need_for("aliyun") == asr.min_free_for("aliyun")
    assert asr.memory_need_for("aliyun") == asr.MIN_FREE_MEMORY_FOR_MODEL


def test_memory_check_runs_once_per_config(monkeypatch):
    """内存预检仅在实际加载时执行，命中缓存不再读内存"""
    calls = []

    def fake_available(*a, **k):
        calls.append(1)
        return 8 * 1024**3

    monkeypatch.setattr(asr, "available_memory", fake_available)
    created = []
    factory = _factory(created, _Instance)
    _get("fun_local", factory, {"model_dir": "/a"})
    _get("fun_local", factory, {"model_dir": "/a"})
    _get("fun_local", factory, {"model_dir": "/b"})
    assert len(calls) == 2


def test_build_locks_are_recycled():
    """构建锁用完即删，不随配置数堆积"""
    factory = _factory([])
    for i in range(6):
        _get("fun_local", factory, {"model_dir": f"/m{i}"})
    assert len(asr._LOCAL_ASR_CACHE) == 6
    assert asr._LOCAL_ASR_BUILD_LOCKS == {}


def test_cache_hit_is_not_blocked_by_a_slow_build():
    started = threading.Event()
    build_done = threading.Event()

    def slow_factory():
        started.set()
        time.sleep(0.4)
        build_done.set()
        return _Instance()

    builder = threading.Thread(
        target=_get, args=("fun_local", slow_factory, {"model_dir": "/slow"})
    )
    builder.start()
    assert started.wait(2)

    created = []
    warm = _get("fun_local", _factory(created, _Instance), {"model_dir": "/warm"})
    hit = _get("fun_local", _factory(created, _Instance), {"model_dir": "/warm"})

    # 先断言再 join：join 会把 build_done 置为 True
    assert hit is warm
    assert not build_done.is_set(), "缓存命中被另一条 key 的冷启动阻塞了"
    builder.join(timeout=5)


def _install_fake_provider(monkeypatch, name, created):
    class FakeProvider:
        def __init__(self, *args, **kwargs):
            created.append((args, kwargs))

    monkeypatch.chdir(_SERVER_ROOT)
    monkeypatch.setitem(
        sys.modules,
        f"core.providers.asr.{name}",
        types.SimpleNamespace(ASRProvider=FakeProvider),
    )


def test_create_instance_caches_local_type(monkeypatch):
    """位置参数与关键字参数必须映射到同一个 key。"""
    created = []
    _install_fake_provider(monkeypatch, "fun_local", created)
    config = {"model_dir": "/tmp/funasr"}
    first = asr.create_instance("fun_local", config, True)
    second = asr.create_instance("fun_local", dict(config), True)
    third = asr.create_instance("fun_local", config=dict(config), delete_audio_file=True)
    assert first is second is third
    assert len(created) == 1


def test_create_instance_does_not_cache_remote_type(monkeypatch):
    created = []
    _install_fake_provider(monkeypatch, "aliyun", created)
    config = {"api_key": "fake"}
    first = asr.create_instance("aliyun", config, True)
    assert first is not asr.create_instance("aliyun", config, True)
    assert len(created) == 2
