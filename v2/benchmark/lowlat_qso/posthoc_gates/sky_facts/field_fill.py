"""Scratch only: per field, run the repository's own wise_fill.apply(df, "F1") on the stored compact table (read-only, unmodified module) and count what it would fill.  No classification column is read."""
import io, sys, json
sys.dont_write_bytecode = True
sys.path.insert(0, "/home/user/Finding_objects/v2/Preprocess")
import numpy as np, pandas as pd
import wise_fill as WF
import field_facts as FF

def fill_facts(raw: bytes, field: str) -> dict:
    d = pd.read_csv(io.BytesIO(raw), compression="gzip", low_memory=False)
    out, rep = WF.apply(d, WF.MAIN_ARM)
    r = {"field": field, "n_rows": int(len(d)), "arm": rep["arm"], "no_allwise_row": rep["no_allwise_row"], "filled": rep["filled"],
         "artifact_masked": rep["artifact_masked"], "withheld_W1": rep["band_withheld"]["W1"], "withheld_W2": rep["band_withheld"]["W2"]}
    for k, v in rep["reasons"].items():
        r["reason__" + k] = int(v)
    filled = out[WF.REASON_COLUMN].eq(WF.REASON_FILLED) if WF.REASON_COLUMN in out else pd.Series(False, index=out.index)
    cats = d["catalogs"].fillna("").astype(str)
    tok = cats.str.split("|")
    gaialess = ~tok.apply(lambda t: "Gaia DR3" in t)
    b = pd.Series(FF.gal_b(pd.to_numeric(d["ra"], errors="coerce").to_numpy(float), pd.to_numeric(d["dec"], errors="coerce").to_numpy(float)), index=d.index)
    highb = b.abs() >= 20
    lstype = d["desi_legacy_surveys_dr10__type"].fillna("").astype(str).str.strip() if "desi_legacy_surveys_dr10__type" in d else pd.Series("", index=d.index)
    num = lambda c: pd.to_numeric(out[c], errors="coerce") if c in out else pd.Series(np.nan, index=out.index)
    r.update(filled_gaialess=int((filled & gaialess).sum()), filled_gaialess_highb=int((filled & gaialess & highb).sum()), filled_highb=int((filled & highb).sum()),
             filled_PSF=int((filled & (lstype == "PSF")).sum()), filled_gaialess_highb_PSF=int((filled & gaialess & highb & (lstype == "PSF")).sum()),
             filled_W1mag_finite=int((filled & num("allwise__W1mag").notna()).sum()), filled_W2mag_finite=int((filled & num("allwise__W2mag").notna()).sum()),
             filled_std_wise_w1_finite=int((filled & num("std_mag__wise_w1").notna()).sum()) if "std_mag__wise_w1" in out else -1,
             filled_std_wise_w2_finite=int((filled & num("std_mag__wise_w2").notna()).sum()) if "std_mag__wise_w2" in out else -1,
             filled_std_ls_w1_finite=int((filled & num("std_mag__ls_w1").notna()).sum()) if "std_mag__ls_w1" in out else -1)
    return r
