"""Scratch only. Per-field facts of ONE stored field table (validation-data objects_blind.csv.gz): columns, row counts, non-null counts, Gaia-less stratum.
Reads no classification column.  No network from here (the caller streams the blob)."""
import gzip, hashlib, io, json, sys
import numpy as np, pandas as pd

LS = "desi_legacy_surveys_dr10__"
TARGET = [LS + c for c in ("flux_w1", "flux_w2", "flux_ivar_w1", "flux_ivar_w2", "maskbits", "type", "flux_r", "fracflux_r")] + \
         ["allwise__W1mag", "allwise__W2mag", "allwise__W3mag", "allwise__snr3", "allwise__e_W1mag", "allwise__e_W2mag", "allwise__qph", "allwise__ph_qual",
          "allwise__snr1", "allwise__snr2", "std_mag__wise_w1", "std_mag__wise_w2", "std_mag__ls_w1", "std_mag__ls_w2", "gaia_dr3__phot_g_mean_mag", "catalogs", "ra", "dec"]
NGP_RA, NGP_DEC = np.radians(192.85948), np.radians(27.12825)

def gal_b(ra, dec):
    a, d = np.radians(ra), np.radians(dec)
    return np.degrees(np.arcsin(np.sin(d) * np.sin(NGP_DEC) + np.cos(d) * np.cos(NGP_DEC) * np.cos(a - NGP_RA)))

def facts(raw: bytes, field: str) -> dict:
    head = pd.read_csv(io.BytesIO(raw), compression="gzip", nrows=0)
    cols = list(head.columns)
    use = [c for c in TARGET if c in cols]
    d = pd.read_csv(io.BytesIO(raw), compression="gzip", usecols=use, low_memory=False)
    n = len(d)
    out = {"field": field, "n_rows": n, "n_cols": len(cols), "header_sha256": hashlib.sha256("\n".join(cols).encode()).hexdigest()[:16]}
    for c in TARGET:
        out["has_col__" + c] = int(c in cols)
    num = lambda c: pd.to_numeric(d[c], errors="coerce") if c in d else pd.Series(np.nan, index=d.index)
    cats = d["catalogs"].fillna("").astype(str) if "catalogs" in d else pd.Series("", index=d.index)
    tok = cats.str.split("|")
    has = lambda name: tok.apply(lambda t: name in t)
    gaia_tok, ls_tok, aw_tok, ps1_tok, tm_tok = has("Gaia DR3"), has("DESI Legacy Surveys DR10"), has("AllWISE"), has("Pan-STARRS1 DR2 MeanObject"), has("2MASS PSC")
    gaia_sub = cats.str.contains("Gaia DR3", regex=False)
    out.update(n_tok_gaia=int(gaia_tok.sum()), n_sub_gaia=int(gaia_sub.sum()), n_tok_ls=int(ls_tok.sum()), n_tok_allwise=int(aw_tok.sum()), n_tok_ps1=int(ps1_tok.sum()), n_tok_2mass=int(tm_tok.sum()))
    out["n_short_name_tokens"] = int(sum(1 for t in set(x for ts in tok for x in ts if x) if t in ("DESI Legacy", "Pan-STARRS1", "DESI Legacy Surveys")))  # benchmark short names present in this table (0 = long names only)
    f1, f2, i1, i2 = num(LS + "flux_w1"), num(LS + "flux_w2"), num(LS + "flux_ivar_w1"), num(LS + "flux_ivar_w2")
    ok1, ok2 = f1.notna() & i1.notna() & (i1 > 0), f2.notna() & i2.notna() & (i2 > 0)
    W1, W2, W3, S3 = num("allwise__W1mag"), num("allwise__W2mag"), num("allwise__W3mag"), num("allwise__snr3")
    out.update(n_ls_flux_w1=int(f1.notna().sum()), n_ls_flux_w2=int(f2.notna().sum()), n_ls_ivar_w1=int(i1.notna().sum()), n_ls_ivar_w2=int(i2.notna().sum()),
               n_ls_ok_w1=int(ok1.sum()), n_ls_ok_w2=int(ok2.sum()), n_ls_ok_both=int((ok1 & ok2).sum()), n_ls_maskbits=int(num(LS + "maskbits").notna().sum()),
               n_allwise_W1mag=int(W1.notna().sum()), n_allwise_W2mag=int(W2.notna().sum()), n_allwise_W3mag=int(W3.notna().sum()), n_allwise_snr3=int(S3.notna().sum()),
               n_std_wise_w1=int(num("std_mag__wise_w1").notna().sum()), n_std_wise_w2=int(num("std_mag__wise_w2").notna().sum()))
    no_row = (~cats.str.contains("AllWISE", regex=False)) & W1.isna() & W2.isna()
    out.update(n_no_allwise_row=int(no_row.sum()), n_no_allwise_row_with_ls_ok_any=int((no_row & (ok1 | ok2)).sum()))
    ra, dec = num("ra"), num("dec")
    b = pd.Series(gal_b(ra.to_numpy(float), dec.to_numpy(float)), index=d.index)
    highb = b.abs() >= 20
    gaia_less_tok = ~gaia_tok
    gaia_less_sub = ~gaia_sub
    gmag = num("gaia_dr3__phot_g_mean_mag")
    lstype = d[LS + "type"].fillna("").astype(str).str.strip() if (LS + "type") in d else pd.Series("", index=d.index)
    out.update(abs_b_min=float(b.abs().min()) if n else np.nan, abs_b_max=float(b.abs().max()) if n else np.nan, field_is_highb=int(bool(highb.all())) if n else 0,
               n_gaialess_tok=int(gaia_less_tok.sum()), n_gaialess_sub=int(gaia_less_sub.sum()), n_gaialess_gmag_nan=int(gmag.isna().sum()),
               n_gaialess_tok_highb=int((gaia_less_tok & highb).sum()), n_gaialess_tok_highb_ls=int((gaia_less_tok & highb & ls_tok).sum()),
               n_gaialess_tok_highb_ls_PSF=int((gaia_less_tok & highb & ls_tok & (lstype == "PSF")).sum()),
               n_gaialess_tok_highb_ls_ok_any_w=int((gaia_less_tok & highb & ls_tok & (ok1 | ok2)).sum()),
               n_gaialess_tok_highb_allwise=int((gaia_less_tok & highb & aw_tok).sum()),
               n_gaialess_tok_highb_ls_allwise=int((gaia_less_tok & highb & ls_tok & aw_tok).sum()),
               n_gaialess_tok_highb_ls_no_allwise_row=int((gaia_less_tok & highb & ls_tok & no_row).sum()),
               n_gaialess_tok_highb_ls_no_row_ok_any=int((gaia_less_tok & highb & ls_tok & no_row & (ok1 | ok2)).sum()))
    return out

if __name__ == "__main__":
    raw = open(sys.argv[1], "rb").read()
    print(json.dumps(facts(raw, sys.argv[2]), indent=1, default=str))
