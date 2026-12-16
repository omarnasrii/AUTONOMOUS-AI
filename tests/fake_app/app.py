"""A small GTK app for the GUI integration test.

It shows a label and a button. A click changes the label, so the test can
prove that a real input reached the app and the result is visible.
"""
import gi

gi.require_version("Gtk", "3.0")

from gi.repository import GLib, Gtk


class SmokeWindow(Gtk.Window):
    def __init__(self):
        super().__init__(title="TP Smoke App")
        self.set_default_size(420, 220)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(24)
        self.label = Gtk.Label(label="IDLE")
        self.label.set_name("status")
        button = Gtk.Button(label="Show result")
        button.set_name("action")
        button.connect("clicked", self.on_show)
        self.dialog_button = Gtk.Button(label="Show error")
        self.dialog_button.connect("clicked", self.on_error)
        box.add(self.label)
        box.add(button)
        box.add(self.dialog_button)
        self.add(box)

    def on_show(self, *_args):
        self.label.set_text("RESULT OK")

    def on_error(self, *_args):
        dialog = Gtk.MessageDialog(
            transient_for=self, flags=0, message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK, text="Erreur: acces refuse",
        )
        dialog.run()
        dialog.destroy()


def main():
    GLib.set_prgname("tp-smoke-app")
    GLib.set_application_name("TP Smoke App")
    window = SmokeWindow()
    window.connect("destroy", Gtk.main_quit)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
