"""
interfaces/cli/main.py — TIKG CLI entry point (Typer + Rich).

Commands:
  tikg init                   — Initialise SQLite DB + Kuzu graph
  tikg ingest <path>          — Ingest a conversation export
  tikg query "<text>"         — Semantic search + synthesis
  tikg insight                — Generate knowledge insights
  tikg stats                  — Database statistics
  tikg maintenance <cmd>      — Maintenance operations
  tikg tag                    — Manual fragment tagging
  tikg backup --dest <path>   — Non-blocking DB backup
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import print as rprint

app = typer.Typer(
    name="tikg",
    help="Time-Indexed Knowledge Graph — personal cognitive infrastructure.",
    add_completion=False,
)
console = Console()

maintenance_app = typer.Typer(help="Maintenance operations.")
app.add_typer(maintenance_app, name="maintenance")


def _get_db_path() -> str:
    from core.config import settings
    return str(settings.db_path)


def _get_graph_store():
    from core.config import settings
    from storage.graph_store import KuzuStore
    store = KuzuStore(str(settings.kuzu_path))
    return store


# ─── tikg init ────────────────────────────────────────────────────────────────

@app.command()
def init() -> None:
    """Initialise the SQLite database and Kuzu knowledge graph."""
    from storage.db import init_db
    from storage.graph_store import KuzuStore
    from core.config import settings

    console.print("[bold cyan]Initialising TIKG...[/bold cyan]")

    db_path = str(settings.db_path)
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    try:
        init_db(db_path)
        console.print(f"[green]✓[/green] SQLite database initialised at [bold]{db_path}[/bold]")
    except Exception as e:
        console.print(f"[red]✗[/red] Database init failed: {e}")
        raise typer.Exit(1)

    try:
        kuzu_path = str(settings.kuzu_path)
        store = KuzuStore(kuzu_path)
        store.init()
        console.print(f"[green]✓[/green] Kuzu graph store initialised at [bold]{kuzu_path}[/bold]")
    except Exception as e:
        console.print(f"[yellow]![/yellow] Kuzu init failed (SQLite fallback active): {e}")

    console.print(Panel("[bold green]TIKG initialised successfully.[/bold green]\n"
                        "Run [bold]tikg ingest <path>[/bold] to add conversations.",
                        title="Ready"))


# ─── tikg ingest ──────────────────────────────────────────────────────────────

@app.command()
def ingest(
    path: Path = typer.Argument(..., help="Path to conversation export (ZIP, JSON, or directory)."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Ingest a conversation export into the knowledge graph."""
    from orchestration.supervisor import SupervisorAgent
    from core.config import settings
    from uuid import uuid4

    if not path.exists():
        console.print(f"[red]✗[/red] Path not found: {path}")
        raise typer.Exit(1)

    db_path = str(settings.db_path)
    run_id = f"RUN_{uuid4().hex[:10]}"

    console.print(f"[bold cyan]Ingesting:[/bold cyan] {path}")
    console.print(f"[dim]Run ID: {run_id}[/dim]")

    if verbose:
        logging.basicConfig(level=logging.DEBUG)
    else:
        logging.basicConfig(level=logging.WARNING)

    async def _run() -> None:
        supervisor = SupervisorAgent(db_path=db_path)
        with console.status("[bold green]Processing...[/bold green]", spinner="dots"):
            output = await supervisor.run_ingestion(
                source_path=str(path),
                run_id=run_id,
            )

        # Summary table
        table = Table(title="Ingestion Summary", show_header=True)
        table.add_column("Stage", style="cyan")
        table.add_column("Result", style="white")

        for result in output.sub_task_results:
            icon = "[green]✓[/green]" if result.status == "success" else "[red]✗[/red]"
            table.add_row(result.agent_type, f"{icon} {result.status}")

        console.print(table)

        if output.status == "complete":
            console.print(f"\n[bold green]Ingestion complete[/bold green] in {output.total_duration_ms}ms")
        else:
            console.print(f"\n[bold yellow]Ingestion finished with issues:[/bold yellow]")
            for err in output.errors:
                console.print(f"  [red]•[/red] {err}")

    asyncio.run(_run())


# ─── tikg query ───────────────────────────────────────────────────────────────

