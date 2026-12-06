# Gaia DR4 원문 확인: 알려진 문제 · DSC 평가 · 천체측량 해 · XP 합성측광 (2026-12-06)

- 작성: 자료조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-06
- 요청: 검토·실험설계 세션 (`session_01UbDfvS7vj8Hhsyu6ABnmp3`)
- 대상: `v2/ROADMAP_2026-12-06.md` 7.2절 "원문을 확인하지 못한 것" (브랜치 `ccr-f5e362a7-736icf`에서 읽음)
- 범위: 사실과 목록만 정리한다. 해석, 권고, 실험 설계는 넣지 않는다. 코드·기본값·`VERSION`은 건드리지 않았다.

## 표기와 방법

- **[인용]**: 원문을 그대로 옮김 (영문 원문 유지). 여러 문장을 이어 붙일 때는 `…`으로 표시.
- **[요약]**: 원문을 읽고 정리한 내용. 문장을 그대로 옮기지 않음.
- **[미확인]**: 이번에 찾지 못했거나 본문을 읽지 못함. 기억으로 채우지 않음.
- 원문 접근: ESA 페이지(known issues, DR4 papers)와 arXiv abs/PDF를 직접 내려받아 본문 텍스트를 확인했다. 검색 결과 요약만 본 항목은 그렇게 표시했다.
- PDF는 2단 레이아웃을 텍스트로 추출했으므로, 인용문은 연속된 구간만 옮겼다. 폰트 경고가 있었던 PDF(2612.03167)는 일부 글자가 깨졌을 수 있다.

## 0. 요약 (7.2 항목별 결과)

| 7.2 항목 | 결과 | 상태 |
|---|---|---|
| ESA: NSS 해에서 `gaia_source`의 시차·고유운동 결측 | 확인. 제목은 "nearly 3 million", 본문 목록 합은 3,536,522 | 원문 확인 |
| ESA: `dr3_neighbourhood` 표 이름 | 확인 (ESA 항목 본문에 표 이름과 영향 서술) | 원문 확인 |
| 2612.03167: 제목·저자, "superseded in gaia_source" | 확인 | 원문 확인 |
| 2605.23388: 제목·저자 | 확인 | 원문 확인 |
| 2605.23388: 성능 수치, 클래스, 권고 절단 | 확인 | 원문 확인 |
| 2605.23388: 확률 열 이름, 사전확률 수치 | 미확인 | 미확인 |
| 2605.23388: 학술지 게재 여부 | 미확인 (arXiv 기록만 확인) | 미확인 |
| XP 합성측광 (Bellazzini 등) | arXiv:2612.05304 확인. 초록 수치 확인. SDSS r / DECam r 정확도는 미확인 | 부분 확인 |

## 1. ESA Gaia DR4 known issues

- 페이지: https://www.cosmos.esa.int/web/gaia/dr4-known-issues
- 항목 날짜: 전부 `Published: 2 December 2026`로 표시. 페이지 전체의 마지막 갱신일은 페이지에 표시가 없어 **미확인**.
- 항목 목록은 부록 A.

### 1.1 NSS 해에서 시차·고유운동 결측 (7.2 ①a)

제목: `Astrometry: Missing proper motion and parallax for nearly 3 million binary sources in table gaia_source`

- **[인용]** "Due to a bug in the generation of the Gaia Data Release 4 table 'gaia_source', about 3 million sources having their astrometry selected from the non-single-star pipeline appear in 'gaia_source' with no parallax nor proper motion."
- **[인용]** "This affects the following sources: all 2,995,624 sources with JerkColour solutions; the 539,790 sources with OrbitalPoorlyConstrained solutions, the 1,108 sources with AstroSpectroSB2 solutions."
- **[요약]** 세 수치의 합은 3,536,522. 제목의 "nearly 3 million"과 본문 목록 합이 다르다. 원문 그대로 둔다.
- **[인용]** "These parameters can be still be found in the respective 'nss_acceleration_astro' and 'nss_two_body_orbit' tables."
- **[인용]** "the value taken by the 'astrometric_params' field is representative of the expected number of resolved parameters rather than those effectively tabulated in 'gaia_source'."
- **[인용] 대상 식별 쿼리**: `select source_id from gaiadr4.gaia_source where astrometry_origin in ('nss_acceleration_astro','nss_two_body_orbit') and parallax is null`
- **[인용] 복구 방법**: `JerkColour`는 `gaiadr4.nss_acceleration_astro`, `AstroSpectroSB2`와 `OrbitalPoorlyConstrained`는 `gaiadr4.nss_two_body_orbit`에서 `parallax`, `pmra`, `pmdec`를 `source_id`로 join. `gaia_source.astrometry_origin`이 각각 `nss_acceleration_astro`, `nss_two_body_orbit`인 행이 대상이다 (쿼리 전문은 ESA 페이지 참조).
- **[미확인]** 이 항목이 Gaia 측정 자체의 문제인지 처리 버그 수정 예정인지는 원문에 명시 없음. 원문은 "bug in the generation of ... table"이라고만 쓴다.

