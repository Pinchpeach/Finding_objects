# 문헌 조사 K-M2S: 채점도구 검토용 근거 정리 (2026-12-12)

요청 세션: `session_01UbDfvS7vj8Hhsyu6ABnmp3` (연구 방향 세션)
범위: 문헌·문서만 조회. vizier.* 질의 호스트와 천문 아카이브 질의는 열지 않음. 문헌 PDF/초록은 arXiv, 출판사, 학회 사이트에서만 받음. 외부 요청에 사용자 이름·이메일·프로젝트명 넣지 않음.

## 검증 수준 표기

- **✔원문**: 본문 PDF를 내려받아 텍스트에서 인용문을 직접 확인함
- **✔초록**: arXiv 초록 페이지 또는 출판사 초록을 확인함 (본문 미확인)
- **2차**: 검색 결과 요약 또는 다른 논문의 인용으로만 확인함
- **✗미확인**: 찾지 못했거나 본문에서 확인하지 못함

---

## Q1. 퀘이사 카탈로그의 purity / completeness 정의

| 출처 | 검증 | 정의 / 수치 (인용) |
|---|---|---|
| Shu+2019, arXiv:1909.02010 (MNRAS 489, 4741) | ✔원문 (이전 세션) | TPR = "fraction of AGNs that are classified as AGNs"; FPR = "fraction of non-AGNs that are mis-classified as AGNs". 분모가 **테스트 셋 내** AGN/비-AGN 개수이며 하늘 전체 기준이 아님. C75: P_RF ≥ 0.69 → completeness 75% (G≤20에서 약 90%), R85: P_RF ≥ 0.94 → reliability 85%. 테스트 셋 67,756 AGN / 468,147 non-AGN |
| Bailer-Jones+2023 (Gaia DR3 extragalactic), arXiv:2206.05681 | ✔원문 (이전 세션) | qso_candidates purity 52%는 **모듈 중복 추정**으로 계산 (다른 모듈 purity 96%, DSC 24% 가정). 저자들은 검증 표본 분포가 대표적이지 않아 "raw purities are meaningless"라고 서술 |
| Delchambre+2023 (Gaia DR3 Apsis III), arXiv:2206.06710 | ✔원문 (이전 세션) | completeness = TP/(TP+FN), purity = TP/(TP+FP). 검증 표본의 오염 비율을 클래스 사전확률에 맞춰 혼동행렬을 보정: "if the validation data set does not have a representative fraction of contamination, or if this is not adjusted, the predicted purities will be erroneous". completeness는 보정에 영향받지 않음 |
| Quaia, Storey-Fisher+2024, arXiv:2306.17749 | ✔원문 (이전 세션) | 전체 후보 purity "around 52%" (Gaia Collab. 2023a 인용). 고순도 부분집합 1,942,825개 "estimated purity of 95%". Quaia 자체의 purity 수치는 본문에서 찾지 못함 (✗). DR16Q 기준 completeness 99.8%, purity 98.7–99.7%는 Lyke+2020 인용 (2차) |
| CatNorth, Fu+2024, arXiv:2310.12704 | ✔초록 + 원문 일부 (이전 세션) | purity "∼90% while maintaining high completeness". 검증은 DR16Q 기준. completeness는 "higher than DR16Q at bright end and low z"라는 정성 서술만 있음. 수치 ✗ |
| CatGlobe/CatSouth, Fu & Wu 2025, arXiv:2503.14141 | 2차·부분 (이전 세션) | purity/completeness 수치 ✗ 미확인 |

**정리 (Q1)**
- "purity"의 분모는 ① 검증/테스트 셋 내 비율인지, ② 하늘 전체 사전확률로 보정했는지, ③ 모듈 중복 추정인지에 따라 같은 이름이라도 뜻이 다름. 이 세 경우를 명시하지 않은 수치는 비교할 수 없음.
- completeness는 대체로 **검증 셋 내 TPR**로 정의되며, 소수 클래스 사전확률 보정의 영향을 받지 않음 (Delchambre+2023 §3.3, ✔원문).
- Quaia 자체의 purity는 ✗ 미확인. 52%/95%는 Gaia 측 추정치를 빌린 값임.

