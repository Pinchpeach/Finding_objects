# Gaia DR4 기준 정하기: 문헌·문서 보강 (2026-12-06)

`PREREG_DR4_CRITERIA_2026-12-06.md`(DR4 기준 자료 수집의 사전 등록)가 기대는 근거만 모았다. 앞선 `LITERATURE_GAIA_DR4_2026-11-25.md`, `LITERATURE_GAIA_DR4_2026-12-03.md`를 대체하지 않고 그 빈 곳을 채운다. 표시: **✔원문**(제가 원문 텍스트에서 그 문장을 직접 읽음), **보고**(검색 결과나 하위 도구의 보고로만 알고 원문을 못 읽음), **✗미확인**(찾지 못함). 이 문서는 값을 정하지 않는다.

## 1. RUWE의 DR4 문턱

| 사실 | 표시 | 출처·원문 |
|---|---|---|
| DR4(관측 66개월)에서 단일 별이 좋은 맞춤으로 남는 **UWE 한계 = 1.15**, DR5는 1.11 | ✔원문(초록과 3.1절 표) | Guerriero, Penoyre & Brown, arXiv:2511.02476v1 (2025-11-04), "Nominal thresholds for good astrometric fits, and prospects for binary detectability, for the full extended Gaia mission". 초록: "for upcoming DR4 (RUWE_lim=1.15) and DR5 (RUWE_lim=1.11), using the full mission nominal scanning law." 3.1절: "For the upcoming data releases, we obtain UWE_DR4,lim=1.15 and UWE_DR5,lim=1.11." |
| 한계의 정의: 시뮬레이션한 단일 별(GUMS)의 UWE 분포 꼬리를 Student t로 맞추고 생존 함수가 **10⁻⁶** 밑으로 떨어지는 값 | ✔원문(3.1절) | "We then ask when the s.f. falls beneath some probability cut-off value, here 10^-6 corresponding to one in a million single stars being excluded as bad fits." |
| **이 값은 재정규화하지 않은 UWE에 대한 것이다.** 게시되는 RUWE(등급·색별 정규화)에 대한 한계가 아니다 | ✔원문(2.2절) | "we report the exact UWE (with no need for renormalization) throughout the rest of this work." |
| 등급·색에 따른 한계는 주지 않는다. 관측 횟수에 따른 어림식 UWE_lim(N_obs) ≈ 1 + 3.5/√(N_obs − 5)(식 8)와 "자주 관측되는 하늘에서는 더 낮은 한계"를 말한다 | ✔원문(식 8, 초록) | 같은 논문 |
| 저널 게재 사항 | ✗미확인 | 읽은 본문에 없음 |
| `astrometric_gof_al`, `ipd_gof_harmonic_amplitude`, `unreliable_astrometry` 표지의 DR4 권고 | ✗미확인 | 같은 논문 본문에 이름이 없고, DR4 공식 문서에도 찾지 못함 |

**우리 값과의 관계.** 우리 DR4 RUWE (b) 값 1.158488은 보정 영역에서 "DR3 RUWE > 1.4와 같은 비율"을 가르는 분위 값이다(`PREREG_DR4_PAIRED_2026-12-03.md` 7.2절, ADDENDUM 2b). 위 논문의 1.15는 **다른 정의의 이론 값**(시뮬레이션 단일 별, 정규화 안 한 UWE, 10⁻⁶ 꼬리)이라서 일치를 기대할 이유는 없고, **0.008 차이로 가깝다는 사실만 방향 확인**이다. 일치 여부로 문턱을 바꾸지 않는다.

## 2. 퀘이사 고유운동·시차의 형식 오차 대 실제 폭 (C8·C9)

- **CRF4 기준의 폭은 문헌·문서 어디서도 찾지 못했다**(✗미확인). 앞선 `LITERATURE_GAIA_DR4_2026-12-03.md`의 표(전역 영점 −46 μas, RMS 계통 시차 7.1–8.0 μas, 고유운동 3.2–4.1 μas/yr)는 **계통 오차 요약**이고 오차 대 폭의 비가 아니다. 이번 검색(영어 검색 3건, 2026-12-06)에서도 DR4 퀘이사의 정규화 폭을 준 논문은 없었다. 같은 날 본 DR4 논문 `arXiv:2602.20906`(PSF 표류 주사 모형, 본문 읽기 실패)과 A&A `aa58618-25`(403 거부)는 내용을 확인하지 못했다.
- DR3 값(참고): 퀘이사 고유운동 정규화 폭 1.05–1.1(Klioner+2022, A&A 667, A148; **앞선 문헌 파일의 인용을 그대로 옮김, 이번에 원문을 다시 읽지 않음**). 검색 결과에 SDSS 퀘이사 약 367,000개에서 성분당 1.07과 1.09라는 서술이 있었으나 논문 이름을 확인하지 못해 **보고**로만 둔다.
- **결론: 값은 문헌에서 얻을 수 없고 D1 자료의 측정으로만 정한다.** 사전 등록은 측정 방법과 채택 규칙을 먼저 고정한다.

