"""Pruebas de los atajos de la CLI."""

import sys
from pathlib import Path

from typer.testing import CliRunner

from aulastep import cli


def test_punto_sin_subcomando_abre_la_previsualizacion(monkeypatch):
    received: dict[str, object] = {}

    def preview(activity_dir: Path) -> None:
        received["activity_dir"] = activity_dir

    monkeypatch.setattr(cli, "run_preview", preview)
    monkeypatch.setattr(cli.sys, "argv", ["aulastep", "."])

    cli.main()

    assert received["activity_dir"] == Path(".")


def test_publish_current_activity_delegates_to_activities_repository(make_activity, monkeypatch, tmp_path):
    source = make_activity()
    repository = tmp_path / "actividades-aula"
    script = repository / "scripts" / "publicar_actividad.py"
    script.parent.mkdir(parents=True)
    script.touch()
    calls: list[list[str]] = []

    def run(command: list[str], check: bool) -> None:
        calls.append(command)

    monkeypatch.chdir(source)
    monkeypatch.setenv(cli.REPOSITORIO_ACTIVIDADES_ENV, str(repository))
    monkeypatch.setattr(cli.subprocess, "run", run)

    result = CliRunner().invoke(cli.app, ["publish", "."])

    assert result.exit_code == 0, result.output
    assert calls == [[sys.executable, str(script), "publicar", str(source.resolve())]]


def test_publish_activity_requires_a_repository(make_activity, monkeypatch):
    monkeypatch.chdir(make_activity())
    monkeypatch.delenv(cli.REPOSITORIO_ACTIVIDADES_ENV, raising=False)

    result = CliRunner().invoke(cli.app, ["publish", "."])

    assert result.exit_code == 2
    assert cli.REPOSITORIO_ACTIVIDADES_ENV in result.output
