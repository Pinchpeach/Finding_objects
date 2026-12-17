# 문헌 조사 Q′: VVDS 최종 공개와 PD16 계수, 개수 대조 선례 (2026-12-17)

요청 세션: `session_01UbDfvS7vj8Hhsyu6ABnmp3` (연구 방향 세션, 조사 요청 Q′)
범위: 문헌·문서만. vizier.* 질의 호스트와 천문 아카이브 질의는 열지 않음(VizieR 표 번호·FITS 열 확인 ✗, 아카이브 조회 금지 조건). 문헌 PDF는 arXiv에서만 받음. 외부 요청에 사용자 이름·이메일·프로젝트명을 넣지 않음.

표기: **✔원문** (PDF 본문에서 확인) / **✔초록** / **2차** (검색 요약 또는 다른 논문 인용) / **✗미확인**

---

## 0. 정정 (이전 노트 Q, 2026-12-17)

- `v2/LITERATURE_Q_PURITY_TRUTH_2026-12-17.md` Q4 표의 "PD16 차등 계수 ✔원문(변광 선택, deg⁻² mag⁻¹)"은 **관측 계수가 아니라 PD16 Table 7의 PLE+LEDE 모형 예측값**이다. 이번 확인으로 84.9·135.5·22.0·42.0·57.4는 Table 7 행을 합산해 재현되었다 (아래 Q′2 §2-2).
- `v2/LITERATURE_N_STAR_QSO_RATIO_2026-12-10.md`는 이미 "모델 예측, 관측 r 계수 아님"이라고 적고 있어 정정이 필요 없다.
- 이 정정은 Q 노트에 한 줄로 반영한다.

---

## 1. Q′1. VVDS 최종 공개 (Le Fèvre+2013, arXiv:1307.0545)

### 1-a. 영역·면적·등급 한계 (✔원문, Table 3 및 §2)

| 영역 | 중심 (α, δ) | (b, l) | 유효 면적 | 등급 한계 | 조사 |
|---|---|---|---|---|---|
| 1003+01 | 10h03m00s, +01°30′00″ | (42.6°, 237.8°) | 1.9 deg² | 17.5 ≤ I_AB ≤ 22.5 | Wide |
| 1400+05 | 14h00m00s, +05°00′00″ | (62.5°, 342.4°) | 2.2 deg² | 17.5 ≤ I_AB ≤ 22.5 | Wide |
| 2217+00 | 22h17m50.4s, +00°24′00″ | (−44.0°, 63.3°) | 4.0 deg² | 17.5 ≤ I_AB ≤ 22.5 | Wide |
| 0226−04 | 02h26m00s, −04°30′00″ | (−58.0°, −172.0°) | 0.61 deg² | 17.5 ≤ I_AB ≤ 24 (Deep) | Deep (Wide 부분 포함) |
| ECDFS | 03h32m28s, −27°48′30″ | (−54.5°, 223.5°) | 0.13 deg² | 17.5 ≤ I_AB ≤ 24 (Deep) | Deep |
| 0226−04 UD | 02h26m28.8s, −04°23′06″ | (58.0°, −172.0°) | 512 arcmin² ≈ 0.142 deg² | 23 ≤ i_AB ≤ 24.75 | Ultra-Deep |

- Wide 합계 "covers 8.7 deg² in five fields (0226-04, 1003+01, 1400+05, 2217+00, ECDFS)" (✔원문 §2). 세 Wide 장 면적 합은 1.9+2.2+4.0 = 8.1 deg²이고 나머지 0.6은 Deep 장 안의 Wide 부분으로 보이나 **✗ 분해 미확인**.
- Deep 합계 0.74 deg² ("11,486 galaxy redshifts in 0.74 deg²", ✔원문).
- 주의: Wide 등급 한계 I_AB ≤ 22.5 (원문 Table 1). 요청하신 "Wide I<22.5" 확인됨.

### 1-b. 표적 추출률과 등급·형태 무관성, 유형별 성공률

