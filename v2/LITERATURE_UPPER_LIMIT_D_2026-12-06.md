# 조사 D: 미검출 밴드의 처리 — Legacy Surveys DR10 열 정의, 밴드 범위, 상한값 선례 (2026-12-06)

- 작성: 자료조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-06
- 요청: 연구 방향 세션 (`ccr-f5e362a7-736icf`의 `v2/PROGRAM_OWN_CRITERIA_2026-12-06.md` §16–§17 맥락)
- 범위: 사실과 목록만 정리. 해석, 권고, 실험 설계는 넣지 않는다. 코드·기본값·`VERSION`은 건드리지 않았다.

## 표기와 방법

- **[원문]**: 공식 문서·논문에서 그대로 옮김 (영문 유지). 확인한 URL을 항목마다 적었다.
- **[요약]**: 원문을 읽고 정리. 추론이면 "추론"이라고 밝혔다.
- **[찾지 못함]**: 확인한 범위에서 찾지 못함.
- 확인한 문서: Legacy Surveys DR10 카탈로그 설명 (`/dr10/catalogs/`), 데이터 설명 (`/dr10/description/`), 파일 설명 (`/dr10/files/`), 비트마스크 (`/dr10/bitmasks/`). DR10 "Known Issues" 페이지는 404로 열리지 않았다.

---

## D1. Tractor 열 정의: `nobs_*`, `flux_*`, `flux_ivar_*`, `allmask_*`, `psfdepth_*`, `galdepth_*`

### D1-1. `nobs_*` [원문, /dr10/catalogs/]
- "nobs_g int16 Number of images that contribute to the central pixel in g filter for this object (not profile-weighted)" (r, i, z도 같은 형식).
- DR10 조각 설명의 `NOBS_G` 등도 같은 정의: "Number of images that contribute to the central pixel in the g filter for this location (not profile-weighted)" [원문, /dr10/files/, Random/Sweep 파일 계열].

### D1-2. `flux_*`, `flux_ivar_*` [원문, /dr10/catalogs/]
- "flux_g float32 nanomaggy model flux in g"
- "flux_ivar_g float32 1/nanomaggy² Inverse variance of flux_g"
- [원문, /dr10/description/] Gaia 기반 보정 별에 대해: "The flux_ivar_[griz] values for these 'retained' Gaia sources are set to zero." — 이것은 **보정용 별에 대한 규칙**이다. 관측 여부를 나타내는 규칙으로 쓸 수 없다.
- **관측 안 한 밴드의 행이 어떻게 적히는지**: [찾지 못함]. 문서 어디에도 "미관측 밴드의 `flux_*`/`flux_ivar_*`는 0 또는 NaN" 같은 규칙이 없다.

### D1-3. `allmask_*`, `anymask_*` [원문, /dr10/catalogs/; /dr10/bitmasks/]
- "allmask_g int16 Bitwise mask set if the central pixel from all images satisfy each condition in g as cataloged on the DR10 bitmasks page"
- "anymask_g … if the central pixel from any image satisfies each condition in g"
- [요약] "all images"의 조건을 이미지가 0장인 경우에 어떻게 평가하는지 문서에 없다. 즉 미관측 밴드에서 `allmask_*`가 0인지 특정 값인지 **찾지 못함**.
- 비트마스크 페이지의 MASKBITS 정의는 밝은 별, 포화, 은하 등 픽셀 수준 조건이다 [원문, /dr10/bitmasks/]. 밴드 관측 여부 비트는 없다. 관측 여부 비트는 **찾지 못함**.

### D1-4. `psfdepth_*`, `galdepth_*` [원문, /dr10/catalogs/]
- "psfdepth_g float32 1/nanomaggy² For a 5σ point source detection limit in g, 5/sqrt(psfdepth_g) gives flux in nanomaggies and −2.5[log10(5/sqrt(psfdepth_g)) − 9] gives corresponding AB magnitude"
- "galdepth_g float32 1/nanomaggy² As for psfdepth_g but for a galaxy (0.45" exp, round) detection sensitivity"
- [원문, /dr10/files/, 브릭 요약 파일] "psfdepth_g float32 5-sigma PSF detection depth in g-band (AB mag), using PsfEx PSF model." 그리고 "galdepth_g … 5-sigma galaxy (0.45" round exp) detection depth in g-band (AB) mag."
- **단위가 파일마다 다르다**: Tractor 카탈로그는 1/nanomaggy²(역분산형), 브릭 요약 파일은 AB 등급. 같은 열 이름으로 다른 단위를 쓴다.
- [요약·추론] 공식 변환식 `5/sqrt(psfdepth)`는 `psfdepth = 0`이면 정의되지 않는다(무한 한계). 따라서 `psfdepth = 0`을 "미관측"으로 쓸 수 있는지는 식으로 보면 무의미한 값이 된다. 문서가 `psfdepth = 0`을 미관측 표시로 정의하지는 **않는다**. [찾지 못함] 문서상 명시 규칙.

