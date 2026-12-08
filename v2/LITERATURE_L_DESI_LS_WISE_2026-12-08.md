# 조사 L: 어두운 QSO(r 21–23)를 광학 grz + Legacy Surveys 강제 측광 unWISE W1·W2로 고르는 근거와 한계

작성일: 2026-12-08
요청: 연구방향 세션 (session_01UbDfvS7vj8Hhsyu6ABnmp3), 개선 후보 C10 근거 (배경: ccr-f5e362a7-736icf 2b6912c0, v2/REPORT_M2_POSTVERDICT_2026-12-09.md §6.8)
범위: arXiv 원문 PDF 본문 확인. 측정 데이터 내려받기 없음. 요청자가 기억한 서지는 모두 대조했습니다.
표기: ✔원문 = 원문 인용·표로 확인 / 계산 = 원문 수치로 계산 / 요약만 = 캡션·요약만 확인 / 미확인 = 찾지 못했거나 원문에 없음

---

## 0. 서지 확인 (요청자 기억 대조)

| 요청자 기억 | 확인 결과 |
|---|---|
| Yèche 외 2020, RNAAS (DESI QSO 표적) | ✔ "Preliminary Target Selection for the DESI Quasar (QSO) Sample", arXiv:2010.11280, RNAAS 4, 179 (2020). 입력은 Legacy Surveys DR8. |
| Chaussidon 외 2023, ApJ | ✔ "Target Selection and Validation of DESI Quasars", ApJ 944, 107 (2023), arXiv:2208.08511. |
| (추가) Lang, Hogg & Schlegel 2016 | ✔ "WISE photometry for 400 million SDSS sources", AJ 151, 36, arXiv:1410.7397. |
| (추가) Meisner, Lang & Schlegel 2016/2017 | ✔ "Full-depth coadds of the WISE and first-year NEOWISE-Reactivation images", arXiv:1603.05664 (full-depth coadd). |
| (추가) Schlafly, Meisner & Green 2019 unWISE | ✔ "The unWISE Catalog: Two Billion Infrared Sources from Five Years of WISE Imaging", arXiv:1901.03337. 요청자 기억의 "Schlafly 2019"는 이 논문입니다. LS 강제 측광과는 별개입니다. |
| Dey 외 2019 (LS 개요) | ✔ arXiv:1804.08657 (DESI Legacy Imaging Surveys overview). |
| Lupton, Gunn & Szalay 1999 (asinh) | ✔ arXiv:astro-ph/9903081, AJ 118, 1406. |
| Lyke 외 2020 (DR16Q) | ✔ arXiv:2007.09001. |
| Lang 2014 unWISE coadd | 미확인 (arXiv:1405.0308은 본문 확인하지 않음). |

---

## 1. DESI QSO 표적 선정 (Yèche 2020; Chaussidon 2023)

### 1-1. 입력: 플럭스 공간인가 — ✔(플럭스 결합), 음수 플럭스 처리는 미확인

- ✔ Chaussidon 2023 §3: 색을 플럭스 가중 결합으로 정의합니다. flux(grz) = [flux(g) + 0.8·flux(r) + 0.5·flux(z)] / 2.3, W는 flux(W) = 0.75·flux(W1) + 0.25·flux(W2). 즉 색 공간이 아니라 플럭스 공간의 선형 결합입니다.
- ✔ Yèche 2020 본문: 같은 결합 flux(W) = 0.75·flux(W1) + 0.25·flux(W2), flux(grz) = (flux(g) + 0.8·flux(r) + 0.5·flux(z)) / 2.3과 동일합니다.
- ✔ Yèche 2020: "We also impose a minimum signal-to-noise ratio in both WISE bands." (임계값 숫자는 원문에서 찾지 못함 — 미확인)
- ✔ Chaussidon 2023 §3: 두 밴드 플럭스의 가중 평균이라는 정의만 있고, **음수 플럭스나 저 S/N 플럭스를 어떻게 다루는지는 본문에 기술이 없습니다** (미확인).
- ✔ Yèche 2020: 주 RF는 "grzW1W2 colors and r-band magnitude"를 입력으로 씀 (RF 입력 플럭스 처리 세부는 미확인).

### 1-2. 등급 한계

