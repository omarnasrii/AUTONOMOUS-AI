"""MySQL adapter.

Data checks use the mysql client, so a table or a row count is proven by data,
not by pixels. The screenshot is evidence for the report only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from subprocess import TimeoutExpired
from subprocess import run as subprocess_run

from ..backends.pixel import capture_active, focus_window
from ..errors import ToolError


@dataclass
class MySqlConnection:
    host: str
    port: int
    user: str
    password: str
    database: str = ""

    @classmethod
    def from_config(cls, config: dict) -> MySqlConnection:
        missing = [key for key in ("db_host", "db_port", "user") if not config.get(key)]
        if not config.get("db_password"):
            missing.append("db_password")
        if missing:
            raise ToolError(
                "cheatsheet: mysql-workbench needs " + ", ".join(missing)
            )
        return cls(
            host=config["db_host"],
            port=int(config["db_port"]),
            user=config["user"],
            password=config["db_password"],
            database=config.get("database", ""),
        )

    def command(self, sql: str) -> list[str]:
        cmd = [
            "mysql", "-h", self.host, "-P", str(self.port),
            "-u", self.user, "-N", "-B",
        ]
        if self.database:
            cmd.append(self.database)
        cmd.extend(["-e", sql])
        return cmd

    def query(self, sql: str, timeout: float = 20) -> list[list[str]]:
        """Run a query. Return rows as lists of strings. Raise on failure."""
        env = dict(os.environ, MYSQL_PWD=self.password)
        proc = subprocess_run(
            self.command(sql), capture_output=True, text=True,
            env=env, timeout=timeout, check=False,
        )
        if proc.returncode != 0:
            message = (proc.stderr or proc.stdout).strip().splitlines()
            raise ToolError(f"mysql failed: {message[0] if message else 'unknown error'}")
        return [line.split("\t") for line in proc.stdout.splitlines() if line]

    def probe(self) -> str | None:
        try:
            self.query("select 1")
        except (ToolError, TimeoutExpired) as exc:
            return str(exc)
        return None


class MySqlWorkbench:
    """The GUI. Data assertions use ``MySqlConnection``."""

    window_class = "mysql-workbench"

    def __init__(self, connection: MySqlConnection):
        self.connection = connection

    def probe(self) -> str | None:
        return self.connection.probe()

    def focus(self) -> None:
        if not focus_window(self.window_class):
            raise ToolError("cannot focus MySQL Workbench")

    def capture(self, name: str, out_dir: str | Path = "figures") -> Path:
        out = Path(out_dir) / f"{name}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        self.focus()
        capture_active(str(out))
        return out

    def assert_query(self, sql: str, expected: str) -> None:
        rows = self.connection.query(sql)
        text = "\n".join("\t".join(row) for row in rows)
        if expected not in text:
            raise ToolError(f"query {sql!r}: expected {expected!r} in {text!r}")
