# 광학 밴드가 빠진 Legacy Surveys 행과 두 적외선 색(z−W1, W1−W2)만의 퀘이사 선택: 문헌 (과제 커, 2026-11-30)

원문 읽기는 `web-fetch` 보조 에이전트가 했다(HTML 판; PDF는 읽지 못했다). 아래에서 **원문 인용**, **에이전트가 요약으로만 본 것**, **읽지 못한 것**을 가른다. 에이전트가 요약으로만 본 숫자는 규칙·문턱에 쓰지 않았다.

## 1. Legacy Surveys DR10 문서

| 사실 | 출처 | 읽은 방식 |
|---|---|---|
| "DR10 of the Legacy Surveys provides i-band observations for the first time." 원래 DECaLS/MzLS/BASS는 g, r, z였다 | https://www.legacysurvey.org/dr10/description/ | 원문 |
| DECaLS g, r, z는 프로그램 2014B-0404(2014-08-09 – 2019-03-07); 그 밖의 DECam g, r, i, z는 2013-01-08 – 2021-08-30에 찍었고 "mainly DES, DELVE and DeROSITAS" | 같은 쪽 | 원문 |
| "DR10 only contains updates for the south part of the Legacy Surveys from new imaging with DECam." 남쪽은 Dec ≤ 32.375°이고 북쪽은 DR9(g, r, z) | https://www.legacysurvey.org/dr10/updates/ , description | 원문 |
| **한 밴드라도 지나간 면적**(deg²): g 21,619, r 20,135, i 17,732, z 20,810, **네 밴드 모두** 15,342 | description | 원문 |
| `release`: "Integer denoting the camera and filter set used, which will be unique for a given processing run of the data". DR10 = 10000, DR10.1 = 10002이고 둘 다 DECam g, r, i, z. **프로그램(DECaLS, DES, DELVE)은 코드로 가려지지 않는다** | https://www.legacysurvey.org/dr10/catalogs/ , https://www.legacysurvey.org/release/ | 원문 |
| WISE: "forced photometry … in the unWISE maps at the locations of Legacy Surveys optical sources" | description | 원문 |
| `flux_ivar_[griz]`가 0인 경우는 문서에 "retained Gaia sources" 하나만 적혀 있다 | description | 원문 |
| **문서에 없는 것**: (a) 어떤 영역이 z만(또는 일부 밴드만) 가졌는지, (b) 밴드가 없는 천체의 `flux`, `flux_ivar`, `nobs`가 어떻게 저장되는지(0인지 NaN인지) | 읽은 쪽 전부 | — |

**우리가 측정으로 메운 것**: (a)는 DR10 브릭 표(`survey-bricks-dr10-south.fits.gz`, 366,912개 0.25° × 0.25° 브릭; `nexp_[griz]`, `nexphist_*`, `nobjs`)로 직접 만들었다(`ls_dr10_band_map.py`). 브릭 픽셀 히스토그램으로 센 밴드별 면적이 문서의 "한 밴드라도 지나간 면적"과 같다(g 21,618 / 21,619, r 20,134 / 20,135, i 17,732 / 17,732, z 20,810 / 20,810 deg²). 읽은 열이 맞다는 확인이다. (b)는 이 컨테이너가 받은 DR10 행에서 직접 읽었다: 밴드가 없는 천체는 `flux = 0`, `flux_ivar = 0`, `nobs = 0`이다(`results_2026-11-30_ls_residual/`의 z-only 행, `release` 10000).
출처별(DECaLS / DES / DELVE) 분포는 만들지 못했다: 그것은 CCD 표(`survey-ccds-decam-dr10.fits.gz`, 1.2 GB)의 `propid`에서 나오며 이번에는 받지 않았다(§4).

## 2. 두 적외선 색만으로 퀘이사를 고를 수 있는가

### 2.1 Stern+2012, ApJ 753, 30 (arXiv:1205.0811; 원문 약 1/3 읽음: 초록, 1–2.2절)
* 기준: "W1−W2 ≥ 0.8" (Vega). 초록: 이 단순 기준이 Spitzer 중적외선 AGN 후보의 78 %를 찾고 "the reliability is 95 %". 다른 밴드는 기준에 들어가지 **않는다**(광학·IRAC은 정답 쪽).
* 표본 조건: W2 S/N ≥ 10(깊이 "15.05 mag", 2.1절), 섞임 깃발 `nb ≤ 2`, 회절 가시·잔상·후광 깃발 제거.
* 오염: "minimal contamination from purely star-forming galaxies below a redshift of z ∼ 1"; 더 깊은 자료에서는 어두운 고적색편이 은하가 "significant contamination"이 된다(2.2절). W2 ≈ 15의 한계가 유일한 완화책이다. **어두운 낮은 S/N WISE 천체에 대한 문장은 읽은 범위에 없다.**
* 신뢰도·완전도는 IRAC로 고른 AGN(Stern+2005)에 대한 것이지 분광이 아니다.