### D1-5. `apflux_masked_*`, `apflux_*` [원문, /dr10/catalogs/]
- "apflux_masked_g float32[8] Fraction of pixels masked in g-band aperture flux measurements; 1 means fully masked (ie, fully ignored; contributing zero to the measurement)"
- "apflux_g … masked by invvar=0 (inverse variance of zero …)"
- [요약] 개구 측광의 마스크 비율이 있다. 밴드별 **관측 여부**의 직접 열로는 정의되어 있지 않다.

### D1-6. "관측됐으나 미검출"과 "미관측"을 `nobs_* > 0`으로 가르는 방법
- [요약·추론] `nobs_*`는 "중심 픽셀에 기여한 이미지 수"이다 [원문]. 정의상 0이면 그 픽셀을 덮은 이미지가 없다는 뜻으로 읽힌다. 따라서 `nobs_* = 0`은 미관측에 가깝다.
- 그러나 **`nobs_* > 0`은 검출을 뜻하지 않는다**. 관측했지만 신호가 약해 검출되지 않은 경우도 `nobs > 0`이다. 즉 `nobs_* > 0`은 "덮인 여부"를 가르고, "검출 여부"는 `flux` 대 `flux_ivar`(예: 플럭스 / 표준오차)로 따로 봐야 한다는 뜻이다. (추론; 문서가 이 구분을 명시하지는 않는다.)
- [찾지 못함] 문서가 "`nobs_* > 0`이면 관측, 0이면 미관측"이라고 명시한 문장.
- [찾지 못함] 문서가 권장하는 "미관측 표시 열".
- 더 맞는 열 후보: 문서에 있는 것은 `nobs_*`, `psfdepth_*`, `galdepth_*`, `apflux_masked_*`다. 이 중 어느 것도 미관측 전용으로 정의되지 않았다.

---

## D2. DR10에서 r 밴드가 없는 영역이 생기는 이유와 위치

### D2-1. 프로그램 구성 [원문, /dr10/description/]
- "In DR10, we focus, instead, on incorporating new imaging from DECam into the 'southern' (Declination ≤ 32.375°) Legacy Surveys footprint"
- "Notably, DR10 of the Legacy Surveys provides i-band observations for the first time."
- "DR10 includes images from DECaLS g,r,z-band observations (survey program 2014B-0404) observed between 9th August 2014 and 7th March 2019."
- "DR10 also includes g,r,i,z-band DECam observations from a range of non-DECaLS surveys, including observations that were conducted between 8th January 2013 and 30th August 2021. The bulk of these additional DECam observations are from the Dark Energy Survey (including the full six years of the survey); the DELVE Survey, and the DeROSITA Survey."
- "Information on the exact observations included in DR10 can be derived from the Legacy Surveys survey-ccds-* files."

### D2-2. 밴드별 면적 [원문, /dr10/description/]
"Band/Number of Passes ≥1 ≥2 ≥3"
- g-band: 21,619 / 20,241 / 17,290 deg²
- r-band: 20,135 / 19,108 / 16,576 deg²
- i-band: 17,732 / 15,862 / 13,024 deg²
- z-band: 20,810 / 19,548 / 16,762 deg²
- All bands jointly: 15,342 / 13,281 / 9,923 deg²
- [원문] "These estimates are derived from the geometry of the CCDs that contribute to the Legacy Surveys footprint, using the random catalogs at a density of 50,000 deg⁻²."

### D2-3. 이 표로 추론할 수 있는 것 (추론)
- r 밴드 면적(≥1 패스 20,135 deg²)은 g 밴드(21,619 deg²)보다 작다. 따라서 g는 있고 r은 없는 영역이 존재한다는 것은 이 표와 모순되지 않는다. 다만 **그 영역의 위치와 크기는 이 표에서 나오지 않는다**. [추론, 찾지 못함]
- i 밴드는 "처음 제공"이므로 i가 없는 영역이 많다(17,732 deg²). 이는 DR10이 i를 추가한 영역과 그렇지 않은 영역의 차이다 [원문].

