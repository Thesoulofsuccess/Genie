"""Shared pytest configuration for the Genie validation harness.

Responsibilities:
* Put ``src/`` and the repo root on ``sys.path`` so ``import genie...`` and
  ``import config...`` work without an editable install (deps may still be
  installing while these tests are authored).
* Register custom markers so ``-W error`` / strict-markers stays clean.
* Expose a soft dependency-probe (:func:`have`) and a session-wide in-memory
  SQLite engine + ``Base.metadata`` bootstrap when SQLAlchemy is available.

Design rule for this harness: **never hard-fail on a missing optional dep**.
Every test that needs pandas / sqlalchemy / cvxpy guards on ``importorskip``
or the ``requires_*`` fixtures below, so the suite *collects and runs* even
mid-install. Real contract assertions only execute once the dep lands.
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

# --------------------------------------------------------------------------- #
# Path bootstrap
# --------------------------------------------------------------------------- #
REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
for p in (str(SRC), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


# --------------------------------------------------------------------------- #
# Dependency probing
# --------------------------------------------------------------------------- #
def have(module: str) -> bool:
    """Return True if *module* is importable, without importing it eagerly."""
    return importlib.util.find_spec(module) is not None


def module_present(dotted: str) -> bool:
    """True if a (possibly nested) module like ``genie.portfolio.optimizer`` exists."""
    try:
        return importlib.util.find_spec(dotted) is not None
    except (ModuleNotFoundError, ValueError):
        return False


def public_callable(dotted_module: str, attr: str):
    """Import ``dotted_module`` and return ``attr`` if it's callable, else None.

    Returns None on any import error so SKIP-guarded stubs can auto-activate
    only when the real implementation lands.
    """
    try:
        mod = importlib.import_module(dotted_module)
    except Exception:
        return None
    fn = getattr(mod, attr, None)
    return fn if callable(fn) else None


# --------------------------------------------------------------------------- #
# Markers
# --------------------------------------------------------------------------- #
def pytest_configure(config: pytest.Config) -> None:
    for name, desc in [
        ("contract", "validates a frozen cross-agent data contract"),
        ("gate", "institutional acceptance gate (must pass before ship)"),
        ("backtest", "regime-conditioned / optimizer backtest harness"),
        ("live", "requires live data sources or network (skipped by default)"),
        ("slow", "long-running test"),
    ]:
        config.addinivalue_line("markers", f"{name}: {desc}")


# --------------------------------------------------------------------------- #
# Fixtures: optional-dep guards
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def requires_pandas():
    return pytest.importorskip("pandas", reason="pandas not installed yet")


@pytest.fixture(scope="session")
def requires_numpy():
    return pytest.importorskip("numpy", reason="numpy not installed yet")


@pytest.fixture(scope="session")
def requires_sqlalchemy():
    return pytest.importorskip("sqlalchemy", reason="sqlalchemy not installed yet")


@pytest.fixture(scope="session")
def requires_cvxpy():
    return pytest.importorskip("cvxpy", reason="cvxpy not installed yet")


# --------------------------------------------------------------------------- #
# Fixtures: in-memory DB
# --------------------------------------------------------------------------- #
@pytest.fixture()
def memory_session(requires_sqlalchemy):
    """A fresh in-memory SQLite session with all ORM tables created.

    Uses the project's own ``Base`` (from ``genie.core.db``) so the test
    exercises the *real* mapped models, not a copy. Each test gets an isolated
    engine so there is zero cross-test state.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    # Import models so they register on Base.metadata.
    from genie.core import models  # noqa: F401
    from genie.core.db import Base

    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    sess = Session()
    try:
        yield sess
    finally:
        sess.close()
        engine.dispose()


# --------------------------------------------------------------------------- #
# Fixtures: config loaders
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="session")
def weights_yaml():
    """Parsed ``config/weights.yaml`` as a dict (PyYAML is a hard dep, present early)."""
    import yaml

    path = REPO_ROOT / "config" / "weights.yaml"
    with path.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)
