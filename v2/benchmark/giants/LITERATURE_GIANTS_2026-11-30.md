# 거성(RGB/AGB)의 물리 상태 근거: 원문으로 읽은 것과 못 읽은 것 (과제 처, 2026-11-30)

`physical` 축이 RGB·AGB 천체를 `STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE`로 남기는 문제(`axes/physical.py` 260행)를 고치기 전에 읽은 문헌이다. 읽는 일은 `web-fetch` 보조 에이전트가 시작했고, 에이전트가 가져온 **arXiv 원고 PDF를 내가 직접 `pdftotext`로 풀어 본문을 확인했다**(인용에 절 번호를 붙였다). 에이전트의 요약만 본 문장은 "요약만"으로 따로 적는다.
정답 목록(`Classifier/truth/fixed`의 Vrard+2025 Kepler 목록)은 진단과 마지막 확인 1회에만 쓰고, 이 문헌에서 나온 숫자를 규칙·문턱으로 옮기지 않는다(문턱은 `giants_calibration`에서 정한다).

## 1. 원문으로 읽은 것

### 1.1 Andrae+2023, GSP-Phot (arXiv:2206.06138, A&A 674, A27; 원고 `AA_2022_43462`)
| 사실 | 절 | 원문 |
|---|---|---|
| GSP-Phot은 G < 19인 천체만 처리했다. 575.9백만 중 **471백만(81.7 %)**만 남긴다. | 3.3 | "Of the original 575.9 million sources with G < 19, 471 million survive the filtering process (∼81.7 %)." |
| 걸러지는 다섯 조건: (i) 시차 없음, (ii) BP·RP 통과 수 < 10·15, (iii) 예측한 G와 관측 G가 0.1 mag 넘게 다름, (iv) 역거리와 시차가 시차 오차의 10배 넘게 다름, (v) MCMC 수용률 < 10 % | 3.3 | "we filter out results when one or more of the following conditions apply" (i–v) |
| 붉은 거성은 온도–소광 축퇴가 특히 풀기 어렵다. APOGEE와의 Teff 차이의 중앙값 169 K, RMS 1294 K; 시차 S/N > 20만 남기면 105 K, 369 K | 3.5.1, 표 1 | "The deviations are larger for APOGEE, which includes a significant fraction of red giants with relatively high extinction" |
| 시차가 나쁜 천체(ϖ/σ < 10)에서 logg를 **체계적으로 과대**평가한다(너무 가혹한 거리 사전분포) | 3.5.2, 그림 9 | "For sources with poor parallax measurements (ϖ/σϖ < 10), Fig. 9 reveals that GSP-Phot tends to systematically overestimate log g." |
| 좋은 시차에서 별진동 logg와 비교: logg < 2.5인 거성은 약 0.25 dex 과대. 그 구간은 불확실도 검증에서 **빼 둔다**("편향이 있어서") | 3.5.2, 3.9 | "only a mild systematic overestimation by ∼0.25 dex for giants with log g < 2.5 dex"; "We exclude sources for which the asteroseismic reference value is below 2.5 dex, because our log g estimates are biased in that regime." |
| 불확실도는 약 10배 과소평가 | 3.9 | "our uncertainties are underestimated by a factor of ∼10" |

**의미**: 이 저장소가 쓰는 GSP-Phot logg(Ciardi 경계 + 3.5)는 logg < 2.5의 광도 큰 거성에서 검증되지 않은 구간이다. Vrard+2025의 AGB 후보는 정의상 logg < 2.2(아래 1.4)이므로 바로 그 구간이다.
`validated_range`가 아니라 "산출되면 쓸 수 있으나 빠질 수 있다"가 정확하다: 5개 조건 중 하나라도 걸리면 값이 없다.

### 1.2 Lebzelter+2023, Gaia DR3 LPV 후보 (arXiv:2206.05745v2, A&A 674, A15)
| 사실 | 절 | 원문 |
|---|---|---|
| 후보 대부분은 시차가 나쁘다: 시차 오차 15 % 미만은 "거의 92,000개"(후보 약 172만 중 약 5 %) | 3.2 | "Almost 92 000 of our LPV candidates have parallax uncertainties smaller than 15 %." |
| 시차가 좋은 후보는 "상부 거성 가지를 따라" 있고 "대부분은 AGB 별의 예상 영역"에 있다. G_abs > −0.5의 푸른 별(약 4 %)은 "적색 덩어리 별과 적색 거성의 혼합"이라고 추정한다 | 3.2 | "The bulk of the sources lies in the expected region of AGB stars. Blue stars fainter than G_abs = −0.5 amount to about 4 % of the LPV candidates. We suspect them to be a mixture of red clump stars and red giants." |
| OGLE와 비교한 오염률은 0.7–2.0 %(YSO 0.2 %, 자전 변광성 0.3 %). "시차가 큰(가까운) 표본에서는 오염 비율이 더 크다" | 4.3 | "the true contamination rate lies between these 0.7 % and 2.0 %"; "the fraction of such contaminants will be larger in volume-limited samples of relatively nearby stars." |
| 적색초거성과 매우 붉은 별은 시차로 제한한 표본보다 카탈로그에 더 많다 | 3.2 | "Red supergiants and highly reddened stars will be more frequent in the catalogue than in the sample limited by parallax uncertainty." |

