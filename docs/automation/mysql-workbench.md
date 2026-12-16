# MySQL Workbench

**Type:** GTK application (GTK3).
**Best path:** a read-only SQL account, queried through `MySqlConnection`. AT-SPI
for the GUI. Playwright over CDP only when the instance really answers on a port.
**Fallback:** ydotool and `control.py`.

## SQL path (preferred)

Reading table data through a client is deterministic. It needs no click and no
OCR. Put a read-only account in the cheatsheet:

```yaml
mysql-workbench:
  db_host: "127.0.0.1"
  db_port: 3306
  user: "<read-only user>"
  db_password: "<password>"
  database: "DEVSOFT"
```

The `database` key is also required for the automatic `USE <database>` fix.
Without it, the fix is skipped. Repo code has no database default.

```python
from autonomous_ia.apps.mysql import MySqlConnection, MySqlWorkbench
from autonomous_ia.cheatsheet import get_app_config

conn = MySqlConnection.from_config(get_app_config("mysql-workbench"))
assert conn.probe() is None
rows = conn.query("select count(*) from DEVSOFT.THEME")

workbench = MySqlWorkbench(conn)
workbench.assert_query("show databases", "DEVSOFT")
workbench.capture("resultats", out_dir="figures")
```

Use this path from a script or a test. The plan runner has no SQL step yet: a
`run` step stops with a clear message. For a plan, capture the Workbench window
and use `text_present` on the visible result.

## Start with accessibility

```bash
QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 mysql-workbench
# For the GTK toolkit:
GTK_MODULES=gail:atk-bridge mysql-workbench
```

## Find the elements (AT-SPI)

```python
import dogtail.tree

root = dogtail.tree.root
app = root.application('mysql-workbench')
for window in app:
    print(window.roleName, window.name)
    for child in window:
        print('  ', child.roleName, child.name)
```

You can also point the `accerciser` GUI at the window and copy the node path.

## Automate (AT-SPI)

```python
from dogtail.tree import root

app = root.application('mysql-workbench')
app.menuBar.File.New_Model.click()
app.dialog('New Model').child('Model Name').typeText('MyModel')
```

## Capture a figure (AT-SPI)

```bash
autonomous-shot --auto mysql-workbench workbench
```

The command finds the window, captures the screen, and crops to the window.

## Screenshots with validation + auto-fix (if Electron/CDP)

Some MySQL Workbench versions support `--remote-debugging-port`. Probe the port
first. Do not assume it.

```bash
mysql-workbench --remote-debugging-port=9222
autonomous-shot --auto mysql-workbench query-result --validate --cdp-port 9222 --max-retries 3
```

Or via `autonomous-run-tp`:

```json
[
  {"app": "mysql-workbench", "action": "open", "cdp_port": 9222},
  {"action": "wait", "seconds": 8},
  {"app": "mysql-workbench", "action": "execute", "sql": "USE DEVSOFT; SELECT * FROM THEME;"},
  {"app": "mysql-workbench", "action": "capture", "name": "themes", "validate": true, "cdp_port": 9222}
]
```

Auto-fix strategies for MySQL Workbench (portable, generic):
- Execute `USE <database>` on "no database selected"
- Re-run script (with CREATE TABLE) on "table doesn't exist"
- Dismiss error dialogs, retry transient errors, clear invalid input

Machine-specific config in `~/.config/autonomous-ia/cheatsheet.yaml`:
```yaml
mysql-workbench:
  db_host: "127.0.0.1"
  db_port: 3306
  user: "<read-only user>"
  db_password: "<password>"
  database: "DEVSOFT"
  window_match: "mysql-workbench"
```