- Target Sampling Rate 정의 (✔원문 §5.2): TSR = N_target / N_phot^parent. 원문: "As the VVDS is purely magnitude selected, the first sampling to consider is the fraction of objects targeted … as a function of i-band magnitude. We call this the Target Sampling Rate … This ratio does not depend on the magnitude of the sources, as the VVDS tar-…" (문장 잘림; 취지는 등급과 무관하게 같은 비율로 표적을 뽑는다는 것).
- Photometric Sampling Rate (PSR)와 Spectroscopic Sampling Rate (SSR)는 등급 함수 그림(Fig. 9, Fig. 12)으로 제시. 수치 표 ✗.
- 별 선택: "This results from the deliberate absence of photometric star-galaxy separation ahead of the spectroscopic observations to avoid removing compact extragalactic objects. While galactic stars represent a high 34% fraction of the wide survey, they represent only 8.2% and 3.2% of deep and Ultra-Deep samples" (✔원문 §6.2 부근).
- **요청 (d) 질문 "별 선택을 하지 않는다가 Wide에도 해당하는가"**: ✔원문으로 답하면 예. "purely magnitude-limited" 설계는 Wide·Deep·UD 모두에 적용되며, 별 34%가 Wide 샘플에 들어 있다 (§2, §6.2).
- 유형별 분광 성공률 (별, 넓은 선 AGN, 은하): 표로 제시된 것은 **flag 확률**뿐이다 (아래 1-c). 유형별 성공률 표 ✗.
- flag 확률의 실측치 (✔원문 §3.4): flag 1: 48%, flag 2: 84%, flag 3: 98%, flag 4: 100%, flag 9: 72% (맞을 확률).

### 1-c. 적색편이 품질 표지 (zflag)

- 정의 (✔원문 §3.4, 원문 목록): "4: 100% probability to be correct; 3: 95–100%; 2: 75–85%; 1: 50–75%; 0: No redshift could be assigned; 9: spectrum with a single emission line."
- 실측 확률(위 1-b)은 정의 범위와 어긋난다: flag 1은 정의 50–75% vs 실측 48%. 원문에 두 값이 모두 있어 **둘 다 인용**해야 한다.
- AGN·별을 가리는 표지 값: **✗ 미확인**. 원문 Table 1에 AGN 열(Wide 304, Deep 115, UD 3, 합 422)이 있으나 개별 객체의 AGN 표지 비트는 추출하지 못함. Ultra-Deep에만 flag 1.5가 추가되었다는 문장이 있음 (✔원문, 정확한 의미 ✗).
- 별 분류 표지: 별은 zflag 체계와 별도로 "Galactic stars with an observed spectrum" 12,430으로 집계 (✔원문).

### 1-d. 영역별·등급 칸별 별·type-I AGN 수

- 전체: 은하 34,594, type-I AGN 422, 별 12,430 (✔원문 §1·§6).
- 영역별 AGN: Wide 304, Deep 115, UD 3 (✔원문 Table 1, 합 422 일치).
- 영역별 별 비율: Wide 34%, Deep 8.2%, UD 3.2% (✔원문).
- 산술 점검 (계산값): 0.34×25,805 + 0.082×11,486 + 0.032×938 ≈ 8,774 + 942 + 30 ≈ 9,746 ≠ 12,430. 분모(샘플 정의)가 다를 가능성이 있으나 **원인 ✗ 미확인**.
- 등급 칸별 별·AGN 수: 표·그림에서 추출하지 못함 (✗). 원문 그림 위치 확인 필요.

### 1-e. 공개 자료 위치와 열

- 위치: "redshift sample is available at http://cesam.lam.fr/vvds" (✔원문, 서론 부근). 원문 데이터 절 "The main parameters available on the database" 목록 (✔원문):
  - 식별자 (IAU 표기), α₂₀₀₀, δ₂₀₀₀
  - 광대역 측광 u′grizJHKs
  - 분광 적색편이, 분광 적색편이 신뢰 표지
  - 측광 적색편이
  - TSR, SSR, PSR 가중치
  - 분광·측광 마스크 (영역 파일)
  - 스펙트럼 및 썸네일 (FITS 다운로드)
- 별 스펙트럼과 측광: "The photometric data and spectra of 12,430 Galactic stars are …" (✔원문, 공개 목록에 포함됨 여부는 ✗ 미확인 — 문장이 잘림).
- **VizieR 표 번호: 이 논문 본문에 명시 없음 (✗). VizieR는 열지 않았으므로 번호 확인 불가.**

