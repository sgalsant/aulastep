"""Pruebas de la recarga automática de la previsualización."""

import functools
import http.server
import threading
from urllib.request import urlopen

from aulastep.compiler import build
from aulastep.preview import (
    _RELOAD_SCRIPT_MARKER,
    _inject_live_reload,
    _PreviewHandler,
    _ReloadNotifier,
)


def test_inyecta_recarga_solo_una_vez(tmp_path):
    index = tmp_path / "index.html"
    index.write_text("<html><body>Actividad</body></html>", encoding="utf-8")

    _inject_live_reload(index)
    _inject_live_reload(index)

    html = index.read_text(encoding="utf-8")
    assert html.count(_RELOAD_SCRIPT_MARKER) == 1
    assert 'new EventSource("/__aulastep/reload")' in html


def test_build_publicada_no_inyecta_recarga(make_activity, tmp_path):
    report, dist = build(make_activity(), output=tmp_path / "dist")

    assert report.ok and dist is not None
    assert _RELOAD_SCRIPT_MARKER not in (dist / "index.html").read_text(encoding="utf-8")


def test_notificador_espera_hasta_una_recompilacion_correcta():
    notifier = _ReloadNotifier()
    result: list[int] = []
    finished = threading.Event()

    def wait_for_reload() -> None:
        result.append(notifier.wait_for_reload(0))
        finished.set()

    thread = threading.Thread(target=wait_for_reload)
    thread.start()
    assert not finished.wait(0.05)

    notifier.notify()

    assert finished.wait(1)
    thread.join()
    assert result == [1]


def test_endpoint_emite_un_evento_de_recarga(tmp_path, monkeypatch):
    notifier = _ReloadNotifier()
    monkeypatch.setattr(notifier, "wait_for_reload", lambda _revision: 1)
    handler = functools.partial(_PreviewHandler, directory=str(tmp_path), notifier=notifier)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        with urlopen(f"http://127.0.0.1:{server.server_port}/__aulastep/reload") as response:
            assert response.headers["Content-Type"] == "text/event-stream"
            assert response.read() == b"event: reload\ndata: 1\n\n"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