### D2-4. 왜 특정 브릭에서 r이 없는지에 대한 서술
- [찾지 못함] 개별 브릭 단위로 "r 없음"의 원인을 적은 문서는 확인하지 못했다. 문서는 DECam 프로그램의 구성과 면적만 적었다.

### D2-5. 남쪽 하늘의 밴드별 범위
- 남쪽 경계: Dec ≤ 32.375° [원문]. "Typically, the Legacy Surveys has defined locations at Dec ≥ 32.375° and that are north of the Galactic Plane as 'northern' for BASS/MzLS imaging and locations at Dec < 32.375° or that are south of the Galactic Plane as 'southern' for DECam imaging." [원문]
- 밴드별 경계 좌표 목록은 [찾지 못함].

### D2-6. DESI DR1 분광 범위와의 겹침
- [원문, DESI DR1 릴리스 페이지, data.desi.lbl.gov/doc/releases/dr1/] "Photometric bands (Legacy Surveys DR9): g, r, z, W1, W2, W3, W4" 그리고 "Approximate area: Main Survey / Backup 2,726 sq. deg.; Main Survey / Bright 9,739 sq. deg.; Main Survey / Dark 9,528 sq. deg."
- [원문, 같은 페이지 그림 설명] "The thick solid contours enclose the DESI footprint, the thin solid line shows the Galactic plane, and the thin solid contour shows the footprint of the Dark Energy Survey. Backup tiles observing bright stars extend beyond the core DESI footprint."
- **중요**: DESI DR1의 표적 측광은 **Legacy Surveys DR9**(g, r, z, W1–W4)로 명시되어 있다. DR10의 i 밴드는 DR1 측광 기준에 포함되지 않는다 [원문, 위 표 기준].
- [검색 요약] DR1 논문: 타일이 Legacy Surveys 영상이 있는 곳에 중심을 둔다, 대략 −23.5 < Dec < 77.7. 원문 미확인.
- [검색 요약] 운영 논문: DR9 Legacy 영상 영역 내 −18° < δ < 77.7°. 원문 미확인. 두 남쪽 경계가 다르다.
- **DR10 r 결측 영역과 DESI DR1 분광 범위의 겹침 면적**: [찾지 못함]. DR10 밴드별 영역의 좌표 지도와 DR1 footprint 파일을 맞대어야 한다.

---

## D3. 미검출 밴드의 상한값으로 색의 하한을 주는 방법의 선례

### D3-1. Mortlock 등 2011 — 고z 퀘이사 확률 선택 (arXiv:1101.4965)
- 제목: "Probabilistic selection of high-redshift quasars" / 저자: D. J. Mortlock, M. Patel, S. J. Warren 외.
- **[원문] 상한값의 우도**: "In any band for which only an upper limit, of F_lim,b (≃ 5σ_b in most cases), is given, the likelihood is simply the probability that a source of true flux F_t,b(θ_t) would be observed with a measured flux below the stated detection limit."
- **[원문] 식 (7)**: Pr(F̂_b < F_lim,b | F(θ_t)) = ½ [1 + erf((F_lim,b − F_t,b(θ_t)) / (√2 σ_b))].
- **[원문] 일부 밴드만 상한인 경우**: "The likelihood for a source with detections in some bands and only upper limits in others is a rather strange combination of probability densities (for the measurements) and cumulative probabilities (for the upper limits). However, this is not problematic in the context of model comparison as the same combinations … appear in both the numerator and denominator …"
- **[원문] 상한만 있을 때의 한계**: "With only an upper limit it is impossible to reconstruct the likelihood … as no information is retained about how far below the detection limit the source's measured flux was." 그래서 가능하면 개구 플럭스를 직접 재라고 권한다 [원문, "With access to the raw data aperture fluxes can be measured for all undetected sources, but in some cases this is not possible"].
- 분류 대상: 고z 퀘이사 대 별 (두 클래스 모형 비교). 은하·별·퀘이사 3클래스는 아니다.