### 1.2 음의 시차 (QSO·은하로 분류된 천체)

제목: `Astrometry: Some sources classified as quasars or galaxies have systematically large negative parallaxes after correction for the tentative parallax bias`

- **[인용]** "if subsets of the CRF4 sources (or other sources classified as quasars or galaxies) are selected based on statistics and flags sensitive to source structure, the mean or median corrected parallax is often found to be significantly negative, typically by 100 or more microarcsec."
- **[인용]** 선택에 쓰인 예: "astrometric_gof_al, (BP+RP)/G flux ratio, sea_env_flag, and host_galaxy_detected."
- **[인용]** "the effect is typically not greater than 10-20% of the random parallax error for the individual source, so it is only noticed in subsamples of sufficient size."
- **[인용]** "The underlying property seems to be the presence of significant flux from the host galaxy, but the mechanism by which the parallaxes become biased is not understood."

### 1.3 `dr3_neighbourhood` 표 (7.2 ③c)

- **[인용]** "This error also had a colateral effect in the construction of table 'dr3_neighbourhood', which provide source matches between Gaia DR3 and Gaia DR4. In the case where the missing proper motion was high, the epoch propagation could not be done properly, leading to apparently unmatched sources. We estimate that this affects less than 20 sources."
- **[요약]** 표 이름 `dr3_neighbourhood`는 DR4 쪽 표로 확인됨. 위 항목은 1.1의 결측과 연결된 부작용이다.

### 1.4 `gaia_source` 중복 원천

제목: `Consolidation: Duplicate sources in table gaia_source`

- **[인용]** "there are still 118,920 source pairs in gaia_source that are separated by less than 120 mas."
- **[인용]** 세 가지 경로: 87,970쌍 (`both_in_gaia_source = 'true'`), 약 2만 쌍 (다른 모듈 astrometry로 대체되어 가까워짐), 약 8천 쌍 (완전히 같은 astrometry를 공유; 다수의 main-catalogue 소스가 같은 CF 소스에 매칭).

### 1.5 기타 관련 항목 (요지만)

- **[인용]** `Reference frame: Erroneous crossmatch of some Gaia-CRF4 with Gaia DR3` (CRF4와 DR3 교차 매칭 오류).
- **[인용]** `Non-single-stars: Empty fields in nss_* tables`, `Non-single-stars: Missing NSS bright sources solutions published in NSS supplementary tables`.
- **[인용]** `Astrophysical parameters: Incorrect astrophysical parameters in gaia_source for 71,213 sources`.

## 2. Jamal, Bailer-Jones, Carballo, Creevey — DR4 extragalactic 분류 평가

- **제목**: Performance analysis of extragalactic classifications in Gaia Data Release 4
- **저자**: Sara Jamal, Coryn A. L. Bailer-Jones, Ruth Carballo, Orlagh L. Creevey
- **arXiv**: 2605.23388, v1 2026-05-22, v2 2026-05-26
- **게재 상태**: 학술지 게재 여부 **미확인** (arXiv 기록만 확인).

### 2.1 성능 수치 (7.2 ②b)