### 1-f. DESI Legacy Surveys DR10 grz 영역 포함 여부 (문헌·좌표로 판단; 아카이브 열지 않음)

- 좌표 판단: 여섯 장의 δ는 −27.8° ~ +5.0°로 모두 DR10 설명의 남측 분할 기준(δ ≤ 32.375°, 2차 검색 요약: "DR10's 'southern' footprint is defined as Dec ≤ 32.375°, and DR10 adds new DECam imaging there") 아래에 있다. 따라서 **좌표상 DECam 남측(grz 포함 가능) 영역**이다.
- 같은 요약 (2차): "DECaLS covers the sky below about 30° in all three DECam bands." 1804.08657(Dey+2019, Overview)도 같은 취지이나 본문 ✗.
- 확정 불가 항목: 장 안의 픽셀·영역별 실제 grz 포함률은 survey-ccds 목록이 필요하고 아카이브 조회라 이번 조사에서 하지 않음 (✗).
- 은하면 부근 제외 여부: 장의 |b|는 42.6°~62.5°(Wide)와 54.5°~58°(Deep/ECDFS)로 높아 은하면 저위도 제외 문제는 해당 없다고 볼 수 있다 (좌표 기반 판단).

---

## 2. Q′2. Palanque-Delabrouille+2016 (arXiv:1509.05607, A&A 587, A41)

### 2-1. 관측 계수와 오차 (✔원문)

- **Table 2 (원시 계수, g 칸)**: 변광 선택 새 QSO 7900, 기존 알려진 QSO 5976 (본문). "Known 4155 / 1389 / 432 / 5976" 행이 보이나 칸별 전체 표 값은 ✗ (추출 불완전). 캡션: "Raw number counts … in several g magnitude bins." 오차: Poisson (Table 3 캡션).
- **Table 3 (면적 밀도, deg⁻², z 칸: z<0.9 / 0.9–2.1 / >2.1)** — 가장 중요한 표:

| 등급 | 출처 | z<0.9 | 0.9–2.1 | >2.1 | 합계 |
|---|---|---|---|---|---|
| g<21.5 | 본 연구 (완전도 보정) | 16±1 | 64±1 | 26±1 | **106±1** |
| g<21.5 | 깊은 영역 (원시, 36°<α<42°) | 18±1 | 60±2 | 29±2 | 108±3 |
| g<21.5 | 이전 LF (Paper LF) | 16 | 50 | 21 | 87 |
| g<22.5 | 본 연구 (완전도 보정) | 23±1 | 119±1 | 56±1 | **198±1** |
| g<22.5 | 깊은 영역 (원시) | 23±1 | 101±3 | 51±2 | 175±4 |
| g<22.5 | 이전 LF | 27 | 96 | 48 | 171 |

(✔원문 Table 3. 본 연구 값은 완전도 보정 후, 깊은 영역 값은 원시 계수. 캡션: "Uncertainties on raw counts are Poisson noise.")

- 완전도 보정 요소 (✔원문 §4): 분광 완전도 spect(g), 형태 morph(z,g), 표적 선택 sel(g, m_diff), 타일링 tiling, 분광 실패. 타일링 값 0.959 (새 QSO 전체). 표적 선택 완전도 평균 0.86. 새 QSO 평균 보정 0.93 (7900 기준).
- 형태 보정의 크기: "The morphology incompleteness 1/morph is a factor ∼1.7 in 0.8–1.0 and is compatible with 1.0 for z > 1" (✔원문).
- 이전 LF 논문과의 차이: "a small global increase of 10 to 20% in number counts over these previous estimates" (✔원문). 이전 LF의 전체 보정은 "1.2 at g<20 to a factor 2" (✔원문). 이 차이는 완전도 보정의 차이로 저자들이 설명.
- 깊은 영역 대조: g<21.5에서 보정 계수와 깊은 영역 계수가 1.5σ 이내 일치, g<22.5에서 보정 계수가 깊은 영역보다 약 10% 큼 (✔원문).

### 2-2. 모형 예측 계수 (Table 7, ✔원문) — 0.5 mag 칸, 10⁴ deg²당 N