| ASAS-SN LPV(진폭 > 0.15 mag)의 **Gaia LPV 카탈로그 회수율**: 전체 78.6 %, SR 79.6 %, L 75.1 %, Mira 89.1 % | 4.1.1, 표 5 | "Table 5: … ASAS-SN … LPV 225 726 / 177 346 / 78.6 %, Mira 89.1 %, SR 79.6 %, L 75.1 %" (표 그대로) |
| Gaia LPV 후보는 G 진폭(5–95 % 범위) > 0.1 mag만 | 초록, 2.1 | "with G variability amplitudes larger than 0.1 mag (5-95 % quantile range)" |

**의미**: LPV 카탈로그 소속은 거성(상부 RGB, AGB, 적색초거성)의 근거이긴 하나 RGB와 AGB를 가르지 않고, 후보의 대부분은 시차가 나빠 CMD 길을 못 쓴다. 근거로 쓰려면 다른 근거(색, 진폭)와 짝을 지어야 한다(변형 설계에서 시험). **정답 목록의 LPV 250개 중 66개(26.4 %)가 `NO_EVIDENCE`인 것은 이 회수율과 맞는다**: 정답 목록(ASAS-SN II/366)의 LPV는 SR·L형이고 Gaia LPV 카탈로그가 ASAS-SN LPV의 21.4 %(=100−78.6)를 담지 못한다는 것이 표 5의 값이다. 66개는 세 변광 수집기(Gaia 분류 결과, Gaia SOS, ZTF) 모두 0행이었고 수집기 오류는 없다(기준 예측 파일의 `collectors` 열). 분류기가 못 푼 것이 아니라 근거가 아카이브에 없는 경우다.

### 1.3 Lebzelter+2018, Gaia + 2MASS 측광으로 AGB 하위 부류 식별 (arXiv:1808.03659, A&A 616, L13)
계획서는 이 논문을 "Gaia–2MASS diagram"이라고 불렀으나 **본문에 그 이름은 없다**. 제목은 "A new method to identify subclasses among AGB stars using Gaia and 2MASS photometry"이고 **대마젤란은하(LMC)의 Gaia DR2 LPV만** 쓴다.
* 축: x = W_RP − W_K, y = K_s(**겉보기** 등급). W_RP = G_RP − 1.3 (G_BP − G_RP)(식 1), W_K = K_s − 0.686 (J − K_s) (2절).
* 구분(표 1): 산소 풍부 / 탄소 풍부 경계 W_RP − W_K = 0.7 + 0.15 (K_s − 10.8)²; **"faint AGB and RGB"는 한 묶음**이다: "O-rich and K_s ≥ 11.98 and K_s ≥ 13.5 − 5.067 (W_RP − W_K − 0.1)".
* 3절: "The tip of the RGB is located close to K_s = 12 in the LMC (Cioni et al. 2000). We therefore assume that the stars in the group 'RGB and faint AGB' are primarily tip-RGB stars or stars on the early AGB."
* **절대 등급의 숫자는 없다**(LMC의 겉보기 등급뿐). `subclass.RGB_TIP_MKS = −6.2`는 이 논문의 값이 아니라 코드 주석(`subclass.py` 850–859행)이 Nikolaev & Weinberg 2000과 Gorski+2018의 LMC 끝(K_s ≈ 12.3, 거리 지수 18.5)에서 가져왔다고 적은 값이다(두 논문은 이번에 읽지 않았다). 같은 주석이 이미 "클럼프와 끝 사이에서는 LPV가 RGB일 수도 조기 AGB일 수도 있고 측광으로는 가를 수 없다"고 적고 그 구간을 `RED_GIANT`(RGB 또는 AGB)로 부른다.

