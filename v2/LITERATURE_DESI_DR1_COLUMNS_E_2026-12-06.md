# 조사 E: DESI DR1 적색편이 목록의 열 정의와 정답 품질 조건 (2026-12-06)

- 작성: 자료조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-06
- 요청: 연구 방향 세션 (`ccr-f5e362a7-736icf`의 `v2/PREREG_DRAFT_PAIRED_MISSING_BAND_2026-12-06.md` §4.0 정답 품질 조건)
- 범위: 원문 확인만. 해석, 권고, 실험 설계는 넣지 않는다. 코드·기본값·`VERSION`은 건드리지 않았다.

## 표기와 방법

- **[원문]**: 공식 문서, 논문, 소스 코드에서 그대로 옮김 (영문 유지). 확인한 URL을 항목마다 적었다.
- **[요약]**: 원문을 읽고 정리.
- **[찾지 못함]**: 확인한 범위에서 찾지 못함.
- VizieR 쪽은 확인하지 못했다. 아래 "E1" 참조.

---

## E1. VizieR V/161 열 설명 (`COADD_FIBER`, `COADD_EXP`, `ZCAT_PRIMARY`, `delChi2`, `OType`, `Prog`, `Type`, `Fr`)

### E1-1. 접근 결과
- [찾지 못함] VizieR ReadMe. 다음 주소가 모두 HTTP 404였다: `cdsarc.cds.unistra.fr/ftp/V/161/ReadMe`, `cdsarc.cds.unistra.fr/viz-bin/ReadMe/V/161`, `vizier.cds.unistra.fr/viz-bin/VizieR-3?-source=V/161`, `vizier.cds.unistra.fr/viz-bin/VizieR?-source=V/161`, `vizier.cds.unistra.fr/viz-bin/nph-Cat/ReadMe?V/161`.
- [원문] `cdsarc.cds.unistra.fr/viz-bin/cat/V/161`은 200을 받았으나 본문이 빈 조회 화면(70자)이라 열 목록이 없다.
- [원문] VOR 기록 페이지 `dc.g-vo.org/rr/q/lp/custom/CDS.VizieR/V/161`: "DESI DR1 redshift catalog … Published by CDS". 열 목록 없음. 항목 수 28,425,963 [검색 요약].
- 결론: **VizieR 열 정의 원문은 이번 조사에서 확인하지 못했다.**

### E1-2. 열 이름별 상태
| 요청 열 | VizieR 정의 | DESI 원래 이름과의 대응 |
|---|---|---|
| `COADD_FIBER` | [찾지 못함] | 원래 이름은 `COADD_FIBERSTATUS`로 쓰인다 [원문, DESI 데이터 모델 bitmasks 페이지]. VizieR의 줄임 이름이 같은 열인지는 **확인 못함** |
| `COADD_EXP` | [찾지 못함] | DR1 논문 본문 텍스트에서 `COADD`로 시작하는 열 이름은 `COADD_FIBERSTATUS`만 확인됨 (텍스트 검색). 대응 열을 특정할 수 없음 |
| `ZCAT_PRIMARY` | [찾지 못함] | DESI 원래 이름 `ZCAT_PRIMARY`는 확인됨 (E3) |
| `delChi2` | [찾지 못함] | DESI 원래 이름 `DELTACHI2`로 쓰인다 [원문, DR1 논문] (E1-3) |
| `OType` | [찾지 못함] | DESI 원래 이름으로 보이는 `OBJTYPE`은 DR1 페이지에 있다 (`OBJTYPE=='TGT'`) [원문]. VizieR `OType`과 같은지 **확인 못함** |
| `Prog` | [찾지 못함] | DESI 원래 이름 `PROGRAM`은 DR1 페이지에 `PROGRAM=='other'`로 쓰인다 [원문]. 같은지 **확인 못함** |
| `Type` | [찾지 못함] | DESI 원래 이름 `SPECTYPE` (`GALAXY`, `QSO`, `STAR`) [원문]. 같은지 **확인 못함** |
| `Fr` | [찾지 못함] | DESI 열 목록에서 대응을 찾지 못함 |

- [요약] VizieR 열 이름이 DESI 원래 이름과 다를 수 있다. 이번 조사로는 대응을 확인하지 못했다. 쌍 실험 사전 등록에는 **DESI 원래 이름(DR1 페이지, DR1 논문, 데이터 모델)을 쓰는 편이 원문으로 확인 가능하다**는 점만 적는다. 이것은 해석이 아니라 확인 가능 여부에 대한 사실이다.

