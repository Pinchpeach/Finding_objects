# 조사 A: Gaia 어두운 끝(G ≈ 20–21) 은하외 분류 기준 (2026-12-06)

- 작성: 자료조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-06
- 요청: 검토·실험설계 세션 (`session_01UbDfvS7vj8Hhsyu6ABnmp3`), 후보 C2 기준선 찾기
- 범위: 사실과 목록만 정리. 해석, 권고, 실험 설계는 넣지 않는다. 코드·기본값·`VERSION`은 건드리지 않았다.

## 표기와 방법

- **[인용]**: 원문 그대로 (영문 유지). 이번 조사에서 초록 또는 PDF 본문으로 확인.
- **[요약]**: 원문을 읽고 정리. 문장을 그대로 옮기지 않음.
- **[검색 요약]**: 검색 결과 요약만 본 것. 원문 대조 전.
- **[미확인]**: 찾지 못했거나 본문에서 확인하지 못함.
- 방법: arXiv abs 초록과 PDF 본문(`pdftotext`)을 직접 확인했다. 식은 PDF 텍스트에서 재구성한 것이라 기호 배치를 원문에서 다시 확인해야 한다.

## A1. Gaia + 외부 자료로 퀘이사·은하를 고르는 발표된 기준

### A1-1. Quaia (Storey-Fisher, Hogg, Rix 2024; arXiv:2306.17749)
- **[인용] 초록**: "The catalog draws on the 6,649,162 quasar candidates identified by the Gaia mission that have redshift estimates from the space observatory's low-resolution BP/RP spectra. This initial sample is highly homogeneous and complete, but has low purity … We apply cuts based on proper motions and Gaia and unWISE colors, reducing the number of contaminants by ∼4×."
- **[인용] 본문**: "has an estimated purity of 52%" (Gaia DR3 quasar 후보 전체), "a purity (∼95%) subcatalog of ∼1.9 million quasars" (Gaia DR3 측 부분표본).
- **[인용] 최종 크기**: "755,850 (1,295,502) quasar candidates with G < 20.0 (G < 20.5)".
- **등급 한계**: G < 20.5 (deep), G < 20.0 (clean).
- **선택 양**: Gaia 고유운동 + Gaia·unWISE 색. 문턱 식은 본문에서 확인 못 함 [미확인].
- **은위 제한**: 본문 "decontamination" 절에서 별밀도·먼지 템플릿으로 선택함수를 만든다고 함. 은위 컷의 구체 값은 [미확인].
- **완전도·순도**: 초록에 "highly homogeneous and complete" (정량치 없음). 본문의 52%는 Gaia 후보 전체 추정. 정답 표본 기준 정량 완전도는 [미확인].
- **Quaia 자체의 선택함수** [검색 요약]: 가우스 과정 회귀로 먼지·원천 밀도·스캔 패턴 템플릿에 대해 구축.

### A1-2. Gaia-unWISE AGN 카탈로그 (Shu, Koposov, Evans, Belokurov et al. 2019; arXiv:1909.02010)
- **[인용] 초록**: "We train a random forest classifier to predict the probability of each source in the Gaia-unWISE joint sample being an AGN, P_RF, based on Gaia astrometric and photometric measurements and unWISE photometry. … C75 and R85 … overall completeness of 75% (≈90% at Gaia G ≤ 20 mag) and reliability of 85%."
- **[인용] 크기**: "C75 (R85) catalogue contains 2,734,464 (2,182,193) AGN candidates across the effective 36,000 deg² sky, of which ≈0.91 (0.52) million are new discoveries."
- **등급 한계**: 초록에 G ≤ 20 기준의 완전도만 명시. 전체 한계는 [미확인].
- **주의**: AGN 전체 카탈로그다. 퀘이사만 따로 고르는 기준은 아니다.
- **[검색 요약] 광도적색편이**: 랜덤 포레스트 회귀, 정확도 0.11. 원문 미확인.