**의미**: 이 방법도 RGB와 조기 AGB를 가르지 못한다(저자들이 한 묶음으로 둔다). 측광만으로 RGB와 AGB를 나누는 근거는 이 문헌에 없다.

### 1.4 Vrard+2025, Kepler 적색 거성의 진화 단계 (arXiv:2411.03101, A&A 697, A165(저널 정보는 요약만))
이 논문이 정답 목록(RGB/AGB)의 출처다. 계획서는 "Vrard+2025 table4 EV = 1 확실한 RGB, EV = 2 AGB 후보"라 쓰는데, 원문의 정의는 다음과 같다.
* 초록: "Asteroseismology can distinguish between the RC and the other status, but distinguishing RGB and AGB has been difficult seismically and spectroscopically."
* 8절 도입: "The separation between RGB and AGB stars is difficult to perform with spectroscopy or seismology because the stellar properties of those red giants are very similar."
* 8절 방법: logg < 2.2인 별만, 별진동 질량·[M/H]·[α/M]·별진동 logg로 모형 격자(Tayar+2017)에서 Teff를 내삽(T_int)해 APOGEE 관측 Teff와의 차 ΔT_ref(식 6)를 본다; **2σ 위(ΔT_ref > 61.68 K)를 AGB 후보**로 한다. "398 stars are identified as likely belonging to the AGB following this criterion. We would expect 96 of them to be RGB stars scattered into the AGB domain by observational errors." (약 24 %가 RGB 오염으로 예상)
* 이 구분에 필요한 것: 별진동 질량과 logg, APOGEE의 정밀한 Teff. 그림 9의 AGB–RGB Teff 차이는 수십–백여 K 규모다(모형 궤적 기준), GSP-Phot Teff 오차(1.1절 표 1: 중앙값 110–170 K)보다 작다.

**의미(중요)**: ① 정답 목록의 "AGB"는 **조기 AGB 후보(logg < 2.2)이고 약 24 %가 RGB**일 것으로 저자들이 예상한다. ② RGB와 AGB의 차이는 질량·logg를 아는 상태의 Teff 차이 수십 K 수준이라, Gaia 측광·GSP-Phot으로는 구분할 수 없다. ③ 따라서 이 천체들에 정답으로 요구할 수 있는 것은 "적색 거성(RED_GIANT)"까지이고(검증 도구도 `family_match`로 그렇게 센다) RGB/AGB 정확 라벨은 근거가 없다.

### 1.5 Suh 2021, 은하 AGB 카탈로그 (arXiv:2107.02350, ApJS 256, 43(저널 정보는 확인하지 못했다))
제목은 "A New Catalog of Asymptotic Giant Branch Stars in Our Galaxy"다. 읽은 범위: 초록–VIII.4.
* 18,381개 은하 AGB, 그중 Mira 8,407개(AAVSO VSX). 산소/탄소 풍부 구분은 IRAS LRS 형, SiO 메이저, **그림 2·3의 손으로 그은 안내선**(W3[12]−W4[22] 대 K[2.2]−W3[12])이고 **수치 색 문턱은 본문에 없다**. J, H, W1−W2, W2−W3로 AGB를 고르는 규칙도 없다.
* **Gaia 교차 일치, 시차 개수, 왜소 탄소별의 언급이 본문에 없다**(`grep`으로도 확인: "dwarf", "Gaia", "parallax" 0회). 절대 등급(M_Ks)·RGB/AGB 경계의 언급도 읽은 범위에 없다.
* 오염은 YSO·적색초거성 몇 개와 시각 탄소별(CI-GC, CW-GC) 일부가 "AGB 단계가 아닐 수 있다"는 정도로만 적혀 있다(II.6).

**의미**: 이 카탈로그는 알려진(Mira, IRAS, 메이저) 먼지 많은 AGB의 **목록**이다. Vrard의 조기 AGB는 거기 없다(정답 목록 250개 중 `agb_suh2021` 일치 0개, 기준 예측 파일). WISE 색으로 Kepler형 AGB를 고르는 근거는 이 문헌에 없다. 코드의 `AGB_MAX_MKS = −1.0` 거름은 Suh의 것이 아니라 이 저장소 자체의 판단이다(`physical.py` 주석).

