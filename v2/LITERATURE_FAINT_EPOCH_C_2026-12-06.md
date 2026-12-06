# 조사 C: r ≈ 22–24 퀘이사의 다중시기·변광 자료와 변광 선택 성능 (2026-12-06)

- 작성: 자료조사 세션 (브랜치 `ccr-11b302f6-pzbklm`), 2026-12-06
- 요청: 검토·실험설계 세션 (`session_01UbDfvS7vj8Hhsyu6ABnmp3`), 후보 C4
- 질문: r ≈ 22–24에서 쓸 수 있는 공개 다중시기·변광 자료의 깊이·면적과, 그 등급에서 변광으로 퀘이사를 고른 연구의 순도·완전도
- 범위: 사실과 목록만 정리. 해석, 권고, 실험 설계는 넣지 않는다. 코드·기본값·`VERSION`은 건드리지 않았다.

## 표기와 방법

- **[인용]**: 원문 그대로 (영문 유지). arXiv 초록, 공식 문서 또는 PDF 본문에서 확인.
- **[요약]**: 원문을 읽고 정리.
- **[검색 요약]**: 검색 결과 요약만 본 것. 원문 대조 전.
- **[미확인]**: 찾지 못했거나 본문에서 확인하지 못함.

## 결론 요약 (사실만)

- 변광 기반 퀘이사 선택을 **검증된 수치와 함께** 보고한 연구는 대부분 **r ≲ 22.4** (SDSS Stripe 82) 또는 **i < 22** (DES 초기 SN 필드) 이하에서 이루어졌다.
- **r ≈ 22–24에서 변광 기반 퀘이사 선택의 완전도·순도를 정량 보고한 연구는 이번 검색에서 찾지 못했다.**
- 공개 다중시기 자료 중 깊이가 r ≈ 22–24에 닿는 것은 Rubin DP1(공식 문서의 깊이 수치는 미확인), HSC-SSP(i ≈ 26, Wide 층), 그리고 Legacy Surveys DR10의 깊이 히스토그램(수치 미확인)이다. ZTF는 단일 시기 깊이가 g ≈ 21.2, r ≈ 21 수준이라 r ≈ 22–24보다 얕다.
- Legacy Surveys DR3–DR7에는 W1/W2 강제 측광 광도곡선이 있다. 이것은 광학이 아니라 중적외선이며, DR10에서 광도곡선의 존재는 확인하지 못했다.

## C1. 공개 다중시기·변광 자료: 깊이와 면적

### C1-1. Legacy Surveys (DR3–DR10)
- **[인용] 광학 관측 범위** (DR10 설명): "…observations of ~14,000 square degrees of extragalactic sky visible from the northern hemisphere in three optical bands (g,r,z), which was augmented with four infrared bands from NEOWISE." (DR10 설명 페이지의 일반 서술.)
- **[인용] 깊이**: DR10은 "median 5σ point source (AB) depths for areas with different numbers of DECam observations"의 히스토그램만 제공. 수치는 텍스트에서 확인하지 못함 [미확인].
- **[인용] 중적외선 강제 측광 (DR10)**: "DR10 also includes WISE fluxes from all imaging through year 7 of NEOWISE-Reactivation force-photometered in the unWISE maps at the locations of Legacy Surveys optical sources."
- **[인용] 광도곡선 (DR3–DR7, 1804.08657)**: "the Legacy Surveys DR3–DR7 also include W1/W2 forced photometry light curves corresponding to all optically detected sources. These light curves are measured from time-resolved unWISE coadds … In DR7, the Legacy Surveys W1/W2 light curves typically have 10 coadded epochs per band, spanning a ≈7.5 year time baseline."
- **[인용] DESI 활용 제안**: "such light curves provide variability information on all optically-detected sources, which can be used, among other things, for the DESI quasar selection, although this possibility has not yet been tested in detail."
- **[미확인]** DR10에서 시기별 광도곡선이 제공되는지 여부. DR10 설명에는 "fluxes"만 나온다.
- **[검색 요약]** 2018년 DECaLS DR3에서 unWISE 시기별 강제 측광으로 W1−W2 변동을 측정한 선행 연구가 있음 (이 연구의 깊이·순도는 미확인).

