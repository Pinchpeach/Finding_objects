# 조사 K: 퀘이사 면밀도 등급 함수, 분광된 별, 적색편이별 완전도, 작동점 비교 방법

작성일: 2026-12-08
요청: 연구 방향 세션 (session_01UbDfvS7vj8Hhsyu6ABnmp3), 요청 K-1 > K-2 > K-3 > K-4 (마감 2026-12-09 03:00Z)
범위: 논문 원문(arXiv PDF·HTML 본문)을 내려받아 확인했습니다. 측정 데이터 내려받기 없음.
표기: ✔원문 = 원문 인용·표 수치로 확인 / 계산 = 원문 수치로 직접 계산(계산식 표기) / 요약만 = 원문 요약·그림 캡션만 확인 / ✗미확인 = 찾지 못했거나 원문 텍스트에 수치가 없음

---

## 먼저 이해한 내용

- K-1: 퀘이사 면밀도의 등급 함수를 원문 수치로 찾고, 그 값을 영역 면밀도와 견줄 수 있게 등급 체계·누적 여부·완전도 보정·적색편이 범위를 함께 적습니다.
- K-2: SDSS(BOSS·eBOSS 포함) 퀘이사 표적에서 r>20 또는 G>20인 별이 분광된 경로와, 별이 차지하는 몫의 원문 수치를 찾습니다.
- K-3: 색·운동 선택의 적색편이별 완전도, 특히 z≈2.5–3.5에서 별 궤적과 겹치는지를 찾습니다.
- K-4: 이진 후보 목록과 확률 분류기를 같은 거짓 양성률(또는 같은 작동점)에서 비교한 방법론 문헌이 있는지 찾습니다.

---

## K-1. 퀘이사 면밀도의 등급 함수 (G 19–21, r 20–23)

### 1-1. Richards et al. 2006, SDSS DR3 퀘이사 계수 (i 밴드, 통계 표본) — ✔

출처: Richards et al. 2006, AJ 131, 2766 (arXiv:astro-ph/0601434), §4 Number counts와 Table 2·3.
- 등급 체계: SDSS i (AB), 표본 자체는 i≈15–19.1 (z<3) 및 i≤20.2 (z>3). ✔ 초록 원문: "The sample extends from i = 15 to i = 19.1 at z ≲ 3 and to i = 20.2 for z ≳ 3."
- 누적 여부: Table 2·3은 N(i)(0.25 mag당, deg⁻²) 와 N(<i)(누적, deg⁻²) 둘 다 제공. ✔ 표 캡션 원문.
- 완전도 보정: 표 열 NQ(관측), NQ cor(선택 효과 보정). 0.3<z<2.2에서는 보정이 "negligible"이라고 적혀 있음. ✔
- 면적: 유효 면적 1622 deg² (분광 완전도 77.4%, i<19.1 기준). ✔
- 원문 수치:
  - Table 2 (0.3<z<2.2), i 열: N(<i) = 7.90 deg⁻² at i=19.225 (N(i)=2.62 per 0.25 mag), N(<i) = 5.28 at i=18.975. ✔ (i 19.475 이상은 원문 표 텍스트에서 "..." 로 생략)
  - Table 3 (3<z<5), i 열: N(<i) = 0.49 deg⁻² at i=19.325; N(<i) = 0.99 at i=19.825; N(<i) = 1.37 at i=20.075 (N(i)=0.38 per 0.25 mag). ✔
  - 계산: 3<z<5 구간에서 i 19.3–20.1 누적 증가분 = 1.37 − 0.49 = 0.88 deg⁻² (계산). 
- 한계: 이 표는 i 밴드, z 구간으로 나뉜 값입니다. G 19–21이나 r 20–23에 직접 대응하지 않고, 두 밴드 사이 변환은 원문에 없습니다. 0.3<z<2.2 표는 전 적색편이 면밀도가 아닙니다.

### 1-2. Quaia (Storey-Fisher et al. 2024, arXiv:2306.17749) — G 밴드, 면밀도 ✔(일부)

