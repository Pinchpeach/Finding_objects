# r S/N < 3 천체의 QSO 등급 사전: 문헌과 코드 근거 (과제 로, 2026-12-01)

CLAUDE.md 규칙 1: 변형을 만들기 전에 근거를 모았다. 이 문서는 근거만 둔다. 측정·판정은 `benchmark/rsn_prior/`와 `WORK_REPORT_2026-12-01.md`.

확인 표시: ✔원문 = 보조 에이전트가 arXiv 원문(PDF 텍스트 추출, 프리프린트 판)을 읽고 문장을 인용해 왔다(저널 판과 문구·번호가 조금 다를 수 있음). ○ = 읽지 않음. **에이전트가 건넨 arXiv 번호 세 개와 저널 서지 하나가 틀렸고 보고에서 바로잡았다**(Hogg & Turner는 astro-ph/9711154, Marchesi는 1512.01105, Bovy XDQSOz는 ApJ 749, 41).

## 1. 코드에서 본 결함 (이 저장소의 사실)

* QSO 등급 사전(`qso_options.magnitude_prior`, 기본으로 켜진 `c1a_half`)은 `r_mag()`가 주는 r에서 `PI_QSO`의 칸(경계 18, 20, 21, 22 mag; 칸 값 0.0007, 0.0037, 0.0056, 0.0077, 0.0011)을 읽는다. r이 없으면 인자 1(사전 없음).
* `r_mag()`의 사슬 첫 항 `ls_r_mag`(`03_extract_features.ls_mag`)는 **flux > 0이고 S/N = flux·√ivar ≥ 3일 때만** 값이 있다. S/N < 3의 r은 flux가 양수여도 NaN이고 사슬은 PS1·SDSS·Gaia로 넘어간다. 이 천체들(r ≳ 24–25)은 어느 사슬 항에도 없으면 **사전을 못 받는다**.
* 같은 모양의 다른 사전(`faint_class_prior.r_magnitude`, 어두운 별:은하 비율)은 `std_mag__ls_r`(flux > 0이면 S/N 제한 없음)를 쓰고 flux ≤ 0인 천체는 3σ 상한 등급에서 읽는다(2.55.0). 즉 **두 사전이 같은 천체의 r을 다르게 읽는다.**
* 도 과제의 탐색(`benchmark/lowlat_qso/results_2026-11-30_rless_cause/rsn_explore*.csv`, 변형 아님): 정상 하늘(대조 팔)의 기본 QSO 라벨 880개 중 369개(42 %)가 이 경우이고, 사슬에 `std_mag__ls_r`를 더하면 대조 팔 QSO 라벨이 894 → 525(z < 22.7은 445 → 416), 바뀐 707개는 QSO → GALAXY 347·STAR 15·UNKNOWN 7, 반대 방향은 0이다.
* `r_mag`를 읽는 곳: 기본 경로는 `magnitude_prior` 하나. `desi_threshold`(`c3b`)와 Stage 5의 `faint`(`c8`)는 기본으로 꺼진 선택지다. 이번 변경은 사슬의 NaN을 채우는 것만 하므로 S/N ≥ 3이거나 다른 조사에 r이 있는 천체는 바뀌지 않는다.

## 2. 이미 있는 근거와 "알려진 불일치" (읽은 결과)

`LITERATURE_FAINT_QSO_2026-11-23.md` 5절, `WORK_REPORT_2026-11-23c.md` 6절, `qso_options.py` 주석, `ALGORITHM.md`의 2.52.0 사전확률 층:

* 2.52.0의 통합 사전: Saerens et al. (2002) 사전확률 이동으로 융합 확률(훈련 때 클래스 균형 1/3)에 실제 하늘의 클래스 비율을 곱한다. QSO 쪽은 등급 칸의 QSO 몫 `PI_QSO`에서 제곱근으로 완화한 odds 인자(`half`)이고, 별:은하는 COSMOS2020 정답으로 센 비율(`faint_class_prior_cosmos.csv`).
* `PI_QSO`의 r > 22 칸(0.0011)은 분자가 22–23 한 등급의 문헌 밀도(110 deg⁻²)인데 분모가 22부터 끝까지의 모든 천체라서 **24–25 구간의 실제 몫**(COSMOS Chandra 1형 ÷ 천체: 보정 0.0012 / 시험 0.0011)과 같고, 22–24에서는 3–7배 낮다(22–23: 0.0051–0.0081, 23–24: 0.0023–0.0033). 이 불일치를 고친 변형(`pi22`, `pi22lit`)은 COSMOS2020 정확도·ECE·NLL이 나빠져 채택하지 않았고, 어두운 QSO는 후보 표시(`FAINT_QSO_CANDIDATE`, 22 ≤ r < 24, p_qso ≥ 0.1)로 다룬다.
* **이번 변경과 그 불일치의 관계**: 새로 사전을 받는 천체는 r S/N < 3, 즉 이 저장소의 깊이에서 r ≳ 24–25다. 그 천체에 r > 22 칸의 0.0011을 주는 것은 **그 칸이 바르게 대응하는 구간(24–25)에 쓰는 것**이다. 22–24의 낮은 값 문제는 건드리지 않고(S/N ≥ 3이면 바뀌지 않음) 키우지도 않는다. 단 r > 25에서의 QSO 몫은 측정이 없다(Chandra 1형 ÷ 천체는 24–25까지만 있다): 0.0011이 거기서 높은지 낮은지 모른다.
* 후보 표시는 `std_mag__ls_r`로 22 ≤ r < 24를 고르므로 S/N 제한이 없다. 이 천체들이 새로 사전을 받으면 p_qso가 달라질 수 있고 후보 표시의 대상이 되기도 한다(측정 항목).

