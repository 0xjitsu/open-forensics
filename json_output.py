"""Strict JSON output shared by the command-line tools."""
from __future__ import annotations

import contextlib
import json
import math
import sys


def clean(value):
    if hasattr(value, "tolist"):
        return clean(value.tolist())
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def emit(value) -> None:
    print(json.dumps(clean(value), ensure_ascii=False, allow_nan=False))


def run(enabled: bool, compute, render) -> None:
    """Emit one JSON value, or render the usual human-readable output."""
    if not enabled:
        render(compute())
        return
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = compute()
    except SystemExit as exc:
        if exc.code in (None, 0):
            raise
        message = exc.code if isinstance(exc.code, str) else "Command failed."
        if not isinstance(exc.code, str):
            message += " See standard error for details."
        emit({"error": message})
        raise SystemExit(1)
    except Exception as exc:
        emit({"error": str(exc) or type(exc).__name__, "type": type(exc).__name__})
        raise SystemExit(1)
    emit(result)