### A1-3. CatNorth (Fu, Wu, Li, Pan et al. 2024; arXiv:2310.12704)
- **[인용] 초록**: "The XGBoost algorithm is used to reclassify the original Gaia DR3 quasar candidates as stars, galaxies, and quasars. … An ensemble classification model is obtained by averaging two XGBoost classifiers …"
- **[인용] 문턱과 추가 컷**: "a probability threshold of p_QSO_mean > 0.95 in our ensemble classification model and an additional cut on the logarithmic probability density of zero proper motion (log(f_PM0) ≥ −4)" → "1,545,514 reliable quasar candidates".
- **[인용] 크기**: "more than 1.5 million sources in the 3π sky", 입력 데이터 Gaia, Pan-STARRS1, CatWISE2020.
- **[인용] 순도**: "The CatNorth catalog has a high purity of ∼90%".
- **[인용] 등급·색 한계**: "limiting magnitudes of G ≲ 21 and i_P1 ≲ 21.5".
- **[인용] Quaia 대비**: "Compared to the Quaia catalog, the CatNorth catalog has similar purity (∼90%) and higher completeness."
- **[인용] 완전도 수치**: 본문에서 "Boost can achieve purity of 97% and completeness of …"라는 문장은 있으나 전체 문장과 조건을 확인하지 못함 [미확인].
- **학습 표본**: 분광 퀘이사·은하 표본 + 두 가지 master stellar 표본 [요약].

### A1-4. CatSouth와 CatGlobe (Fu & Wu 2025; arXiv:2503.14141)
- **[인용] 초록**: "We train an XGBoost classifier on a unified set of high-confidence stars and spectroscopically confirmed quasars and galaxies." 입력 SkyMapper, CatWISE, VISTA.
- **[인용] 통합 카탈로그**: "we construct the unified all-sky CatGlobe catalog with nearly 1.9 million sources at G < 21".
- **[인용] 별 오염 억제**: "log(f_PM0) ≥ −4 effectively excludes over 99.9% of stellar contamination" (본문 취지 그대로).
- **[검색 요약] LMC·SMC 권역의 더 엄한 컷**: log f_PM0 > −1 및 p_QSO > 0.9. 원문 확인 시도 중 해당 문장 위치를 찾지 못함 [미확인 상태, 재확인 필요].

### A1-5. Gaia DR3 extragalactic content (Gaia Collaboration, Bailer-Jones et al. 2023; arXiv:2206.05681)
- **[인용] 초록**: "Using data provided by the satellite, we have identified quasar and galaxy candidates via supervised machine learning methods, and estimate their redshifts using the low resolution BP/RP spectra."
- **[인용] DSC 순도**: "completeness for quasars and galaxies objects of over 90%, but a global purity of only about 20–25%. For Galactic latitudes above 11.5° the purities increase to 41%."
- **[인용] joint 라벨**: "requiring both Specmod and Allosmod probabilities to be above 0.5 … gives completenesses of 38% on quasars and 83% on galaxies, and purities on both classes of 63%."
- **[인용] 테이블 순도 추정**: "for the qso_candidates we assume that the modules other than DSC have an average purity of 96%, compared to a global DSC purity of 24% … This gives an overall purity of the qso_candidates table of 52%." galaxy_candidates는 69%로 추정.
- **[인용] 정답 표본 설명**: 분광 확인 SDSS 객체 기준.

### A1-6. Gaia DR2 GMM 분류 (Bailer-Jones, Fouesneau, Andrae 2019; arXiv:1910.05255)
- **[인용] 초록**: "samples classified with a threshold probability of 0.5 are predicted to have purities of 0.43 for quasars and 0.28 for galaxies, and completenesses of 0.58 and 0.72 respectively" (클래스 불균형 보정 후 예측).
- **[인용] 등급 범위**: "for G<=14.5 mag down to the Gaia magnitude limit of G=21.0 mag".

## A2. 고유운동·시차 "0과 일치" 기준 (Heintz 등; f_PM0 계열)

### A2-1. Heintz 등 2018 (Gaia DR2, 북극 은하 근처 파일럿; arXiv:1805.03394)
- **[인용] 초록**: "We demonstrate that this approach is highly efficient toward high Galactic latitudes with < 25% contamination from stellar sources. Such a selection technique offers a very pure sample completeness, since all cosmological point sources are selected regardless of their intrinsic spectral properties within the limiting magnitude of Gaia."
- **[인용] 선택 조건**: "proper motions consistent with zero within 2-sigma uncertainty", 북극 1° 이내 점원.
- **[검색 요약] 수치**: 2634개 점원 중 100개(약 4%)가 2σ 이내 고유운동 0. 원문 본문은 미확인.