### 1.6 Mucciarelli, Bellazzini & Massari 2021, Gaia EDR3 색–Teff 관계 (arXiv:2106.03882, A&A 653, A90; 변형 `teff_colour`의 근거)
arXiv PDF를 내가 직접 `pdftotext`로 풀어 읽었다(2절, 표 1, 부록 A의 계수 문단). 코드의 상수는 이 표와 대조했다.
| 사실 | 절 | 원문 |
|---|---|---|
| 식 1: θ = 5040/Teff = b0 + b1 C + b2 C² + b3 [Fe/H] + b4 [Fe/H]² + b5 [Fe/H] C, **왜성과 거성을 따로** 맞춤 | 2절 | "θ = b0 + b1 C + b2 C2 + b3 [Fe/H] + b4 [Fe/H]2 + b5 [Fe/H]C (1) and considering separately dwarf and giant stars" |
| **거성의 (BP−RP)₀: 색 범위 [0.33–1.81], σ = 83 K, N = 209, 계수 0.5323 0.4775 −0.0344 −0.0110 −0.0020 −0.0009** (코드 `MUCCIARELLI_GIANT_COEF`와 같다) | 표 1 | 표 그대로(왜성의 (BP−RP)₀는 [0.39–1.50], 61 K, N = 436) |
| 왜성/거성 경계는 log g = 3.0이고 그 경계에서 두 관계의 Teff 차이는 10–20 K | 2절 | "temperature differences given by the relations for dwarfs and giants at the adopted dwarf/giant threshold (log g=3.0) is about 10-20 K" |
| **관계는 가림 보정된 색**에 대한 것이다: Gaia 등급은 Gaia Collaboration(2018)의 반복 절차로, 색 초과 E(B−V)는 González Hernández & Bonifacio(2009)의 것으로 보정해 만들었다 | 2절 | "Gaia magnitudes have been corrected for interstellar reddening following the iterative procedure described in Gaia Collaboration et al. (2018)" |
| 1σ 분산을 "보수적인 불확실도"로 쓰고 색 오차는 제곱합으로 더한다; [Fe/H] ±0.1 dex는 Teff를 ~10 K 이하로만 바꾼다 | 2절 | "typical 1σ dispersion … This uncertainty should be added in quadrature to that obtained by propagating the colour error" |
| BP/RP 혼입이 있는 별에서도 (BP−RP)₀는 Teff 지표로 쓸 만하다(혼합 영향이 두 필터에 비슷하게 작용) | 4절 | "reliable Teff estimates can obtained also for these stars, using (BP − RP)0 as Teff indicator" |

**의미**: ① 색 범위·σ·계수는 원문과 같다. ② 이 관계의 입력은 **가림 보정된** (BP−RP)₀다: 보정 없이 쓰면 가려진 뜨거운 별이 차가운 별처럼 읽힌다(보정 표본에서 실제로 일어났다, 결과 README 2절). 이것이 `teff_colour_guarded`의 근거다(문헌이 "가림 보정이 없으면 쓰지 마라"고 쓴 문장이 있는 것은 아니고, 관계가 가림 보정된 색으로 만들어졌다는 사실에서 내가 끌어낸 것). ③ 1.81 위의 색은 보정 범위 밖이다: 코드는 1.81의 값(상한; [Fe/H] = 0에서 3,926 K)을 쓴다. 이 값도 5,500 K보다 훨씬 낮아 `Teff < 5500 K` 판정은 같다(실제 Teff는 더 낮다). 범위 밖 값을 Teff로 보고하는 것 자체는 문헌이 뒷받침하지 않으므로 증거 기록에 `bp_rp0`와 함께 남는다. ④ 거성의 [Fe/H] 의존은 작다(b3, b4, b5가 작음): GSP-Phot [M/H]가 없으면 0을 쓴다.

