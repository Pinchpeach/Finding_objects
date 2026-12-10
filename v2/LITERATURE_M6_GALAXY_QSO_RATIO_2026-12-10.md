# 조사 요청 M-6 — 고위도 어두운 천체에서 은하 대 QSO 면밀도 비 (C10 GALAXY 안전 조건 근거)

- 날짜: 2026-12-10
- 요청: session_01UbDfvS7vj8Hhsyu6ABnmp3 (조사 요청 M 추가 6번, 1·2와 같은 순위)
- 용도: C10 초안 2판(2ba2d7af) §4 GALAXY 안전 조건(+0.5 %p) 근거 산수
- 표기: ✔원문 / 계산 / 해석 / 미확인 / ✗문서 없음

## 0. 요약 (요청에 대한 답)

- **평가 세션의 "30–50배"는 이 문헌 값으로 재현되지 않음.** 형태 구분 없이 세면 r≈21.25에서 은하:QSO ≈ 49, r≈23.25에서 ≈ 130 (계산). 30–50은 r≈21 근처에서만 맞음.
- 점원(PSF 형태) 한정 비는 **직접 측정치를 찾지 못함 (미확인)**. 원문에 있는 것은 "PSF 형태 cut이 없으면 은하 오염이 약 10배"라는 문장뿐 (✔원문, 해석 의존). 이를 적용하면 점원 한정 비는 대략 5–13 수준으로 추정되지만 이는 해석이며 확정 아님.
- 따라서 GALAXY 안전 조건 산수는 "30–50"보다 **훨씬 큰 은하 비(형태 cut 전 기준 ~50–130)**를 기준으로 잡고, 점원 한정 비는 자체 데이터로 측정하는 것이 맞음.

## 1. 사용한 원문 값

### 1-1. 은하 계수 (Metcalfe et al. 2001, MNRAS 323, 795, arXiv:astro-ph/0010153)
- ✔원문 (Table 9, "r-band differential galaxy counts from the 6hr WHT frame. Corrections are based on artificial stars."), 열 "Corrected Ngal (deg⁻²)" — 단위는 **bin 당** (bin 폭 0.5 mag):

| r_ccd bin | 보정 N (deg⁻², bin 당) | 환산 (deg⁻² mag⁻¹, ×2) |
|---|---|---|
| 21.0–21.5 | 1825 | 3650 |
| 21.5–22.0 | 3275 | 6550 |
| 22.0–22.5 | 4700 | 9400 |
| 22.5–23.0 | 8050 | 16100 |
| 23.0–23.5 | 12275 | 24550 |

- ✔원문 (Metcalfe 본문): 전체 은하 수가 "exceeds 1.5 × 10⁶ /sq. deg." (B~29), 기울기 d log N/dm ≈ 0.25–0.37 (r 영역).
- **한계 (해석)**: 6시간 WHT 프레임 한 장 기반의 깊은 필드 계수라 면적이 작아 cosmic variance가 있음. 면적은 원문에서 확인 못 함. 본 표는 **형태 구분 없는 전체 은하** 계수.
- ✗문서 없음: 점원(PSF) 형태 은하의 등급별 비율은 이 문헌에 없음.

### 1-2. QSO 계수 (Palanque-Delabrouille et al. 2016, A&A 587, A41, arXiv:1509.05607)
- ✔원문 (Table 7, "Predicted differential quasar counts over 15.5 < r < 24 and 0 < z < 6 for a survey covering 10,000 deg², based on our best-fit PLE or PLE+LEDE luminosity function model", 모든 z 합): 여러 0.5 mag bin, 10,000 deg² 기준 — 계산으로 deg⁻² 환산.
  - PLE+LEDE 열 기준 (N / 10⁴ deg² → deg⁻², bin 당 → ×2 per mag):

| r bin (중심) | N (10⁴ deg², bin 당) | deg⁻² bin⁻¹ | deg⁻² mag⁻¹ |
|---|---|---|---|
| 21.25 | 373,634 | 37.4 | 74.7 |
| 21.75 | 475,834 | 47.6 | 95.2 |
| 22.25 | 600,426 | 60.0 | 120.1 |
| 22.75 | 754,956 | 75.5 | 151.0 |
| 23.25 | 948,101 | 94.8 | 189.6 |

- ✔원문 (본문 §5 부근): "We predict 266±3 deg⁻² quasars to g < 23, and 304 ± 7 deg⁻² quasars to r < 23" (두 모델 평균). Table 5 r<23 PLE+LEDE 296 deg⁻². Table 7 cumulative(r bin 15.75–22.75 합)은 계산상 ≈ 298 deg⁻² — 일치.
- ✔원문 (초록): 모델이 g<22.5에서 0.3%, g<23에서 1.1% 이내로 일치 (모델 간 차이이며 관측 불확도 아님).
- **주의 (해석)**: Table 7의 r 값은 g 기준 LF를 BOSS DR12Q 평균 g−r(z)로 변환한 **모델 값**이지 r 관측 계수가 아님.
- 변동성 선정 자료 (eBOSS 94.5 deg²) 원시 계수 (Table 2): g<21 new 1206 / known 4155; 21–22 new 4174 / known 1389; >22 new 2520 / known 432 (raw, 면적 94.5 deg²). 완전도 보정 평균 0.70 (new). 이 원시값으로 세면 21–22 구간 raw ≈ 59 deg⁻² (new+known, 계산), 보정은 bin 단위가 아니므로 생략.

