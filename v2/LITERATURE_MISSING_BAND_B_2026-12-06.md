# 조사 B: 측광 밴드가 빠진 천체의 분류 (독자성 확인, 2026-12-06)

- 작성: 자료조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-06
- 요청: 검토·실험설계 세션 (`session_01UbDfvS7vj8Hhsyu6ABnmp3`), 후보 C3
- 질문: 측광 밴드 결측을 명시적으로 다루는 천체 분류·측광 적색편이 연구가 있는가? 결측 패턴별 모형, 결측 지시 변수, 대체(imputation) 등.
- 범위: 사실과 목록만 정리. 해석, 권고, 실험 설계는 넣지 않는다. 코드·기본값·`VERSION`은 건드리지 않았다.

## 표기와 방법

- **[인용]**: 원문 그대로 (영문 유지). arXiv 초록 또는 PDF 본문에서 확인.
- **[요약]**: 원문을 읽고 정리.
- **[검색 요약]**: 검색 결과 요약만 본 것. 원문 대조 전.
- **[미확인]**: 찾지 못했거나 본문에서 확인하지 못함.
- A&A 저널 페이지는 접근이 차단되었다(HTTP 403). 2026 CSST 논문은 arXiv 판본(2605.13219)으로 확인했다.

## 결론 요약 (사실만)

- 측광 결측을 명시적으로 다룬 연구는 **있다**. 다만 확인된 것은 대부분 (a) 측광 적색편이 또는 (b) 특정 망원경 자료 한 종류에 대한 것이다.
- **별·은하·퀘이사 3클래스 분류에서 결측 패턴별로 성능 저하와 회복을 정량화한 연구는 이번 검색에서 찾지 못했다.** 검색 문구를 바꿔 여러 차례 확인했다.
- 결측 처리의 방식은 (i) 결측 값 대체(KNN, iterative imputer, GAIN, SAITS), (ii) 결측을 특징으로 두는 희소성 인지 모형(XGBoost 계열 기본 분기 처리, ARIADNE), (iii) 결측 패턴별로 모형을 따로 학습, 이 세 갈래로 나뉜다.
- 2026 CSST 논문은 결측 메커니즘이 MCAR·MAR과 MNAR(플럭스 한계)로 다르며, 일반 대체 모형은 MNAR에서 해롭다고 보고한다. 결측 원인이 "측정 불가"와 "천체가 흐림"으로 구분된다는 점이 핵심 근거다.

## B1. 측광 적색편이 (MNAR·대체 중심)

### B1-1. CSST 결측 대체 비교 (2026; arXiv:2605.13219, A&A 709, A239 [검색 요약]로 추정 동일 논문)
- **[인용] 초록**: "missing photometric bands are a common observational challenge that can significantly degrade photo-z estimation accuracy. … We benchmark a range of representative machine learning (ML) and deep learning (DL) architectures, identifying k-nearest neighbors (KNN) and the attention-based SAITS model as the leading performers. … Our results show that KNN yields the highest accuracy under idealized missing completely at random (MCAR) conditions with complete training sets, whereas robustness tests reveal that SAITS significantly outperforms KNN when training data is incomplete or when applied to realistic mixed-mechanism scenarios."
- **[인용] 도메인 일치**: "domain consistency between training and testing missingness patterns is a prerequisite for optimal performance, highlighting the risks of domain shift in supervised regression tasks."
- **[인용] MNAR**: "while general imputation models are highly effective for MCAR and missing at random (MAR) data, they are detrimental when applied to missing not at random (MNAR) data arising from flux limits, as statistical models fail to capture the physical information inherent in these non-detections."
- **[인용] 권고 방향**: "we advocate for more sophisticated architectures capable of disentangling stochastic missingness from physical non-detections."
- **자료**: CSST 모의 자료.
- **보고 수치**: 초록에 정량치 없음. 본문 표는 미확인.

### B1-2. CSST GAIN 대체 (Luo 등; arXiv:2406.01719)
- **[인용] 초록**: "we employ a deep learning method called Generative Adversarial Imputation Networks (GAIN) to impute the missing photometric data in CSST … when the data missing rate is below 30%, the imputation of photometric data exhibits high accuracy, with higher accuracy in the g, r, i, z, and y bands compared to the NUV and u bands."
- **결측 지시 변수**: 초록에 언급 없음 [미확인].
- **성능 수치**: 초록에 정량치 없음.

## B2. 별·은하·퀘이사 또는 하위 분류 (분류 중심)

### B2-1. VEXAS DR2 (Maravelias 등 계열 아님; arXiv:2103.09257)
- **[인용] 초록**: "We develop feature imputation to classify also objects for which magnitudes in one or more bands are missing. We classify in total ~90 million objects in the Southern Hemisphere." 3클래스 (별·은하·퀘이사), 앙상블 32개 모형.
- **[인용] DR2 갱신**: "The DR2 tables update the DR1 with the addition of imputed magnitudes and membership probabilities to each of the three classes."
- **결측 지시 변수, 패턴별 모형**: 초록에 명시 없음 [미확인].
- **성능 저하·회복 수치**: 초록에 없음 [미확인].

