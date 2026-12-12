# 문헌 조사 K-M2S-2 (2026-12-12)

요청 세션: `session_01UbDfvS7vj8Hhsyu6ABnmp3` (연구 방향 세션, 둘째 요청)
범위: 문헌·문서만 조회. vizier.* 질의 호스트와 천문 아카이브 질의는 열지 않음. 문헌은 arXiv·출판사·학회 사이트에서 받은 PDF/초록, 그리고 검색 결과(2차)만 사용. 외부 요청에 사용자 이름·이메일·프로젝트명을 넣지 않음.

검증 수준: ✔원문 (PDF 본문에서 인용 확인) / ✔초록 (초록만) / 2차 (검색 요약 또는 다른 논문의 인용) / ✗미확인 (찾지 못했거나 본문에서 확인 못 함)

---

## 1. 분광 정답의 오분류 (Q1)

### 1-a. SDSS/BOSS 파이프라인 분류와 ZWARNING
- **Bolton 외 2012**, arXiv:1208.0022 (BOSS DR9 spectroscopic pipeline, AJ) (✔원문)
  - 원문: "Redshift classification errors for all objects are reported by the ZWARNING bitmask keyword."
  - 원문: "fewer than 0.3% of objects classified as quasars with ZWARNING = 0 by idlspec2d have misidentified the observed emission lines … leading to redshift errors Δz > 0.1."
  - 원문: "About 12% of the quasar targets in the CORE and BONUS samples are assigned a non-zero ZWARNING flag … Visual inspection reveals that 13% of these objects are truly quasars."
  - 원문: "Of those objects that are classified with ZWARNING = 0 as quasars in idlspec2d, approximately 1% are revealed to be stars. … only 23 objects classified as stars with ZWARNING = 0 are shown to be quasars in visual inspection."
  - 해석: 이 수치는 DR9 시각 검사 표본(189,018 spectra) 기준이다. **"별로 분류된 것 중 실제 QSO의 비율"은 분모(별로 분류된 전체 수)가 주어지지 않아 계산 불가 (✗).** 23개라는 절대 개수만 확인.
  - ZWARNING 비트 정의 전체는 Bolton 2012 본문에 없고 SDSS 비트마스크 페이지 참조만 있음 (✗ 비트별 의미 미확인).
- **Lyke 외 2020 (DR16Q)**, arXiv:2007.09001, ApJS 250:8 (✔원문)
  - 분광 정답 평가식: Comp = (N_pq + N_vq) / N_tq (식 1), Contam = N_nq / (N_tq + N_nq) (식 2). N_pq: 파이프라인이 QSO로 맞게 분류한 수, N_vq: 시각 검사로 확인한 QSO 수, N_nq: QSO로 잘못 분류된 스펙트럼 수.
  - 기준 표본은 SDSS-III/SEQUELS (Myers+2015 §5.1). 결과: completeness 99.2%, contamination 0.5% (원문: "we calculated a completeness of 99.2% and a contamination of 0.5%"). 저자들은 이 표본이 eBOSS 전체의 신호대잡음비를 대표하지 않는다고 명시.
  - DR16Q 최종 수치: "estimated to be 99.8% complete with 0.3%–1.3% contamination" (✔초록). 낮은 S/N 무작위 표본 10,000개 중 DR14Q 시각 검사에서 QSO로 분류된 일부를 DR16Q에서 비-QSO로 재분류 → contamination 0.3%(DR14Q 분류 사용) 또는 1.3%(DR16Q 분류 사용) (✔원문).
  - 시각 검사 대상 선정: 파이프라인 AUTOCLASS 결과에 기반하며, QuasarNET 적용 후 검사 대상이 약 0.6% (8,581 spectra)로 줄었다 (✔원문). ZWARNING3 필드의 UNPLUGGED, SKY, LITTLE COVERAGE, BAD TARGET, NODATA 플래그가 있는 객체는 superset에서 제거 (✔원문).
  - **"별로 분류된 것 중 실제 QSO 비율" 추정: 이 논문에서는 찾지 못함 (✗).** Comp/Contam 식은 QSO 쪽 정의이며, 별 분류 오류율은 별도 수치가 없음.
  - ZWARNING의 정확한 의미는 DR16Q 본문이 각주로 SDSS 비트마스크 페이지를 가리킴 → ✗ (이번 세션에서 접속하지 않음).

### 1-b. 파이프라인 분류 + 시각 검사 통합 방식
- Lyke 외 2020 (✔원문): 자동 분류(AUTOCLASS DR14Q)와 QuasarNET 결과로 검사 대상을 고르고, 검사된 스펙트럼은 CLASS_PERSON 열에 시각 검사 결과 (Table 2). 시각 검사에서 QSO가 아닌 것은 "non-quasar"로 남기고 z는 보정하지 않음 (Z_VI = −1).
- Bolton 외 2012 (✔원문): 시각 검사는 idlspec2d 출력을 출발점으로 쓰고, 시각 검사 후 z 보정 및 PCA 재적합.

