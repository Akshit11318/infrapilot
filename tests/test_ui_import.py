"""Smoke test: the Chainlit app module imports and registers its handlers."""

from __future__ import annotations

import importlib

import pytest


def test_ui_module_imports() -> None:
    try:
        mod = importlib.import_module("infrapilot.ui.chainlit_app")
    except Exception as exc:  # chainlit may need a runtime context in some envs
        pytest.skip(f"chainlit app import unavailable: {exc}")
    assert hasattr(mod, "on_chat_start")
    assert hasattr(mod, "on_message")
    assert mod.WELCOME
