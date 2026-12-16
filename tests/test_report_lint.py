from autonomous_ia.report_lint import lint_file, lint_report

CLEAN = """---
title: "TP Reseau"
author: "Omar Nasri"
date: "2026-12-03"
group: "INDIA"
module: "Reseaux IPV6"
---

## Objectif

Configurer les VLAN et les trunks.

## Resultats

| Test | Attendu | Obtenu | Statut |
|---|---|---|---|
| VLAN 10 | Present | Present | Conforme |

![Schema du reseau](figures/schema.png)
"""


def _figure(tmp_path, name="schema.png"):
    figures = tmp_path / "figures"
    figures.mkdir(exist_ok=True)
    (figures / name).write_bytes(b"png")


def test_clean_report_passes(tmp_path):
    _figure(tmp_path)
    path = tmp_path / "rapport.md"
    path.write_text(CLEAN, encoding="utf-8")
    assert lint_file(path) == []


def test_forbidden_term_fails():
    problems = lint_report(CLEAN + "\nRapport produit avec Playwright.\n")
    assert any("playwright" in problem.casefold() for problem in problems)


def test_automation_word_fails():
    problems = lint_report(CLEAN + "\nResultat obtenu de facon automatique.\n")
    assert any("automatique" in problem for problem in problems)


def test_machine_path_fails():
    problems = lint_report(CLEAN + "\nFichier : /home/user/tp3.pkt\n")
    assert any("/home/" in problem for problem in problems)


def test_local_address_fails():
    problems = lint_report(CLEAN + "\nOuvrir localhost:9222\n")
    assert any("localhost" in problem for problem in problems)


def test_placeholder_fails():
    problems = lint_report(CLEAN.replace("Configurer les VLAN", "Decrivez le but du TP"))
    assert any("placeholder" in problem for problem in problems)


def test_empty_table_row_fails():
    problems = lint_report(CLEAN + "\n| | | | |\n")
    assert any("empty table row" in problem for problem in problems)


def test_missing_figure_fails(tmp_path):
    path = tmp_path / "rapport.md"
    path.write_text(CLEAN, encoding="utf-8")
    problems = lint_file(path)
    assert any("missing figure" in problem for problem in problems)


def test_missing_caption_fails(tmp_path):
    _figure(tmp_path)
    text = CLEAN.replace("![Schema du reseau](figures/schema.png)", "![](figures/schema.png)")
    path = tmp_path / "rapport.md"
    path.write_text(text, encoding="utf-8")
    problems = lint_file(path)
    assert any("without a caption" in problem for problem in problems)


def test_missing_author_fails():
    problems = lint_report(CLEAN.replace('author: "Omar Nasri"', 'author: ""'))
    assert any("author is missing" in problem for problem in problems)


def test_sql_script_is_allowed():
    problems = lint_report(CLEAN + "\nLe script SQL cree la table.\n")
    assert not any("script" in problem for problem in problems)


def test_shell_script_fails():
    problems = lint_report(CLEAN + "\nLe script bash lance le serveur.\n")
    assert any("script" in problem for problem in problems)


def test_allowlist_skips_a_known_term():
    problems = lint_report(
        CLEAN + "\nLa commutation automatique est activee.\n",
        allowlist=("commutation automatique",),
    )
    assert problems == []
