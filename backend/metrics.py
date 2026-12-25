"""In-process counters in Prometheus text format (webhook server process only)."""
import threading
from collections import defaultdict

_lock = threading.Lock()
_values = defaultdict(float)


def inc(name: str, amount: float = 1, **labels) -> None:
    key = name + ("{" + ",".join(f'{k}="{v}"' for k, v in sorted(labels.items())) + "}" if labels else "")
    with _lock:
        _values[key] += amount


def render() -> str:
    with _lock:
        return "".join(f"coderx_{k} {v:g}\n" for k, v in sorted(_values.items()))