**(e) 등급 경계 (G)**: Quaia G<20.0 / G<20.5 (✔원문), CatNorth G<21 및 G<20.5 (✔초록), CatGlobe G<21 (✔초록). Gaia DR3의 G=21.0045 경계 문제는 어느 문헌에서도 설명을 찾지 못함 (✗ 미확인).

**(c) 교차 매칭 반경**: Shu+2019 Gaia DR2–unWISE 최근접 매칭 2″ (✔원문, 이전 세션). CatNorth의 DR16Q–PS1/CatWISE2020 1″ (✔원문, 이전 세션). Shu 본문에 "200"이라는 숫자가 있었으나 잘린 텍스트라 단위·대상을 확정하지 못함 → 인용 보류 (✗).

---

## Q2. DR2 → DR3 소스 손실 (faint end)

- Gaia Collaboration (Brown+2021), Gaia EDR3 summary, arXiv:2012.01533 §5, §6.1 (✔원문, 이전 세션):
  - DR2 와 EDR3 소스 목록은 "should be treated as completely independent"로 서술됨.
  - DR2→EDR3 대응은 `gaiaedr3.dr2_neighbourhood` 테이블의 `dr2_source_id`로 해야 하며, source_id 동일성으로 대응하지 말 것.
  - 0.18″ 이내 쌍은 하나만 남기고 나머지는 duplicate_source로 표시.
  - G<5 영역: 2208건 매칭, 34건은 후보 2개, DR2 소스 5개는 대응 없음, 약 40%는 ID가 바뀜.
- Torra+2021 (EDR3 source list cross-match, A&A 649 — 검색 요약 기준) (2차): DR3 quick inspection 문서 인용으로 "about 2.93% of DR2 sources lack an EDR3 source_id yet have a neighbour"라는 수치를 확인. 논문 본문과 arXiv ID는 찾지 못함 (✗ 미확인). 검색으로 얻은 arXiv 2108.02796은 Seabroke+ RV 논문으로 Torra가 아님 → 사용하지 않음.
- **faint end (G>20.5) 손실 비율: ✗ 미확인.** 위 문헌에서 G 구간별 손실률은 찾지 못함.

---

## Q3. 쌍 비교 (paired binary classifier)

- **Fagerland, Lydersen & Laake 2013**, BMC Med Res Methodol 13:91, doi:10.1186/1471-2288-13-91 (✔원문):
  - 결론 원문: "The easy-to-calculate mid-p test is an excellent alternative to the complex exact unconditional test. Both can be recommended for use in any situation. We also recommend the asymptotic test if small but frequent violations of the nominal level is acceptable."
  - "The McNemar mid-p test ... did not violate the nominal level in any of the 9595 scenarios considered"
  - "we do not recommend use of the McNemar exact conditional test"
  - 해석: 정확 조건부 McNemar(exact conditional)은 권장하지 않음. mid-p가 가장 무난하고, 점근 검정은 명목 수준 위반을 감수할 때 쓸 만함. 단 mid-p가 명목 수준을 보장하지는 않음 (논문 Results 원문).
- **Fagerland, Lydersen & Laake 2014**, Stat Med 33(16):2850–2875 (✔초록, 본문 ✗): 24개 방법 비교, 최적 검정으로 점근 McNemar와 McNemar mid-p를 꼽음. 본문 확인 못함.
- **Newcombe 1998**, Stat Med 17:2635–2650 (✔원문):
  - 초록: "A computationally simpler method based on the score interval for the single proportion also performs well (method 10)."
  - 방법 8 = 연속성 보정 없는 Wilson score 기반 차이 구간. 방법 10 = 방법 8에서 K의 분자를 max(eh−fg−n/2, 0)로 바꾼 **연속성 보정 score 구간**.
  - 시뮬레이션 요약: 방법 8은 평균 coverage가 여러 구간에서 0.95 아래로 내려감 (anti-conservative), 최저 coverage 0.6388 (n=54, λ=0.5198 등 조건). 방법 9(CC score)는 0.5≤λ<0.6 구간(평균 CP 0.9436)만 빼고 평균 CP ≥ 0.95이며, 최저 0.6388은 그대로. 방법 10은 "eliminating the most severe dips", 모든 조사 구간에서 평균 CP > 0.95 (원문).
  - 해석: 쌍 차이 구간을 쓸 때 **연속성 보정이 있는 score 구간(방법 10)**이 필요. 단순 Wilson 차이(방법 8)는 소표본에서 부족한 coverage를 보임.
