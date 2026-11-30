"""Exploration (task "do", NOT a variant): what the QSO magnitude prior does to the control arm when ``std_mag__ls_r`` (S/N not limited) is added to the r chain after ``ls_r_mag`` (defined for S/N >= 3 only).

    python rsn_explore.py SCRATCH_PARENT OUT.csv.gz       (run from benchmark/lowlat_qso; SCRATCH_PARENT holds rless/ and density/ with var/none/<cone>)
"""
import sys, os, pandas as pd, numpy as np
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
SP=sys.argv[1]
sys.path.insert(0,"/home/user/Finding_objects/v2/benchmark/lowlat_qso"); sys.path.insert(0,"/home/user/Finding_objects/v2/benchmark")
import dissect_rless_labels as R, dissect_ls_cones as D
def job(a):
    task,region,root=a
    import table_io
    df=D.read_classified(Path(root)/"var"/"none"/region)
    ev=df.drop(columns=[c for c in R.STAGE5_COLUMNS if c in df.columns])
    top=(df.parent_object_id.isna()).to_numpy()
    out={}
    p=Path(f"/dev/shm/rsn_{os.getpid()}.csv"); o_=Path(f"/dev/shm/rsno_{os.getpid()}.csv")
    Q=R._LV.QSO_OPT
    orig=Q.MAG_COLUMNS
    for name,cols in (("default",orig),("with_std_ls_r",("ls_r_mag","std_mag__ls_r")+orig[1:])):
        Q.MAG_COLUMNS=cols
        ev.to_csv(p,index=False); R._LV.run(p,o_)
        lab=table_io.read_table(o_).primary_class.to_numpy()
        out[name]=lab
    Q.MAG_COLUMNS=orig
    z=D.ls_z_mag(df).to_numpy()
    d=pd.DataFrame(dict(task=task,region=region,z=z[top],default=out["default"][top],patched=out["with_std_ls_r"][top],stored=df.primary_class.to_numpy()[top]))
    return d
if __name__=="__main__":
    jobs=[]
    for task,root in (("rless_confirm",SP+"/rless"),("rless_density",SP+"/density")):
        a=pd.read_csv(f"{task}/arms.csv")
        jobs+=[(task,r,root) for r in a[a.arm=="B_control"].region]
    with ProcessPoolExecutor(4,initializer=R._init_worker,initargs=("",)) as ex: parts=list(ex.map(job,jobs))
    X=pd.concat(parts); X.to_csv(sys.argv[2],index=False)
    area=len(jobs)*R.AREA_EACH
    for c in ("default","patched"):
        q=X[c]=="QSO"
        print(f"{c:8s} control QSO labels: all mags {int(q.sum())} ({q.sum()/area:.0f} deg^-2); z<22.7: {int((q&(X.z<22.7)).sum())} ({(q&(X.z<22.7)).sum()/area:.0f} deg^-2)")
    ch=(X.default!=X.patched); print("labels that change:",int(ch.sum()),"; QSO -> other:",int(((X.default=='QSO')&(X.patched!='QSO')).sum()),"; other -> QSO:",int(((X.default!='QSO')&(X.patched=='QSO')).sum()))
    print("where the QSO labels go:", X[(X.default=='QSO')&(X.patched!='QSO')].patched.value_counts().to_dict())