### D3-2. Sawicki 2012, SEDfit (arXiv:1210.0285)
- **[원문] 상한값 포함 χ²**: 식 (8)의 두 번째 합이 "those bandpasses, indexed with j, that yielded upper limits; here f_lim,j is the 1-σ flux detection threshold in the j-th such bandpass, which fit_sed calculates from the n-σ values (where n = 3, 5, etc.) given in the data catalog."
- **[원문]** "Note that when all bandpasses yield detections, the second term in eq. 8 drops out …"
- 분류가 아니라 SED 적합(적색편이, 나이 등)이다.

### D3-3. Pan-STARRS1 Photometric Classification Server (arXiv:1109.5080)
- **[원문] 본문**: "The use of fluxes f_i,dat instead of the magnitudes allows us to take into account negative datapoints and upper limits."
- 대상: PS1 색으로 별·은하·퀘이사 분류와 광도적색편이. 상한값을 "어떻게" 우도에 넣었는지는 본문에서 확인하지 못했다 [찾지 못함].
- 저자명: 검색 결과에 명시 없음 — 원문 PDF의 저자 목록 재확인 필요 [찾지 못함].

### D3-4. 검색 요약만 본 선례 (원문 미확인)
- SMUVS (arXiv:1712.03905): 비검출에 3σ 상한을 쓰고, 상한을 넘는 템플릿을 버림 [검색 요약].
- HUDF z=6–9 (arXiv:0909.2437): IRAC 비검출에 2σ 상한 [검색 요약].
- A2667 (arXiv:1104.2520): 비검출 규칙(국소·전역 상한, 플럭스와 오차를 한계의 절반으로 두는 규칙)을 비교, 광도적색편이 Δz가 모형 불확실성만큼 변함 [검색 요약].
- 1606.04989: 플럭스 0, 오차 3σ로 두는 χ² 방식 [검색 요약].
- 2212.04511: 빈 구경 플럭스에서 얻은 3σ 한계 [검색 요약].
- 이들은 모두 **광도적색편이 또는 SED 적합**이며, 분류 연구가 아니다.

### D3-5. 분류 쪽 선례
- [찾지 못함] 별·은하·퀘이사 **분류**에서 미검출 밴드를 상한값(검출 한계)으로 색의 하한을 주는 연구는 이번 검색에서 찾지 못했다. 검색한 문구: "non-detection upper limits … censored … random forest or Bayesian star/galaxy/quasar classifier". 결과는 Mortlock 2011(고z 퀘이사 베이즈 선택)과 PS1 PCS(우도 방식 설명 없음)였다.

---

## 찾지 못한 것 (조사 D 전체)

1. 미관측 밴드의 `flux_*`, `flux_ivar_*`, `allmask_*` 값에 대한 문서 규칙 (D1-2, D1-3).
2. 관측 여부를 나타내는 전용 열 또는 `nobs_*`를 쓰는 문서상의 방법 (D1-6).
3. 개별 브릭에서 r 밴드가 없는 원인에 대한 서술 (D2-4).
4. DR10 밴드별 영역의 좌표 지도 (D2-5).
5. DR10 r 결측 영역과 DESI DR1 분광 범위의 겹침 면적 (D2-6). DR1 footprint 면적 2,726 deg²는 원문 확인했지만, DR10 r 결측 영역과 직접 비교할 수는 없다.
6. 분류 쪽 상한값 처리 선례 (D3-5).
7. Legacy Surveys DR10 "Known Issues" 페이지 (404로 열리지 않음).
8. PS1 PCS 논문의 저자 목록과 상한값 우도식 (D3-3).

## 출처

- Legacy Surveys DR10 카탈로그: https://www.legacysurvey.org/dr10/catalogs/
- Legacy Surveys DR10 데이터 설명: https://www.legacysurvey.org/dr10/description/
- Legacy Surveys DR10 파일: https://www.legacysurvey.org/dr10/files/
- Legacy Surveys DR10 비트마스크: https://www.legacysurvey.org/dr10/bitmasks/
- DESI DR1 릴리스 설명: https://data.desi.lbl.gov/doc/releases/dr1/
- Mortlock 등 2011: https://arxiv.org/abs/1101.4965
- Sawicki 2012 (SEDfit): https://arxiv.org/abs/1210.0285
- PS1 Photometric Classification Server: https://arxiv.org/abs/1109.5080
- SMUVS: https://arxiv.org/abs/1712.03905 (검색 요약)
- HUDF z=6–9: https://arxiv.org/abs/0909.2437 (검색 요약)
- A2667: https://arxiv.org/abs/1104.2520 (검색 요약)