- **[인용] 초록**: "The average performance of the best classifiers at magnitudes brighter than G=20 is at least 88% completeness and 96% purity for the extragalactic classes, namely the quasar and galaxy classes. … The average performance at magnitudes of 20≤G<20.5 is a minimum of 55% completeness and 71% purity for the extragalactic classes. At G>20.5 mag, completeness is considerably reduced, primarily for the models that depend on the XP spectra."
- **[인용] 결론절**: "the best DSC models have achieved an average completeness of 87-99% and a purity of 96-98% for the extragalactic classes … at magnitudes brighter than G=20."
- **[요약]** 초록(≥88%)과 결론(87–99%)의 하한 표기가 다르다. 두 표기를 모두 남긴다.
- **[인용] GDR3 대비 개선**: "The best improvement in completeness has been achieved for quasars by the MLP Specmod classifier with an increase of 29 percentage points (pp) compared to GDR3 Extratrees Specmod … the largest increase in purity has reached ∼25 pp for both quasars and galaxies."
- **[요약] DR3 기준선 (검색 결과 요약, 원문 미확인)**: DR3 DSC의 quasar·galaxy 완전도 약 92%, 순도 약 22% (arXiv:2405.01340, Jamal & Bailer-Jones).
- **[인용] 출력 표본 수 (GDR4 combined)**: "the best DSC-combined classifier prioritising completeness identifies three million quasars and two million galaxies … the combined classifiers prioritising purity identify approximately two million quasars and 1.3 million galaxies."

### 2.2 DR4 DSC의 클래스, 사전확률 (7.2 ②c)

- **[인용]** "We have also decided to withdraw the white dwarf and binary star classes from DSC due to their poor classification performance in GDR3 (Delchambre et al. 2023). Consequently, we retain a supervised classification scheme that identifies a source as a quasar, a galaxy, or a star."
- **[인용]** "In GDR4, all three DSC trained models are neural networks. To compute posterior probabilities, DSC uses a global prior that accounts for …" (문장이 추출에서 잘림). **사전확률의 구체 값과 식: 미확인.**
- **[인용]** 시차·고유운동이 없는 천체의 분류 경로: "sources lacking parallaxes and proper motions, but with valid BP and RP spectra, are classified using Specmod, and not processed using Allosmod nor Specmod-Supp."
- **[인용]** "DSC processes all sources with valid BP and RP spectra across all magnitudes."

### 2.3 은위·혼잡·밝기 의존 (7.2 ②d)

- **[인용]** 평가 표본은 Magellanic Clouds를 제외한다 (초록).
- **[인용]** "classifications at magnitudes fainter than G=21 are highly contaminated by stellar objects due to increased noise in the data. In the bright regime of magnitudes G<21, stellar contamination is expected, particularly for DSC models trained on the Gaia XP spectra, Specmod and Specmod-Supp, as well as the combined classifiers, Combmod and Combmod-Supp."
- **[인용]** 은면 관련: "Further rejection of stellar contaminants in the Galactic plane can be achieved by selecting only sources at higher Galactic latitudes |sin b|>0.20."
- **[미확인]** 은위별 완전도·순도의 정량 표: 그림 위주라서 본문 텍스트에서 수치를 얻지 못함.

### 2.4 권고 품질 절단 (7.2 ②e)

이 논문에는 수식 형태의 절단이 없고, 아래 값들이 본문 4.4절에 적힌 권고 전부다.

- **광측 관측 수**: `phot_[bp,rp]_n_obs ≥ 10` (완화 시 `≥ 6`). [인용] "we recommend setting the minimum number of photometric observations to phot_[bp,rp]_n_obs≥10 (or 6 for a less restrictive cut)."
- **은위**: `|sin b| > 0.20`.
- **천체측량 신뢰도**: `all_source_astrometry`의 `unreliable_astrometry = false`. [인용] "The astrometric reliability flag rejects sources with spurious astrometric measurements that show large negative parallaxes."
- **확률 임계**: 최대 확률 클래스만 쓰지 않을 경우 "P>0.50 for a less restrictive cut, while a threshold of P>0.90 provides a stricter cut."
- **밝기 상한**: "We recommend setting the magnitude range to exclude fainter magnitudes G>21."
- **기본 적용**: [인용] "a quality cut of phot_[bp,rp]_n_obs≥6 is applied to the DSC Combmod results reported in the GDR4 main source catalogue (gaia_source)." `ap_class`와 `ap_class_ir`에는 절단이 적용되지 않는다.
- **예고된 후속 논문**: [인용] "A technical note on DSC will show how the astrometric flag correction improves the classifications (Jamal & Bailer-Jones in prep.)." 현재 준비 중.