- PLE+LEDE 블록, r 칸 21.25 = 373,634, 21.75 = 475,834 → 21–22 합 849,468 → 84.9 deg⁻² mag⁻¹ (계산).
- 22.25 = 600,426, 22.75 = 754,956 → 22–23 합 1,355,382 → 135.5 deg⁻² mag⁻¹ (계산).
- 19.25 + 19.75 = 220,167 → 22.0 deg⁻² mag⁻¹ (계산). 20.25 = 209,907 → 0.5 mag당 42.0 → 20–20.5 (계산). 20.75 = 286,955 → 57.4 (20.5–21, 계산).
- **결론: 위 값은 Table 7 모형 예측이다** (표 캡션: "Predicted differential quasar counts over 15.5 < r < 24 and 0 < z < 6 for a survey covering 10,000 deg², based on our best-fit PLE or PLE+LEDE luminosity function model").
- 본문: "We predict 266±3 deg⁻² quasars to g < 23, and 304 ± 7 deg⁻² quasars to r < 23, where the estimate is the mean of the two model estimates" (✔원문).
- 계산 점검: PLE+LEDE 블록의 r<23 칸 합 ≈ 298 deg⁻² (r ≤ 22.75 칸). 본문 304±7과 약 2% 차이. PLE 블록의 15.75–16.75 칸은 이번 추출에서 보지 못해 정밀 점검 ✗.

### 2-3. 요청 항목 답

- 면적: 94.5 deg² (Stripe 82 완전 관측 영역, ✔원문 초록·§3). 깊은 영역 대조는 36°<α<42° (✔원문).
- 적색편이 범위: 광도함수 0.68 < z < 4.0 (✔원문 초록). 모형 예측 0<z<6 (Table 7).
- 넓은 선 QSO만인가: **✗ 미확인**. 원문은 변광 선택 QSO 13,876개 (g ≤ 22.5)라고만 쓰고, 넓은 선 조건을 명시하지 않는다. 형태 칸막이로 mdiff < 0.05 (엄격 형태 컷, ✔원문)를 썼으므로 점원 QSO 표본이다.
- 완전도 보정 여부: 관측 계수(Table 3 본 연구 열)는 보정 후 값 ✔원문. 모형 계수(Table 7)는 예측값이므로 완전도 보정 개념이 없고, 그 모형이 보정된 LF에서 나왔다 (✔원문).
- 오차 막대: 관측 Table 3 ±(Poisson 원시), 모형 Table 7 ±없음. 모형 불확실성은 본문에서 두 모형 차이로 303±7 (r<23) 식으로 제시됨.

---

## 3. Q′3. 측광 QSO 목록의 오염을 개수 대조로 추정한 선례

검색 요약 기준 (2차 — 원문 확인 ✗). 원문 위치는 각 논문의 해당 절로 표기.

| 선례 | 방법 | 확인 수준 |
|---|---|---|
| HSC 고적색편이 QSO 광도함수 z≈4 (Akiyama/HSC 계열, arXiv:1704.05996) | 별 계수를 하위 영역별로 모형화해 등급 함수로 오염률을 적합(오차함수 형태)한 뒤 계수에서 빼 보정. i > 23 초과분을 별과 컴팩트 은하로 설명 | 2차 |
| HSC z≈5 faint end (arXiv:2010.00481) | TRILEGAL으로 별을 시뮬레이션해 색 컷 통과 수 계산. 23.6 < i < 24.1에서 약 14개 통과, 더 밝은 쪽은 0 | 2차 |
| Bayesian 고적색편이 분류 (Carnall 2015, arXiv:1507.07788) | 측광 후보 계수와 분광 계수의 기울기를 비교해 효율 저하(=오염 증가)를 검사 | 2차 |
| KiDS DR4 (arXiv:2010.13857) | QSO 확률 컷을 SDSS 분광 QSO 계수와 후보 계수를 비교해 단계별로 고름 | 2차 |
| 고적색편이 SDSS 시대 다색 조사 (Hall 계열) | 후보·QSO 계수를 기대 광도함수 예측과 비교, 대체로 일치 | 2차 |
| 오래된 SDSS 참고문헌 (구체 번호 ✗) | 희미한 파란 별 계수와 측광 후보 계수를 비교해 오염 근사 | 2차 |
| 0/20,131 모의 별 시험 (z≈5 딥러닝 연구, arXiv:2208.00570) | 모의 별 10만 개로 선택 통과율 측정 | 2차 |