- ✔ Yèche 2020: "we impose a depth limit of r = 22.7 (AB)", 그리고 r>17.5, grz>17.0 (grz는 플럭스 가중 평균) — "at brighter magnitudes, QSOs are rare and stars abundant".
- ✔ Chaussidon 2023: 최종 주 선택 "selects quasars in the magnitude range 16.5 < r < 23" (r_AB 상한 23.0, rAB 16.5–23.0).
- ✔ Chaussidon 2023: Ly-α 고적색편이용 확장 선택은 "22.7 < r < 23.5" (§ 확장 선택).

### 1-3. 표적 밀도

- ✔ Chaussidon 2023 초록: "With a 310 deg⁻² target density, the main selection allows DESI to select more than 200 deg⁻² quasars (including 60 deg⁻² quasars with z > 2.1)".
- ✔ Yèche 2020: 퀘이사 표적 예산 260 fibers deg⁻² (z<2.1 ≥120, z>2.1 ≥50 요구). 전 적색편이 RF는 245 deg⁻², 고적색편이(z>3.5) RF는 15 deg⁻².
- ✔ Yèche 2020: 광도함수(Palanque-Delabrouille 2016) 기반 예측 — RF 195 QSO deg⁻² (z>2.1: 60 deg⁻²), 색 컷 180 QSO deg⁻² (z>2.1: 48 deg⁻²). 완전도 보정 포함이라고 적혀 있음.
- ✔ Chaussidon 2023 §2(또는 §3) 인용: r<22.7 완전 표본 추정 — 190 QSO deg⁻² (z<2.1), 70 (z>2.1), PD2016 QLF 기반 (요청자 기억과 일치 확인).

### 1-4. 분광 확인 효율·완전도 (적색편이 구간별)

- ✔ Chaussidon 2023 §1 또는 목표 절: "Assuming a minimum efficiency of about 65%, the goal of DESI was to obtain the redshifts for 120 and 50 QSOs per deg² in the redshift ranges z < 2.1 and z > 2.1."
- ✔ Chaussidon 2023 초록/§: "the main selection allows DESI to select more than 200 deg⁻² quasars (including 60 deg⁻² with z > 2.1), exceeding the project requirements by 20%."
- ✔ Yèche 2020: "The RF selection performs better than color cuts, particularly at z > 2.1 or at faint magnitudes."
- 미확인: 적색편이 구간(z 2.2–3.5 포함)별 **분광 완전도 수치**는 텍스트 추출에서 찾지 못했습니다. 그림(Fig. 2·7 계열)에 있는 것으로 보이나 수치로 추출하지 않았습니다.

### 1-5. 별 오염률

- ✔ Chaussidon 2023 초록 (초심도 육안 분류, 16.5<r<23 주 선택): "the main selection consists of 71% quasars, 16% galaxies, 6% stars and 7% inconclusive spectra". 분광 표본 기준이며 면밀도 기준이 아닙니다.
- ✔ Chaussidon 2023 Fig. 6 옆 표 (밝기 구간 평균): 주 선택 70.3% QSO / 6.0% stars / 16.3% galaxies / 7.5% inconclusive; SV 선택(r<22.7) 33.5% / 11.9% / 39.8% / 14.8%. 밝기 구간별 분해는 미확인.
- ✔ Chaussidon 2023 §3: 별 차단 WISE 컷 "W1 < 22.3 and W2 < 22.3 ... particularly efficient at getting rid of stars in the Sagittarius Stream".
- ✔ Yèche 2020: 별 차단은 "a stricter W1 − W2 cut to sources near the stellar locus in g − r vs r − z" 및 "stellar morphology" 제한 (은하 약 10배 오염 방지).

---

## 2. LS 강제 측광 WISE의 깊이·S/N과 AllWISE 대비 이득

### 2-1. 기법 — ✔

- ✔ Lang, Hogg & Schlegel 2016 §1: "We perform photometry with The Tractor image modeling code, working on our 'unWISE' coadds ... The result is a measurement of the flux of each SDSS source in each WISE band." 소스 위치는 광학 목록에서 고정하고 WISE 플럭스만 맞춤.
- ✔ Dey et al. 2019 §(Legacy Surveys forced photometry): "the Legacy Surveys DR3–DR7 also include W1/W2 forced photometry light curves corresponding to all optically detected sources." 그리고 DESI 표적용 full-depth W1/W2 stack은 별도로 있다고 적혀 있음("required for DESI targeting").
- ✔ Meisner, Lang & Schlegel 2016 초록: "our full-depth AllWISE+NEOWISER coadds will be an important input for the Dark Energy Spectroscopic Instrument (DESI) selection of luminous red galaxy and quasar targets."