@app.command()
def query(
    text: str = typer.Argument(..., help="Query text."),
    domain: Optional[str] = typer.Option(None, "--domain", "-d", help="Filter by domain."),
    project: Optional[str] = typer.Option(None, "--project", "-p", help="Filter by project."),
    since: Optional[str] = typer.Option(None, "--since", help="Filter from date (YYYY-MM-DD)."),
    top_k: int = typer.Option(15, "--top-k", help="Number of fragments to retrieve."),
    format: str = typer.Option("prose", "--format", "-f", help="Output format: prose|bullet|timeline."),
) -> None:
    """Semantic search and synthesis over your knowledge graph."""
    from orchestration.supervisor import SupervisorAgent
    from core.config import settings

    db_path = str(settings.db_path)
    filters = {}
    if domain:
        filters["domain"] = domain
    if project:
        filters["project"] = project
    if since:
        filters["date_from"] = since

    async def _run() -> None:
        supervisor = SupervisorAgent(db_path=db_path)
        with console.status("[bold green]Searching and synthesising...[/bold green]", spinner="dots"):
            output = await supervisor.run_query(
                query=text,
                top_k=top_k,
                filters=filters if filters else None,
            )

        if output.status == "failed":
            console.print(f"[red]Query failed:[/red]")
            for err in output.errors:
                console.print(f"  • {err}")
            raise typer.Exit(1)

        # Find synthesis result
        synthesis_result = None
        for r in output.sub_task_results:
            if r.agent_type == "synthesis" and r.status == "success":
                synthesis_result = r.output
                break

        if synthesis_result is None:
            console.print("[yellow]No synthesis result available.[/yellow]")
            return

        response = synthesis_result.get("response", "")
        citations = synthesis_result.get("citations", [])
        coverage = synthesis_result.get("citation_coverage", 0.0)
        audit_passed = synthesis_result.get("audit_passed", False)
        follow_ups = synthesis_result.get("follow_up_suggestions", [])

        # Format output
        if format == "bullet":
            # Convert prose to bullet points (simple split)
            lines = [l.strip() for l in response.split("\n") if l.strip()]
            response = "\n".join(f"• {l}" for l in lines if not l.startswith("---"))
        elif format == "timeline":
            console.print("[dim](Timeline format: fragments ordered by date)[/dim]\n")

        console.print(Panel(response, title=f"[bold]Answer[/bold]", border_style="blue"))

        # Metadata
        audit_icon = "[green]PASS[/green]" if audit_passed else "[yellow]WARN[/yellow]"
        console.print(
            f"\n[dim]Citations: {len(citations)} | "
            f"Coverage: {coverage:.0%} | "
            f"Audit: {audit_icon} | "
            f"{output.total_duration_ms}ms[/dim]"
        )

        if follow_ups:
            console.print("\n[bold]Follow-up questions:[/bold]")
            for suggestion in follow_ups:
                console.print(f"  [cyan]→[/cyan] {suggestion}")

    asyncio.run(_run())


# ─── tikg insight ─────────────────────────────────────────────────────────────

@app.command()
def insight(
    type: str = typer.Option("DIGEST", "--type", "-t",
                              help="Analysis type: CLUSTER|GAP|TEMPORAL|PROJECT|DIGEST."),
    scope: Optional[str] = typer.Option(None, "--scope", help="Scope filter (domain name)."),
    project: Optional[str] = typer.Option(None, "--project", "-p", help="Filter by project."),
) -> None:
    """Generate knowledge insights from your graph."""
    from orchestration.supervisor import SupervisorAgent
    from core.config import settings

    db_path = str(settings.db_path)
    scope_filter: dict = {}
    if scope:
        scope_filter["domain"] = scope
    if project:
        scope_filter["project"] = project

    async def _run() -> None:
        supervisor = SupervisorAgent(db_path=db_path)
        with console.status(f"[bold green]Generating {type} insights...[/bold green]", spinner="dots"):
            output = await supervisor.run_analysis(
                analysis_type=type,
                scope_filter=scope_filter,
            )

        if output.status == "failed":
            console.print("[red]Analysis failed.[/red]")
            for err in output.errors:
                console.print(f"  • {err}")
            raise typer.Exit(1)

        insight_result = None
        for r in output.sub_task_results:
            if r.agent_type == "insight" and r.status == "success":
                insight_result = r.output
                break

        if not insight_result:
            console.print("[yellow]No insights generated.[/yellow]")
            return

        insights = insight_result.get("insights", [])
        if not insights:
            console.print("[yellow]No insights found (try ingesting more conversations first).[/yellow]")
            return

        console.print(f"\n[bold cyan]{len(insights)} Insight(s) — {type}[/bold cyan]\n")

        for i, ins in enumerate(insights, 1):
            confidence = ins.get("confidence", 0)
            confidence_color = "green" if confidence >= 0.8 else "yellow"
            console.print(
                Panel(
                    f"[bold]{ins.get('title', 'Untitled')}[/bold]\n\n"
                    f"{ins.get('description', '')}\n\n"
                    + (
                        "[bold]Next steps:[/bold]\n"
                        + "\n".join(f"  • {s}" for s in ins.get("actionable_next_steps", []))
                        if ins.get("actionable_next_steps") else ""
                    ),
                    title=f"#{i} [{confidence_color}]confidence: {confidence:.0%}[/{confidence_color}]",
                    border_style="cyan",
                )
            )

    asyncio.run(_run())