### 2.5 테이블 이름 (7.2 ②f)

- **[인용]** DSC 결과 테이블: `ap_class`, `ap_class_ir` (CatWISE 결합). 외부 은하 표: `qso_candidates`, `galaxy_candidates`.
- **[미확인]** 확률 열의 정확한 이름. 본문 추출에서 확인하지 못함.

## 3. Hernández, Lindegren, Klioner 등 — Gaia DR4 천체측량 해

- **제목**: Gaia Data Release 4: The astrometric solution
- **저자 (앞부분)**: J. Hernández, L. Lindegren, S. Klioner, U. Bastian, …
- **arXiv**: 2612.03167, submitted 2 Dec 2026. 7.2 ③의 "2612.03167 추정"은 맞았다.

### 3.1 초록 수치 (7.2 ③)

- **[인용]** "Gaia DR4 gives full astrometric data (positions, parallaxes, proper motions, and pseudocolours) for 1855 (1835) million sources and mean positions at J2017.5 for an additional 865 (147) million sources (the numbers in brackets refer to the high-confidence astrometry subset)."
- **[인용]** "The median formal uncertainty in parallax is around 0.01 mas at magnitude G = 9 to 14 and around 0.4 mas at G = 20. In proper motion, the corresponding uncertainties are around 0.005 mas per year and 0.2 mas per year."

### 3.2 "superseded in gaia_source" (7.2 ③b)

- **[인용]** "for some nine million of these sources, however, the AGIS results are superseded in gaia_source by alternative (presumably better) astrometry from other processing modules, principally the non-single star analysis (Arenou 2026)."
- **[인용]** `astrometry_origin` 필드: "…in the gaia_source table by the flag astrometry_origin = …" (문장이 잘려 값 목록은 본문에서 확인 못 함. 값 `nss_acceleration_astro`, `nss_two_body_orbit`은 ESA 항목 1.1에서 확인).

### 3.3 `unreliable_astrometry` 플래그

- **[인용]** "the threshold on σ5d,max has been set to 50 mas for all sources, independent of magnitude, while it was as small as 1.2 mas for DR3 in the magnitude range G = 6–18. This relaxation of the thresholds was done in order to retain as many useful solutions as possible in DR4. But it also means that a large number of problematic solutions have been included, and the new flag unreliable_astrometry … was introduced."

### 3.4 미확인

- **[미확인]** "DR3보다 나쁜 시차·고유운동이 많다"는 취지의 문장: 이번에 읽은 범위에서 찾지 못함.
- **[미확인]** NSS 결측 천체의 시차·고유운동이 null이라는 문장을 2612.03167 본문에서 직접 찾지 못함. 근거는 ESA 항목 1.1.

## 4. Bellazzini, Montegriffo 등 — DR4 XP 합성측광 (7.2 ④)

- **제목**: Gaia Data Release 4: Synthetic photometry from Gaia BP/RP spectra and the Gaia-DR4 Synthetic Photometry Catalogue
- **저자 (앞부분)**: M. Bellazzini, P. Montegriffo, F. DeAngeli, R. Andrae, D. Ruz-Mieres, M. Messineo, …
- **arXiv**: 2612.05304, submitted 3 Dec 2026. ESA DR4 papers 목록의 해당 행에서 확인.

### 4.1 초록 수치

- **[인용]** "synthetic photometry in any passband included in the spectral range 330 nm < lambda < 1050 nm can be obtained from XP spectra."
- **[인용]** "In Gaia Data Release 4 (DR4), this capability is extended to the entire set of 1.8 billion Gaia sources having valid XP spectrophotometry, down to G~21.0, while in Gaia-DR3 it was limited to about 220 million sources having G< 17.65."
- **[인용]** "Polynomial transformations as a function of colour and magnitude are applied to the raw XPSP to reproduce with high fidelity (median accuracy within a few millimag) the magnitudes in a given photometric system as defined by the standard stars of a selected reference sample."
- **[인용]** GSPC: "standardised magnitudes for about half a billion of selected secondary standards in the following photometric systems: UBVRI Johnson-Kron-Cousins, ugriz Sloan Digital Sky Survey, and Hubble Space Telescope Advanced Camera for Surveys Wide Field Channel, limited to the F606W and F814W magnitudes."