### E1-3. DESI 원래 이름 중 확인된 정의
- **`DELTACHI2`** [원문, DR1 논문 Redrock 절]: "∆χ2 (DELTACHI2), which is the difference between the two lowest χ2 values across all three spectral classes. Interpreted using Gaussian statistics, DELTACHI2 represents the statistical significance of the best fit relative to the next best fit; for example, a DELTACHI2 value of 25 implies that the best fit is 5σ 'better' than the next best fit (not accounting for systematic uncertainties)."

---

## E2. `COADD_FIBERSTATUS == 0`을 좋은 적색편이 조건으로 권하는 문장과 `ZWARN == 0`의 관계

### E2-1. 권하는 조건 (DR1 페이지와 DR1 논문)
- [원문, DR1 페이지 `data.desi.lbl.gov/doc/releases/dr1/`] "'Useful spectra' are defined as having ZCAT_PRIMARY==True, OBJTYPE=='TGT', and ZWARN==0, which selects all unique, non-sky targets with no known redshift-fitting failures. The Main Survey additionally excludes PROGRAM=='other'."
- [원문, DR1 논문 §3.2 부근] "we use the (logical 'and') condition ZCAT PRIMARY & (ZWARN=0) to select a sample of unique objects with confident redshifts. The criterion ZWARN=0 identifies objects with no known hardware, observing, data quality, or redshift-fitting flags …"
- **`COADD_FIBERSTATUS == 0`을 좋은 적색편이의 조건으로 권하는 문장은 DR1 페이지와 DR1 논문에서 찾지 못했다.** [찾지 못함]

### E2-2. `COADD_FIBERSTATUS`에 대한 경고 (DR1 논문)
- [원문, DR1 논문, 알려진 문제 절] "0.03% of targets incorrectly have COADD FIBERSTATUS=0 even though all of their data are masked. These targets will correctly have ZWARN bit 9 (NODATA) set in the redshift fits. Quality cuts based solely upon COADD FIBERSTATUS without also cutting on ZWARN will have some contamination. This amounts to roughly 8,500 HEALPix-based entries in the individual files. Users who need COADD FIBERSTATUS should get that information from the appropriate v1 summary catalog by matching on TARGETID."
- [요약] 논문은 `COADD_FIBERSTATUS`만으로 자르면 오염이 생긴다고 쓰고, 그 값이 필요하면 v1 요약 카탈로그에서 `TARGETID`로 맞춰 얻으라고 한다. 즉 `COADD_FIBERSTATUS`를 단독 품질 조건으로 쓰지 말라는 취지다.

### E2-3. `ZWARN`이 이미 포함하는지
- [원문, DR1 논문 Redrock 절] "a value of ZWARN=0 indicates that there are no known problems with either the input spectroscopic data nor with the corresponding redshift fit."
- [원문, DR1 논문] `ZWARN` 비트 목록은 데이터 모델에 있다 (`desidatamodel.readthedocs.io/en/latest/bitmasks.html#zwarn`). 이 중 **비트 9 `NODATA`**는 "No data for this fiber, e.g. because spectrograph was broken during this exposure (ivar=0 for all pixels)" [원문, 데이터 모델 bitmasks].
- [원문, 데이터 모델 bitmasks] `FIBERSTATUS` 비트 정의: UNASSIGNED 0, STUCKPOSITIONER 1, BROKENFIBER 2, RESTRICTED 3, MISSINGPOSITION 8 ("Fiber location information is missing"), BADPOSITION 9 ("Fiber >100 microns from target location"), POORPOSITION 10 ("Fiber 30-100 microns from target location"), LOWTRANSMISSION 12 등.
- [요약] `ZWARN=0`은 Redrock 적합과 데이터 문제 비트 전체가 0인 경우다. `COADD_FIBERSTATUS`의 하드웨어 비트(예: BROKENFIBER, BADPOSITION)가 0이 아니어도 `ZWARN`이 0일 수 있다. 두 열은 **같은 정보가 아니다**. DR1 논문은 `ZWARN=0`을 쓰라고 하고, `COADD_FIBERSTATUS`는 단독 조건으로 쓰지 말라고 한다.
- [요약] "ZWARN이 이미 포함하는지"에 대한 직접 문장은 없다. 위 경고(0.03%가 FIBERSTATUS=0인데 데이터는 마스크됨 → ZWARN bit 9)는 **`ZWARN`이 그 경우를 잡는다**는 간접 근거다.

---

## E3. `ZCAT_PRIMARY`의 정의 (같은 천체의 여러 스펙트럼 중 주 스펙트럼 선택 규칙)