## 3. 낮은 S/N 플럭스를 문헌은 어떻게 다루나 (✔원문)

1. **Hogg & Turner 1998**, PASP 110, 727 (arXiv astro-ph/9711154, "A maximum-likelihood method for improving faint source flux and color estimates"), 전체 읽음. 초록: "Flux estimates for faint sources or transients are systematically biased high because there are far more truly faint sources than bright." "sources identified at signal-to-noise ratios of four or less are practically useless." 5절: "since the number-flux relation tends to be rising at the faint end, the low signal-to-noise flux measurements are usually overestimates of the true flux."; r < 4의 측정은 "almost meaningless because they are consistent with almost any true flux between zero and the measured value." 최대우도 보정(식 4)은 S_o > 0을 가정하고 r² < 4q + 4이면 유한한 값이 없다(q = 1.5, r = 3의 예). 가능도는 규격화할 수 없다("the likelihood distributions are not normalizable!"). 에이전트의 계산(논문에 없음): q = 0.5/1.0에서 r = 3의 S_ML/S_o = 0.79/0.67. → **S/N < 3의 평범한 등급은 밝은 쪽으로 치우치고, flux ≤ 0에서는 정의되지 않는다.**
2. **Lupton, Gunn & Szalay 1999**, AJ 118, 1406 (astro-ph/9903081, asinh 등급), 전체 읽음. "for fainter objects (including those with a formally negative flux) our definition is well behaved"; 상한에 대해: "Important information is lost by simply replacing a flux by an arbitrary 2- or 3- σ upper limit." flux 공간 표현을 권한다("In flux space the object would be represented as a multivariate Gaussian probability distribution centered on its measured fluxes, not necessary all positive"). → **3σ 상한으로 바꾸는 것을 저자들은 정보 손실로 본다.** asinh 등급은 S/N ≳ 5에서 평범한 등급과 같고 flux 0에서는 약 1σ flux의 등급으로 포화한다.
3. **Bovy et al. 2011**, ApJ 729, 141 (XDQSO, arXiv:1011.6392; "Think outside the color box"), 읽음: 오차를 가진 모형을 참 값에 대한 주변화로 다루고, 상대 flux를 쓰는 이유로 "the flux measurement can be negative, in which case magnitudes are badly behaved"를 든다. 등급별 수 밀도 사전(별: i 등급 계수의 스플라인, 퀘이사: Hopkins+2007 광도 함수 × 불완전도)을 쓰지만 사전이 쓰는 i 등급은 "always measured at a reasonably signal-to-noise ratio"여서 **주변화하지 않고 측정값을 그대로 쓴다.** 카탈로그는 17.75 ≤ i < 22.45만 덮는다. **Bovy et al. 2012**, ApJ 749, 41 (XDQSOz, arXiv:1105.3975): 낮은 S/N의 색 밴드를 쓰는 것이 핵심이라고 하나 그 처리는 색 밴드에 대한 것이고, 등급 사전 밴드는 XDQSO와 같다.
4. **Benítez 2000**, ApJ 536, 571 (BPZ, astro-ph/9811189), 읽음: 등급 사전 P(T|m₀) = f_t exp[−k_t(m₀ − 20)]; 식 10이 정확한 주변화 p(z|m₀) = ∫ dm̂₀ p(m̂₀) p(m₀|m̂₀) p(z|m̂₀)(p(m̂₀)는 수 계수에 비례)를 쓰고 "slightly blurring and biasing" 효과라며 이후 무시한다. 비검출·상한은 다루지 않는다. → **등급 오차를 사전에 주변화하는 정확한 식은 있으나 S/N < 3 천체를 위한 처방은 어느 글에도 없다.**
5. **Eddington 1913**, MNRAS 73, 359 (스캔 원문 읽음): 관측된 계수는 참 계수와 오차 분포의 합성곱이라 급히 오르는 계수에서 관측 계수가 참 값보다 크다는 집단 수준의 서술이고, 개별 천체의 사후 flux에 대한 것은 아니다. 개별 천체 서술은 Hogg & Turner가 한다. Teerikorpi 2004(Eddington bias 총설)는 ○ 읽지 못했다(출판사 403).
6. **Marchesi et al. 2016**, ApJ 817, 34 (arXiv:1512.01105; Chandra COSMOS Legacy 광학·적외선 대응체), 본문·표 5–7 읽음(그림은 안 봄): "Type 1" = 분광 광폭선 AGN(FWHM > 2000 km/s) 또는 분광이 없으면 SED 템플릿이 "unobscured AGN"인 것; "Type 2"는 비광폭선 또는 obscured AGN·**은하 템플릿**을 포함한다. 광학 대응체의 i 범위 12–27, 확실한 대응체의 i 평균 22.8, 임계 아래 대응체 24.5(중앙값 25.2). 분광 적색이동 완전도는 i = 24에서 약 50 %, i > 25의 약 90 %는 측광 적색이동만 있다. 어두운 대응체의 유형은 대부분 측광 SED로 정한다(논문은 i 구간별 Type 1/2/미분류 표를 주지 않는다). → **이 저장소가 쓰는 정답(`truth_type`: Clsp/Clph)은 X선으로 잡힌 AGN만이고, 어두운 쪽에서는 SED 판정이라 약해진다. QSO 라벨 순도는 하한이다.**