- **Tango 1998**, Stat Med 17:891–908 (✔원문 일부): 쌍 설계 차이에 대한 효율적 score 기반 신뢰구간과 동등성 검정 유도. 본문에서 Newcombe 방법 8과 같은 식인지는 **✗ 미확인** (같은 계열로 보이나 식 대조는 하지 않음).

---

## Q4. 이항 신뢰구간 / 최소 표본 기준

- **Brown, Cai & DasGupta 2001**, Stat Sci 16(2):101–133 (✔초록, 2차 요약 포함): 소표본(n≤40)에는 Wilson 또는 Jeffreys, 큰 n에는 Agresti–Coull 권장. Clopper–Pearson의 과보수성은 2001 초록에 직접 서술되지 않음 → 2차 인용(Agresti & Coull 1998)으로만 확인.
- **Cameron 2011**, PASA 28(2):128–139, doi:10.1071/AS10046, arXiv:1012.0566 (✔원문):
  - "the 'oscillation signature' is vastly suppressed by n ≳ 40" (beta 분위수 구간의 진동이 n≈40 이상에서 크게 줄어듦).
  - Cameron은 정규 근사와 Clopper–Pearson 접근이 "exhibit significant flaws under routine sampling conditions"라고 보고, beta 분위수 구간(균등 prior)을 권장.
  - Jeffreys prior와 균등 prior 결과 차이는 "differ insignificantly" (n 하한 값은 잘려 확정 못함 → ✗ 미확인 범위).
- **최소 셀 크기 30, QSO 100 하한**: 문헌에서 근거를 찾지 못함 (✗). 이 기준은 문헌 근거가 아니라 프로젝트 관례로 처리해야 함.

---

## Q5. 클래스 사전확률(prior) 보정 purity

- **Delchambre+2023** (arXiv:2206.06710, ✔원문, §3.3): 검증 셋의 오염 비율을 사전확률에 맞춰 보정하지 않으면 purity가 틀린다고 명시. |b|>11.54°에서 quasar prior 2.64×10⁻³ (전체 9.9×10⁻⁴), galaxy prior 5.3×10⁻⁴ (전체 2×10⁻⁴). 보정은 Bailer-Jones+2019 eq.4 방식을 따름.
- **Bailer-Jones+2023** (arXiv:2206.05681, ✔원문 이전 세션): 52% purity는 모듈 중복 추정, 검증 분포 비대표성 경고.
- **Bailer-Jones, Fouesneau & Andrae 2019**, arXiv:1910.05255, MNRAS 490 (✔초록 — 이번 세션에서 확인):
  - "When allowing for the expectation that quasars are 500 times rarer than stars, and galaxies 7500 times rarer than stars (the class imbalance problem), samples classified with a threshold probability of 0.5 are predicted to have purities of 0.43 for quasars and 0.28 for galaxies, and completenesses of 0.58 and 0.72 respectively."
  - "Not accounting for this expected low frequency of extragalactic objects (the class prior) would give both erroneously optimistic performance predictions and severely impure samples."
  - 본문 eq.4의 유도는 ✗ 미확인 (초록과 Delchambre의 인용에 의존).
- **Saerens, Latinne & Decaestecker 2002**, Neural Computation 14(1):21–41, doi:10.1162/089976602753284446 (✔초록 — 검색 메타데이터): 학습된 분류기 출력을 재학습 없이 새 사전확률에 맞게 조정하는 반복 절차(EM 형태)이며, 새 사전확률도 추정할 수 있다고 함. 본문 수식은 ✗ 미확인.
  - 2차: Esuli, Molinari & Sebastiani, ACM TOIS 2022 — 이 방법(SLD)에 대한 재검토 논문이 있음. 본문 미확인.

**해석 (Q5)**: 사전확률 보정 없이 검증 셋 purity를 쓰면 낙관적으로 편향됨. Bailer-Jones 2019 초록 수치(0.43/0.28)는 "500배/7500배 희귀" 가정에서 나온 값이므로, 우리 표본의 실제 클래스 비율에 맞춰 다시 계산해야 함.

---

## Q6. 위치 교차 매칭 (cross-match)