### 3-1. 알려진 약점 (원문 또는 2차)

1. **광도함수 예상값 자체가 10–20% 불확실** — PD16 원문: 새 계수가 이전 LF 예측보다 10–20% 높고 전체 보정은 1.2–2배 (✔원문 §4.3). 개수 대조 기준이 이 수준으로 흔들린다.
2. **별·컴팩트 은하와 QSO의 계수 축퇴** — HSC 계열에서 faint 초과분을 별이 설명한다 (2차). 기대 QSO 계수와 관측 계수의 차이를 오염으로 읽으면 별 모형 오차가 그대로 들어간다.
3. **완전도 보정 자체가 형태·색에 의존** — PD16 형태 보정 1.7배 (z 0.8–1.0, ✔원문). 보정이 틀리면 개수 대조가 틀린다.
4. **z 칸 평균의 가림** — 전체 계수만 맞추면 z 의존 오염이 상쇄될 수 있다 (2차, Carnall 2015 취지).
5. **작은 면적의 우연 변동** — PD16 깊은 영역(36°<α<42°) 대조 계수의 Poisson 오차가 ±1–4 deg⁻² (✔원문 Table 3). 면적을 좁히면 이 통계 오차가 오염 추정치와 같은 크기가 될 수 있다 (면적 분해 ✗).

---

## 4. 열린 항목 (이번 조사에서 확인 못 한 것)

1. VizieR 표 번호와 FITS 열 명세 (아카이브 조회 금지 조건).
2. VVDS 개별 객체 AGN 표지 값과 등급 칸별 별·AGN 수 (표·그림 위치 확인 필요).
3. 별 12,430 개 분해 (Wide 34%·Deep 8.2%·UD 3.2% 산술 불일치, 원인 ✗).
4. DR10 픽셀 단위 포함률 (survey-ccds 필요).
5. PD16 Table 2 칸별 ± 값과 "넓은 선 QSO" 여부.
6. HSC·KiDS·Hall 등 Q′3 선례의 원문 확인 (지금은 검색 요약).
7. 측광 QSO 목록에 대한 개수 대조 **순도 추정** 사례를 직접 찾지 못함 (선례는 대부분 선택 효율·오염 보정에 쓰임).

---

## §5. 요청 Q″ — VVDS 열 규약 (2026-12-17 추가)

요청 원문: "조사 요청 Q″ (VVDS 열 규약; 1단계 요약 스크립트의 금지 열 목록이 여기에 달려 있어 우선). v2/LITERATURE_Q2_VVDS_PD16_2026-12-17.md 에 덧붙여 달라. 원문 문장과 절·표 번호로."

표기: ✔원문 = 본문 직접 확인 / ✔초록 = 초록만 / 2차 = 검색 요약 / ✗미확인 = 본문에서 확인 못 함.
사용 텍스트: `1307.0545` = Le Fèvre+2013 최종 릴리스(VVDS final data release), `astro-ph/0409133` = Le Fèvre+2005 (VVDS 초기 논문).

### Q″-1. zflag 규약

| 항목 | 확인 내용 | 표시 |
|---|---|---|
| 기본 flag 목록 0,1,2,3,4,9 | 2013 §3.4 ("flag may take the following values") | ✔원문 |
| 첫 자리 "1" = 넓은 방출선(broad-line AGN) | 2013 §3.4: "The first digit can be '1' indicating that at least one emission line is broad" | ✔원문 |
| 첫 자리 "2" = 주 표적 아님, 우연히 슬릿에 들어옴 | 2013 §3.4: "…'2' if the object is not the primary target in the slit but happens to fall in the slit of a primary target by chance projection" | ✔원문 |
| broad-line 플래그 11,12,13,14,19 | 2005 §6.5 | ✔원문 |
| 두 번째 천체(같은 슬릿) 플래그 20–24, 29 | 2005 §6.5: "classified with a '2' added in front of the flag, leading to flags 20, 21, 22, 23, 24, 29" | ✔원문 |
| 2XX 이외 접두 규약 | 본문에서 발견하지 못함 | ✗미확인 |
| 측정 신뢰도 (flag 1: 48%, 2: 84%, 3: 98%, 4: 100%, 9: 72%) | 2013 신뢰도 절 "We find the following probabilities…" | ✔원문 |
| 2005 flag 신뢰도 (1: 약 48–58%, 2: 약 81–84%, 3: 91–97%, 4: 약 99%) | 2005 §6.5 | ✔원문 (범위 표기는 원문 그대로) |
| 2013 "flag 1" 정의 50–75% vs 측정 48% 불일치 | §3.4 정의표와 측정값이 다름 (이전 노트에 기록) | ✔원문 (둘 다 원문) |
| Gavignaud+2006 (astro-ph/0606060)의 2X 규약 | 본문 미판독; 검색 요약에도 없음 | ✗미확인 |