## 3. C*(BP/RP 초과 플럭스)와 σ_C*(G) (C4·C14·D10)

- DR4 어느 표에도 `phot_bp_rp_excess_factor`는 없고 C*는 아카이브 UDF `GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(…, 'DR4')`로만 얻는다(앞선 문헌 파일 §5 ✔원문 대조). 이번 검색에서도 **DR4의 C* 계수·σ_C*(G)·권장 문턱에 대한 문서나 논문은 없었다**(✗미확인).
- DR3의 C* 정의와 σ_C*(G) 식 18은 Riello et al. 2021, A&A 649, A3(앞선 파일에서 ✔원문). 문턱을 σ의 배수로 정하는 문헌 관행이 갈린다는 점만 검색에서 보였다(3σ, 7σ 등; 정확한 출처는 확인하지 못함, **보고**).
- DR3 식 18 모양(`a + b·G^7.618399`)의 DR4 재맞춤은 `PREREG_DR4_PAIRED_2026-12-03.md` ADDENDUM 2b에서 규칙(가중 rms ≤ 0.25)으로 기각되었다(가중 rms 0.734). 구간별 산포는 G 11.5–18에서 DR3 식보다 0.24–0.31배로 낮고 G > 18에서 가파르게 올라 G 20.25에서 1.11배였다.

## 4. 접속 사실(2026-12-06, 컨테이너에서 직접 시험; 수집 방법 선택의 근거)

| 시험 | 결과 |
|---|---|
| ESA TAP `availability` | HTTP 200, 0.9 s |
| 익명 표 올리기(`tap_upload`, 3행)를 동기 질의로 | HTTP 408 `Job timeout/aborted` |
| 같은 시험을 비동기로 | HTTP 500 |
| 원뿔 3개를 `OR`로 묶은 `gaiadr4.gaia_source` 질의(동기) | 성공, 10.0 s, 4행 |
| 원뿔 100개를 `OR`로 묶은 질의(동기) | 성공, 11.4 s, 138행 |

- 표 올리기가 막힌 이유(익명 제한, 출시 주간의 부하, 그 밖)는 **확인하지 못했다**. 그래서 수집은 올리기를 쓰지 않고 **원뿔 묶음 질의**로 한다.
- DR4의 첫 줄에서 DR3와 **같은 `source_id`**(3827777624172790784)가 돌아왔다. DR4 문서는 식별자를 유지한다고 보장하지 않는다(앞선 문헌 파일 §4, ✔원문). 이 사례 하나로 보존을 가정하지 않고 **위치(J2017.5)로 맞춘다**.

## 5. 밀도 기준 5,000 deg⁻²의 재현 가능성 (C11)

- `qso_options.py`의 주석: "Gaia DR3 sources per deg^2 of the training sky: median of the 200-region fields at |b| > 30 deg away from the Clouds (2026-10-24 counts)"(2.38.0, 커밋 2c8fca7에서 도입). 어떤 통계(영역 단위 개수/면적인지, 천체 단위 10번째 이웃 밀도인지)인지는 **적혀 있지 않다**.
- 저장된 세트 A 200개 영역의 `field.json`(검증 데이터 가지)에서 **영역 단위 `Gaia DR3` 행 수/원뿔 면적의 중앙값**을 다시 셌다: 전체 5,777 deg⁻², |b| > 30° 4,210(141곳), |b| > 30°이고 마젤란 영역(이름 `lmc*`, `smc*`, `mag*`) 제외 **4,146**(130곳). **5,000이 재현되지 않는다**(약 17 % 높음). 천체 단위 10번째 이웃 밀도로는 저장된 `objects.csv.gz`가 영역당 21–334개의 분류 천체만 담고 있어 DR3 Gaia 전체를 다시 만들 수 없다.
- 따라서 "같은 정의로 DR4를 다시 잰다"는 일은 **정의를 새로 고정**해야 하고(사전 등록 §3.1), DR3의 같은 영역을 같은 날 다시 수집해 **같은 통계의 비**를 만든다.