출처: Storey-Fisher et al. 2024, §IV (Properties of the catalog), Table IV.3, Fig. IV.1 캡션.
- 등급 체계: Gaia G. 카탈로그 두 버전: "755,850 (1,295,502) quasar candidates with [G 기준]" — 원문 수식(G 상한)은 HTML에서 깨져 있어 **상한 값 20.0 / 20.5는 이전 M2 노트의 확인값을 따랐습니다** (✗ 이번 조사에서 원문 수식 직접 확인 못함).
- 누적 여부: 두 카탈로그는 G 상한 이하 누적 개수. 구간 개수는 Fig. IV.1 (그림, 수치 없음).
- 완전도 보정: 원문 "a model of Quaia's selection function on sky positions" 있음(✔). 밝기·색 선택 효과의 정량화는 CatNorth가 "not quantified"라고 짚음(✔, CatNorth §1). 등급 구간별 완전도 보정 계수는 ✗미확인.
- 면적·밀도: Table IV.3 원문 열 — Quaia 1,234,715 개, sky fraction 0.73, mean density 40.78 deg⁻², 나머지 면적 30,277.52 deg². ✔ 
  - 계산: 1,295,502 / 30,277.52 ≈ 42.8 deg⁻², 755,850 / 30,277.52 ≈ 25.0 deg⁻² (계산; 면적 30,277.52 deg²를 같은 기준으로 가정). Table IV.3의 1,234,715 행은 "reliable redshift" 하위 표본일 가능성이 있어(표 캡션 "limited to sources with reliable redshifts"는 ✔) 1,295,502와 직접 같은 집합이 아닙니다(✗미확인).
- 적색편이 범위: median redshift 값은 HTML에서 수식이 깨져 확인 못함(✗미확인).

### 1-3. CatNorth (Fu et al. 2024, arXiv:2310.12704) — 면밀도 분포 ✔(요약)

- ✔ 원문: "The CatNorth catalog contains 1,545,514 sources at [G …]" (등급 상한은 수식 깨짐 ✗미확인).
- ✔ 원문: "The highest sky density of CatNorth is 139.40 deg⁻², and the median density is 61.96 deg⁻²" (Figure 12 주변 텍스트).
- 누적 여부·구간: ✗미확인(그림 12 캡션 기준 공간 밀도 맵).

### 1-4. Gaia DR3 QSO 후보 (Gaia Collaboration 2023, arXiv:2206.05681; Delchambre et al. 2023, arXiv:2206.06710) — 전체 밀도 ✔(계산)

- ✔ Gaia DR3 extragalactic 원문 결론: "a high completeness, but low purity (50–70%), set of 6.6 million candidate quasars and 4.8 million candidate galaxies. We provide queries that select purer sub-samples of these containing 1.9 million probable quasars".
- ✔ Quaia 원문: "contains 6,649,162 sources"; purer subset 1,942,825 (estimated purity 95%).
- 계산: 6,649,162 / 41,253 deg² ≈ 161 deg⁻², 1,942,825 / 41,253 ≈ 47 deg⁻² (전천 평균, 은하면 마스크·면적 보정 없음 ✗ 계산 가정).
- ✗미확인: Gaia DR3 qso_candidates의 G 19–21 구간별 개수(원문 본문에 구간표 없음).

### 1-5. Shu et al. 2019 (arXiv:1909.02010) — AGN 후보 면밀도 ✔(계산/원문)

- ✔ 원문: "The C75 (R85) catalogue contains 2,734,464 (2,182,193) AGN candidates across the effective 36,000 deg² sky".
- 계산: 2,734,464 / 36,000 ≈ 76 deg⁻² (AGN 후보, 퀘이사만 아님, 등급 구간 없음).
- ✔ 원문: "the AGN number density in the Gaia-unWISE sample is ∼100 deg⁻² in the Boötes field" (G_peak≈20.1, G99≈21.2 영역, 국지 값).

### 1-6. DESI 주 표적 (Chaussidon et al. 2023, arXiv:2208.08511) — r 16.5–23 ✔