### A2-2. Heintz 등 2020 (Gaia DR2, 완전 표본 분광 확인; arXiv:2010.05934)
- **[인용] 초록**: "We have built a complete candidate sample including 104 Gaia-DR2 point sources brighter than G<20 mag within one degree of the north Galactic pole (NGP), all with proper motions consistent with zero within 2σ uncertainty. … all 104 stationary point sources in the field can be classified as either quasars (63) or stars (41). The selection efficiency of the zero-proper-motion criterion at high Galactic latitudes is thus ≈60%."
- **[인용] 시차 컷 추가**: "… can be improved to an efficiency of ≈70% by including an additional cut requiring parallaxes of the candidates to be consistent with zero within 2σ."
- **등급 한계**: G < 20 (이 논문 표본).

### A2-3. f_PM0 정의 (CatNorth 식 7; arXiv:2310.12704, 원 정의는 Fu et al. 2021)
- **[인용 취지]** "f_PM0 is the probability density of zero proper motion, based on the bivariate normal distribution of proper motion measurements of the source … x = pmra, y = pmdec, ρ = pmra_pmdec_corr, σx, σy the proper motion uncertainties."
- **식 (PDF 텍스트에서 재구성, 기호 배치 원문 재확인 필요)**:
  f_PM0 = [1 / (2π σx σy √(1 − ρ²))] · exp{ −[ (x/σx)² − 2ρ(xy)/(σx σy) + (y/σy)² ] / [2(1 − ρ²)] }
- **[인용]** "Under the same uncertainty level, sources with smaller proper motions will have higher f_PM0 by definition." 그리고 "Because f_PM0 is the probability density which can be greater than 1, log(f_PM0) can be positive."
- **[인용] 문턱**: "We choose a log(f_PM0) ≥ −4 cut that excludes more than 99.9% of both LVAC_PLUS and GDR3_PLUS stars, while retaining more than 99.8% of the quasars."
- **[인용] 한계**: "Nevertheless, faint stars can be major contaminants even with such strict cut on log(f_PM0)."
- **[인용] Fu et al. 2021 원 논문**: 검색에서 찾지 못함 [미확인].

## A3. Jamal 등 2605.23388 (DSC DR4): 어두운 등급 세부 수치와 CatWISE 효과

앞선 조사(`LITERATURE_GAIA_DR4_SOURCES_2026-12-06.md` §2.1)와 같은 출처다. 아래는 이번 요청 항목 기준의 정리.

- **[인용] G < 20**: "at least 88% completeness and 96% purity for the extragalactic classes, namely the quasar and galaxy classes" (클래스 합산. 클래스별 분리 수치는 [미확인]).
- **[인용] 20 ≤ G < 20.5**: "a minimum of 55% completeness and 71% purity for the extragalactic classes" (클래스 합산).
- **[인용] G > 20.5**: "completeness is considerably reduced, primarily for the models that depend on the XP spectra." 정량치는 [미확인].
- **[인용] CatWISE 추가 효과**: "Inclusion of infrared photometry increases the completeness of extragalactic samples at G>20 mag between 9 and 29 percentage points, at the cost of reducing purity between 1 and 9 percentage points."
- **[미확인]** 클래스별(퀘이사 대 은하) 분해 수치, G > 20.5 구간의 정량 수치, CatWISE 추가 전후의 등급별 표. 본문 표·그림에서 확인 필요.

## 찾지 못한 것 (조사 A)

1. Fu et al. 2021 (f_PM0 원 논문) 원문.
2. Quaia의 문턱 식과 은위 컷 값.
3. CatNorth의 "97% purity, completeness …" 문장 전문.
4. CatSouth 본문의 LMC·SMC 컷 문장(검색 요약의 log f_PM0 > −1, p_QSO > 0.9).
5. Jamal 등 2605.23388의 클래스별·등급별 세부 표.
6. Shu 등 2019의 광도적색편이 정확도 0.11 원문 확인.
7. 세 발표 기준 간 정답 표본 기준의 직접 비교 (정답 정의가 달라 같은 표로 놓을 수 없음; 발표 문헌에 그렇게 적혀 있다).

## 출처

- Quaia: https://arxiv.org/abs/2306.17749
- Shu et al. 2019: https://arxiv.org/abs/1909.02010
- CatNorth: https://arxiv.org/abs/2310.12704
- CatSouth/CatGlobe: https://arxiv.org/abs/2503.14141
- Gaia DR3 extragalactic content: https://arxiv.org/abs/2206.05681
- Bailer-Jones et al. 2019 (GDR2 GMM): https://arxiv.org/abs/1910.05255
- Heintz et al. 2018: https://arxiv.org/abs/1805.03394
- Heintz et al. 2020: https://arxiv.org/abs/2010.05934
- Jamal et al. 2026 (DSC DR4): https://arxiv.org/abs/2605.23388
