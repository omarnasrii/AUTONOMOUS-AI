# MySQL Workbench

**Type:** GTK application.
**Best path:** AT-SPI (dogtail or pyatspi).
**Fallback:** ydotool and `control.py`.

## Start with accessibility

```bash
QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 mysql-workbench
# For the GTK toolkit:
GTK_MODULES=gail:atk-bridge mysql-workbench
```

## Find the elements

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

## Automate

```python
from dogtail.tree import root

app = root.application('mysql-workbench')
app.menuBar.File.New_Model.click()
app.dialog('New Model').child('Model Name').typeText('MyModel')
```

## Capture a figure

```bash
autonomous-shot --auto mysql-workbench workbench
```

The command finds the window, captures the screen, and crops to the window.
