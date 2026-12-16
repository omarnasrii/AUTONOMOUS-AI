from autonomous_ia.app_fixers import pick_fix_button


def test_pick_fix_button_matches_allowlist():
    assert pick_fix_button(["Cancel", "OK"]) == "Cancel"
    assert pick_fix_button(["Supprimer"]) is None
    assert pick_fix_button(["Fermer"]) == "Fermer"


def test_mysql_use_fix_needs_a_database_in_the_cheatsheet(monkeypatch):
    import asyncio

    from autonomous_ia import app_fixers

    monkeypatch.setattr(app_fixers, "get_app_config", lambda name: {})
    fixer = app_fixers.AppFixer()
    calls = []

    class Page:
        def query_selector(self, *args):
            calls.append(args)

    asyncio.run(fixer._mysql_fix_use_database(Page(), []))
    assert calls == []