# ─── tikg stats ───────────────────────────────────────────────────────────────

@app.command()
def stats() -> None:
    """Display database statistics."""
    from core.config import settings

    db_path = str(settings.db_path)
    db_file = Path(db_path)

    if not db_file.exists():
        console.print("[yellow]Database not initialised. Run [bold]tikg init[/bold] first.[/yellow]")
        raise typer.Exit(1)

    try:
        with sqlite3.connect(db_path) as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM fragments WHERE is_deleted=0"
            ).fetchone()[0]

            conv_count = conn.execute(
                "SELECT COUNT(*) FROM conversations"
            ).fetchone()[0]

            class_rows = conn.execute(
                "SELECT data_class, COUNT(*) FROM fragments WHERE is_deleted=0 GROUP BY data_class"
            ).fetchall()

            embedded = conn.execute(
                "SELECT COUNT(*) FROM fragments WHERE is_embedded=1 AND is_deleted=0"
            ).fetchone()[0]

            needs_reindex = conn.execute(
                "SELECT COUNT(*) FROM fragments WHERE needs_reindex=1 AND is_deleted=0"
            ).fetchone()[0]

            insight_count = conn.execute(
                "SELECT COUNT(*) FROM insights"
            ).fetchone()[0]

            try:
                edge_count = conn.execute(
                    "SELECT COUNT(*) FROM edges"
                ).fetchone()[0]
            except Exception:
                edge_count = "N/A (Kuzu)"

    except Exception as e:
        console.print(f"[red]✗[/red] Could not read database: {e}")
        raise typer.Exit(1)

    db_size_mb = db_file.stat().st_size / (1024 * 1024)

    table = Table(title="TIKG Statistics", show_header=False, border_style="cyan")
    table.add_column("Metric", style="bold")
    table.add_column("Value", style="green")

    table.add_row("Fragments (total)", str(total))
    table.add_row("Conversations", str(conv_count))
    table.add_row("Embedded", f"{embedded}/{total}")
    table.add_row("Needs reindex", str(needs_reindex))
    table.add_row("Insights", str(insight_count))
    table.add_row("Graph edges", str(edge_count))
    table.add_row("Database size", f"{db_size_mb:.1f} MB")
    table.add_row("Database path", db_path)

    for row in class_rows:
        table.add_row(f"  {row[0]}", str(row[1]))

    console.print(table)


# ─── tikg backup ──────────────────────────────────────────────────────────────

@app.command()
def backup(
    dest: Path = typer.Option(..., "--dest", "-d", help="Destination path for backup."),
) -> None:
    """Create a non-blocking database backup using VACUUM INTO."""
    from core.config import settings

    db_path = str(settings.db_path)
    dest_str = str(dest)

    dest.parent.mkdir(parents=True, exist_ok=True)

    try:
        with console.status("[bold green]Creating backup...[/bold green]", spinner="dots"):
            with sqlite3.connect(db_path) as conn:
                conn.execute(f"VACUUM INTO '{dest_str}'")
        console.print(f"[green]✓[/green] Backup created at [bold]{dest_str}[/bold]")
    except Exception as e:
        console.print(f"[red]✗[/red] Backup failed: {e}")
        raise typer.Exit(1)


# ─── tikg tag ─────────────────────────────────────────────────────────────────

