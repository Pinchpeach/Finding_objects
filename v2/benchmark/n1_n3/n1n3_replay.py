"""N3 report 2: which decision lines are reached by which objects, and what they decided.  A replay of the classifier code with call-site counters; the code is NOT changed.

Definition (N3 report 2): "판정 줄별로: 그 줄에 도달하는 천체 수, 그 가운데 T의 수, T에서 그 줄이 실제로 판정을 낸(조건이 참이 된) 수."  The lines are the ones the definition lists (main ``e4c9cf15``):
``Classifier/subclass.py`` 873 (Ks, red clump), 1030-1031 (J, K of the Wesenheit colour), 1039-1040 (J, K of the AGB colour features), 1107 (Ks of the absolute magnitude), and
``Classifier/axes/phenomenon.py`` 249 (``std_mag__2mass_*``, the planetary-nebula infrared colours).  ``abs_mags`` (1107) is also called by ``axes/physical.py`` 200 (Suh 2021 veto): counted as its own site.

How: the three classifier modules are loaded from the checkout (the same way ``Classifier/control.py`` loads them), the module-level ``_num`` that reads a magnitude is wrapped by a function
that looks at its caller (function name + the column names it was asked for) and records "this object reached this line" and which band's value it read; then ``classify(row)`` of each module is called
on the rows the pipeline gave them.  The rows are rebuilt from ``classifier_input.csv`` (what ``control.run`` reads) plus the eight axis columns ``subclass.annotate`` copies in, from the final table.
The replayed outputs (``subclass_code``, ``subclass_tags``, ``subclass_rule``, ``phenomenon_class``, ``phenomenon_status``, ``physical_status``) are compared with the stored ones: a row that differs is
counted (``replay_mismatch``) and its counts are kept apart, so a replay that does not reproduce the run cannot pass for a measurement of it.

Why a replay with wrappers and not line coverage (``sys.settrace``): the wrapper knows the object and the band, and it records the value the line actually read (first finite of ``2mass_psc__*mag``,
``allwise__*mag``), which is what the upper-limit question needs; coverage would say "the line ran" only.  Why not edit the classifier to count: the definition says no code change.
The line numbers are pinned: ``verify_pins`` reads the source and refuses to run when a line is not the one the definition names (a newer checkout would need the definition read again).
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import n1n3_lib as L  # noqa: E402

J_KEYS = ("2mass_psc__Jmag", "allwise__Jmag")
K_KEYS = ("2mass_psc__Kmag", "allwise__Kmag")
PINS = {  # (file under Classifier/, 1-based line) -> text the line must contain
    ("subclass.py", 873): '_num(row, "2mass_psc__Kmag", "allwise__Kmag")',
    ("subclass.py", 1030): '_num(row, "2mass_psc__Jmag", "allwise__Jmag")',
    ("subclass.py", 1031): '_num(row, "2mass_psc__Kmag", "allwise__Kmag")',
    ("subclass.py", 1039): '_num(row, "2mass_psc__Jmag", "allwise__Jmag")',
    ("subclass.py", 1040): '_num(row, "2mass_psc__Kmag", "allwise__Kmag")',
    ("subclass.py", 1107): '_num(row, "2mass_psc__Kmag", "allwise__Kmag")',
    ("axes/phenomenon.py", 249): '_num(row, f"std_mag__2mass_{band}")',
    ("axes/physical.py", 200): "sub_mod.abs_mags(row)",
}
# (module tag, name of the calling function, the column names asked for) -> (site name, band)
SITES = {
    ("sub", "star_tags", K_KEYS): ("subclass:873", "K"),
    ("sub", "wesenheit_dw", J_KEYS): ("subclass:1030", "J"),
    ("sub", "wesenheit_dw", K_KEYS): ("subclass:1031", "K"),
    ("sub", "agb_features", J_KEYS): ("subclass:1039", "J"),
    ("sub", "agb_features", K_KEYS): ("subclass:1040", "K"),
    ("sub", "abs_mags", K_KEYS): ("subclass:1107", "K"),  # from subclass.agb_chemistry; from physical.classify the context says "physical"
    ("phen", "_vega", ("std_mag__2mass_j",)): ("phenomenon:249", "J"),
    ("phen", "_vega", ("std_mag__2mass_h",)): ("phenomenon:249", "H"),
    ("phen", "_vega", ("std_mag__2mass_ks",)): ("phenomenon:249", "K"),
}
SITE_NAMES = ["subclass:873", "subclass:1030", "subclass:1031", "subclass:1039", "subclass:1040", "subclass:1107", "physical:1107", "phenomenon:249"]
AXIS_COLUMNS = ("physical_class", "physical_subtype", "physical_confidence", "physical_status", "variability_class", "variability_subtype", "variability_status", "phenomenon_status")  # subclass.annotate


class PinError(RuntimeError):
    pass


def verify_pins(classifier_dir: Path) -> None:
    for (rel, line), text in PINS.items():
        src = (classifier_dir / rel).read_text(encoding="utf-8").splitlines()
        if len(src) < line or text not in src[line - 1]:
            raise PinError(f"{rel}:{line} does not contain {text!r}: this checkout is not the one the definition names")


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Replayer:
    """Loads the classifier modules of ``v2_root`` and replays rows through them with the counters on."""

    def __init__(self, v2_root: Path):
        cls = Path(v2_root) / "Classifier"
        verify_pins(cls)
        self.sub = _load(cls / "subclass.py", "n1n3_subclass")
        self.phen = _load(cls / "axes" / "phenomenon.py", "n1n3_phenomenon")
        self.phys = _load(cls / "axes" / "physical.py", "n1n3_physical")
        self.phys._subclass = lambda: self.sub  # physical.classify calls subclass.abs_mags through this: the counters must see that call
        self.ctx = "subclass"
        self.events: dict = {}
        self.aux: dict = {}
        self._wrap("sub", self.sub)
        self._wrap("phen", self.phen)
        self._wrap_agb()

    # -- counters -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def _wrap(self, tag, mod):
        orig = mod._num

        def num(row, *keys):
            val = orig(row, *keys)
            hit = SITES.get((tag, sys._getframe(1).f_code.co_name, tuple(keys)))
            if hit is not None:
                site, band = hit
                if site == "subclass:1107" and self.ctx == "physical":
                    site = "physical:1107"
                e = self.events.setdefault(site, {})
                e[band] = (val is not None, L.band_is_upper_limit(row, band) if val is not None else None)
            return val

        mod._num = num

    def _wrap_agb(self):
        sub = self.sub
        phot, chem = sub.agb_photometric, sub.agb_chemistry

        def agb_photometric(row):
            res = phot(row)
            if res is not None:
                model = sub._agb_model() or {}
                feats = (model.get("models", {}).get(res[2]) or {}).get("features", [])
                self.aux["agb_model"] = res[2]
                self.aux["agb_features"] = list(feats)
                self.aux["agb_chem"] = res[0]
            return res

        def agb_chemistry(row):
            res = chem(row)
            self.aux["agb_chemistry"] = res
            return res

        sub.agb_photometric, sub.agb_chemistry = agb_photometric, agb_chemistry

    # -- one row -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
    def replay(self, row: dict) -> dict:
        """Run the three ``classify`` functions on ``row``; return what was reached, what was an upper limit there, what fired, and the replayed outputs."""
        self.events, self.aux = {}, {}
        self.ctx = "subclass"
        res_sub = self.sub.classify(row)
        events_sub, aux_sub = self.events, self.aux
        self.events, self.aux = {}, {}
        self.ctx = "physical"
        res_phys = self.phys.classify(row)
        events_phys = self.events
        self.events, self.aux = {}, {}
        self.ctx = "phenomenon"
        res_phen = self.phen.classify(row)
        events_phen = self.events
        events = {**events_sub, **events_phys, **events_phen}

        feats, applied = set(aux_sub.get("agb_features", [])), "agb_model" in aux_sub
        chem = aux_sub.get("agb_chemistry")
        tags = res_sub.get("tags") or []
        fired = {
            "subclass:873": any(t.get("tag") == "RED_CLUMP" for t in tags),
            "subclass:1030": applied and "dW" in feats,
            "subclass:1031": applied and "dW" in feats,
            "subclass:1039": applied and "jk" in feats,
            "subclass:1040": applied and ("jk" in feats or "kw3" in feats) or bool(chem and chem.get("dusty")),
            "subclass:1107": bool(chem and (str(chem.get("not_agb") or "").startswith("M_Ks") or chem.get("below_tip"))),
            "physical:1107": res_phys.get("status") == "SUH2021_MATCH_BELOW_RED_CLUMP",
            "phenomenon:249": res_phen.get("label") == "PN" and res_phen.get("status") == "IR_COLOUR_PN_CANDIDATE_AKRAS2019",
        }
        out = {
            "replay_subclass_code": res_sub.get("code"),
            "replay_subclass_tags": "; ".join(t["label"] for t in tags) or None,
            "replay_subclass_rule": res_sub.get("rule"),
            "replay_phenomenon_class": res_phen.get("label"),
            "replay_phenomenon_status": res_phen.get("status"),
            "replay_physical_status": res_phys.get("status"),
        }
        for site in SITE_NAMES:
            ev = events.get(site)
            out[f"reach:{site}"] = ev is not None
            # T at this site: one of the bands this line read is an upper limit (only bands that gave a number)
            out[f"T:{site}"] = bool(ev is not None and any(u for ok, u in ev.values() if ok and u))
            out[f"fired:{site}"] = bool(ev is not None and fired[site])
        return out


def prepare_rows(classifier_input_rows: list[dict], final_by_id: dict) -> list[dict]:
    """The rows ``subclass.annotate`` sees: the classifier-input row plus the eight axis columns of the same object from the final table."""
    rows = []
    for r in classifier_input_rows:
        r = dict(r)
        extra = final_by_id.get(r.get("object_id"))
        if extra is not None:
            for c in AXIS_COLUMNS:
                if c in extra:
                    r[c] = extra[c]
        rows.append(r)
    return rows


def compare_with_stored(replayed: dict, stored: dict) -> bool:
    """Does the replay reproduce the stored outputs of the row?  (text equality after the same ``None``/NaN reading)"""

    def norm(v):
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return ""
        return str(v)

    pairs = [("replay_subclass_code", "subclass_code"), ("replay_subclass_tags", "subclass_tags"), ("replay_subclass_rule", "subclass_rule"),
             ("replay_phenomenon_class", "phenomenon_class"), ("replay_phenomenon_status", "phenomenon_status"), ("replay_physical_status", "physical_status")]  # fmt: skip
    return all(norm(replayed[a]) == norm(stored.get(b)) for a, b in pairs)