### 1-c. 색 선택이 완전도에 주는 편향
- **Richards 외 2002**, arXiv:astro-ph/0202251, AJ 123, 2945 (✔원문, 이번 세션에서 본문 확인)
  - 원문: "Nearly 95% of previously known quasars are recovered (based on 1540 quasars in 446 square degrees). The overall completeness, estimated from simulated quasars, is expected to be over 90%, whereas the overall efficiency (quasars:quasar candidates) is better than 65%."
  - 원문 (§4.1): "the SDSS quasar target selection algorithm targets 1456 of 1540 (94.5%) of known quasars … and establishes an upper limit to the completeness of our algorithm with respect to real AGN."
  - 원문: "the completeness of the algorithm at z ∼ 3.5 and z ∼ 4.5 was unacceptably low" (초기 알고리즘에서 확인된 문제).
  - 해석: 완전도의 분모가 "이미 알려진 퀘이사"이므로 기존 표본이 이 알고리즘과 같은 공간에 치우쳐 있을 가능성이 있다. 저자들도 **상한**이라고 적음. 완전도를 z·등급의 함수로 나타낸 것은 시뮬레이션 격자 기반 (Fig. 10).
- Lyke 외 2020 §2 (✔원문): CORE 표적 선정은 SDSS 점원, g<22 또는 r<22, XDQSOz 확률 >20% (z>0.9), WISE–optical 색 컷 적용. 밀도 ∼70 deg⁻². 색 선택에 의한 완전도 편향의 정량 값은 이 절에서 찾지 못함 (✗).
- Ross 외 2012 (arXiv:1105.0606, BOSS 표적 선정 DR9): 이전 노트 인용. 이번 세션에서는 완전도 편향 절을 확인하지 않음 (✗).
- 2차 (검색 요약): Vanden Berk 외 2005의 색 선택 완전도 약 93.8%, Richards 2002 z≈2.5 부근 선택 확률 급락 (Richards 2006 등 후속 연구). 본문 확인 ✗.

---

## 2. Gaia DR2 → EDR3/DR3 faint 원천 손실 (Q2)

- **Fabricius 외 2021, Gaia EDR3 catalogue validation**, A&A 649, A5, arXiv:2012.06242 (✔원문)
  - 원문: "If we use a closeness limit of 10 mas, as many as 3.8% sources have vanished. … if we relax it to 50 mas it is only 0.61% of the sources. Going all the way to 200 [mas], 0.18% are still missing."
  - 원문: "In the faint end, the fraction of missing sources is very small at 18 mag, it increases slowly until 20.7 mag after which it [rises] reaching 20% at 21.1 mag."
  - 해석: G>20.5 구간에서 손실률은 20.7 mag 이후 급증해 21.1 mag에서 약 20%. 다만 문장이 PDF 추출에서 잘려 있고, 그림 1은 50 mas 기준이라 정확한 기준 반경은 **✗ 확정 못함** (맥락상 50 mas 근접 기준으로 보이나 원문 확인 필요).
- **Torra 외 2021, EDR3 source list cross-match**, A&A 649, A10, arXiv:2012.06420 (✔원문, 서지 포함)
  - 원문 (§ 삭제 소스 비율): "Of these 7.3% of sources without matched transits, about 57% have been deleted because they did correspond to a spurious detection … The remaining 43% … are deleted during the final cluster-source assignment … We note that the percentage of deleted sources is higher at the faint end because spurious detections are more frequent in this magnitude regime."
  - 원문 (HPM): "the number of HPM sources has decreased by about 85% at the faint end (G > 18)".
  - 해석: 정성적으로 faint end에서 삭제 비율이 높다는 것은 원문 확인. **G>20.5 구간의 정량 손실률은 ✗ 미확인.**
- Gaia DR3 문서 원천 목록·dr2_neighbourhood 절 (2차, 검색 요약): 2.93% 수치 인용. 원문 ✗.

## 3. 우연 일치율 실무와 Pineau 2017 서지 (Q3)