### E3-1. 논문과 문서 원문
- [원문, DR1 논문 §3.3.2] "ZCAT PRIMARY chooses the 'best' observation of objects which have been observed in different surveys or programs."
- [원문, DR1 논문 §3.3.2] "The 'best' redshift can be retrieved using the ZCAT PRIMARY boolean column, which is derived using the Python script desispec.zcatalog.find_primary_spectra. This same script can be adopted to subselect multiply-observed targets from a custom selection of spectra to determine the recommended redshift."
- [원문, DR1 논문 §3.3.2] zall-tilecumulative: "ZCAT PRIMARY indicating the recommended best single tile-based redshift per target."
- [원문, DR1 논문 §3.3.2] "For analyses seeking the 'best' redshift for a given target, regardless of the DESI-specific survey/program combination, we recommend the zall-pix-iron.fits file."

### E3-2. 선택 규칙 (소스 코드, 원문)
[원문] `desispec/zcatalog.py`의 `find_primary_spectra` (`raw.githubusercontent.com/desihub/desispec/main/py/desispec/zcatalog.py`), docstring:
> "1. Spectra with ZWARN=0 are given top preference.
> 2. Among multiple entries with ZWARN=0, spectra with the highest value of 'sort_column' are given the preference.
> 3. If there are no spectra with ZWARN=0, spectra with the highest value of 'sort_column' are given the preference."

- 기본 `sort_column`은 `TSNR2_LRG`. 단 **ZCATALOG 생성 단계에서는 `sort_column='EFFTIME_SPEC'`로 호출한다** [원문 코드 주석: "For SV, it selects the best spectrum including cmx+special+sv1+sv2+sv3. For Main, it selects the best spectrum for main+special"]. 그 결과가 `ZCAT_PRIMARY` 열에 기록된다.
- 구현: `ZWARN != 0` 여부를 1차 정렬 키로, 그 다음 `1/sort_column` (역순 = 값이 클수록 좋음)을 2차 정렬 키로 써서 `TARGETID`마다 첫 행을 `SPECPRIMARY = 1`로 둔다.
- `ZWARN` 열이 없으면 `ZWARN_BEST`를 쓴다.
- `sort_column` 값이 0이면 `1e-99`를 더해 역수를 만든다.

### E3-3. 확인하지 못한 것
- [찾지 못함] **위 코드가 DR1 제작 시점의 버전과 같은지.** 확인한 코드는 `main` 브랜치의 현재 버전이다. DR1 zcatalog 제작에 쓰인 `desispec` 버전은 확인하지 못했다. 따라서 "DR1 `ZCAT_PRIMARY`는 이 규칙으로 만들어졌다"는 문장은 **확인되지 않았다**. 논문은 "this same script can be adopted"라고 쓰고 있으므로 같은 스크립트를 쓴다는 것은 원문 근거가 있다.
- [찾지 못함] `EFFTIME_SPEC`의 정의 (노출 유효 시간). 확인하지 못함.
- [찾지 못함] DR1 `zall-pix` 파일에서 `ZCAT_PRIMARY`가 채워진 방식(위 호출이 DR1 제작에도 쓰였는지).

---

## 찾지 못한 것 (조사 E 전체)

1. VizieR V/161 열 설명 원문 (ReadMe 404, 기록 페이지에 열 목록 없음). 따라서 `COADD_FIBER`, `COADD_EXP`, `OType`, `Prog`, `Type`, `Fr`의 정의를 확인하지 못했다.
2. `COADD_EXP`에 대응하는 DESI 열.
3. `COADD_FIBERSTATUS == 0`을 권하는 문장: 찾지 못함 (반대로 단독 사용 경고가 있다).
4. `ZWARN`이 `COADD_FIBERSTATUS`의 어떤 비트를 포함하는지에 대한 직접 문장.
5. DR1 제작 시점의 `find_primary_spectra` 버전과 `EFFTIME_SPEC` 정의.

## 출처

- DESI DR1 릴리스 페이지: https://data.desi.lbl.gov/doc/releases/dr1/
- DESI DR1 논문 (arXiv:2503.14745): https://arxiv.org/abs/2503.14745
- DESI 데이터 모델 bitmasks: https://desidatamodel.readthedocs.io/en/latest/bitmasks.html
- DESI 데이터 모델 zcatalog: https://desidatamodel.readthedocs.io/en/latest/DESI_SPECTRO_REDUX/SPECPROD/zcatalog/
- desispec zcatalog 소스 (main): https://raw.githubusercontent.com/desihub/desispec/main/py/desispec/zcatalog.py
- VizieR V/161 기록 (VOR): https://dc.g-vo.org/rr/q/lp/custom/CDS.VizieR/V/161
- VizieR ReadMe (404): https://cdsarc.cds.unistra.fr/ftp/V/161/ReadMe