### 1.7 먼지 지도의 문서와 초록 (과제 허; `web-fetch` 보조 에이전트가 각 쪽에서 읽은 짧은 인용; 내가 쪽을 다시 읽지는 않았다)
| 사실 | 쪽 | 인용 |
|---|---|---|
| LS DR10 Tractor의 `ebv`는 SFD98이고 `mw_transmission_*`는 그 값에 DECam 계수를 곱한 것이다. **이 저장소의 `std_ebv`(= −2.5 log10(`mw_transmission_g`)/3.214)는 그래서 SFD98 E(B−V)다** | legacysurvey.org/dr10/catalogs | "Galactic extinction E(B-V) reddening from SFD98, used to compute the `mw_transmission_` columns"; "A / E(B-V) = 3.995, 3.214, 2.165, 1.592, 1.211, 1.064 for the DECam u, g, r, i, z, Y" (코드의 `R_DECAM_G = 3.214`와 같다) |
| SFD98에 Schlafly & Finkbeiner(2011)의 14 % 재보정은 LS 쪽에 **쓰이지 않는다**(계수만 DECam용으로 갱신) | 같은 쪽 | "The Galactic extinction values are derived from the SFD98 maps, but with updated coefficients" |
| SF11: SFD98의 14 % 재보정 | arXiv:1012.4804 초록 | "using the 14% recalibration of SFD first reported by S10 and confirmed in this work" |
| SFD98의 해상도·정확도(%)는 **초록에 없다** | arXiv:astro-ph/9710327 초록 | "with DIRBE-quality calibration and IRAS resolution" (수치는 이번에 원문 본문으로 확인하지 못했다) |
| Bayestar19(3차원): 하늘의 3/4 | arXiv:1905.02734, dustmaps | "covers the sky north of a declination of -30 degrees, out to a distance of several kiloparsecs" |
| Edenhofer 2024(3차원): 69 pc–1.25 kpc, 각해상도 최대 14′(Nside = 256); 전천 여부는 초록에 없다 | arXiv:2308.01295, dustmaps | "angular resolution of up to 14' (Nside = 256)"; "516 logarithmically spaced distance bins spanning 69 pc to 1250 pc" |
| Edenhofer 2023 데이터의 크기(**내가 Zenodo API로 직접 확인**) | zenodo.org/records/8187943 | `mean_and_std_healpix.fits` 3.25 GB, `mean_and_std_lbd.fits` 11.7 GB, `samples_healpix.fits` 19.5 GB |
| dustmaps 문서에는 내려받기 크기가 없다 | dustmaps.readthedocs.io | (찾지 못함) |
**의미**: ① 파이프라인의 `std_ebv`와 IRSA 먼지 서비스의 `refPixelValueSFD`는 **같은 지도의 같은 양**(SFD98 E(B−V))이라 보정 표본에 붙인 값이 생산 값과 같은 정의다. ② 3차원 지도는 한 장이 GB 단위라 저장소 안에 둘 수 없다. ③ SFD98의 해상도와 불확도는 이번에 원문으로 확인하지 못했다; 지도 해상도에 따른 정확도 손실은 우리 값에서 직접 쟀다(결과 README).

## 2. 요약만 본 것, 읽지 못한 것
* A&A 출판본(`aanda.org`는 403)과 arXiv 원고의 차이는 확인하지 않았다. Andrae 원고의 판은 v1, Lebzelter 2023은 v2, Vrard는 v1.
* Lebzelter+2018의 부록 B(Gaia DR2 LPV의 한계 K_s = 13.7, G_RP = 17.5, "G = 20까지 완전")는 에이전트의 요약만이다.
* Vrard 8절 식 7 이후와 표 4의 `EV` 열의 정의("0 미정, 1 확실한 RGB, 2 AGB 후보")는 에이전트의 요약만이다(원문 PDF의 같은 대목을 다시 확인할 것).
* Suh 2021의 IX–X절과 부록 표.
* **읽지 못한 문헌**: Fouesneau+2023(FLAME), Recio-Blanco+2023(GSP-Spec; 이 저장소는 보정식만 쓴다), Bessell & Brett 1988 / Collier Cameron 2007 같은 시차 없는 거성–왜성 구분(환산 고유운동·J−H 대 H−K), Marigo+2008·2017의 이론 광도, APOGEE DR17 원문. 이 중 시차 없는 구분은 변형(3.3절 후보)을 만들기 전에 읽어야 하며, 읽지 못하면 그 변형은 만들지 않는다.

## 3. 시험할 가설 (진단 측정 전에 정리; 예측은 `PREDICTIONS_GIANTS_2026-11-30.md`)
1. GSP-Phot 값의 **부재**는 걸러짐 조건(1.1)으로 설명된다: 광도 큰 차가운 거성은 (iii)(iv)에 더 잘 걸릴 수 있다. → 진단 D1.
2. logg < 2.2의 AGB 후보는 GSP-Phot의 검증 구간 밖이다(1.1). → 진단에서 logg 값의 분포.
3. 검증 도구가 RGB·AGB 정답 천체에 모으는 근거는 **시차·측광을 뺀다**. 실제 사용에서는 시차 S/N ≥ 5이면 CMD 길이 먼저 쓰이므로(기준 APOGEE 시험: III 재현율 99.4 %, 정밀도 95.9 %, `bright_metrics.json`) 이 검증의 적용 범위(coverage)는 실사용의 범위를 과소평가할 수 있다. → 진단 (P)와 (B)의 비교.
4. RGB/AGB를 가르는 근거는 Gaia 측광에도, WISE 색에도, 목록에도 없다(1.3–1.5). → `RED_GIANT` 유지.