### 2.2 Assef+2018, ApJS 234, 23 (arXiv:1706.09901; 원문 약 1/3 읽음: 초록, 1–III.1.4, 식 1–5)
* R90(식 4): W1−W2 > α exp{β (W2 − γ)²} (W2 > γ), W1−W2 > α (W2 ≤ γ), (α, β, γ) = (0.650, 0.153, 13.86). C75(식 5): W1−W2 > 0.71. 목록 조건은 "S/N > 5 in W2"와 포화 한계.
* II절: "redder W1–W2 colors were required" at "increasingly fainter W2 magnitudes" because of "evolution in the contamination by non-active galaxies and the larger uncertainties at fainter magnitudes."
* 신뢰도 90 %(R90)와 완전도 75 %(C75)의 기준은 NDWFS Boötes의 **SED로 정한 AGN**(â > 0.5)이고, 분광 순도가 아니다. R90의 완전도 17 %, C75의 신뢰도 51 %(II절).
* 오염원: YSO, AGB, H II 영역, 행성상 성운(III.1.1–2).
* 광학 없이 쓰는 것은 의도된 사용이다(광학·NIR은 기준을 만드는 데만 쓰임). **광학이 없을 때의 처리는 문장으로 적혀 있지 않다.**

### 2.3 Chaussidon+2023, ApJ 944, 107 (arXiv:2208.08511; 원문 약 70 % 읽음: 초록–VII.2)
* 선택: 무작위 숲이 grzW1W2의 "10 possible colors" + r 등급으로 학습한다. 조건 "16.5 < r_AB < 23.0", "W1 < 22.3 and W2 < 22.3"(별 제거), 형태 PSF(DR9). 표적 밀도 "310 deg⁻²".
* 순도: 초깊이 대조 영역에서 주 선택은 70.3 % 퀘이사, 16.3 % 은하, 6.0 % 별, 7.5 % 불확실(표 3); 약 1000 s 합본에서 "99.4 ± 0.1 % purity and 93.5 ± 0.1 % efficiency"(VII.2).
* 오염원: "one-quarter of the contaminants are stars and the other three-quarters are galaxies", 별과 은하는 "in the middle of the QSO color space"(VI.1). 분광이 있는 오염원은 17개뿐(VI.2).
* **광학 밴드가 없을 때 무엇을 하는지는 읽은 범위에 적혀 있지 않다.** z−W1과 W1−W2만의 순도도 없다: 색은 10개 색 안에 들어 있을 뿐이다.

### 2.4 이 문헌이 우리 문제에 주는 것
1. 세 논문 중 어느 것도 **"z−W1과 W1−W2만으로 선택한 퀘이사의 순도"를 어떤 등급에서도 적지 않았다**(에이전트가 이 질문을 따로 확인). Stern과 Assef의 W1−W2 컷은 **밝은 W2(≲ 15–17)**에서 정해졌고, Assef는 어두워질수록 더 붉은 컷을 요구한다. Chaussidon은 광학 색과 r 등급이 함께 있어야 70 %다.
2. 따라서 z-only LS 행(z와 WISE 강제측광만, 대부분 z ≳ 21)에서 두 IR 색만으로 QSO를 말하는 것은 **문헌이 뒷받침하는 사용이 아니다**. 우리 색 kNN은 참조 집합(DESI DR1 표적: 이미 grzW1W2 색으로 골라진 천체)과 같은 색에서 이웃을 세는 것이라 두 색의 평면에서는 "DESI가 표적으로 고른 천체의 분포"를 되돌려 줄 뿐이다.
3. 이 결론은 문헌의 문장이 아니라 위 사실들에서 내가 끌어낸 것이다(문장으로 적힌 것은 위의 1).

## 3. z 또는 W1 등급으로 만든 퀘이사 수 밀도 사전의 근거

에이전트가 찾은 것: **z 밴드나 W1/W2 등급에서의 퀘이사 면밀도, 또는 같은 등급의 전체 천체 중 퀘이사 비율을 적은 문헌은 읽은 범위에 없다.**
* Richards+2006, AJ 131, 2766: 광도함수와 계수가 **i 밴드**이고(초록: i = 15–19.1), 표 2–3의 수치 행은 읽은 범위에 없었다. §2.4: 퀘이사 후보 알고리즘의 효율 "49 %, 61 %, 77 %"는 퀘이사 표적 중 분광으로 확인된 비율이지 모든 천체 중 비율이 아니다.
* Assef+2013, ApJ 772, 26: 초록 "130 ± 4 deg⁻² AGN candidates for W2 < 17.11 with 90 % reliability"; 표 1–3(요약으로만 봄)은 W2 한계별 계수이고 등급 구간별 값이 아니다.
* Assef+2018: R90 평균 151 deg⁻², C75 695 deg⁻²(요약만, 등급별 아님).
* Palanque-Delabrouille+2016(A&A 587, A41): **읽지 못했다**(A&A 쪽 HTTP 403). Chaussidon+2023의 등급별 계수: 읽은 범위에 없다.

