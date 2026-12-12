"""VizieR's own status line, read from the answer itself, whatever the astroquery version (2026-12-12, defect O1).

Why this exists.  When VizieR cannot serve a query it still answers HTTP 200 with a VOTable that carries ``<INFO name="QUERY_STATUS" value="ERROR">`` and the
server's sentence (``<INFO name="Error" value="The database is not currently reachable."/>``; the layout of astroquery's own test file ``no_server_error.xml``).
What the client does with it depends on the astroquery version:

* 0.4.11 (and before) has no ``QUERY_STATUS`` check: the answer has no table, so it is read as "no rows" -- or, when a table is there, as that table.  A silent failure.
* 0.4.12 raises, but before the server's sentence it deletes the cache file of the query (``vizier/core.py`` ``_raise_error_on_server_error``); with ``cache=False``
  (``_catalog_utils.vizier_query``, 2.60.0) there is no such file and the sentence is lost behind a ``FileNotFoundError``.

``new_vizier()`` returns an astroquery ``Vizier`` whose answers are looked at first, here: an answer with ``QUERY_STATUS`` = ``ERROR`` raises ``VizierServerError``
carrying the server's sentence, the same way for every version; any other answer is handed to astroquery unchanged.  So what astroquery would have returned is
returned as before (a table, or no table = no row), and nothing that answered fine changes.

What is a failure and what is an empty answer (the criterion, ``WORK_REPORT_2026-12-12_m2_tool_fixes.md`` section 2):

* failure: no answer (connection, timeout, HTTP error), an answer that is not a VOTable, an answer whose ``QUERY_STATUS`` is ``ERROR`` (any case, at the top level or in a
  resource; this module), an answer whose columns or ids do not read (the callers' own checks);
* empty: an answer that parsed, whose ``QUERY_STATUS`` is not ``ERROR``, and that has no table row.  The service said nothing is wrong, so the cone has no row.

Only ``QUERY_STATUS`` is read (as astroquery 0.4.12 does); an ``Error`` INFO next to another status, or none, is not treated as a failure -- the layout of such an
answer is not known, and making a failure out of it would turn answers that may be fine into retries.

No astroquery import at module level (the collectors import astroquery when they ask).
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET

MAX_SENTENCE = 300
_ERROR_WORD = re.compile(rb"error", re.IGNORECASE)


class VizierServerError(RuntimeError):
    """VizieR answered with QUERY_STATUS = ERROR: ``sentence`` is what the server said."""

    def __init__(self, sentence: str):
        super().__init__(f"VizieR answered QUERY_STATUS=ERROR: {sentence}")
        self.sentence = sentence


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]  # ``{namespace}INFO`` and ``ns0:INFO`` (parsed) alike


def _first_line(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line
    return ""


def server_error(content) -> str | None:
    """The server's sentence when ``content`` (bytes or text of a VOTable) has an INFO ``QUERY_STATUS`` = ``ERROR``; ``None`` for every other answer, a truncated or non-XML one included.

    The sentence is the first non-blank ``Error`` INFO value, else the first non-blank line of the status INFO's text, else a note that there was none (at most 300 characters)."""
    if isinstance(content, str):
        content = content.encode("utf-8", "replace")
    if not content or b"QUERY_STATUS" not in content or not _ERROR_WORD.search(content):
        return None  # cheap: an answer that does not mention both is not an error answer (a table is not parsed twice for nothing)
    status_error, error_values, status_text = False, [], ""
    try:
        for _, el in ET.iterparse(io.BytesIO(content), events=("end",)):
            tag = _local(el.tag)
            if tag == "INFO":
                name = el.get("name") or ""
                if name == "QUERY_STATUS" and (el.get("value") or "").strip().upper() == "ERROR":
                    status_error = True
                    status_text = status_text or "".join(el.itertext())
                elif name == "Error":
                    error_values.append(el.get("value") or "")
            elif tag == "TR":
                el.clear()  # a long table is not kept in memory
    except ET.ParseError:
        pass  # what was read before the break counts (an error answer is short and comes first)
    if not status_error:
        return None
    sentence = next((v.strip() for v in error_values if v.strip()), "") or _first_line(status_text) or "(the answer carries no message)"
    return sentence[:MAX_SENTENCE]


_CLASSES: dict = {}


def _strict_class(base):
    if base not in _CLASSES:

        class StrictVizier(base):
            """``Vizier`` that raises ``VizierServerError`` for an answer with QUERY_STATUS = ERROR before astroquery reads it (any version)."""

            def _parse_result(self, response, *args, **kwargs):
                sentence = server_error(getattr(response, "content", b""))
                if sentence is not None:
                    raise VizierServerError(sentence)
                return super()._parse_result(response, *args, **kwargs)

        _CLASSES[base] = StrictVizier
    return _CLASSES[base]


def new_vizier(**kwargs):
    """``astroquery.vizier.Vizier(**kwargs)`` (the arguments of ``VizierClass``) with the status check of this module.

    The object is made the way every collector made it before (``Vizier(...)`` of the module, so that a test that replaces ``astroquery.vizier.Vizier`` still replaces it) and then
    its class is swapped for the checking subclass; an object that is not an astroquery ``VizierClass`` (a test double) is returned as it is."""
    import importlib

    mod = importlib.import_module("astroquery.vizier")  # the module in sys.modules, not an attribute of the package
    obj = mod.Vizier(**kwargs)
    base = getattr(mod, "VizierClass", None)
    if base is not None and isinstance(obj, base):
        obj.__class__ = _strict_class(type(obj))
    return obj


def astroquery_version() -> str:
    """The installed astroquery version, for the run records (``unknown`` when it cannot be read)."""
    try:
        import astroquery

        return str(astroquery.__version__)
    except Exception:  # noqa: BLE001 - a record, never a reason to stop
        return "unknown"