- **Pineau 외 2017, "Probabilistic multi-catalogue positional cross-match"**, A&A 597, A89, DOI 10.1051/0004-6361/201629219, arXiv:1609.00818 (✔원문 초록 — 서지 일치 확인; 권·쪽은 2차 메타데이터). 요청 서지 **맞음**.
  - 원문 초록: "We thus call this cross-match a χ-match … The volume of the χ-test domain of acceptance – a 2(n − 1)-dimensional acceptance ellipsoid – is used to estimate the expected numbers of spurious associations. … We validated our theoretical results by generating and cross-matching synthetic catalogues."
  - 식 (85) (✔원문): n̂_{A∩B} = n_A n_B k_γ² — 두 목록의 개수와 허용 영역 면적 k_γ²으로 **밀도 기반 기대 우연 쌍**을 계산.
  - 무작위 배치 시험 (✔원문, §시뮬레이션 절): 입력 면적을 반경 0.42° 원으로 두고, 각 천체를 균일 분포로 무작위 배치한 뒤 카탈로그별 위치 오차 분포에서 오차를 뽑아 위치를 흐린다(blur). 이후 같은 방식으로 대조해 우연 대응 수를 셈. 식 (170)–(171)이 무작위 배치 결과를 밀도 기반 기대값과 비교하는 형태.
  - "The results we obtain do not depend on the order used to cross-correlate the catalogues." (✔원문)
- **Budavári & Szalay 2008**, ApJ 679:301, arXiv:0707.1611 (✔초록): 원형 위치 오차를 가진 여러 카탈로그에 대한 베이즈 인자 재귀 알고리즘. 수식 본문 ✗.
- **위치를 옮겨 다시 대조하는 시험을 쓴 목록 논문의 예**: 이번 세션에서는 Pineau 2017 자체의 합성 카탈로그 검증 외에 실제 목록 논문의 적용 예를 찾지 못함 (✗). 후보로 Gaia DR2 외부 교차 매칭 (Marrese 외 2019, A&A 621 A144, arXiv:1808.09151)은 2차 검색 요약에서만 확인했고 우연 일치 절은 확인하지 않음 (✗).

## 4. 짝 비율 차이 구간의 권고 (Q4)

- **Fagerland, Lydersen & Laake 2014**, Stat Med 33(16):2850–2875, doi:10.1002/sim.6148 (✔초록, Europe PMC 원문 초록):
  - 원문: "For the difference between proportions, we recommend two simple confidence intervals with closed-form expressions and the asymptotic score interval."
  - **어떤 두 구간인지는 초록에 없음 → ✗ 미확인.** Newcombe 방법 10은 닫힌 형식(closed-form) 구간이고 Tango 1998은 점수(score) 기반이므로 후보는 될 수 있으나 본문 대조를 못 했음. 따라서 "Newcombe 10 대 Tango 중 무엇을 권하는가"는 **답 불가**.
  - 같은 초록: 쌍 검정은 "asymptotic McNemar test and the McNemar mid-p test" 권장 (✔초록).
- **Newcombe 1998**, Stat Med 17:2635–2650 (✔원문): 방법 10 = "CC to K" (분자 max(eh−fg−n/2, 0)로 연속성 보정한 score 구간).
  - 95% 구간, 9,100개 매개변수 점, 10 ≤ n ≤ 100 (원문 coverage 표): 방법 10 평균 coverage 0.9672, **최저 coverage 0.9031**. 비교: 방법 8 최저 0.6388, 방법 9 최저 0.6388 (원문 표).
  - 90% 구간 표: 방법 10 평균 0.9301, 최저 0.8572.
  - 큰 n에서 방법 10 평균 coverage 0.9776 (원문).
  - 원문: "the mean CP exceeded 0.95 for each of the zones examined" (방법 10).
- **Tango 1998**, Stat Med 17:891–908 (✔원문 일부): 쌍 설계의 효율적 score 구간과 동등성 검정. Newcombe 방법 8과 식이 같은지는 ✗.

## 5. 클래스 사전확률 보정과 별:퀘이사 비 (Q5)

- **Bailer-Jones 외 2019**, arXiv:1910.05255 (✔원문 본문):
  - 사전확률 설정 (원문): "we adopt a class prior of (star, quasar, galaxy) = (7500, 15, 1), which when normalized is (0.997871, 0.001996, 0.000133)."
  - 근거 (원문): GDR2 전체의 ~10억 소스 중 "one million quasars or AGN in GDR2 … would imply a ratio to stars of 1700:1. However, these have certainly missed some quasars, especially at low Galactic latitudes. We choose to adopt a slightly higher ratio of 500:1."
  - 재가중 (원문): "re-weight the confusion matrix to reflect the class prior, by multiplying each row of the confusion matrix by π_k … This adjustment affects the purities … but not the completenesses."
  - 식 (4)의 정확한 형태는 PDF 추출이 깨져 ✗ 확인 (대략 λ_k ∝ π_k/α_k, α_k는 균형 테스트 셋의 클래스 비율로 읽힘).
  - 초록 수치 (✔초록): 0.5 임계값에서 퀘이사 purity 0.43, completeness 0.58; 은하 purity 0.28, completeness 0.72.
