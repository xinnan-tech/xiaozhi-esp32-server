import importlib
import os
import sys

current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_dir, "..", ".."))
if project_root not in sys.path:
    sys.path.insert(0, project_root)


def create_instance(class_name: str, *args, **kwargs):
    """Dynamically load a RealtimeProvider by provider type name."""
    module_file = os.path.join(
        project_root, "core", "providers", "realtime", f"{class_name}.py"
    )
    if os.path.exists(module_file):
        lib_name = f"core.providers.realtime.{class_name}"
        if lib_name not in sys.modules:
            sys.modules[lib_name] = importlib.import_module(lib_name)
        return sys.modules[lib_name].RealtimeProvider(*args, **kwargs)

    raise ValueError(
        f"不支持的Realtime类型: {class_name}，请检查该配置的type是否设置正确"
    )