### C1-2. Rubin Observatory DP1 (공개 데이터 미리보기)
- **[인용] 공식 문서** (dp1.lsst.io): "…observed with the LSST Commissioning Camera of seven ~1 square degree fields over seven weeks in late 2024." 릴리스 날짜 "Mon Jun 30 2025".
- **[인용] 데이터 구성 (검색 결과 일부)**: 원본·보정 단일 시기 영상, 쌓은 영상(coadd), 차이 영상, 검출 목록. 접근은 Rubin 데이터 권한 보유자에 한함 [검색 요약].
- **깊이**: 공식 문서 메인 페이지에는 수치가 없다. Overview 페이지에 "Coadded image depths" 항목이 있으나 본문 수치는 확인하지 못함 [미확인].
- **[검색 요약] 깊이**: ECDFS의 5σ 점원 깊이가 r ≈ 26 (한 논문 보고). 다른 필드는 어떤 밴드에서든 약 2.2등급 이내로 얕다 (릴리스 초록 인용 취지). 원문 재확인 필요.
- **[검색 요약] 면적**: 약 15 deg² (7개 비연속 필드). 공식 문서의 "seven ~1 deg²"와 어긋난다. 최종 면적은 원문 대조 필요 [미확인 상태].
- **[검색 요약] 깊이 기준 정제 면적**: 약 4.6 deg² (4개 필드, 한 후속 분석).

### C1-3. HSC-SSP (Subaru Hyper Suprime-Cam)
- **[인용] QHSC 초록**: "The Wide layer covering ∼1470 deg² to a depth of i ∼ 26 mag" (HSC-SSP Public Data Release 3 기준).
- **시기별 자료**: Wide 층의 다중시기 공개 여부는 확인하지 못함 [미확인]. QHSC는 단일 시기 색으로 선택한다.
- **[검색 요약] HSC 과도(transient) 조사**: COSMOS 1.77 deg², 2016년 11월–2017년 6월. 이것은 i-band 다중시기이며 렌즈 퀘이사 탐색에 쓰였다 (Chao 등 2021, arXiv:2009.07854). 퀘이사 완전도·순도는 보고하지 않음.

### C1-4. ZTF (Zwicky Transient Facility)
- **[인용] 단일 시기 중앙 깊이** (2508.12076 본문): "The median single-epoch depth of ZTF reaches ∼21.2, ∼21, and ∼20.5 in g, r, and i bands, respectively."
- **[인용] 5σ 한계** (QZO, 2502.13054): "We robustly classify objects fainter than the 5σ SNR limit at g = 20.8 by requiring g < n_obs/80 + 20.375."
- **면적**: 공개 ZTF DR20 광도곡선 기준. 정량 면적은 초록에 없음 [미확인].
- **결론**: ZTF의 단일 시기 깊이는 r ≈ 21 수준으로, r ≈ 22–24 구간에는 미치지 못한다. 다수 시기 누적으로 깊이를 넘는 경우는 원문에서 확인하지 못함.

### C1-5. SDSS Stripe 82 (깊이 참고용)
- **[인용] 1002.2642 초록**: "~60 epochs of imaging data, taken over ~5 years, from the SDSS stripe 82 (S82) survey."
- **[인용] 1508.04121 초록**: "Color analysis is performed on 5-band single- and multi-epoch SDSS optical photometry to a depth of r ∼22.4. … variability parameters are calculated … using 10 to >100 observations over timescales from ~1 day to ~8 years."
- **[인용] 확장 후보**: "The 22,867 quasar candidates that are not spectroscopically confirmed reach a depth of i ∼22.0".

### C1-6. DES (Dark Energy Survey) SN 필드
- **[인용] 1611.05456 초록**: "variability uses the multi-band chi2-probability that sources are constant in the DES Year 1 griz-band light curves … We conduct our analyses at two magnitude limits, i<19.8 mag and i<22 mag."
- **면적과 시기 수**: 초록에 없음 [미확인].

## C2. 변광 기반 퀘이사 선택의 순도·완전도

