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
from utils import get_entry_duration, get_human_ts_delta, get_sheet_duration

app = typer.Typer(
    help="Track time from the command line.",
    no_args_is_help=False,
    rich_markup_mode="rich",
)
app_dir = Path.home() / ".track-time-cli"
app_dir.mkdir(exist_ok=True)

db_path = app_dir / "db.json"
db = DB(db_path)

c = Console()


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context):
    """Show the current status of the active sheet."""
    if ctx.invoked_subcommand is not None:
        return

    active_sheet = db.active_sheet()

    if not active_sheet:
        c.print_no_active_sheet()
        c.print("[dim]Create one with[/dim] [bold]tt sheet <name>[/bold]")
        return

    active_sheet_entry = db.active_sheet_active_entry()
    entries = active_sheet["entries"]
    completed_entries = [entry for entry in entries if entry["end"] is not None]
    total_duration = get_sheet_duration(active_sheet)

    status = Table(
        box=box.ROUNDED,
        title="[bold cyan]Status[/bold cyan]",
        show_header=False,
        padding=(0, 1),
    )
    status.add_column("Label", style="dim", no_wrap=True)
    status.add_column("Value")
    status.add_row("Sheet", f"[bold cyan]{active_sheet['name']}[/bold cyan]")
    status.add_row("Entries", str(len(entries)))
    status.add_row(
        "Tracked",
        humanize.naturaldelta(total_duration) if total_duration > 0 else "[dim]0 seconds[/dim]",
    )

    if active_sheet_entry:
        status.add_row("Now", f"[bold]{active_sheet_entry['description']}[/bold]")
        status.add_row("Started", _fmt_entry_time(active_sheet_entry["start"]))
        status.add_row(
            "Elapsed", f"[green]{humanize.naturaldelta(get_entry_duration(active_sheet_entry))}[/green]"
        )
        status.add_row("Notes", str(len(active_sheet_entry.get("notes", []))))
    else:
        status.add_row("Now", "[yellow]idle[/yellow]")
        if completed_entries:
            last_entry = completed_entries[-1]
            status.add_row("Last", f"[bold]{last_entry['description']}[/bold]")
            status.add_row("Ended", _fmt_entry_time(last_entry["end"]))
            status.add_row(
                "Duration", humanize.naturaldelta(get_entry_duration(last_entry))
            )
        else:
            status.add_row("Last", "[dim]No entries yet[/dim]")

    c.print(status)

    if not active_sheet_entry:
        c.print("[dim]Start tracking with[/dim] [bold]tt in \"What you're working on\"[/bold]")
        return

    c.print("")
    c.print_running(active_sheet_entry)

    notes = active_sheet_entry.get("notes", [])
    if notes:
        c.print("[dim]Recent notes[/dim]")
        for n in notes:
            since = get_human_ts_delta(n["mts"])
            c.print(f"  [green]{since} ago[/green] [blue]{n['text']}[/blue]")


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


def _parse_at(at: Optional[str]) -> Optional[datetime]:
    if at is None:
        return datetime.now()
    parsed = dateparser.parse(at)
    if not parsed:
        c.print_error(f"Could not parse time [bold]'{at}'[/bold]")
        return None
    return parsed