- **Delchambre 외 2023** (Apsis III, arXiv:2206.06710, 이전 세션 ✔원문): |b| > 11.54°에서 quasar prior 2.64×10⁻³, galaxy 5.3×10⁻⁴; 전체 quasar prior 9.9×10⁻⁴, galaxy 2×10⁻⁴.
  - 별:퀘이사 비 (이 값들로부터 계산, 근사): 1/(2.64×10⁻³) ≈ 380:1 (|b|>11.54°), 1/(9.9×10⁻⁴) ≈ 1,010:1 (전체). 은하는 각각 약 1,890:1, 5,000:1.
  - 주의: 이 값들은 Gaia 표본 전체 기준이며 등급·은위별 표가 아님.
- **DSC 사전 표 (2차)**: 2021 DSC 검증 보고서에서 퀘이사 1/1000, 은하 1/5000 (상대 사전확률) — 검색 요약에서만 확인, 원문 ✗.
- **등급·은위별 별:퀘이사 수 비 (r ≈ 21–23, "Gaia 없음" 층)**:
  - 이전 노트 값 재인용 (✔원문, N 요청): Ross 외 2012 Fig. 1 점원 ~1000 deg⁻² mag⁻¹ (g 21–22), Palanque-Delabrouille 외 2016 QSO 84.9 (r 21–22), 135.5 (r 22–23) deg⁻² mag⁻¹ → 별:QSO ≈ 11–12 (g 21–22 근사). Bilir 외 2008의 경도 의존성 ~2.6배.
  - **Robin 외 2003 (Besançon 모형)**: A&A 409, 523, arXiv:astro-ph/0401052 (✔서지, 검색 요약). 은위·등급별 별 계수 표는 본문 확인 ✗.
  - 결론: "Gaia 없음" 층에서 등급·은위별로 바로 쓸 수 있는 별:퀘이사 비 표는 **찾지 못함**. 위 Gaia 전체 사전 값과 N 노트의 r 21–23 점원 비를 임시 범위로만 쓸 수 있음.

## 6. 정리 (K-M2S-2 답변 요약)

| 질문 | 확보 | 못 찾은 것 |
|---|---|---|
| 1. 별 → 실제 QSO 비율 | Bolton 2012 ✔원문: ZWARNING=0 QSO 중 ~1%가 별, 별 중 23개가 QSO (DR9 시각 검사) | 분모 없는 비율 ✗; ZWARNING 비트 정의 ✗ |
| 1. 분광 정답 통합 방식 | Lyke 2020 ✔원문: 식 (1)(2), SEQUELS 기준 99.2%/0.5%, 시각 검사 흐름 | — |
| 1. 색 선택 완전도 편향 | Richards 2002 ✔원문: 94.5% (알려진 QSO 기준, 상한), z≈3.5/4.5 결함 | 색 선택 편향의 정량 보정 ✗ |
| 2. faint 원천 손실 | Fabricius 2021 ✔원문: 20.7 mag 이후 증가, 21.1 mag에서 약 20% (기준 반경 확정 ✗); Torra 2021 ✔원문: faint end 삭제 비율 높음 | G>20.5 정량 손실률 ✗ |
| 3. 우연 일치 실무 | Pineau 2017 ✔원문: 식 (85) 밀도 기대값, 무작위 배치 + 위치 blur 시험 | 실제 목록 논문의 시험 적용 예 ✗ |
| 3. Pineau 서지 | 일치 확인 (A&A 597 A89, arXiv:1609.00818) | — |
| 4. Fagerland 2014 구간 권고 | 초록: "two simple CIs with closed-form expressions and the asymptotic score interval" | 두 구간의 이름 ✗ (Newcombe 10 vs Tango 답 불가) |
| 4. Newcombe 방법 10 최저 coverage | ✔원문: 95%, 10≤n≤100, 최저 0.9031, 평균 0.9672 | — |
| 5. Bailer-Jones 2019 사전 보정 | ✔원문: (7500,15,1), 500:1 근거, 행별 π_k 곱 | 식 (4) 정확한 형태 ✗ |
| 5. 등급·은위별 별:퀘이사 | Gaia 전체 380:1 / 1010:1 (계산), N 노트 r 21–23 비 ~11–12 | Robin 2003 수치 ✗, DSC 표 2차 |

## 7. 열린 항목

1. Fagerland 2014 본문 (두 구간 이름) — PubMed/Wiley 본문 미접속.
2. Fabricius 2021 faint-end 그림 1 기준 반경 확정.
3. Torra 2021 G>20.5 정량 손실률.
4. Richards 2002 및 Ross 2012의 색 선택 완전도 편향 정량값 (Richards는 §4.1 상한 문장만 확인).
5. Bailer-Jones 2019 식 (4) 정확한 형태.
6. Robin 2003 은위·등급별 표.
7. 목록 논문에서의 우연 일치 시험 적용 예.
