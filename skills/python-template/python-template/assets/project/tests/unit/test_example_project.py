"""Tests for example_project."""

import logging

import pytest

from example_project.__main__ import main
from example_project.logger import JsonFormatter


@pytest.mark.usefixtures("restore_root_logging")
def test_main_prints_banner_and_exits_zero(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOG_JSON", "false")

    assert main() == 0
    assert "example-project" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("env", "level", "formatter"),
    [
        ({}, logging.INFO, JsonFormatter),
        ({"LOG_LEVEL": "debug", "LOG_JSON": "off"}, logging.DEBUG, logging.Formatter),
    ],
)
@pytest.mark.usefixtures("restore_root_logging")
def test_main_sets_up_logging_from_the_environment(
    env: dict[str, str],
    level: int,
    formatter: type[logging.Formatter],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)

    main()

    root = logging.getLogger()
    assert root.level == level
    assert type(root.handlers[0].formatter) is formatter