- ✔ 원문: "With a 310 deg⁻² target density, the main selection allows DESI to select more than 200 deg⁻² quasars (including 60 deg⁻² quasars with z > 2.1)". 선택 범위: "16.5 < r < 23" (✔, §3) — r 밝기 구간별 표적 밀도는 Fig. 6 ("Target densities as a function of the r magnitude") 캡션만 확인, 수치는 ✗미확인.

### 1-7. BOSS 퀘이사 표적 (Ross et al. 2012, arXiv:1105.0606) — 면밀도 ✔

- ✔ 원문: "Our mean z > 2.2 quasar surface density was 15.46 z > 2.20 quasar deg⁻², with a global efficiency of 26.0%." 
- ✔ 원문: CORE 20 targets deg⁻², 선택 효율 "just over 50%" (10 z>2.20 quasar deg⁻²).

### K-1 정리

| 자료 | 밴드 | 등급 구간 | 누적/구간 | 완전도 보정 | 적색편이 | 면밀도 |
|---|---|---|---|---|---|---|
| Richards+2006 (Table 2) | i | 15–19.2 | 누적 N(<i) 및 구간 N(i) | 0.3<z<2.2에서 보정 무시 가능 | 0.3–2.2 | N(<i=19.2)=7.90 deg⁻² ✔ |
| Richards+2006 (Table 3) | i | 17–20.1 | 누적·구간 | NQ cor 제공 | 3–5 | N(<i=20.1)=1.37 deg⁻² ✔ |
| Quaia (Storey-Fisher+2024) | G | G 상한 (20.0, 20.5 확인값) | 누적 (두 버전) | 선택함수 지도(sky) | median z ✗ | 25.0 / 42.8 deg⁻² (계산) |
| CatNorth (Fu+2024) | G (상한 수식 깨짐) | — | — | "not quantified" 보고 | — | median 61.96 deg⁻² ✔ |
| Gaia DR3 candidates | G (구간표 없음) | — | — | 중간 완전도 | — | ≈161 deg⁻² (6.65M 전천 평균, 계산) |
| DESI 주 표적 | r 16.5–23 | 전 구간 | 총계 | 미확인 | — | 310 target deg⁻², >200 QSO deg⁻² ✔ |
| BOSS (Ross+2012) | g/r (표 없음) | — | 총계 | 효율 26% | z>2.2 | 15.46 deg⁻² ✔ |

✗미확인 (K-1 핵심): **G 19–21 구간별 퀘이사 면밀도**와 **r 20–23 구간별 면밀도**를 한 문헌에서 완전도 보정 포함으로 준 원문은 찾지 못했습니다. 다음 확인 후보는 Quaia Fig. IV.1의 G 분포(수치 추출 필요)와 DESI Fig. 6의 r 밝기별 표적 밀도(수치 추출 필요)입니다.

---

## K-2. SDSS/BOSS 퀘이사 표적의 별 (r>20 또는 G>20)

### 2-1. 표적 선택 경로 — ✔ 원문

- ✔ Ross et al. 2012 (§ 표적 선택): BOSS 퀘이사 표적 등급 상한은 "g ≤ 22.0 or r ≤ 21.85"입니다(원문 확인, 절 번호 미확인). "a bright limit of i > 17.8 was set to reduce stellar contamination at the bright end." 밝은 쪽 별 차단은 등급 하한 설정으로 처리.
- ✔ Ross et al. 2012: 단일 시기 SDSS 영상의 XDQSO 목록에서 "the deeper Stripe 82 photometry eliminates many noisy stellar contaminants in the single-epoch XDQSO target list". 즉 깊은 측광 영역에서 잡음성 별 오염이 줄어든다고 명시 (정량 없음).
- ✔ Richards et al. 2006 §1 (서론, p.5): "2.7 and 3.5 have colors very close to those of normal stars ... which greatly decreases the efficiency and completeness of the quasar sample in the vicinity of these redshifts." (K-3과 연결)
- ✔ DESI(Chaussidon 2023 §3): "to reject stars, we apply a cut on the (WISE) magnitudes (W1 < 22.3 and W2 < 22.3)". 별 차단 수단으로 적외선 등급 사용.