### 2-2. 깊이와 S/N — 일부 ✔, 핵심 수치 미확인

- ✔ Dey et al. 2019: DR1 unWISE 강제 측광(Lang 2014 coadd, 13개월 WISE)의 "5σ limiting magnitudes of 20.0 and 19.3 AB mag in W1 and W2". 이후 NEOWISE-R 추가로 더 깊어졌다고 명시 (Meisner 2017a,b 인용).
- ✔ Schlafly et al. 2019 초록: unWISE 카탈로그는 "detects sources at 5σ roughly 0.7 magnitudes fainter than the AllWISE catalog" (AllWISE 대비 약 0.7 mag 깊음).
- ✔ Lang et al. 2016 §1: "Many sources have little flux in the WISE bands, so often the measurements we report are consistent with zero. However, for many sources we get three- or four-sigma measurements; these sources would not be reported by the WISE pipeline and will not appear in the WISE catalog."
- ✔ Lang et al. 2016 §서론: 정밀 측정은 SDSS 위치 고정 덕에 WISE 파이프라인 대비 "consistent set of sources between SDSS and WISE" 및 blended 소스의 정확도 개선.
- 미확인: **r 21–23 QSO에서 W1·W2가 유의하게 검출되는 비율**은 찾지 못했습니다(그림·표 수치로 추출하지 않음). DR8/DR9 point-source 5σ WISE 깊이 수치도 본문에서 확인하지 못했습니다.
- 계산 가정 없음(원문 수치만).

### 2-3. AllWISE 대비 이득 — ✔(정성)

- ✔ Schlafly 2019: "relative to AllWISE, unWISE doubles the number of galaxies detected" (초록/§서론 수준; 정확한 문장은 본문 대조 필요).
- ✔ Lang 2016: 강제 측광은 "small-signal measurements can be used in stacking analyses" — 즉 AllWISE 카탈로그에 없는 약한 신호를 쓸 수 있음.

---

## 3. 저 S/N 적외선 색 사용 시 편향 (양수 플럭스만 쓰면 생기는 선택, asinh/플럭스비 관행)

- ✔ Lupton, Gunn & Szalay 1999 초록: "For objects detected at signal-to-noise ratios of greater than about five, our modified definition is essentially identical to the traditional one; for fainter objects (including those with a formally negative flux) our definition is well behaved, tending to a definite value with finite error."
- ✔ Lupton 1999 §3: softening b ≈ 1.042σ (b = √(aσ) 최적), "b is approximately equal to the noise in the flux." 즉 기본 b는 잡음 한 개 수준. ✔ "If the error in its measured flux is 1σ, the error in µ is ±0.52."
- ✔ Lang et al. 2016: 저 S/N 플럭스가 0 근처에 흩어짐 — 따라서 **양수 플럭스로만 색을 만들면 신호가 약한 천체가 체계적으로 빠집니다** (정성 추론; 원문은 "consistent with zero"까지만 적음).
- ✔ Yèche 2020: 최소 WISE S/N 요구 → 적외선 색을 쓰는 표적 선택에서 실제로 쓰는 선택 효과.
- 미확인: 양수만 쓸 때의 **정량 편향 크기**(완전도 감소율, 색 편향 크기)는 이 세 문헌에서 찾지 못했습니다.
- 미확인: DESI 표적이 flux(W)를 음수 허용으로 쓰는지 여부 (Chaussidon 2023 본문에 기술 없음).

요약: asinh는 음수 플럭스를 정의할 수 있게 하는 문헌 근거(✔)이고, DESI 표적 선정이 그 방식을 쓴다는 원문은 찾지 못했습니다(미확인). "플럭스 공간 + 최소 S/N" 조합이 현재 관행입니다(✔).

---

## 4. z < 1의 숙주가 보이는 AGN을 "QSO"로 셀지 (표적 선정·카탈로그 관행)