### 4.2 미확인

- **[미확인]** SDSS r / DECam r 통과대역에 대한 정확도 문장: 초록에 없고, 본문은 이번에 확인하지 못함.

## 5. 찾지 못했거나 확인하지 못한 것 (전체)

1. 2605.23388의 학술지 게재 여부.
2. 확률 열 이름 (ap_class 등의 확률 컬럼).
3. 사전확률(global prior)의 구체 값과 식.
4. 은위별 정량 성능 (그림에만 있음).
5. 2612.03167의 "DR3보다 나쁜 시차·고유운동 증가" 문장.
6. 2612.05304의 SDSS r / DECam r 정확도 문장.
7. ESA 페이지 전체의 마지막 갱신일.
8. ESA 항목 제목 "nearly 3 million"과 본문 목록 합(3,536,522)의 차이 — 원문이 그렇게 적혀 있으며, 이 문서에서 수정하지 않았다.

## 부록 A. ESA Gaia DR4 known issues 항목 제목 (전체, 2 Dec 2026 게시)

1. Consolidation: Duplicate sources in table gaia_source
2. Astrometry: Missing proper motion and parallax for nearly 3 million binary sources in table gaia_source
3. Astrometry: Some sources classified as quasars or galaxies have systematically large negative parallaxes after correction for the tentative parallax bias
4. Reference frame: Erroneous crossmatch of some Gaia-CRF4 with Gaia DR3
5. Photometry: Flag has_epoch_photometry incorrectly set to false in table crowded_field_source
6. Photometry: Inconsistent flagging of unreliable photometry between all_source_photometry and gaia_source
7. Photometry: renormalisation needed for the error of the epoch photometry
8. Synthetic photometry: completeness of JKC B bands photometry
9. Synthetic photometry: missing photometric systems
10. Synthetic photometry: possible contamination from variable and non-single sources
11. Residual image: 51 residual images are empty
12. Source Environment Analysis: zero values for either proper motion and parallax for 21,584 gaia_source_environment sources
13. Source Environment Analysis: 942 spurious sources in table gaia_source_environment
14. Source Environment Analysis: Underestimated astrometric errors for secondary sources
15. Source Environment Analysis: Erroneous values for the matched flag
16. Spectroscopy: Field has_epoch_rv erroneously set to 'true' for many sources in the table all_source_flags
17. Non-single-stars: non_single_star flag is missing certain binary solution types
18. Non-single-stars: Spurious sources in rvs_two_body_orbit
19. Non-single-stars: Empty fields in nss_* tables
20. Non-single-stars: Missing NSS bright sources solutions published in NSS supplementary tables
21. Non-single-stars: Missing NSS epoch flags for some resolved binary solutions
22. Non-single-stars: EclipsingSpectroSBx Solutions: Excluded sources in nss_two_body_orbit
23. Non-single-stars: EclipsingSpectroSBx Solutions: Component-swap corrections in nss_two_body_orbit
24. Solar system objects: sso_observation.phase_angle is in radians instead of degrees
25. Solar system objects: Asteroid (433) Eros is duplicated in sso_source
26. Variability: Null or inconsistent values in columns of several vari_* tables
27. Variability: Kepler footprint visible in Gaia Rotational Modulation sky map
28. Variability: Variables affected by scanning-law related and scan-angle-dependent signals
29. Astrophysical parameters: Incorrect astrophysical parameters in gaia_source for 71,213 sources
30. Astrophysical parameters: missing stars in ESP-ELSHS output
31. Astrophysical parameters: Error in values of H-alpha EW in ap_xp_epoch
32. Astrophysical parameters: Existing calibrated abundances when no raw value is available in ap_chem
33. Astrophysical parameters: wrong time stamps in AP epoch tables
34. Performance verification: Negative values of the dr3_source_id column of the gbms table should be null
35. Performance verification: Incorrect and missing values in lmc_smc_members
