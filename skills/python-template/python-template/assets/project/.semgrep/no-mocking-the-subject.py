from unittest import mock
from unittest.mock import patch

import pytest

from example_project import billing, orders


def test_patches_what_it_calls() -> None:
    with patch.object(billing, "total", return_value=5):
        # ruleid: no-mocking-the-subject
        assert billing.total([]) == 5


def test_patches_by_path() -> None:
    with patch("example_project.billing.total", return_value=5) as fake:
        # ruleid: no-mocking-the-subject
        assert billing.total([]) == 5
    fake.assert_called_once()


@mock.patch("example_project.billing.total", return_value=5)
def test_decorated(_fake: mock.Mock) -> None:
    # ruleid: no-mocking-the-subject
    assert billing.total([]) == 5


def test_monkeypatched(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(billing, "total", lambda _: 5)
    # ruleid: no-mocking-the-subject
    assert billing.total([]) == 5


def test_patches_a_dependency(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(orders, "fetch", lambda: [1])
    with patch("example_project.billing.rate", return_value=2):
        # ok: no-mocking-the-subject
        assert billing.total([]) == 2


def test_same_name_elsewhere() -> None:
    with patch("example_project.orders.total", return_value=2):
        # ok: no-mocking-the-subject
        assert billing.total([]) == 2


def test_wraps_the_real_one() -> None:
    with patch.object(billing, "total", wraps=billing.total) as spy:
        # ok: no-mocking-the-subject
        assert billing.total([]) == 0
    spy.assert_called_once()