### 2-2. 별이 차지하는 몫 (원문 수치) — ✔(DESI 한정), ✗(SDSS r>20 수치)

- ✔ Chaussidon et al. 2023 초록/§: "Visual selection of ultra-deep observations indicates that the main selection consists of 71% quasars, 16% galaxies, 6% stars and 7% inconclusive spectra." (16.5 < r < 23 주 표적 중 초심도 관측 육안 분류; 별 비율은 **분광 표본 기준**이며 면밀도 기준이 아님)
- ✔ 같은 논문 Fig. 6 캡션 옆 표(본문 인용): 주 선택(r 밝기별) "70.3% QSOs, 6.0% stars, 16.3% galaxies, 7.5% inconclusive"; SV 선택(r<22.7) "33.5%, 11.9%, 39.8%, 14.8%". 이 두 행은 밝기 구간 전체 평균이며, r 20–23 구간만 떼어 낸 값은 ✗미확인.
- ✗미확인: SDSS/BOSS 분광 표본 중 r>20 또는 G>20인 별의 **개수나 비율**을 준 원문은 Ross 2012·Richards 2006 본문에서 찾지 못했습니다.
- 참고(미검증 단서): 검색 요약에서 "2405.01340 재평가가 G≥20에서 순도를 20%→62%로 올린다"는 내용이 보였으나, 원문을 열어 확인하지 않았습니다 (✗미확인).

### K-2 정리

별이 분광 퀘이사 표적에 들어가는 경로는 (1) 색이 별 궤적과 겹치는 적색편이 구간(✔ Richards §2, Ross 초록), (2) 얕은 측광에서 잡음성 별(✔ Ross §), (3) 적외선 차단이 불완전한 경우(✔ DESI §3)입니다. 다만 r>20·G>20 별의 **정량 몫**은 SDSS/BOSS 원문에서 찾지 못했습니다. "별 표본이 하늘의 별을 대표하지 않는다"는 주장의 원문 근거로는 쓸 수 있으나, 크기는 ✗미확인입니다.

---

## K-3. 색·운동 선택의 적색편이별 완전도 (z≈2.5–3.5, 별 궤적 겹침)

### 3-1. 별 궤적과의 겹침 — ✔ 원문

- ✔ Richards et al. 2006 §2 (위 인용): z≈2.7–3.5의 퀘이사는 색이 일반 별과 매우 가까워 효율과 완전도를 떨어뜨린다.
- ✔ Ross et al. 2012 서론: "One of the biggest challenges in achieving this goal is an efficient target selection algorithm for quasars in the redshift range 2.2 < z < 3.5, where their colors tend to overlap those of the far more numerous stars."
- ✔ Ross et al. 2012 원문: "Our current algorithms select an average of 15 z > 2.20 quasars deg⁻² from 40 targets deg⁻² using single-epoch SDSS imaging." (위 1-7과 동일 출처)

### 3-2. 공식 완전도 수치 (CatNorth·Quaia·Shu+2019)

- ✔ Shu et al. 2019 (§ 초록): C75 완전도 75%, "≈90% at Gaia G ≤ 20 mag"; R85 신뢰도 85%. 적색편이별 완전도 수치는 원문 텍스트에 없음(Figure 6은 G 등급 임계값별 완전도; 그림 수치 ✗미확인).
- ✔ CatNorth (Fu et al. 2024) §7.2 원문: "The CatNorth catalog is also more complete in the low-redshift and red regimes in comparison to DR16Q." 정성적 비교. 적색편이별 완전도 수치는 ✗미확인.
- ✔ CatNorth 원문: 순도 "∼90%" (alttext 원문 확인). 완전도는 "high completeness"라고만 적혀 있음.
- ✔ Quaia (Storey-Fisher 2024): Gaia DR3 후보 전체는 "estimated purity of 52%" (Gaia 측 추정치), "purer" 부분집합은 95%. 적색편이별 완전도 없음(✗미확인).
- ✔ Delchambre et al. 2023 Table (Combmod, 검증 표본): quasar 완전도 0.916 / 순도 0.240; |sin b|>0.2에서 0.935 / 0.412 (✔ 표 원문 확인). 적색편이별 값은 원문에 없음 (✗미확인). 같은 표에서 "physical binary star" 완전도 0.002 (✔ 원문 표).

