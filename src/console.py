from typing import Union

from rich.console import Console as RConsole
from rich.table import Table

from db import Sheet, SheetEntry
from utils import get_human_ts_delta

c = RConsole()


class Console:
    def print(self, message: Union[str, Table]):
        c.print(message)

    def print_error(self, msg: str):
        c.print(f"[red]{msg}[/red]")

    def print_no_active_sheet(self):
        self.print_error("No active time sheet")

    def print_no_active_entry(self, sheet: Sheet):
        self.print_error(f"No active entry on time sheet {sheet['name']}")

    def print_running(self, entry: SheetEntry):
        d_human = get_human_ts_delta(entry["start"])
        desc = entry["description"]
        c.print(f"[green]Running for[/green] [yellow]{d_human}[/yellow] [blue]| {desc}")
