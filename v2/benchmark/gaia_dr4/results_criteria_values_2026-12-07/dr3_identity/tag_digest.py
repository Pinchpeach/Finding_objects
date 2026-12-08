"""usage: python -I -B tag_digest.py WORKTREE
Digest of Classifier.subclass.star_tags over the first 4,000 rows of every stored DR3 feature file (the DR3-identity check of README 14.9), run against the subclass.py of WORKTREE."""
import sys, hashlib, importlib.util, glob, math
from pathlib import Path
import pandas as pd
W = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("subclass_under_test", W / "v2" / "Classifier" / "subclass.py")
sc = importlib.util.module_from_spec(spec); sys.path.insert(0, str(W / "v2" / "Classifier")); sys.path.insert(0, str(W / "v2" / "Preprocess")); spec.loader.exec_module(sc)
h = hashlib.sha256(); rows = 0; files = 0; cc = 0; tagged = 0
for f in sorted(glob.glob(str(W / "v2/benchmark/catalog_features/*.csv.gz"))):
    df = pd.read_csv(f, nrows=4000, low_memory=False); files += 1
    for rec in df.to_dict("records"):
        row = {k: (None if (isinstance(v, float) and math.isnan(v)) else v) for k, v in rec.items()}
        t = sc.star_tags(row); rows += 1; tagged += bool(t)
        cc += sum(1 for x in t if (x.get("name") if isinstance(x, dict) else x[0]) == "CLOSE_COMPANION")
        h.update(repr([sorted(x.items()) if isinstance(x, dict) else list(x) for x in t]).encode()); h.update(b"\n")
print(f"rows={rows} files={files} tagged_rows={tagged} CLOSE_COMPANION={cc} sha256={h.hexdigest()}")