**결론**: 변형 (나)(r이 없을 때 z 또는 W1 기반 등급 사전)은 **문헌에 기댈 수 없다**. 우리 저장소에서 쓸 수 있는 자료는 COSMOS의 Chandra 제1형·COSMOS2020 표(LS r 구간별 몫, `faint_qso_share_cosmos.csv`)뿐이고 그것은 LS z 또는 W1 구간으로 다시 나눌 수 있다. 그렇게 만든 사전은 **경험적 값**이다(이 자료로 정하고 다른 자료에서 확인한다). 문헌의 값으로 말하지 않는다.

## 4. 읽지 못한 것
* Stern+2012 2.3절 이후와 3–4절, Assef+2018 III.2절 이후, Chaussidon+2023 VII.3절 이후(요약만).
* Palanque-Delabrouille+2016; Richards+2006 표 2–3의 숫자 행; Assef+2013의 식 1(그림).
* DR10 CCD 표(`propid`)로 만드는 출처별(DECaLS/DES/DELVE) 지도.
* 위 논문들의 PDF판(그림).

## 5. Quasar surface density to r < 23 (task "go", the density check of the r-less bricks)
Read from the paper text (PDF text I extracted myself) and from the HTML by a `web-fetch` helper (marked).
* **Palanque-Delabrouille et al. 2016, A&A 587, A41 (arXiv:1509.05607), Sect. 6, text I read**: "We predict 266±3 deg−2 quasars to g < 23, and 304 ± 7 deg−2 quasars to r < 23, where the estimate is the mean of the two model estimates and the uncertainty is the difference between the estimate from either model and the mean." Table 5 (r < 23): 311 (PLE), 296 (PLE+LEDE); (g < 23): 269, 263. These are **model predictions** from the quasar luminosity function (0.68 < z < 4.0), not counted densities. Observed in Stripe 82: 13,876 quasars to g_dered = 22.5 over 94.5 deg^2 (abstract; the per-deg^2 value is my arithmetic, 147, not stated; Table 3 of the helper's summary: 198 ± 1 deg^-2 corrected counts, not checked).
* **Chaussidon et al. 2023, ApJ 944, 107 (arXiv:2208.08511), helper's verbatim quotes**: "selects quasars in the magnitude range 16.5<r<23"; "With a 310 per sq. deg. target density"; "the main selection consists of 71% quasars, 16% galaxies, 6% stars and 7% inconclusive spectra"; "allows DESI to select more than 200 QSOs per sq. deg."  (310 x 0.71 ~ 220 deg^-2 quasars among the targets.)
* **Colour used to turn "r < 23" into a z-band limit**: not found in Chaussidon+2023 (helper). The conversion used by the density check, z_AB < 22.7, assumes r - z ~ 0.3: the median of the control arm's own QSO labels that have a measured colour (161 of 428 labels, IQR 0.13-0.45; `rless_confirm` control arm of the spectroscopic check). That is a property of what the classifier calls QSO, not an independent colour of true quasars; the density check reports z < 22.3 and z < 23.0 beside it.

## 6. Task "do" (r-less rows, 2026-11-30): what the code and the literature say about the r magnitude chain and the priors
Read in the original: **Flewelling et al. 2020, ApJS 251, 7 (arXiv:1612.05243v3), Sect. VII.8 "NULLS as -999"** (a helper agent read the HTML text; I did not open it myself): "The PSPS uses -999 to denote NULL values, as PSPS is based off of CasJobs which also does not use NULL."; Appendix A: "The PSPS uses -999 to denote NULL values." The DR2 table pages (https://outerspace.stsci.edu/display/PANSTARRS/PS1+MeanObject+table+fields) list -999 as the "Default Value" of `rMeanPSFMag`, `rMeanKronMag`, `rMeanApMag`; **no DR2 page states the rule in a sentence** (the DR1 database paper is the only sentence). So a PS1 row without an r detection holds -999 in `rMeanPSFMag`; `units._magcol` and `03_extract_features` remove it, `qso_options.r_mag` did not (task "do": `V2_LS_BANDS=rchain_clean`).

From the repository, not re-read in this task (docstrings of `faint_class_prior.py`, `qso_options.py`): the faint star:galaxy prior is the class mix of COSMOS2020 truth objects per 0.5 mag of LS r (`faint_class_prior_cosmos.csv`), argued from Henrion et al. 2011 (MNRAS 412, 2286), Juric et al. 2008, Yasuda et al. 2001; the QSO magnitude prior is the real-sky QSO fraction per r bin (`qso_options.PI_QSO`, tempered by the square root). **Both priors are functions of the r magnitude and equal 1 (no effect) where no r exists**; that is what makes the labels of the r-less rows depend on the likelihood alone (measured: `results_2026-11-30_rless_cause`).

What the literature does **not** give (as in §3): a prior or a selection based on z or W1 magnitudes. `prior_z` (the LS z magnitude stands in for r) is an empirical stand-in, judged by what it does to the label density against the physical upper limit (§5) and to the class mix of extended sources, not by a paper. Chaussidon et al. 2023 (§2.3 above): 16.5 < r < 23 and grzW1W2 together; the simple prescription `hold_rless` follows it (a QSO label needs an r-band measurement), it is not taken from a paper that holds such labels.
