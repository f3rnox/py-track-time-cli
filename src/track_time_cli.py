from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Optional

import dateparser
import humanize
import typer
from rich import box
from rich.table import Table

from console import Console
from db import DB, SheetEntry, SheetNote
from utils import get_human_ts_delta, get_sheet_duration

app = typer.Typer()
app_dir = Path.home() / ".track-time-cli"
app_dir.mkdir(exist_ok=True)

db_path = app_dir / "db.json"
db = DB(db_path)

c = Console()


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context):
    if ctx.invoked_subcommand is not None:
        return

    active_sheet = db.active_sheet()

    if not active_sheet:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    c.print_running(active_sheet_entry)

    for n in active_sheet_entry["notes"]:
        since = get_human_ts_delta(n["mts"])
        c.print(f"[green]{since} ago[/green][blue]: {n['text']}")


def _fmt_entry_time(ts: float) -> str:
    dt = datetime.fromtimestamp(ts)
    today = datetime.today().date()
    yesterday = (datetime.today() - timedelta(days=1)).date()

    if dt.date() == today:
        return dt.strftime("%I:%M %p")
    elif dt.date() == yesterday:
        return "Yesterday " + dt.strftime("%I:%M %p")
    else:
        return dt.strftime("%b %d %I:%M %p")


def list_command():
    active_sheet = db.active_sheet()

    if not active_sheet:
        c.print_no_active_sheet()
        return

    entries = active_sheet["entries"]

    if not entries:
        c.print(
            f"[yellow]No entries in sheet [bold]{active_sheet['name']}[/bold][/yellow]"
        )
        return

    t = Table(
        box=box.ROUNDED,
        title=f"[bold cyan]{active_sheet['name']}[/bold cyan]",
        header_style="bold",
        padding=(0, 1),
        show_lines=True,
    )

    t.add_column("#", justify="right", style="dim", no_wrap=True)
    t.add_column("Start", justify="right", style="cyan", no_wrap=True)
    t.add_column("End", justify="right", no_wrap=True)
    t.add_column("Duration", style="yellow", no_wrap=True)
    t.add_column("Description", style="bold")
    t.add_column("Notes", style="dim")

    total_duration = 0.0
    now_ts = datetime.now().timestamp()

    for i, entry in enumerate(entries, 1):
        is_active = entry["end"] is None
        end_ts = now_ts if is_active else entry["end"]
        duration = end_ts - entry["start"]

        if not is_active:
            total_duration += duration

        start_str = _fmt_entry_time(entry["start"])
        end_str = (
            "[bold green]● running[/bold green]"
            if is_active
            else _fmt_entry_time(entry["end"])
        )
        duration_str = (
            f"[green]{humanize.naturaldelta(duration)}[/green]"
            if is_active
            else humanize.naturaldelta(duration)
        )

        notes = entry.get("notes", [])
        notes_str = "\n".join(
            f"[cyan]{_fmt_entry_time(n['mts'])}[/cyan]  {n['text']}" for n in notes
        )

        t.add_row(
            str(i),
            start_str,
            end_str,
            duration_str,
            entry["description"],
            notes_str,
        )

    c.print(t)

    if total_duration > 0:
        total_human = humanize.naturaldelta(total_duration)
        c.print(f"  [dim]total:[/dim] [yellow bold]{total_human}[/yellow bold]")


def in_command(description: Annotated[str, typer.Argument()], at: Optional[str] = None):
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if active_sheet_entry:
        c.print(f"Already checked into time sheet {active_sheet['name']}")
        return

    final_at = dateparser.parse(at) if at else datetime.now()

    if not final_at:
        c.print_error("Failed to parse at argument")
        return

    entry = SheetEntry(
        start=final_at.timestamp(), end=None, description=description, notes=[]
    )

    db.append_active_sheet_entry(entry)

    c.print(f"Checked in at {final_at.time()}")


def out_command(at: Optional[str] = None):
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    final_at = dateparser.parse(at) if at else datetime.now()

    if not final_at:
        c.print_error("Failed to parse at argument")
        return

    active_sheet_entry["end"] = final_at.timestamp()
    db.write()

    c.print(f"Checked out at {final_at.time()}")


def sheet_command(
    name: Annotated[str, typer.Argument()], delete: Optional[bool] = False
):
    if delete:
        if db.delete_sheet(name):
            c.print(f"[green]Deleted sheet[/green] [blue]{name}[/blue]")
        else:
            c.print_error(f"No such sheet [blue]{name}[/blue]")

        return

    if db.active_sheet() == name:
        c.print_error(f"Time sheet [blue]{name}[/blue] already active")
        return

    if not db.has_sheet(name):
        db.append_sheet({"name": name, "entries": []})
        c.print(f"[green]Created time sheet [blue]{name}[/blue][/green]")

    db.set_active_sheet(name)
    c.print(f"[green]Switched to time sheet[/green] [blue]{name}[/blue]")


def sheets_command():
    t = Table(box=box.MINIMAL)
    t.add_column("Sheet", justify="right", style="yellow")
    t.add_column("Entries", style="green")
    t.add_column("Total Time", style="blue")

    for s in db.sheets():
        total = get_sheet_duration(s)
        delta = humanize.naturaldelta(total) if total > 0 else "-"
        t.add_row(s["name"], f"{len(s['entries'])}", delta)

    c.print(t)


def note_command(text: Annotated[str, typer.Argument()]):
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    mts = datetime.now()
    note = SheetNote(text=text, mts=mts.timestamp())
    active_sheet_entry["notes"].append(note)
    db.write()

    c.print(
        f"[green]Saved note at [yellow]{mts.time()}[/yellow][blue]: {note['text']}[/blue]"
    )


def edit_command(description: Annotated[str, typer.Argument()]):
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    active_sheet_entry["description"] = description
    db.write()

    c.print(f"[green]Edited active entry: [bold]{description}[/bold][/green]")


def resume_command():
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if active_sheet_entry:
        c.print_error(f"Already checked into time sheet {active_sheet['name']}")
        return

    last_entry = active_sheet["entries"][-1]

    if last_entry:
        start = datetime.now()
        start_ts = start.strftime("%B %d, %Y %I:%M %p")
        entry = SheetEntry(
            start=start.timestamp(),
            end=None,
            description=last_entry["description"],
            notes=[],
        )

        active_sheet["entries"].append(entry)
        db.write()

        c.print(f"[green]Checked in at[/green] [yellow]{start_ts}[/yellow]")
    else:
        c.print_error("No prior time sheet entry")


app.command("list")(list_command)
app.command("in")(in_command)
app.command("out")(out_command)
app.command("sheet")(sheet_command)
app.command("sheets")(sheets_command)
app.command("note")(note_command)
app.command("resume")(resume_command)
app.command("edit")(edit_command)

if __name__ == "__main__":
    app()