### B2-2. Euclid ARIADNE, 정지 은하 선택 (Humphrey 등 2023; arXiv:2209.13074)
- **[인용] 초록**: "The pipeline has 'sparsity-awareness', so that missing photometry values are still informative for the classification."
- **[인용]** 메타 학습으로 트리 앙상블, 최근접 이웃, 딥러닝을 결합.
- **[검색 요약]** 결측 개수를 특징으로 추가, 결측 대체 방식은 분류기별로 최적이 다름. 원문 본문 미확인.
- **[검색 요약]** 완전도와 F1이 UVJ 등 기존 방법보다 최대 2배 향상. 초록 미확인. 이 논문은 별·은하·퀘이사 분류가 아니라 정지 은하 선택이다.

### B2-3. 대질량 별 분류기, M31·M33 (Maravelias 등 2022; arXiv:2203.08125)
- **[인용] 초록**: "The missing data imputation was explored using simple replacement with mean values and an iterative imputor, which proved more capable. We also found that r-i and y-[3.6] were the most important features."
- **결측 패턴별 모형**: 명시 없음.
- **정량치**: "Independent application to IC 1613, WLM, and Sextans A galaxies resulted in an overall lower accuracy of ~70%, attributed to metallicity and extinction effects." (결측 처리 자체의 정량치는 초록에 없음.)

### B2-4. 대질량 별 분류기 II (2025; arXiv:2504.01232)
- **[인용] 초록**: "We report classifications for 1,147,650 sources, with 276,657 sources (~24%) being robust."
- **[검색 요약] 결측 특징 2개(3밴드 결측)까지 정확도 손실 약 10%**: 초록에서 확인되지 않음 [미확인].

### B2-5. M 왜성 아형 분류 (Sithajan 등 2023; arXiv:2304.14113)
- **[인용] 초록**: "The five most useful features for the prediction are r-z, r-i, r-J, r-H, and g-z, and hence lacking data in all SDSS bands substantially reduces the prediction accuracy."
- **[검색 요약] 밴드 조합별로 모형을 따로 학습하는 방식이 단일 모형에 결측을 대체하는 방식보다 우수 (특히 NIR 밴드만 있을 때)**: 초록 중간 문장으로 일부만 확인 [미확인 부분 있음].

### B2-6. 준지도 분류 (Asadi 등 2025; arXiv:2507.14072)
- **[인용] 초록**: 별·은하·퀘이사 분류, CPz 카탈로그, K-means와 랜덤 포레스트, F1 98.8%, 98.9%, 92.0% (별·은하·퀘이사).
- **결측 처리**: 초록에 언급 없음. 이번 목적(결측 밴드)과는 직접 관련이 없다. 참고용.

## B3. 탐사 간 측광 결합과 결측 (정성적 언급)

### B3-1. S-PLUS DR2 (2021; arXiv:2106.11986) [검색 요약]
- 결측 밴드가 모형에 편향을 줄 수 있다고 쓰고, 자료가 특징 공간에서 분리되므로 결측이 분류에 영향이 적을 것으로 정성적으로 주장. 정량 검증은 없다. 원문 미확인.

## 결측 메커니즘과 모형의 관계 (확인된 것만)

| 출처 | MCAR | MAR | MNAR (플럭스 한계) | 근거 |
|---|---|---|---|---|
| CSST 2026 (2605.13219) | 일반 대체 모형 효과적 | 효과적 | 해로움 | [인용] |
| CSST GAIN (2406.01719) | 결측률 30% 미만에서 정확도 높음 | 명시 없음 | 명시 없음 | [인용] |
| ARIADNE (2209.13074) | 희소성 인지로 결측을 정보로 사용 | — | — | [인용] |

## 찾지 못한 것 (조사 B)

1. 별·은하·퀘이사 3클래스 분류에서 **결측 패턴별 성능 저하와 회복을 정량화한 논문**. 검색을 여러 문구로 시도했으나 찾지 못했다. "같은 조건에 발표된 기준이 없다"는 결과로 읽을 수 있으나, 검색 범위의 한계가 있어 단정할 수는 없다.
2. 결측 지시 변수를 명시적으로 쓰고 그 효과를 보고한 3클래스 분류 연구 (ARIADNE는 희소성 인지 방식으로 가까우나, 이 논문은 정지 은하 선택이다).
3. 결측 패턴별 모형을 따로 학습하는 방식을 다룬 정량 비교 (Sithajan 2023은 일부 확인, 세부 수치 미확인).
4. A&A 2026 CSST 본문의 MNAR 실험 수치 (저널 접근 차단).
5. 2504.01232의 "결측 특징 2개까지 손실 약 10%" 문장 (검색 요약, 초록에서 미확인).

## 출처

- CSST 대체 비교 (2026): https://arxiv.org/abs/2605.13219
- CSST GAIN (Luo 등): https://arxiv.org/abs/2406.01719
- VEXAS DR2: https://arxiv.org/abs/2103.09257
- Euclid ARIADNE (Humphrey 등 2023): https://arxiv.org/abs/2209.13074
- 대질량 별 분류기 I (Maravelias 등): https://arxiv.org/abs/2203.08125
- 대질량 별 분류기 II (Maravelias 등 2025): https://arxiv.org/abs/2504.01232
- M 왜성 아형 (Sithajan 등 2023): https://arxiv.org/abs/2304.14113
- 준지도 분류 (Asadi 등 2025): https://arxiv.org/abs/2507.14072
- S-PLUS DR2: https://arxiv.org/abs/2106.11986
- 저널 판본 (접근 차단, 403): https://www.aanda.org/articles/aa/full_html/2026/05/aa59116-26/aa59116-26.html
