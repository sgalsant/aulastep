"""`aulastep preview`: servidor local de desarrollo con recompilación automática.

Solo es una herramienta de desarrollo; el producto final no necesita servidor.
"""

from __future__ import annotations

import contextlib
import functools
import http.server
import socket
import tempfile
import threading
import webbrowser
from os import PathLike
from pathlib import Path
from socketserver import BaseServer
from urllib.parse import urlsplit

from rich.console import Console

from .compiler import build

console = Console()

_RELOAD_ENDPOINT = "/__aulastep/reload"
_RELOAD_SCRIPT_MARKER = "data-aulastep-live-reload"
_RELOAD_SCRIPT = f"""<script {_RELOAD_SCRIPT_MARKER}>
  const source = new EventSource("{_RELOAD_ENDPOINT}");
  source.addEventListener("reload", () => window.location.reload());
</script>"""


class _ReloadNotifier:
    """Coordina las recompilaciones correctas con los navegadores conectados."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._revision = 0

    def revision(self) -> int:
        with self._condition:
            return self._revision

    def notify(self) -> None:
        with self._condition:
            self._revision += 1
            self._condition.notify_all()

    def wait_for_reload(self, revision: int) -> int:
        with self._condition:
            self._condition.wait_for(lambda: self._revision > revision)
            return self._revision


def _inject_live_reload(index: Path) -> None:
    """Añade el cliente de desarrollo sin contaminar la compilación publicada."""
    html = index.read_text(encoding="utf-8")
    if _RELOAD_SCRIPT_MARKER in html:
        return
    index.write_text(html.replace("</body>", f"{_RELOAD_SCRIPT}\n</body>"), encoding="utf-8")


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        pass

    def end_headers(self) -> None:  # sin caché durante el desarrollo
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class _PreviewHandler(_QuietHandler):
    def __init__(
        self,
        request: socket.socket | tuple[bytes, socket.socket],
        client_address: tuple[str, int],
        server: BaseServer,
        *,
        directory: str | PathLike[str] | None = None,
        notifier: _ReloadNotifier,
    ) -> None:
        self._notifier = notifier
        super().__init__(request, client_address, server, directory=directory)

    def do_GET(self) -> None:
        if urlsplit(self.path).path != _RELOAD_ENDPOINT:
            super().do_GET()
            return

        revision = self._notifier.wait_for_reload(self._notifier.revision())
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(f"event: reload\ndata: {revision}\n\n".encode())


def preview(
    activity_dir: Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True
) -> None:
    activity_dir = activity_dir.resolve()
    with tempfile.TemporaryDirectory(prefix="aulastep-preview-") as tmp:
        dist = Path(tmp) / "dist"
        notifier = _ReloadNotifier()

        def rebuild(notify: bool = True) -> bool:
            report, out = build(activity_dir, output=dist, clean=False)
            for issue in report.issues:
                style = "red" if issue.level.value == "error" else "yellow"
                console.print(f"[{style}]{issue}[/{style}]")
            if out is None:
                console.print(
                    "[red]La actividad no compila; se mantiene la última versión válida.[/red]"
                )
                return False
            _inject_live_reload(out / "index.html")
            if notify:
                notifier.notify()
            console.print(f"[green]Compilado[/green] → {out}")
            return True

        if not rebuild(notify=False):
            console.print("[red]Corrige los errores para poder previsualizar.[/red]")
            return

        handler = functools.partial(_PreviewHandler, directory=str(dist), notifier=notifier)
        server = http.server.ThreadingHTTPServer((host, port), handler)
        url = f"http://{host}:{port}/"
        console.print(f"[bold]Previsualización[/bold] en {url}  (Ctrl+C para salir)")
        threading.Thread(target=server.serve_forever, daemon=True).start()
        if open_browser:
            with contextlib.suppress(Exception):
                webbrowser.open(url)

        try:
            from watchfiles import watch

            for _changes in watch(activity_dir, recursive=True):
                console.print("[dim]Cambios detectados; recompilando…[/dim]")
                rebuild()
        except KeyboardInterrupt:
            pass
        finally:
            server.shutdown()
            console.print("Previsualización detenida.")