| 연구 | 자료·깊이 | 선택 | 보고 완전도 | 보고 효율·순도 | 출처 |
|---|---|---|---|---|---|
| Schmidt 등 2010 | SDSS S82, ~60 epoch, ~5 yr | 변광 A-γ 평면 | UV-excess 선택 대상에서 90% | 순도 95% (UV-excess 대상) | [인용] arXiv:1002.2642 |
| Butler & Bloom 2011 | SDSS S82, 밝기 의존 구조함수 | 시계열 단일 밴드 | 기본 컷에서 99% | 허위 경보율 조정 가능 | [인용] arXiv:1008.3143 |
| Peters 등 2015 | SDSS S82, r ~22.4, 10–>100 epoch | 변광 단독 / 색 단독 / 결합 | 91% / 93% / 97% | 효율 98% / 98% / 97% | [인용] arXiv:1508.04121 |
| Tie 등 2017 | DES SN 필드, i<22 (그리고 i<19.8) | 변광 + W1−W2 또는 XDQSOz | 두 한계 모두 >85% | 효율 >80% (밝은 한계), >60% (어두운 한계) | [인용] arXiv:1611.05456 |
| Nakoneczny 등 (QZO) 2025 | ZTF DR20 광도곡선, g < 20.8 | Transformer + XGBoost | 명시 없음 | ≥100 epoch에서 F1 0.97 | [인용] arXiv:2502.13054 |

- **참고**: 초록에 쓰인 "efficiency"는 연구마다 정의가 다를 수 있다. 위 표는 각 논문 용어를 그대로 옮겼다.
- **Schmidt 등 2010**: 2.5 < z < 3 구간에서 변광 완전도가 색 선택이 어려운 구간에서 더 높다는 취지의 문장이 있으나 전체 수치는 초록에서 잘림 [미확인 부분].
- **Peters 등 2015**: 이득은 2.7 < z < 3.5에서 가장 크다 [인용].
- **Tie 등 2017**: 변광 단독 완전도는 초록에 명시되지 않음. 결합 방법만 >85%로 보고.

### C2-1. HSC 기반 색 선택 (변광 없음, 참고)
- **[인용] QHSC (2511.14369) 초록**: "The numbers of quasar candidates in the QHSC catalog are 1,184,574 (master), 371,777 (HSC+WISE), 87,460 (GoldenU), and 120,572 (GoldenV), with respective completeness values of 85.3%, 92.7%, 89.8%, and 91.3%." 평가 표본은 HETDEX, VVDS, zCOSMOS-bright.
- **순도**: 초록에 명시 없음 [미확인].
- **범위**: 단일 시기 색 기반이므로 변광 기반 선택과 직접 비교할 수 없다.

## 찾지 못한 것 (조사 C)

1. r ≈ 22–24에서 **변광 기반** 퀘이사 선택의 완전도·순도 (검색한 모든 연구는 r ≲ 22.4 또는 i < 22 이하). 이번 검색 범위에서 찾지 못함.
2. DR10 광도곡선이 제공되는지 여부 (DR3–DR7은 확인됨).
3. DP1의 정확한 깊이(r ≈ 26 주장은 검색 요약)와 면적(15 deg² 대 공식 문서의 7 deg² 표현).
4. HSC-SSP 시기별 공개 자료의 깊이와 면적, 그리고 HSC 변광 기반 퀘이사 선택 연구 (찾지 못함).
5. DES 변광 완전도·순도의 면적과 시기 수 (1611.05456 본문 확인 필요).
6. ZTF 면적(정량)과, 누적 시기에 따른 r ≈ 22–24 도달 여부.
7. 2018 DECaLS 선행 연구(W1−W2 변동)의 완전도·순도 (검색 요약만).

## 출처

- Legacy Surveys DR10 설명: https://www.legacysurvey.org/dr10/description/
- Legacy Surveys 개요 (DR3–DR7 광도곡선, 1804.08657): https://arxiv.org/abs/1804.08657
- Rubin DP1 공식 문서: https://dp1.lsst.io/
- QHSC (HSC-SSP): https://arxiv.org/abs/2511.14369
- ZTF 깊이 (2508.12076): https://arxiv.org/abs/2508.12076
- QZO (2502.13054): https://arxiv.org/abs/2502.13054
- Schmidt 등 2010: https://arxiv.org/abs/1002.2642
- Butler & Bloom 2011: https://arxiv.org/abs/1008.3143
- Peters 등 2015: https://arxiv.org/abs/1508.04121
- Tie 등 2017: https://arxiv.org/abs/1611.05456
- HSC 과도 조사 렌즈 탐색 (Chao 등 2021): https://arxiv.org/abs/2009.07854