**금지 열 판단에 쓸 수 있는 점**: 첫 자리 1은 "broad-line AGN", 2는 "슬릿 내 2차 천체" 의미이므로, 두 값 모두 *별·은하 분류*가 아니라 *분광 관측 조건*을 뜻한다. 2005 §6.5가 "no attempt has been made to separate starburst galaxies from type 2, narrow line AGN"이라고 명시하므로 **좁은 방출선 type-2 AGN은 은하 쪽에 남아 있고 flag 1X로 표시되지 않는다**(✔원문).

### Q″-2. 별(star)의 표시 방법

| 항목 | 확인 내용 | 표시 |
|---|---|---|
| 별 분광 존재 | 2013 §1·§8: "12 430 Galactic stars have an observed spectrum" / "The photometric data and spectra of 12 430 Galactic stars are also available on this data release" | ✔원문 |
| 별을 사전에 제외하지 않은 이유 | 2013: "deliberate absence of photometric star-galaxy separation ahead of the spectroscopic observations to avoid removing compact extragalactic objects" | ✔원문 |
| 별 비율 | 2013: wide 34%, deep 8.2%, UD 3.2% | ✔원문 |
| 2005: 별은 분광 단계에서 식별 | "no star/galaxy selection is done a priori before spectroscopy… they have to be identified in the redshift measurement process" | ✔원문 |
| 별의 z 값(z=0 등), 별 전용 flag 값, 별 전용 열 | 본문에 명시 없음. 2013 DB 열 목록(§8)에도 별 전용 열 없음 | ✗미확인 |

**중요한 불일치**: 2013 본문은 별 12,430개만 명시한다. 필드별 비율(34%, 8.2%, 3.2%)로 역산하면 약 9,746개가 나와 12,430과 맞지 않는다(✗ 원인 미확인; 샘플 크기·면적 가중 차이일 가능성, 그 이상은 판단 불가). **별 식별을 이 비율에 기대지 말 것.**

### Q″-3. TSR / SSR / PSR 정의

| 항목 | 확인 내용 | 표시 |
|---|---|---|
| DB 열 목록 (TSR, SSR, PSR 가중치 포함) | 2013 §8 "The main parameters available on the database are as follows" | ✔원문 |
| TSR = N_target / N_phot^parent | 2013 §5.2 | ✔원문 (정의식) |
| TSR는 등급에 무관 | 2013: "does not depend on the magnitude" | ✔원문 |
| **TSR는 Deep에서 일정하지 않음 (크기 의존)** | 2013: "not strictly constant" (표적 선택이 작은 천체를 선호), "TSR depends on the x-radius of the objects, the projection of the angular size on the slit" | ✔원문 |
| SSR = N_spec / N_target, 등급·적색편이 함수 | 2013 §5.2 "function of both the selection magnitude and redshift" | ✔원문 |
| SSR 수치 (밝은 쪽 ≈1 → 어두운 쪽 ≈0.8, z≤1.2; z>2에서 0.8–1) | 2013 SSR 절 (이전 메모 기록) | ✔원문 (수치는 본문 기록) |
| PSR = N_phot^parent / N_phot^full, UD에만 적용 | 2013: w_PSR=1 for Wide/Deep | ✔원문 |
| 각 열이 flag·type·등급에 따라 어떻게 채워지는지 | 본문에 열 단위 설명 없음 | ✗미확인 |