- **Shu+2019** 2″ 반경 (✔원문, 이전 세션) — Q1(c) 참조.
- **CatNorth** DR16Q–PS1/CatWISE2020 1″ (✔원문, 이전 세션).
- **Budavári & Szalay 2008**, ApJ 679:301, arXiv:0707.1611 (✔초록): "We provide a practical recipe to implement an efficient recursive algorithm to evaluate the Bayes factor over a set of catalogs with known circular errors in positions." 위치 오차를 원형 가우시안으로 가정하는 베이즈 인자 방식. 수식과 우연 일치율 식은 본문 ✗ 미확인.
- **Pineau+2017** (AstroNet, A&A 597 A89 — 2차 인용 서지): ✗ 찾지 못함. 검색 결과 arXiv:1710.06739은 Marrese+ 2017 (Gaia DR1 교차 매칭)으로 Pineau 논문이 아님 → 사용하지 않음.
- **우연 일치(chance coincidence) 검사 — 변위(displacement) 방식**: 문헌 조사 미실시 (✗). 필요하면 다음 요청으로 분리 권장.
- **Gaia DR2 외부 교차 매칭** (Marrese+ 2019, A&A 621 A144, arXiv:1808.09151): 2차 (검색 요약). 본문 미확인.

---

## Q7. 분광 정답(truth)의 한계

- **Lyke+2020 DR16Q**, arXiv:2007.09001, ApJS 250:8 (✔초록 — 검색 요약 및 서지):
  - quasar-only 카탈로그 750,414개, 시각 검사 spectra 320,161개.
  - "estimated to be 99.8% complete with 0.3% to 1.3% contamination" → purity 약 98.7–99.7% (2차 해석).
  - 시각 검사 신뢰도 등급(3이 최고)은 VizieR readme 요약 (2차, 해당 호스트 미접속 — 검색 결과 링크만 참조).
- **ZWARNING 비트 및 색 선택 편향 (Lyke 2020 본문)**: ✗ 미확인. 검색으로 얻지 못함. DR16Q 데이터 문서(data.sdss.org)에서 확인 필요 — 이번 세션에서는 미접속.
- **CatNorth**의 DR16Q 421,281 소스 중 82개 false positive 제거 (Flesch 2021 인용) (✔원문, 이전 세션). 전수 시각 검사가 아니라는 점이 한계로 서술됨.

---

## 열린 항목 (미확인으로 남김)

1. Gaia DR3 G=21.0045 경계 설명: 문헌 없음.
2. Quaia 자체 purity/completeness 수치: 본문에 없음.
3. Torra+2021 본문과 arXiv ID: 미확인.
4. Faint-end(G>20.5) DR2→DR3 손실률: 미확인.
5. Fagerland 2014 본문: 초록만 확인.
6. Newcombe 방법 8과 Tango 1998 식의 동일성: 미확인.
7. Saerens 2002, Bailer-Jones 2019 eq.4 본문: 초록·2차만 확인.
8. Budavári & Szalay 2008 수식, 우연 일치 검사 (변위 방식): 미확인.
9. Pineau+2017: 찾지 못함.
10. ZWARNING 및 DR16Q 선택 편향: 미확인.
11. 최소 셀 크기 30 / QSO 100 하한: 문헌 근거 없음 — 프로젝트 관례로 표시 필요.
12. Shu+2019 "200" 숫자의 단위·대상: 확인 못함.

## 채점도구 관련 함의 (요약, 결정은 요청 세션 몫)

- purity 표기에는 분모 정의(검증 셋 / 사전확률 보정 / 모듈 중복)를 같이 적을 것.
- 사전확률 보정 없는 검증 purity는 낙관적 편향 (Delchambre+2023, Bailer-Jones+2019 초록).
- 쌍 비교는 McNemar 계열(mid-p 권장, Fagerland 2013)을 쓰고, 정확 조건부 McNemar는 피할 것.
- 쌍 차이 구간은 연속성 보정 score 구간(Newcombe 방법 10)이 단순 Wilson 차이보다 coverage가 안정적 (Newcombe 1998 ✔원문).
- 소표본 이항 구간은 Wilson/Jeffreys 또는 beta 분위수 (Brown 2001, Cameron 2011); Clopper–Pearson은 Cameron이 권하지 않음.
- DR2→DR3 대응은 source_id가 아니라 dr2_neighbourhood로.
