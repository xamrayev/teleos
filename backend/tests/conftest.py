from __future__ import annotations

import pytest

from agentos.app import AgentOS
from agentos.config import Settings
from agentos.storage import Database

from .fakes import FakeModel, provider


@pytest.fixture
def make_os(tmp_path):
    created: list[AgentOS] = []

    def factory(script=None, sub_script=None, **settings_kw):
        settings = Settings.model_validate({"home": str(tmp_path / "home"),
                                            "workspace": {"path": str(tmp_path / "ws")}, **settings_kw})
        main = FakeModel(script or [])
        sub = FakeModel(sub_script) if sub_script is not None else None
        aos = AgentOS(settings, db=Database(":memory:"), model_provider=provider(main, sub))
        aos.fake = main  # type: ignore[attr-defined]
        aos.fake_sub = sub  # type: ignore[attr-defined]
        created.append(aos)
        return aos

    yield factory