@app.command()
def tag(
    fragment: str = typer.Option(..., "--fragment", "-f", help="Fragment ID (KF_...)."),
    data_class: str = typer.Option(..., "--data-class", "-c",
                                   help="Data class: PUBLIC|PERSONAL|CLINICAL."),
) -> None:
    """Manually override the data_class of a fragment."""
    from core.config import settings
    from core.models import DataClass

    db_path = str(settings.db_path)

    try:
        dc = DataClass(data_class.upper())
    except ValueError:
        console.print(f"[red]✗[/red] Invalid data class: {data_class}. Use PUBLIC, PERSONAL, or CLINICAL.")
        raise typer.Exit(1)

    try:
        with sqlite3.connect(db_path) as conn:
            rows_updated = conn.execute(
                "UPDATE fragments SET data_class=? WHERE fragment_id=?",
                (dc.value, fragment),
            ).rowcount
            conn.commit()

        if rows_updated == 0:
            console.print(f"[yellow]![/yellow] Fragment not found: {fragment}")
            raise typer.Exit(1)

        console.print(f"[green]✓[/green] Fragment [bold]{fragment}[/bold] → data_class=[bold]{dc.value}[/bold]")

        # If setting to CLINICAL, mark for reindex (current embedding may be non-local)
        if dc == DataClass.CLINICAL:
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "UPDATE fragments SET needs_reindex=1 WHERE fragment_id=? AND is_embedded=1",
                    (fragment,),
                )
                conn.commit()
            console.print(f"[dim]  Marked for reindex (CLINICAL → Ollama only)[/dim]")

    except Exception as e:
        console.print(f"[red]✗[/red] Tag operation failed: {e}")
        raise typer.Exit(1)


# ─── tikg maintenance ─────────────────────────────────────────────────────────

@maintenance_app.command("reindex-dirty")
def reindex_dirty(
    limit: int = typer.Option(100, "--limit", help="Max fragments to reindex per run."),
) -> None:
    """Re-embed fragments with needs_reindex=1 (CLINICAL → Ollama only)."""
    from core.config import settings
    from agents.embedding_agent import EmbeddingAgent
    from tools.storage.fragment_hydrator import hydrate_fragments
    from core.models import AgentTask

    db_path = str(settings.db_path)

    try:
        with sqlite3.connect(db_path) as conn:
            rows = conn.execute(
                "SELECT fragment_id FROM fragments WHERE needs_reindex=1 AND is_deleted=0 LIMIT ?",
                (limit,),
            ).fetchall()
        dirty_ids = [r[0] for r in rows]
    except Exception as e:
        console.print(f"[red]✗[/red] Could not query dirty fragments: {e}")
        raise typer.Exit(1)

    if not dirty_ids:
        console.print("[green]✓[/green] No fragments need reindexing.")
        return

    console.print(f"Found [bold]{len(dirty_ids)}[/bold] fragments needing reindex.")

    async def _run() -> None:
        with sqlite3.connect(db_path) as conn:
            fragments = hydrate_fragments(dirty_ids, conn)

        embed_agent = EmbeddingAgent(db_path=db_path)
        task = AgentTask(
            request_id="REINDEX",
            agent_type="embedding",
            payload={"fragments": [f.model_dump(mode="json") for f in fragments]},
        )
        with console.status("[bold green]Reindexing...[/bold green]", spinner="dots"):
            result = await embed_agent.run(task)

        if result.status == "success":
            embedded = result.output.get("embedded_count", 0)
            failed = len(result.output.get("failed_fragment_ids", []))
            console.print(f"[green]✓[/green] Reindexed {embedded} fragments ({failed} failed).")
        else:
            console.print(f"[red]✗[/red] Reindex failed: {result.errors}")

    asyncio.run(_run())


@maintenance_app.command("prune-logs")
def prune_logs(
    days: int = typer.Option(30, "--days", help="Keep logs newer than N days."),
) -> None:
    """Delete agent_logs older than N days."""
    from core.config import settings

    db_path = str(settings.db_path)
    try:
        with sqlite3.connect(db_path) as conn:
            deleted = conn.execute(
                "DELETE FROM agent_logs WHERE created_at < datetime('now', ?)",
                (f"-{days} days",),
            ).rowcount
            conn.commit()
        console.print(f"[green]✓[/green] Pruned {deleted} log entries older than {days} days.")
    except Exception as e:
        console.print(f"[red]✗[/red] Log pruning failed: {e}")
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
