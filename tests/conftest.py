from __future__ import annotations

import pytest

from runner.store import Fixture, load_fixture


@pytest.fixture(scope="session")
def fx() -> Fixture:
    return load_fixture()
