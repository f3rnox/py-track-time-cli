import json
from pathlib import Path
from typing import TypedDict


class SheetNote(TypedDict):
    text: str
    mts: float


class SheetEntry(TypedDict):
    start: float
    end: float | None
    description: str
    notes: list[SheetNote]


class Sheet(TypedDict):
    name: str
    entries: list[SheetEntry]


class JSONDB(TypedDict):
    active_sheet: str
    sheets: list[Sheet]


db_default: JSONDB = {"active_sheet": "", "sheets": []}


class SheetNotFoundException(Exception):
    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Sheet not found: {name}")


class DB:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

        if not self.path.exists():
            self._write(db_default)

        self.data = self._load()

    def _load(self) -> JSONDB:
        with open(self.path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write(self, data: JSONDB):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    def write(self):
        self._write(self.data)

    def active_sheet(self) -> Sheet | None:
        return self.sheet(self.data["active_sheet"])

    def sheet(self, name: str) -> Sheet | None:
        for s in self.data["sheets"]:
            if s["name"] == name:
                return s

        return None

    def set_active_sheet(self, name: str):
        if not self.has_sheet(name):
            raise SheetNotFoundException(name)

        self.data["active_sheet"] = name
        self.write()

    def sheets(self) -> list[Sheet]:
        return self.data["sheets"]

    def has_sheet(self, sheet: str) -> bool:
        return any(s.get("name") == sheet for s in self.sheets())

    def append_sheet(self, sheet: Sheet):
        self.data["sheets"].append(sheet)
        self.write()

    def append_active_sheet_entry(self, entry: SheetEntry):
        return self.append_sheet_entry(self.data["active_sheet"], entry)

    def append_sheet_entry(self, sheet_name: str, entry: SheetEntry):
        sheet = self.sheet(sheet_name)

        if not sheet:
            raise Exception(f"Sheet {sheet_name} not found")

        sheet["entries"].append(entry)

        self.write()

    def active_sheet_entry(self, sheet_name: str) -> SheetEntry | None:
        sheet = self.sheet(sheet_name)

        if not sheet:
            return None

        if len(sheet["entries"]) == 0:
            return None

        last_entry = sheet["entries"][-1]

        if last_entry["end"] is not None:
            return None

        return last_entry

    def active_sheet_active_entry(self) -> SheetEntry | None:
        return self.active_sheet_entry(self.data["active_sheet"])

    def delete_sheet(self, name: str) -> bool:
        s = self.sheet(name)

        if s:
            self.data["sheets"].remove(s)
            self.write()
            return True
        else:
            return False
