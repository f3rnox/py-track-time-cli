from datetime import datetime

import humanize

from db import Sheet, SheetEntry


def get_human_ts_delta(from_ts: float) -> str:
    duration = datetime.now().timestamp() - from_ts
    return humanize.naturaldelta(duration)


def get_entry_duration(entry: SheetEntry) -> float:
    end = entry["end"] if entry["end"] else datetime.now().timestamp()
    return end - entry["start"]


def get_sheet_duration(sheet: Sheet) -> float:
    total_duration = 0

    for e in sheet["entries"]:
        total_duration += get_entry_duration(e)

    return total_duration