### 1-3. DESI 표적 QSO 밀도 (Chaussidon et al. 2023, ApJ 944, 107, arXiv:2208.08511)
- ✔원문 (본문 초록 부근): "With a 310 deg⁻² target density, the main selection allows DESI to select more than 200 deg⁻² quasars (including 60 deg⁻² quasars with z > 2.1)".
- ✔원문 (본문 §3.1): "a complete QSO sample, brighter than magnitude r = 22.7, would contain about 190 QSOs per deg² at z < 2.1 and about 70 at z > 2.1" (DESI 설계 전제, Palanque-Delabrouille 2016 LF 기반).
- ✔원문 (본문 §3.3): 주 선정은 PSF 형태 cut 후 16.5 < r < 23.0; "to avoid an almost 10-fold contamination by galaxies that otherwise enter our selection region" (형태 cut으로 은하 유입을 약 1/10로 줄임 — 원문 문장 그대로의 의미).
- ✔원문 (본문 샘플 분광 분류): 초고심도 분광 샘플의 구성 "71% quasars, 16% galaxies, 6% stars, and 7% inconclusive". (분광 분류 기반, 등급별 아님)
- ✗문서 없음: 본문 PDF에서 "185 at r<23" / "200 at r<23" 값은 찾지 못함 (검색 요약에만 있음 → 미확인).

## 2. 비 계산 (계산)

은하 (형태 무관, Metcalfe) : QSO (모든 z, PD16 PLE+LEDE, g→r 변환 모델 값):

| r 중심 | 은하 (deg⁻² mag⁻¹) | QSO (deg⁻² mag⁻¹) | 은하/QSO |
|---|---|---|---|
| 21.25 | 3650 | 74.7 | **≈ 49** |
| 21.75 | 6550 | 95.2 | **≈ 69** |
| 22.25 | 9400 | 120.1 | **≈ 78** |
| 22.75 | 16100 | 151.0 | **≈ 107** |
| 23.25 | 24550 | 189.6 | **≈ 129** |

- 은하 계수 bin 중심은 Metcalfe bin 중심(21.25, 21.75, 22.25, 22.75, 23.25)과 맞춤. QSO는 PD16 bin 중심이 같음.
- **주의**: 두 값은 서로 다른 면적·관측 (WHT 깊은 필드 대 모델 10⁴ deg²). 비율은 자릿수 추정으로만 사용.

## 3. 점원(PSF) 한정 비 (미확인 → 해석 범위)

- 점원 형태 은하의 등급별 비율을 제시한 문헌을 찾지 못함 (미확인).
- 원문으로 가능한 것은 Chaussidon §3.3의 "almost 10-fold contamination by galaxies" 문장 하나. 이를 "PSF cut이 은하 유입을 약 1/10로 줄인다"로 읽으면 점원 한정 비는 위 표의 값을 대략 1/10 한 수준, 즉 **약 5–13** (해석).
- 이는 원문 문장을 비율로 읽은 해석이며, LS PSF 조건에서 점원 은하 비율은 별도 측정이 필요.
- 평가 세션의 "30–50"은 형태 cut 전 기준으로는 r≈21.25 근처 (≈49)에서만 맞음. r≈23 근처에서는 맞지 않음.

## 4. 미확인 / 한계

1. Driver et al. 2016 (GAMA) 및 Yasuda et al. 2001 (SDSS r') 계수 표: 이번 검색에서 원문 표를 얻지 못함. 1512.04921로 받은 PDF는 엉뚱한 논문 (LHC diphoton)이라 버림 — 인용하지 않음.
- Metcalfe 2001 Table 9는 r_ccd (WHT) 기준이며 LS r(DECam/Mosaic)와 완전히 동일하지 않음. 색 보정 미확인.
2. 점원 은하 비율 (LS PSF, r 21–23): 미확인.
3. 은하 계수 면적 (6hr WHT 프레임): 미확인.
4. Chaussidon "185/200 deg⁻² at r<23" (검색 요약): 본문 미확인.
5. 등급별 은하 계수가 고위도 (|b| 큼)에서도 같은지 — 원문 미확인 (Metcalfe는 HDF 두 필드).

## 5. 출처

- Palanque-Delabrouille et al. 2016, A&A 587, A41 — https://arxiv.org/abs/1509.05607 (Table 2, 5, 7; 본문 §5)
- Metcalfe et al. 2001, MNRAS 323, 795 — https://arxiv.org/abs/astro-ph/0010153 (Table 9)
- Chaussidon et al. 2023, ApJ 944, 107 — https://arxiv.org/abs/2208.08511 (§3.1, §3.3)