@app.command("list")
def list_command():
    """List all entries on the active time sheet."""
    active_sheet = db.active_sheet()

    if not active_sheet:
        c.print_no_active_sheet()
        return

    entries = active_sheet["entries"]

    if not entries:
        c.print(
            f"[yellow]No entries on sheet [bold]{active_sheet['name']}[/bold][/yellow]"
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

    completed_duration = 0.0
    running_duration = 0.0
    now_ts = datetime.now().timestamp()

    for i, entry in enumerate(entries, 1):
        is_active = entry["end"] is None
        end_ts = now_ts if is_active else entry["end"]
        duration = end_ts - entry["start"]

        if is_active:
            running_duration += duration
        else:
            completed_duration += duration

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

    parts = []
    if completed_duration > 0:
        parts.append(
            f"[dim]completed:[/dim] [yellow bold]{humanize.naturaldelta(completed_duration)}[/yellow bold]"
        )
    if running_duration > 0:
        parts.append(
            f"[dim]running:[/dim] [green bold]{humanize.naturaldelta(running_duration)}[/green bold]"
        )
    total = completed_duration + running_duration
    if total > 0:
        parts.append(
            f"[dim]total:[/dim] [cyan bold]{humanize.naturaldelta(total)}[/cyan bold]"
        )
    if parts:
        c.print("  " + "  ".join(parts))


@app.command("in")
def in_command(
    description: Annotated[str, typer.Argument(help="What you are working on.")],
    at: Annotated[
        Optional[str],
        typer.Option(help="Start time (natural language, e.g. '10 minutes ago')."),
    ] = None,
):
    """Check in and start tracking time on the active sheet."""
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if active_sheet_entry:
        elapsed = get_human_ts_delta(active_sheet_entry["start"])
        c.print_error(
            f"Already checked in on [bold]{active_sheet['name']}[/bold] "
            f"for {elapsed} ([bold]{active_sheet_entry['description']}[/bold])"
        )
        return

    final_at = _parse_at(at)
    if not final_at:
        return

    entry = SheetEntry(
        start=final_at.timestamp(), end=None, description=description, notes=[]
    )

    db.append_active_sheet_entry(entry)

    ts_str = final_at.strftime("%I:%M %p")
    c.print(
        f"[green]Checked in at[/green] [yellow]{ts_str}[/yellow] "
        f"[dim]on[/dim] [cyan]{active_sheet['name']}[/cyan] "
        f"[dim]|[/dim] [bold]{description}[/bold]"
    )


@app.command("out")
def out_command(
    at: Annotated[
        Optional[str],
        typer.Option(help="End time (natural language, e.g. '5 minutes ago')."),
    ] = None,
):
    """Check out and stop tracking the active entry."""
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    final_at = _parse_at(at)
    if not final_at:
        return

    if final_at.timestamp() < active_sheet_entry["start"]:
        start_str = _fmt_entry_time(active_sheet_entry["start"])
        c.print_error(f"End time cannot be before start time ({start_str})")
        return

    active_sheet_entry["end"] = final_at.timestamp()
    db.write()

    duration = active_sheet_entry["end"] - active_sheet_entry["start"]
    ts_str = final_at.strftime("%I:%M %p")
    c.print(
        f"[green]Checked out at[/green] [yellow]{ts_str}[/yellow] "
        f"[dim]after[/dim] [yellow]{humanize.naturaldelta(duration)}[/yellow] "
        f"[dim]|[/dim] [bold]{active_sheet_entry['description']}[/bold]"
    )


@app.command("sheet")
def sheet_command(
    name: Annotated[str, typer.Argument(help="Name of the time sheet.")],
    delete: Annotated[
        bool,
        typer.Option("--delete", "-d", help="Delete the named sheet."),
    ] = False,
):
    """Create, switch to, or delete a time sheet."""
    if delete:
        sheet = db.sheet(name)
        if not sheet:
            c.print_error(f"No sheet named [bold]{name}[/bold]")
            return

        entry_count = len(sheet["entries"])
        if entry_count > 0:
            confirm = typer.confirm(
                f"Sheet '{name}' has {entry_count} "
                f"{'entry' if entry_count == 1 else 'entries'}. Delete?"
            )
            if not confirm:
                c.print("[dim]Cancelled[/dim]")
                return

        db.delete_sheet(name)

        if db.data["active_sheet"] == name:
            db.data["active_sheet"] = ""
            db.write()

        c.print(f"[green]Deleted sheet[/green] [cyan]{name}[/cyan]")
        return

    active_sheet = db.active_sheet()
    if active_sheet and active_sheet["name"] == name:
        c.print(f"[yellow]Already on sheet[/yellow] [cyan bold]{name}[/cyan bold]")
        return

    if not db.has_sheet(name):
        db.append_sheet({"name": name, "entries": []})
        c.print(f"[green]Created sheet[/green] [cyan]{name}[/cyan]")

    db.set_active_sheet(name)
    c.print(f"[green]Switched to sheet[/green] [cyan bold]{name}[/cyan bold]")


@app.command("sheets")
def sheets_command():
    """List all time sheets."""
    sheets = db.sheets()

    if not sheets:
        c.print("[yellow]No time sheets yet. Create one with [bold]tt sheet <name>[/bold][/yellow]")
        return

    active_name = db.data["active_sheet"]

    t = Table(box=box.ROUNDED, header_style="bold", padding=(0, 1))
    t.add_column("", justify="center", width=2, no_wrap=True)
    t.add_column("Sheet", style="cyan", no_wrap=True)
    t.add_column("Entries", justify="right", style="green", no_wrap=True)
    t.add_column("Total Time", style="yellow", no_wrap=True)

    for s in sheets:
        is_active = s["name"] == active_name
        marker = "[bold green]●[/bold green]" if is_active else ""
        name_style = f"[bold cyan]{s['name']}[/bold cyan]" if is_active else s["name"]
        total = get_sheet_duration(s)
        delta = humanize.naturaldelta(total) if total > 0 else "[dim]-[/dim]"
        t.add_row(marker, name_style, str(len(s["entries"])), delta)

    c.print(t)


@app.command("note")
def note_command(
    text: Annotated[str, typer.Argument(help="Note text to attach to the running entry.")],
    at: Annotated[
        Optional[str],
        typer.Option(help="Timestamp for the note (natural language)."),
    ] = None,
):
    """Add a note to the currently running entry."""
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    mts = _parse_at(at)
    if not mts:
        return

    note = SheetNote(text=text, mts=mts.timestamp())
    active_sheet_entry["notes"].append(note)
    db.write()

    ts_str = mts.strftime("%I:%M %p")
    c.print(
        f"[green]Note saved[/green] [dim]at[/dim] [yellow]{ts_str}[/yellow] "
        f"[dim]|[/dim] [blue]{note['text']}[/blue]"
    )


@app.command("edit")
def edit_command(
    description: Annotated[str, typer.Argument(help="New description for the active entry.")],
):
    """Edit the description of the currently running entry."""
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    old_desc = active_sheet_entry["description"]
    active_sheet_entry["description"] = description
    db.write()

    c.print(
        f"[green]Updated entry:[/green] [dim]{old_desc}[/dim] [dim]→[/dim] [bold]{description}[/bold]"
    )


@app.command("resume")
def resume_command():
    """Resume the last completed entry as a new time entry."""
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if active_sheet_entry:
        c.print_error(
            f"Already checked in on [bold]{active_sheet['name']}[/bold] "
            f"([bold]{active_sheet_entry['description']}[/bold])"
        )
        return

    if not active_sheet["entries"]:
        c.print_error(
            f"No prior entries on sheet [bold]{active_sheet['name']}[/bold] to resume"
        )
        return

    last_entry = active_sheet["entries"][-1]
    start = datetime.now()
    entry = SheetEntry(
        start=start.timestamp(),
        end=None,
        description=last_entry["description"],
        notes=[],
    )

    active_sheet["entries"].append(entry)
    db.write()

    ts_str = start.strftime("%I:%M %p")
    c.print(
        f"[green]Resumed at[/green] [yellow]{ts_str}[/yellow] "
        f"[dim]|[/dim] [bold]{last_entry['description']}[/bold]"
    )


@app.command("cancel")
def cancel_command():
    """Discard the currently running entry without saving."""
    active_sheet = db.active_sheet()

    if active_sheet is None:
        c.print_no_active_sheet()
        return

    active_sheet_entry = db.active_sheet_active_entry()

    if not active_sheet_entry:
        c.print_no_active_entry(active_sheet)
        return

    desc = active_sheet_entry["description"]
    elapsed = get_human_ts_delta(active_sheet_entry["start"])

    active_sheet["entries"].remove(active_sheet_entry)
    db.write()

    c.print(
        f"[yellow]Cancelled entry[/yellow] [dim]after[/dim] [yellow]{elapsed}[/yellow] "
        f"[dim]|[/dim] [bold]{desc}[/bold]"
    )


if __name__ == "__main__":
    app()