### K-3 정리

z≈2.5–3.5 구간의 별 궤적 겹침은 Richards 2006과 Ross 2012가 명시합니다(✔). 그러나 **적색편이별 완전도 수치**는 세 문헌 모두 본문 텍스트에서 찾지 못했습니다(✗미확인). Shu+2019 Figure 6, Ross 2012 Figure 14 (Stripe 82 적색편이별 완전도, 캡션 ✔)에 그림으로만 있으므로, 수치를 쓰려면 그림 데이터를 추출해야 합니다.

---

## K-4. 이진 후보 목록과 확률 분류기의 작동점 맞춤 (같은 거짓 양성률에서의 완전도)

- ✔ Lenz et al. (arXiv:2408.12770, "An automated method for finding the most distant quasars"), §2.3: "ROC curves and AUC summaries have been used across astronomy, and represent a better way to characterise high-redshift quasar selection methods." 그러나 "A more subtle metric than the ROC curve and the AUC is hence needed in this situation" (오염원이 압도적일 때 AUC가 실제 성능을 가린다는 취지, §2.3.2). 이 논문은 F_β 측도(β>1, 재현율 우선)를 제안합니다. 
- ✔ Lenz et al.: 전통적 선택은 "somewhat arbitrary choices of magnitude and colour cuts", 확률 방법에서도 "a choice required to set the minimum quasar probability" 있음. 즉 작동점을 정하는 문제를 명시합니다.
- ✔ Gaia DR3 Delchambre et al. 2023 (위 K-3): 분류기 성능을 완전도·순도 쌍으로 보고하며, 같은 거짓 양성률 고정 비교는 하지 않음.
- ✗미확인/찾지 못함: "같은 거짓 양성률(또는 같은 완전도)에서 이진 후보 목록과 확률 분류기를 직접 견준 천문 분류 문헌"은 이번 검색에서 찾지 못했습니다. 가장 가까운 것은 위 Lenz et al.의 방법론 논의입니다.
- 참고: Delchambre 표의 "physical binary star" 완전도 0.002는 Gaia DSC 검증 표본에서 이진 클래스 재현율이 매우 낮다는 원문 수치이므로, 이진 후보 목록과 분류기를 견줄 때 기준이 됩니다.

---

## 미확인 목록 (정직 표기)

1. G 19–21 및 r 20–23 구간별 퀘이사 면밀도 (완전도 보정 포함)의 원문 수치 — 찾지 못함. Quaia Fig. IV.1, DESI Fig. 6 수치 추출이 필요합니다.
2. Quaia 등급 상한 수식(20.0 / 20.5) 원문 직접 확인 — HTML 수식 깨짐. M2 노트 확인값 사용.
3. SDSS/BOSS 분광 표본 중 r>20 또는 G>20 별의 개수·비율 — 찾지 못함.
4. 적색편이별(z 2.5–3.5) 완전도 수치 — 세 공식 문헌 모두 본문 텍스트에 없음 (그림뿐).
5. 같은 거짓 양성률에서 이진 후보와 분류기를 견준 문헌 — 찾지 못함.
6. 검색 요약 단서(2405.01340의 G≥20 순도 20%→62%) — 원문 미확인.

## 설계상 판단 (수치 해석)

- 면밀도 계산에서 면적·완전도 보정 기준이 문헌마다 다릅니다(Richards: 분광 완전도 보정 후 i 밴드, Quaia: 선택함수 지도, DESI: 표적 밀도). 그래서 이 노트는 세 기준을 한 표 안에서 직접 합치지 않았습니다.
- 계산값(25.0 / 42.8 / 161 / 76 deg⁻²)은 모두 면적 가정이 들어간 값입니다. 영역 면밀도와 비교할 때는 같은 면적 기준을 써야 합니다.
