

from __future__ import annotations
import typer
from typing import Optional
from pathlib import Path
from tabulate import tabulate
from .db import (
    open_connection,
    store_task,
    fetch_tasks,
    reset_from_dead,
    fetch_status,
    DEFAULT_DB_PATH
)
from .worker import start_worker_pool, stop_worker_pool

app = typer.Typer(help="A student-built tool to queue tasks and let background workers process them.")

@app.command("add-task")
def add_task(
    data: str = typer.Argument(..., help="Task details in JSON format"),
    db: Optional[str] = typer.Option(None, "--db", help="Path to the DB file")
):
    import json, datetime

    try:
        task_info = json.loads(data)
    except Exception:
        typer.echo("Invalid JSON format.")
        raise typer.Exit(code=1)

    now = datetime.datetime.utcnow().isoformat() + "Z"
    task_info.setdefault("state", "pending")
    task_info.setdefault("attempts", 0)
    task_info.setdefault("max_retries", 3)
    task_info.setdefault("created_at", now)
    task_info.setdefault("updated_at", now)

    db_connection = open_connection(Path(db) if db else DEFAULT_DB_PATH)
    store_task(db_connection, task_info)
    typer.echo(f"Task '{task_info['id']}' added to the queue")

@app.command("show-tasks")
def show_tasks(
    status: Optional[str] = typer.Option(None, "--status", help="Filter by status"),
    db: Optional[str] = typer.Option(None, "--db", help="Path to DB")
):
    db_connection = open_connection(Path(db) if db else DEFAULT_DB_PATH)
    tasks = fetch_tasks(db_connection, status)

    if not tasks:
        typer.echo("No tasks found.")
        return
    
    typer.echo(tabulate(tasks, headers="keys", tablefmt="github"))

@app.command("whats-happening")
def whats_happening(
    db: Optional[str] = typer.Option(None, "--db", help="Path to DB")
):
    db_connection = open_connection(Path(db) if db else DEFAULT_DB_PATH)
    info = fetch_status(db_connection)

    typer.echo("\nTask Summary:\n")
    table = [
        ["Pending", info["counts"]["pending"]],
        ["Processing", info["counts"]["processing"]],
        ["Completed", info["counts"]["completed"]],
        ["Failed", info["counts"]["failed"]],
        ["Dead", info["counts"]["dead"]],
    ]
    typer.echo(tabulate(table, headers=["Status", "Count"], tablefmt="github"))

    if info["workers"]:
        typer.echo("\nWorkers:\n")
        typer.echo(tabulate(info["workers"], headers="keys", tablefmt="github"))
    else:
        typer.echo("\nNo workers running.")

worker_app = typer.Typer()
app.add_typer(worker_app, name="workers")

@worker_app.command("kickstart")
def kickstart_workers(
    count: int = typer.Option(1, "--count", help="Workers count"),
    db: Optional[str] = typer.Option(None, "--db", help="Path to DB")
):
    start_worker_pool(count)
    typer.echo(f"Workers started: {count}")

@worker_app.command("shutdown")
def shutdown_workers():
    stop_worker_pool()
    typer.echo("Workers stopped")

dlq_app = typer.Typer()
app.add_typer(dlq_app, name="dlq")

@dlq_app.command("show")
def show_dead_tasks(
    db: Optional[str] = typer.Option(None, "--db", help="Path to DB")
):
    db_connection = open_connection(Path(db) if db else DEFAULT_DB_PATH)
    tasks = fetch_tasks(db_connection, "dead")

    if not tasks:
        typer.echo("DLQ empty")
        return
    
    typer.echo(tabulate(tasks, headers="keys", tablefmt="github"))

@dlq_app.command("give-second-chance")
def retry_dead_task(
    task_id: str = typer.Argument(..., help="Task ID"),
    db: Optional[str] = typer.Option(None, "--db", help="Path to DB")
):
    db_connection = open_connection(Path(db) if db else DEFAULT_DB_PATH)
    reset_from_dead(db_connection, task_id)
    typer.echo(f"Task '{task_id}' moved back to pending")
