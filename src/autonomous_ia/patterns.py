"""Error phrases that a screenshot must not contain.

Shared by the OCR check and the CDP check. OCR can drop accents, so each
French phrase accepts the unaccented form too.
"""
import re

ERROR_PATTERNS = [
    # English
    r"\berror\b", r"\bfailed\b", r"\bfailure\b",
    r"\bexception\b", r"\binvalid\b", r"\bnot found\b", r"\bdenied\b",
    r"\btimeout\b", r"\bcrash\b", r"\bunable to\b", r"\bcould not\b",
    r"\berror code\b", r"\bstack trace\b", r"\bsyntax error\b",
    r"\bdoesn't exist\b", r"\bdoes not exist\b", r"\bunknown\b",
    r"\bconnection refused\b", r"\baccess denied\b", r"\bpermission\b",
    r"\bnull\b", r"\bundefined\b",
    # French
    r"\berreurs?\b", r"\b(?:échec|echec)s?\b",
    r"\bacc[eè]s refus[ée]\b", r"\bimpossible\b",
    r"\bintrouvable\b", r"\bnon trouv[ée]e?\b",
    r"\b(?:é|e)chec de\b", r"\bconnexion refus[ée]e\b",
]

COMPILED_PATTERNS = [re.compile(p, re.IGNORECASE) for p in ERROR_PATTERNS]