**정정 (Q′ 답변 대비)**: 직전 Q′ 답변은 TSR를 "등급 무관 상수"로 적었다. Q″ 대조 결과 TSR는 **Deep에서 등급 무관이라고 하지만 엄밀한 상수는 아니고 천체 크기(x-radius, 슬릿 투영 각 크기)에 의존**한다(✔원문). 해당 문장을 "상수"로 쓰지 말 것.

### Q″-4. 배포 형식·접근

| 항목 | 확인 내용 | 표시 |
|---|---|---|
| 공개 위치 | 2013 §8: "All the VVDS data can be queried on http://cesam.lam.fr/vvds" | ✔원문 |
| 형식 | 2013 §8: "Spectra and images can be retreived in FITS format" | ✔원문 |
| 쿼리 방식 | 2013 §8: 고수준 인터페이스 또는 SQL 명령 | ✔원문 |
| 필드별 파일 vs 유형별 파일 | 본문 미기재 | ✗미확인 |
| 로그인/폼 요구 | 본문에 언급 없음 | ✗미확인 (원문 기준 "없음"을 입증하지 못함) |
| VizieR 테이블 번호 | 2005·2013 본문 어디에도 없음. **이 세션은 vizier.* 및 아카이브 조회를 하지 않는다(제약)** → 확인 불가 | ✗미확인 (조회 제외) |

### Q″-5. 좁은 방출선 type-2 AGN 분류
Q″-1에 포함. 요약: 2005 §6.5 ✔원문 — 별도 분리 시도 없음 → 은하 클래스에 포함.

### Q″-6. CFH12K 측광 astrometry 정확도·권장 매칭 반경

| 항목 | 확인 내용 | 표시 |
|---|---|---|
| CFH12K 이미징 개요 | Le Fèvre+2004 (A&A, aa4105): 4개 필드 > 17 deg², B,V,R,I; 표적 선택용 | 2차 (검색 요약) |
| 측광·astrometry 상세 | Le Fèvre+2004에서 companion 논문(McCracken+2003, astro-ph/0306254; Gwyn+2004 준비 중)을 참조 | 2차 (검색 요약) |
| 0226-04 deep 필드 측광 카탈로그 | McCracken+2003 초록: 측광 카탈로그 생성·신뢰도 기술 | ✔초록 |
| astrometric 정확도 수치 (arcsec) | 검색 요약·초록 모두 수치 없음; 본문 미판독 | ✗미확인 |
| 권장 매칭 반경 | 찾지 못함 | ✗미확인 |

다음 단계(요청이 있을 때): astro-ph/0306254 본문 §astrometry 절을 읽어 수치 확인.

### Q″ 요약 (열 규약 관점, 1단계 요약 스크립트용)

- **금지 열 목록에 넣을 값**: flag 1X (broad-line AGN; 2005 11–14, 19), flag 2X (슬릿 내 2차 천체; 2005 20–24, 29). 1X/2X를 "별·은하 판별"로 쓰면 안 된다.
- **별 관련 열**: 별은 별도 flag·z=0 규약이 본문에 없으므로(✗), 별 판별 규칙을 이 문서에서 가정하지 말고 공개 데이터 열 설명을 직접 확인해야 한다.
- **TSR/SSR/PSR**: 가중치로만 사용. TSR는 크기 의존(정정 반영). PSR는 UD 전용.
- **미확인 항목**: 2X 외 접두 규약, 별 z/flag 값, 열 단위 채움 규칙, 배포 단위, 로그인 요구, VizieR 번호, CFH12K 정확도·매칭 반경.

### 출처
- 1307.0545 (Le Fèvre+2013, arXiv, 최종 릴리스) — §3.4, §3.5 근방 신뢰도, §5.2 TSR/SSR/PSR, §8 데이터 릴리스.
- astro-ph/0409133 (Le Fèvre+2005) — §6.5 flag 규약, 별 식별 서술.
- astro-ph/0306254 (McCracken+2003 초록; 본문 미판독), Le Fèvre+2004 (aa4105; 검색 요약만).
- Gavignaud+2006 (astro-ph/0606060) — 본문 미판독.
