"""ASR 专用线程池。

ASR 的同步 SDK 卸载若与意图识别、记忆等慢调用共用事件循环默认池，会在同一个 FIFO
队列里互相排队；这里单独开池做隔离。池为模块级、跨事件循环共享，线程按需创建。

I/O 型线程阻塞时不占 CPU，池可远大于核数；CPU 型受 GIL 与超订限制，池需贴近核数。
"""

import asyncio
import contextvars
import functools
import os
from concurrent.futures import ThreadPoolExecutor

IO_MAX_WORKERS = 64

_CGROUP_V2_MAX = "/sys/fs/cgroup/cpu.max"
_CGROUP_V1_QUOTA = "/sys/fs/cgroup/cpu/cpu.cfs_quota_us"
_CGROUP_V1_PERIOD = "/sys/fs/cgroup/cpu/cpu.cfs_period_us"


def _cgroup_cpu_quota():
    """容器 CPU 限额（cgroup v2 / v1）；无限制或读不到返回 None。"""
    try:
        with open(_CGROUP_V2_MAX, encoding="utf8") as f:
            quota, period = f.read().split()
        if quota != "max":
            return max(1, int(quota) // int(period))
    except (OSError, ValueError):
        pass

    try:
        with open(_CGROUP_V1_QUOTA, encoding="utf8") as f:
            quota = int(f.read())
        with open(_CGROUP_V1_PERIOD, encoding="utf8") as f:
            period = int(f.read())
        if quota > 0 and period > 0:
            return max(1, quota // period)
    except (OSError, ValueError):
        pass

    return None


def _affinity_cpu_count():
    """进程可用核数；平台不支持返回 None。"""
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:
        return None


def _effective_cpu_count():
    """取各来源中最严格的限制：容器限额、亲和性、逻辑核数。"""
    candidates = [c for c in (_cgroup_cpu_quota(), _affinity_cpu_count(), os.cpu_count()) if c]
    return max(1, min(candidates or [1]))


CPU_MAX_WORKERS = max(1, _effective_cpu_count() * 2 // 3)

_io_pool = ThreadPoolExecutor(max_workers=IO_MAX_WORKERS, thread_name_prefix="asr-io")
_cpu_pool = ThreadPoolExecutor(max_workers=CPU_MAX_WORKERS, thread_name_prefix="asr-cpu")


async def _run(pool, func, *args, **kwargs):
    loop = asyncio.get_running_loop()
    ctx = contextvars.copy_context()
    return await loop.run_in_executor(
        pool, functools.partial(ctx.run, func, *args, **kwargs)
    )


async def run_in_io_pool(func, *args, **kwargs):
    """云端 ASR 请求、音频落盘等 I/O 型阻塞。"""
    return await _run(_io_pool, func, *args, **kwargs)


async def run_in_cpu_pool(func, *args, **kwargs):
    """本地 ASR 解码等 CPU 型阻塞。"""
    return await _run(_cpu_pool, func, *args, **kwargs)