- ✔ Yèche 2020: "We restrict both selections to objects with stellar morphology, to avoid an almost 10-fold contamination by galaxies."
- ✔ Chaussidon 2023 (§2 인용): 퀘이사는 "point-like morphology"로 선택; 점원 조건 PSF 한정이 표적 선택의 기본.
- ✔ Chaussidon 2023 (BGS 논문 arXiv:2208.08512, 요청자 확인 대상 아님): DESI는 저적색편이 AGN을 별도 "BGS AGN" 표본으로 둡니다("a smaller low-z quasar sample (BGS AGN)"). 즉 퀘이사 주 표적과 분리되어 있습니다.
- ✔ Lyke et al. 2020 (DR16Q): "The SDSS Quasar Catalog: DR16Q" 분류는 파이프라인 및 육안 검사에 따른 **분류 절차**로 정의됩니다. 예: "the object was classified as a quasar"; "quasar-only catalog is estimated to be 99.8% complete with 0.3%–1.3% contamination" (✔). DR16Q의 "superset"은 eBOSS가 퀘이사로 표적화한 모든 천체 1,440,615 관측입니다 (✔).
- 미확인: DR16Q의 **명시적 광도·선폭 기준**(예: L_bol 또는 FWHM 임계값)은 텍스트 검색에서 찾지 못했습니다. 정의 조항을 따로 확인해야 합니다.
- 미확인: "z<1 호스트 AGN을 QSO로 셀지"에 대한 DR16Q 절 번호 수준의 명시 정책은 찾지 못했습니다.

---

## 요약표

| 질문 | 결과 |
|---|---|
| 1-1 입력 (플럭스 공간) | ✔ 플럭스 가중 결합 정의 (Chaussidon §3, Yèche §2) |
| 1-1 음수·저 S/N 처리 | 미확인 (Chaussidon에 기술 없음; Yèche는 WISE 두 밴드 최소 S/N만 명시) |
| 1-2 등급 한계 | ✔ r 16.5–23 (주), r≤22.7 (Yèche 2020 DR8 기준), grz>17 & r>17.5 (Yèche) |
| 1-3 표적 밀도 | ✔ 310 deg⁻² (주), >200 QSO deg⁻², z>2.1 60 deg⁻², RF 예측 195 deg⁻² (Yèche) |
| 1-4 분광 효율·완전도 (적색편이별) | 일부 ✔ (65% 최소 효율 목표), 구간별 수치 미확인 (그림) |
| 1-5 별 오염률 | ✔ 육안 분류 6% stars (분광 표본, 면밀도 아님) |
| 2-1 강제 측광 기법 | ✔ Lang 2016, Dey 2019, Meisner 2016 |
| 2-2 깊이·S/N (r 21–23에서 W 검출 비율) | 부분 ✔ (DR1 5σ 20.0/19.3 AB; unWISE 0.7 mag 깊음), 검출 비율 미확인 |
| 2-3 AllWISE 대비 이득 | ✔ 정성 (0.7 mag, 3–4σ 측정 가능) |
| 3 저 S/N 편향 | ✔ asinh 근거 (Lupton), 정량 편향 미확인 |
| 4 z<1 AGN 정책 | 부분 ✔ (point-like/stellar morphology, BGS AGN 분리), DR16Q 명시 기준 미확인 |

---

## 미확인 항목 (정직 표기)

1. 음수·저 S/N WISE 플럭스를 DESI 표적 선정에서 어떻게 처리했는지 (Chaussidon 2023 본문에 없음).
2. 적색편이 구간별(z 2.2–3.5 포함) 분광 완전도 수치 (그림뿐).
3. r 21–23 QSO에서 W1·W2 유의 검출 비율, LS DR8/DR9 point-source WISE 5σ 깊이 (본문 추출 못함).
4. 양수 플럭스만 쓸 때의 정량 편향 크기.
5. DR16Q 퀘이사 정의의 명시적 광도·선폭 기준.
6. Lang 2014 unWISE coadd 본문 (arXiv:1405.0308).

---

## 설계상 판단 (요청자 저장소 대조 관련)

- 요청자가 말한 `02_integrate_objects.py`의 "AllWISE 행이 있을 때만 값 교체" 규칙은 이 문헌들로 판단할 수 없습니다. 문헌은 "강제 측광이 더 깊고 일관된 소스 집합을 준다"(✔)까지만 뒷받침하고, 교체 정책의 옳고 그름은 저장소 쪽 검증이 필요합니다.
- "2.49.0에서 교체를 채택하지 않음"의 판단 근거는 이 조사 범위 밖입니다.
