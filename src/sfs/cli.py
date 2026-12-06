"""Typer CLI for visual semantic image indexing, search, live watching, and API serving."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.table import Table

from sfs.config import Settings
from sfs.container import SfsContainer
from sfs.core.types import SearchQuery

app = typer.Typer(
    name="sfs",
    help="NextGenFileSystem — Pure Visual Semantic Image Search",
    no_args_is_help=True,
)
vfolder_app = typer.Typer(help="Manage saved semantic Collections")
docs_app = typer.Typer(help="Index and search Documents & OCR (separate from visual photo search)")
app.add_typer(vfolder_app, name="vfolder")
app.add_typer(docs_app, name="docs")
console = Console()


def _build_container(data_dir: Optional[Path] = None, on_event=None) -> SfsContainer:
    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    return SfsContainer(settings=settings, on_watcher_event=on_event)


@app.command("index")
def cmd_index(
    folder: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    recursive: bool = typer.Option(True, "--recursive/--no-recursive"),
    force: bool = typer.Option(False, "--force", help="Re-index even unchanged images"),
    batch_size: Optional[int] = typer.Option(None, "--batch-size", "-b", min=1, max=128),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Index all supported images inside a folder using visual embeddings."""
    container = _build_container(data_dir=data_dir)
    try:
        canon = container.platform.normalize_path(folder)
        console.print(f"[bold cyan]Indexing images in:[/bold cyan] {canon}")
        t0 = time.perf_counter()
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("{task.completed}/{task.total}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task_id = progress.add_task("Scanning images...", total=None)

            def _on_step(idx: int, total: int, fpath: Path, outcome: str) -> None:
                progress.update(
                    task_id,
                    total=total,
                    completed=idx,
                    description=f"[{outcome}] {fpath.name[:42]}",
                )

            summary = container.pipeline.index_directory(
                canon,
                recursive=recursive,
                force=force,
                batch_size=batch_size,
                on_progress=_on_step,
            )

        elapsed = max(0.001, time.perf_counter() - t0)
        rate = summary["total"] / elapsed
        console.print(
            Panel.fit(
                f"Total discovered: [bold]{summary['total']}[/bold] in [cyan]{elapsed:.2f}s[/cyan] ({rate:.1f} images/sec)\n"
                f"Indexed: [green]{summary['indexed']}[/green] "
                f"(Exact dupes: {summary.get('deduplicated', 0)}, Near-dups: {summary.get('near_duplicates', 0)})  |  "
                f"Skipped: [yellow]{summary['skipped']}[/yellow]  |  "
                f"Failed: [red]{summary['failed']}[/red]\n"
                f"DB location: [dim]{container.settings.db_path}[/dim]",
                title="Index Complete",
            )
        )
    finally:
        container.close()


@app.command("search")
def cmd_search(
    query: str = typer.Argument(..., help="Describe what you are looking for visually"),
    limit: int = typer.Option(10, "--limit", "-n", min=1, max=100),
    prefix: Optional[str] = typer.Option(None, "--prefix", "-p"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Search indexed images purely by visual semantic similarity."""
    container = _build_container(data_dir=data_dir)
    try:
        t0 = time.perf_counter()
        results = container.search_engine.search(
            SearchQuery(query=query, limit=limit, path_prefix=prefix)
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        if not results:
            console.print(f"[yellow]No indexed images found for:[/yellow] {query!r}")
            return

        table = Table(
            title=f"Visual Matches for {query!r} ({len(results)} hits in {elapsed_ms:.1f} ms)",
            show_lines=True,
        )
        table.add_column("#", justify="right", style="dim", width=3)
        table.add_column("Similarity", justify="right", style="cyan", width=10)
        table.add_column("Image Path", overflow="fold")

        for idx, hit in enumerate(results, start=1):
            table.add_row(
                str(idx),
                f"{hit.similarity:.4f}",
                f"[bold]{hit.filename}[/bold]\n[green]{hit.path}[/green]",
            )
        console.print(table)
    finally:
        container.close()


@app.command("status")
def cmd_status(data_dir: Optional[Path] = typer.Option(None, "--data-dir")) -> None:
    """Display indexed image counts and registered watched directories."""
    container = _build_container(data_dir=data_dir)
    try:
        st = container.pipeline.get_status()
        roots_str = (
            "\n".join(f"  - [{r.id}] {r.path} (recursive={r.recursive})" for r in st.watched_roots)
            or "  (none)"
        )
        console.print(
            Panel.fit(
                f"Database: [cyan]{container.settings.db_path}[/cyan]\n"
                f"Indexed Files: [bold]{st.total_indexed_files}[/bold]  |  "
                f"Unique Contents: [bold]{st.total_unique_contents}[/bold]\n"
                f"Watched Roots:\n{roots_str}",
                title="NextGenFileSystem Status",
            )
        )
    finally:
        container.close()


@app.command("reconcile")
def cmd_reconcile(data_dir: Optional[Path] = typer.Option(None, "--data-dir")) -> None:
    """Reconcile offline moves, renames, edits, and deletions across all watched roots."""
    container = _build_container(data_dir=data_dir)
    try:
        summary = container.reconciler.reconcile_all_roots()
        console.print(f"[green]Reconciliation complete:[/green] {summary}")
    finally:
        container.close()


@app.command("watch")
def cmd_watch(
    folder: Optional[Path] = typer.Argument(None, exists=True, file_okay=False, dir_okay=True),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Watch registered (or specified) folder live, syncing moves/renames without re-embedding."""

    def _log_event(kind: str, src: str, dst: str | None) -> None:
        if dst:
            console.print(f"[cyan][{kind}][/cyan] {src} -> [bold green]{dst}[/bold green] (zero re-embed)")
        else:
            console.print(f"[yellow][{kind}][/yellow] {src}")

    container = _build_container(data_dir=data_dir, on_event=_log_event)
    try:
        if folder is not None:
            canon = container.platform.normalize_path(folder)
            container.root_repo.add_root(canon, recursive=True)
        container.start_background_services(reconcile_on_start=True)
        roots = [r.path for r in container.root_repo.list_roots()]
        console.print(f"[bold green]Watching {len(roots)} root(s). Press Ctrl+C to stop.[/bold green]")
        for r in roots:
            console.print(f"  • {r}")
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        console.print("\n[dim]Stopping watcher...[/dim]")
    finally:
        container.close()


@app.command("serve")
def cmd_serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8765, "--port"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Run the FastAPI server + Web GUI with live filesystem watching."""
    import uvicorn
    from sfs.api.app import create_app

    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    fastapi_app = create_app(settings=settings)
    uvicorn.run(fastapi_app, host=host, port=port)


def _open_standalone_window(url: str, width: int = 1260, height: int = 820) -> None:
    """Launch Edge or Chrome in --app standalone window mode (falls back to default browser)."""
    import shutil
    import subprocess
    import webbrowser

    candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidates:
        if exe and Path(exe).is_file():
            subprocess.Popen([exe, f"--app={url}", f"--window-size={width},{height}"])
            return
    webbrowser.open(url)


@app.command("desktop")
def cmd_desktop(
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Launch the native Windows PySide6 Frosted-Glass Quick Launcher & System Tray app (Ctrl+Shift+F)."""
    from sfs.desktop.tray import run_desktop_app

    console.print("[bold cyan]Starting NextGenFS Native Desktop App[/bold cyan] (Press Ctrl+Shift+F anytime)...")
    raise typer.Exit(code=run_desktop_app(data_dir=data_dir))


@app.command("gui")
def cmd_gui(
    port: int = typer.Option(8765, "--port"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Launch NextGenFileSystem in its own desktop window."""
    import socket
    import threading
    import uvicorn
    from sfs.api.app import create_app

    url = f"http://127.0.0.1:{port}"
    window_url = f"{url}/?v={int(time.time())}"
    console.print(f"[bold cyan]Starting NextGenFS GUI at[/bold cyan] {url} ...")

    def _wait_and_open() -> None:
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    _open_standalone_window(window_url)
                    return
            except OSError:
                time.sleep(0.15)

    threading.Thread(target=_wait_and_open, daemon=True).start()
    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    fastapi_app = create_app(settings=settings)
    uvicorn.run(fastapi_app, host="127.0.0.1", port=port, log_level="warning")


@app.command("quick")
def cmd_quick(
    port: int = typer.Option(8765, "--port"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Launch NextGenFS directly in compact Floating Quick-Find Utility mode."""
    import socket
    import threading
    import uvicorn
    from sfs.api.app import create_app

    url = f"http://127.0.0.1:{port}"
    quick_url = f"{url}/?mode=quick&v={int(time.time())}"
    console.print(f"[bold cyan]Starting NextGenFS Floating Quick-Find at[/bold cyan] {url} ...")

    def _wait_and_open() -> None:
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                    _open_standalone_window(quick_url, width=1020, height=740)
                    return
            except OSError:
                time.sleep(0.15)

    threading.Thread(target=_wait_and_open, daemon=True).start()
    settings = Settings(data_dir=data_dir) if data_dir else Settings()
    fastapi_app = create_app(settings=settings)
    uvicorn.run(fastapi_app, host="127.0.0.1", port=port, log_level="warning")


@vfolder_app.command("add")
def cmd_vfolder_add(
    name: str = typer.Argument(..., help="Virtual folder name, e.g. Suits"),
    query: str = typer.Argument(..., help="Visual search query, e.g. 'a guy in a suit'"),
    top_k: int = typer.Option(25, "--top-k", "-k", min=1, max=200),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Create or update a saved semantic virtual folder."""
    container = _build_container(data_dir=data_dir)
    try:
        vf = container.vfolder_repo.upsert_folder(name=name, query=query, top_k=top_k)
        console.print(
            f"[green]Saved virtual folder[/green] [bold]{vf.name}[/bold] "
            f"(query={vf.query!r}, top_k={vf.top_k})"
        )
    finally:
        container.close()


@vfolder_app.command("list")
def cmd_vfolder_list(data_dir: Optional[Path] = typer.Option(None, "--data-dir")) -> None:
    """List all saved semantic virtual folders."""
    container = _build_container(data_dir=data_dir)
    try:
        folders = container.vfolder_repo.list_folders()
        if not folders:
            console.print("[yellow]No virtual folders saved yet.[/yellow] Add one with: sfs vfolder add Suits \"a guy in a suit\"")
            return
        table = Table(title="Saved Virtual Semantic Folders")
        table.add_column("ID", style="dim", width=4)
        table.add_column("Folder Name", style="bold cyan")
        table.add_column("Search Query")
        table.add_column("Top K", justify="right", width=6)
        for vf in folders:
            table.add_row(str(vf.id), vf.name, vf.query, str(vf.top_k))
        console.print(table)
    finally:
        container.close()


@vfolder_app.command("remove")
def cmd_vfolder_remove(
    name: str = typer.Argument(..., help="Virtual folder name to remove"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Delete a saved semantic virtual folder."""
    container = _build_container(data_dir=data_dir)
    try:
        removed = container.vfolder_repo.delete_by_name(name)
        if removed:
            console.print(f"[green]Removed virtual folder:[/green] {name}")
        else:
            console.print(f"[yellow]Virtual folder not found:[/yellow] {name}")
    finally:
        container.close()


@docs_app.command("index")
def cmd_docs_index(
    folder: Path = typer.Argument(..., exists=True, file_okay=False, dir_okay=True),
    recursive: bool = typer.Option(True, "--recursive/--no-recursive"),
    force: bool = typer.Option(False, "--force"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Index PDFs, DOCX, text files, and scanned document images (separate from photos)."""
    container = _build_container(data_dir=data_dir)
    try:
        canon = container.platform.normalize_path(folder)
        console.print(f"[bold cyan]Indexing documents in:[/bold cyan] {canon}")
        t0 = time.perf_counter()
        summary = container.doc_pipeline.index_directory(canon, recursive=recursive, force=force)
        elapsed = max(0.001, time.perf_counter() - t0)
        console.print(
            Panel.fit(
                f"Total discovered: [bold]{summary['total']}[/bold] in [cyan]{elapsed:.2f}s[/cyan]\n"
                f"Indexed: [green]{summary['indexed']}[/green]  |  "
                f"Duplicates: {summary['deduplicated']}  |  "
                f"Skipped: [yellow]{summary['skipped']}[/yellow]  |  "
                f"Empty: {summary['empty']}  |  "
                f"Failed: [red]{summary['failed']}[/red]",
                title="Document Indexing Complete",
            )
        )
    finally:
        container.close()


@docs_app.command("search")
def cmd_docs_search(
    query: str = typer.Argument(..., help="Search by exact ID/code or natural-language meaning"),
    limit: int = typer.Option(10, "--limit", "-n", min=1, max=50),
    doc_type: Optional[str] = typer.Option(None, "--type", "-t", help="Filter: pdf, docx, text, image_ocr"),
    data_dir: Optional[Path] = typer.Option(None, "--data-dir"),
) -> None:
    """Hybrid search across indexed documents & OCR text."""
    container = _build_container(data_dir=data_dir)
    try:
        t0 = time.perf_counter()
        results = container.doc_search_engine.search(query, limit=limit, doc_type=doc_type)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if not results:
            console.print(f"[yellow]No documents matched:[/yellow] {query!r}")
            return
        table = Table(
            title=f"Document Matches for {query!r} ({len(results)} hits in {elapsed_ms:.1f} ms)",
            show_lines=True,
        )
        table.add_column("#", justify="right", style="dim", width=3)
        table.add_column("Match", style="cyan", width=10)
        table.add_column("Document & Snippet", overflow="fold")
        for idx, hit in enumerate(results, start=1):
            table.add_row(
                str(idx),
                f"{hit.match_kind}\np.{hit.page_num}/{hit.page_count}",
                f"[bold]{hit.filename}[/bold] ({hit.doc_type.upper()})\n[dim]{hit.snippet}[/dim]\n[green]{hit.path}[/green]",
            )
        console.print(table)
    finally:
        container.close()


@docs_app.command("status")
def cmd_docs_status(data_dir: Optional[Path] = typer.Option(None, "--data-dir")) -> None:
    """Display indexed document counts, chunks, OCR availability, and doc roots."""
    container = _build_container(data_dir=data_dir)
    try:
        st = container.doc_pipeline.get_status()
        roots_str = (
            "\n".join(f"  - [{r.id}] {r.path} (recursive={r.recursive})" for r in st.doc_roots)
            or "  (none)"
        )
        console.print(
            Panel.fit(
                f"Indexed Documents: [bold]{st.total_docs}[/bold]  |  "
                f"Searchable Chunks: [bold]{st.total_chunks}[/bold]\n"
                f"Windows Native OCR: [cyan]{'Available' if st.ocr_available else 'Unavailable'}[/cyan]\n"
                f"Document Roots:\n{roots_str}",
                title="Documents & OCR Status",
            )
        )
    finally:
        container.close()


@docs_app.command("reconcile")
def cmd_docs_reconcile(data_dir: Optional[Path] = typer.Option(None, "--data-dir")) -> None:
    """Sync moved, renamed, modified, and deleted documents with zero re-OCR/re-embedding."""
    container = _build_container(data_dir=data_dir)
    try:
        summary = container.doc_pipeline.reconcile_all_roots()
        console.print(f"[green]Document reconciliation complete:[/green] {summary}")
    finally:
        container.close()


if __name__ == "__main__":
    app()