## 4. 그래서 세 변형 (모두 기본 꺼짐, `V2_LS_BANDS` 토큰)

LS r이 **관측됐고(`flux_ivar_r > 0`) S/N < 3**이면서 사슬(LS, PS1, SDSS, Gaia)에 r이 없는 천체(= 지금 사전 인자 1을 받는 천체)에만 적용한다. 다른 천체는 바이트 단위로 같아야 한다.

| 토큰 | 읽는 방식 | 근거와 약점 |
|---|---|---|
| `rsn_flux` | S/N 제한 없는 평범한 등급(탈적색, flux > 0) | `faint_class_prior`와 같다. 문헌: S/N < 4에서는 밝은 쪽으로 치우침(Hogg & Turner), flux ≤ 0은 정의 안 됨(Lupton) → 그 천체는 계속 사전 없음 |
| `rsn_limit` | 모든 S/N < 3 천체를 3σ 상한 등급(탈적색)에서 읽음 | flux ≤ 0도 덮는다. Lupton+1999는 상한 치환이 정보를 버린다고 본다; 상한은 가장 밝은 그럴듯한 값이라 사전을 약하게 두는 쪽으로 보수적 |
| `rsn_post` | 평범한 등급 없이 **flux 공간**에서: 참 flux S의 사후 p(S|S_o, σ) ∝ N(S_o; S, σ), S > 0(평탄 사전; 수 계수 사전은 더 어두운 쪽으로 밀 것이라 사전을 약하게 두는 쪽으로 보수적)로 각 칸의 확률 P_b를 구해 π_eff = Σ_b P_b π_b를 `PI_QSO`에서 만든다 | Lupton·Bovy·Hogg & Turner가 쓰거나 권하는 flux 공간 + Benítez 식 10의 주변화. flux ≤ 0도 같은 식. 논문에 S/N < 3 사전 조회의 예는 없어 **구현은 인용이 아니라 확장**이다 |

**예상(검증 대상)**: 깊이가 보통인 시야에서는 세 변형 모두 거의 모든 대상 천체를 r > 22 칸에 둔다(r > 22는 flux 1.585 nmgy 미만이다. 예를 들어 5σ 깊이가 24 mag인 시야는 σ ≈ 0.05 nmgy라서 S/N < 3의 flux는 0.15 nmgy 미만, 즉 r > 24.5이고 사후의 r < 22 질량은 0이다). 세 변형의 차이는 σ가 큰(얕은) 시야의 천체에서만 생긴다.
`rsn_post`가 이름은 같지만 계산 경로가 달라(정규 누적분포 사용) 다른 둘의 판정에서 어긋나는지를 측정한다.

## 5. 확인하지 못한 것

* r > 25의 QSO 몫(Chandra 1형 ÷ 천체는 24–25까지만).
* 수 계수 사전을 곁들인 완전한 사후(Hogg & Turner 식 1)는 쓰지 않았다(가능도가 S → 0에서 규격화되지 않는다는 논문의 지적; 천체별 q가 필요).
* Teerikorpi 2004와 SPT-SZ·BLAST의 flux 부스팅 논문은 읽지 못했다.
