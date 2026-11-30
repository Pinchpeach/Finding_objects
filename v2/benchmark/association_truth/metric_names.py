"""Which association readings a variant comparison may be concluded from (METRICS.md, 2.62.14): the names, and the check the comparison tools run on their own output.

METRICS.md section 2 marks every reading as dependent on the anchor of an object or not.  ``right_object``, ``wrong_object``, ``unidentified``, ``shared``, ``displaced`` and
``shifted_any_pct`` do not move when only the anchor of a group changes; ``matched``, ``correct``, ``false``, ``unknown``, ``missed``, ``rightly_alone``, the ``alone_*`` split and
everything derived from them (``false_pct_of_matched_known``, ``missed_pct``, the old ``shifted_false_pct``, the exchange table of joined rows) do.  A tool that compares variants
(a change against the base, a paired interval, an exchange table, a decision table) writes only the first group as comparison columns; the second group may stay as a per-variant LEVEL
(the raw count a measurement has: ``LEVELS``) or, in any other role, with the suffix ``_legacy`` (the old name of the column is kept for the history, the suffix says "do not decide from
this").  ``violations`` is that rule; ``check`` stops a tool that breaks it, and ``test_metric_names.py`` runs every tool on synthetic input.
"""

from __future__ import annotations

import re

# the words an anchor dependent reading is made of (a column name is split at "_")
ANCHOR_WORDS = frozenset({"matched", "joined", "unjoined", "correct", "false", "unknown", "missed", "rightly", "alone", "newly", "lost", "switched", "net"})
# the readings that do not move with the anchor (the comparison columns are made of these; a "d_" / "_pp" / "_ci" / "_pct" / "_boot" decoration is ignored)
INVARIANT = ("right_object", "wrong_object", "unidentified", "shared", "displaced", "shifted_any_pct", "with_expected")
# raw per-variant counts a measurement has (one value per variant, not a comparison); the comparison of a level is a ``d_<level>_legacy``
LEVELS = frozenset({"matched", "correct", "false", "unknown", "missed", "rightly_alone", "alone_identified", "alone_wrong", "alone_unidentified", "shift_false", "joined", "unjoined"})
# what the order key changes by definition: who anchors (not an accuracy reading; METRICS.md marks it as a description of the anchor)
DESCRIPTOR_PREFIXES = ("anchored_by_", "d_anchored_by_")
LEGACY = "legacy"


def is_anchor_dependent(col: str) -> bool:
    """True for a column made of an anchor dependent reading, whatever the decoration (``d_missed_pp``, ``false_pct_of_matched_known``, ``new_false``)."""
    words = re.split(r"[_\W]+", str(col).lower())
    return any(w in ANCHOR_WORDS for w in words) or (len(words) > 1 and words[0] == "new" and words[1] in ANCHOR_WORDS)


def violations(columns, levels=LEVELS, descriptors=DESCRIPTOR_PREFIXES) -> list:
    """The columns that are anchor dependent and neither suffixed ``_legacy`` nor a plain level nor a descriptor of the anchors."""
    bad = []
    for c in columns:
        c = str(c)
        words = re.split(r"[_\W]+", c.lower())
        if LEGACY in words or c in levels or c.startswith(tuple(descriptors)):
            continue
        if is_anchor_dependent(c):
            bad.append(c)
    return bad


def check(columns, tool: str, **kw) -> None:
    """Stop with the names when an output of ``tool`` carries an anchor dependent reading as a comparison column."""
    bad = violations(columns, **kw)
    if bad:
        raise SystemExit(f"{tool}: the output has anchor dependent readings that are not marked legacy: {', '.join(bad)} (METRICS.md section 2; compare variants with right_object, wrong_object, unidentified, shared, displaced)")


def legacy(df, keep=()):
    """``df`` with every anchor dependent column that is not a plain level / descriptor renamed ``<name>_legacy``."""
    ren = {c: f"{c}_legacy" for c in df.columns if c not in keep and c in violations(df.columns)}
    return df.rename(columns=ren)
