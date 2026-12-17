from __future__ import annotations

import os

import pytest

# Testlar haqiqiy Keychain'ga tegmasin: maxfiy qiymatlar xotirada.
os.environ["AGENTOS_SECRETS"] = "memory"

from agentos.app import AgentOS
from agentos.config import Settings
from agentos.storage import Database

from .fakes import FakeModel, provider
from .mock_telegram import MockTelegram, seed_demo


@pytest.fixture
def make_os(tmp_path):
    created: list[AgentOS] = []

    def factory(script=None, sub_script=None, **settings_kw):
        settings = Settings.model_validate({"home": str(tmp_path / "home"),
                                            "workspace": {"path": str(tmp_path / "ws"), "background_index": False},
                                            **settings_kw})
        main = FakeModel(script or [])
        sub = FakeModel(sub_script) if sub_script is not None else None
        db = Database(":memory:")
        aos = AgentOS(settings, db=db, model_provider=provider(main, sub), telegram=MockTelegram(db))
        seed_demo(aos)
        aos.fake = main  # type: ignore[attr-defined]
        aos.fake_sub = sub  # type: ignore[attr-defined]
        created.append(aos)
        return aos

    yield factory
