"""SQLite traceability (requirements EOL-06, EOL-08)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS part (
  serial TEXT PRIMARY KEY, part_number TEXT, first_seen TEXT);
CREATE TABLE IF NOT EXISTS test_run (
  id INTEGER PRIMARY KEY AUTOINCREMENT, serial TEXT, ts TEXT, station TEXT, operator TEXT,
  sw_version TEXT, recipe_id TEXT, recipe_rev INTEGER, recipe_hash TEXT, mode TEXT,
  verdict TEXT, fail_cause TEXT, cycle_s REAL);
CREATE TABLE IF NOT EXISTS measurement (
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER REFERENCES test_run(id), name TEXT,
  raw_code INTEGER, value REAL, unit TEXT, usl REAL, al REAL, lsl REAL, pass INTEGER);
CREATE TABLE IF NOT EXISTS master_check (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, day_local TEXT, station TEXT,
  master_serial TEXT, expected TEXT, result TEXT, run_id INTEGER REFERENCES test_run(id),
  r_up REAL, r_down REAL);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def today_local() -> str:
    """Calendar day of the plant (local time), used for the daily master-part check."""
    return datetime.now().astimezone().date().isoformat()


@dataclass
class MeasurementRow:
    name: str
    raw_code: int | None
    value: float
    unit: str
    usl: float | None
    al: float | None
    lsl: float | None
    passed: bool


class Storage:
    def __init__(self, path: str | Path = ":memory:"):
        self.con = sqlite3.connect(str(path), check_same_thread=False)
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SCHEMA)

    def close(self) -> None:
        self.con.close()

    def save_run(self, run: dict, measurements: list[MeasurementRow]) -> int:
        with self.con:
            if run.get("serial"):
                self.con.execute(
                    "INSERT OR IGNORE INTO part VALUES (?,?,?)",
                    (run["serial"], run.get("part_number"), run["ts"]),
                )
            cur = self.con.execute(
                "INSERT INTO test_run (serial, ts, station, operator, sw_version, recipe_id,"
                " recipe_rev, recipe_hash, mode, verdict, fail_cause, cycle_s)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                tuple(
                    run.get(k)
                    for k in (
                        "serial",
                        "ts",
                        "station",
                        "operator",
                        "sw_version",
                        "recipe_id",
                        "recipe_rev",
                        "recipe_hash",
                        "mode",
                        "verdict",
                        "fail_cause",
                        "cycle_s",
                    )
                ),
            )
            run_id = cur.lastrowid
            assert run_id is not None
            self.con.executemany(
                "INSERT INTO measurement (run_id, name, raw_code, value, unit, usl, al, lsl, pass)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                [
                    (run_id, m.name, m.raw_code, m.value, m.unit, m.usl, m.al, m.lsl, int(m.passed))
                    for m in measurements
                ],
            )
        return run_id

    def record_master_check(
        self,
        station: str,
        serial: str,
        expected: str,
        result: str,
        run_id: int | None = None,
        r_up: float | None = None,
        r_down: float | None = None,
    ) -> None:
        """Store one master-part result. ``EolStation.run_master`` calls it with the run_id
        and the measured values; calling it by hand is only meant for unit tests."""
        with self.con:
            self.con.execute(
                "INSERT INTO master_check (ts, day_local, station, master_serial, expected,"
                " result, run_id, r_up, r_down) VALUES (?,?,?,?,?,?,?,?,?)",
                (now_iso(), today_local(), station, serial, expected, result, run_id, r_up, r_down),
            )

    def masters_ok_today(self, station: str, recipe_hash: str, today: str | None = None) -> bool:
        """True when the LATEST check of the day (local) is right for the good master (PASS) and
        for the bad one (FAIL), both made with the recipe in use (``recipe_hash``)."""
        rows = self.con.execute(
            "SELECT m.expected, m.result, r.recipe_hash FROM master_check m LEFT JOIN test_run r"
            " ON r.id = m.run_id WHERE m.station=? AND m.day_local=? ORDER BY m.id",
            (station, today or today_local()),
        ).fetchall()
        latest = {expected: (result, sha) for expected, result, sha in rows}
        return all(latest.get(v) == (v, recipe_hash) for v in ("PASS", "FAIL"))

    def master_history(self, station: str, key: str = "r_up") -> list[tuple[str, float]]:
        """(day, value) of the GOOD master, oldest first: input of the daily I-MR chart."""
        col = {"r_up": "r_up", "r_down": "r_down"}[key]
        return [
            (d, v)
            for d, v in self.con.execute(
                f"SELECT day_local, {col} FROM master_check WHERE station=? AND expected='PASS'"
                f" AND {col} IS NOT NULL ORDER BY id",
                (station,),
            ).fetchall()
        ]
