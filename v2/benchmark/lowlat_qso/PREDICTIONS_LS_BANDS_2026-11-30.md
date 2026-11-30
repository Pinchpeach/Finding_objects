# 예측 (측정 전에 씀): 광학 밴드가 빠진 LS 행의 QSO 라벨, 변형 (가)(나)(다) (과제 커, 2026-11-30)

**이미 본 것(공개).** 과제 어의 결과(`results_2026-11-30_ls_residual/`): 보정 14개 원뿔 LS 행의 26 %가 z-only, `surveys2` 뒤 남은 표본 퀘이사가 아닌 QSO 라벨 46개 중 31개(67 %)가 z-only; 짝 마스크 시험(밴드가 다 있는 원뿔 5개, 5,813개 천체): g, r, i 지움 → base 15 → 165, `surveys2` 10 → 57; 색 kNN이 46개 중 45개에 투표, 30개는 단독; 등급 사전이 1.0인 것이 33개; 46개 중 22개가 `AllWISE|Legacy Surveys`. 이번 과제에서 본 것: DR10 브릭 지도(`results_2026-11-30_ls_bands/`), 흔적(`flux_zero_audit.csv`), 변형 코드를 짠 뒤 **한 원뿔(`lq2_012`)에 `knn_imaged`를 한 번 돌려 줄 끝의 요약(`QSO: 10`)을 봤다**. 어느 변형의 어느 측정도 비교하지 않았다. 확인 세트(저위도 140의 LS 원뿔 17–19개)는 아직 수집하지 않았고 열지 않았다.

**변형(스위치 `V2_LS_BANDS`, 기본 꺼짐, `Preprocess/ls_bands.py`).**
* `knn_optical`: 색 kNN(`LS-CKNN-001`)이 광학 색(g−r 또는 r−z) 하나 이상을 요구(계획서 (가)). 색 오차 > 0.2인 색은 이미 NaN이라 **어두운 밴드가 다 있는 행도 막힐 수 있다**.
* `knn_imaged`: 같은 생각의 가장 좁은 형태: g, r, i가 **하나도 관측되지 않은**(`flux_ivar` 0) 행만 막는다. 밴드가 있는 행은 안 건드린다.
* `prior_z`(나): LS r이 **관측되지 않았고**(`flux_ivar_r = 0`) 다른 r도 없을 때 LS z 등급이 등급 사전(`qso_options.r_mag`, `faint_class_prior.r_magnitude`)에서 r 대신 쓰인다. 문헌 근거 없음(`LITERATURE_LS_BANDS_2026-11-30.md` §3): 경험적 대용.
* `zonly_independent`(다): z-only LS 행은 독립 광학 검출이 아니다: (i) `lowlat_qso.n_surveys`가 안 센다, (ii) 2.55.0 z-only 문(`detection_quality.flag_ls_z_only`)이 r을 **관측하지 못한** z-only 행 중 Legacy Surveys와 AllWISE만 보는 것도 UNKNOWN / UNCONFIRMED로 한다.
* 묶음 `all3` = `knn_imaged,prior_z,zonly_independent`.

**재는 것(측정 전에 고정).**
* **T1 짝 마스크**(`mask_ls_bands.py`, 원뿔 5개 `lq3_001 007 013 029 039`, g, r, i 지움): 표본 퀘이사가 아닌 QSO 라벨 수, 기본과 `surveys2`, 지우지 않은 것과 지운 것. 어가 잰 값: 지우지 않음 15 / 10, 지움 165 / 57.
* **T2 보정 LS 원뿔 14개**(밴드가 부분적으로 없는 곳; 이 14개에서 방법을 고른다): 표본 퀘이사가 아닌 QSO 라벨(기본 99, `surveys2` 46)과 표본 퀘이사(원뿔 중심의 정답) 재현.
* **T3 깊은 COSMOS 26개**(밴드가 다 있다): 1차 라벨이 바뀌는 천체 수; Chandra 제1형의 22 ≤ r < 24 재현·순도.
* **T4 거친 벤치마크**(`validate_catalog_truth.py`, 로컬 특징 14개 카탈로그): 1차 라벨이 바뀌는 천체 수.
* **T5 확인 LS 원뿔**(저위도 확인 140 중 DR10 브릭 지도로 LS 행이 있는 17개 중심 + 가장자리 원뿔): 보정에서 고른 것을 **한 번만**. 지금은 수집만 한다.
* **선택 규칙**(보정 T1–T4로): 후보가 되려면 (i) T3와 T4에서 밴드가 다 있는 천체의 1차 라벨이 **0개** 바뀌고(`knn_optical`은 이 조건을 시험해 보려는 것이다), (ii) T1에서 지운 상태의 기본 라벨이 지우지 않은 상태의 2배 이하(≤ 30), (iii) T2에서 `surveys2` 뒤 남는 거짓 라벨이 46의 절반 이하(≤ 23)이고 표본 퀘이사를 하나 넘게 잃지 않는다. 조건을 만족하는 **가장 작은 토큰 묶음**을 확인에 쓴다. 기본값은 안 바꾼다.

| # | 예측 | 틀리는 조건 |
|---|---|---|
| L1 | T1 지운 상태, 기본: `knn_imaged` = `knn_optical`(지운 행은 광학 색이 전부 NaN이라 같은 행을 막는다: **두 변형의 개수가 같다**), **15–60**(색 kNN이 단독인 것이 많다) | 두 변형이 다르거나 60 초과 |
| L2 | T1 지운 상태, 기본: `prior_z` **80–140**(등급 사전이 z ≈ 21–23에서 QSO 오즈를 ×0.08–0.35로 누른다) | 범위 밖 |
| L3 | T1 지운 상태, 기본: `zonly_independent` **70–130**(Legacy Surveys와 AllWISE만 보는 것만 막으므로 PS1·SDSS·Gaia가 있는 것은 남는다) | 범위 밖 |
| L4 | T1 지운 상태, 기본: `all3` **≤ 40** | 40 초과 |
| L5 | T1 **지우지 않은** 상태: `knn_imaged`, `prior_z`, `zonly_independent`, `all3`는 **15개 그대로**(밴드가 있는 행은 안 바뀐다). `knn_optical`은 15 이하 | 15에서 달라짐 |
| L6 | T2 보정 14개 + `surveys2`: `knn_imaged` **≤ 23**(46개 중 z-only 31개의 대부분이 kNN이 단독/주 투표), `zonly_independent` **≤ 30**(`AllWISE|LS` 22개), `prior_z` **30–46**, `all3` **≤ 15** | 범위 밖 |
| L7 | T2 표본 퀘이사: 어느 변형이든 **잃는 것 ≤ 1개**(중심 퀘이사는 밝아서 밴드가 있다) | 2개 이상 |
| L8 | T3 COSMOS: `knn_imaged`, `prior_z`, `zonly_independent`는 **1차 라벨이 바뀌는 천체 0개**(밴드가 다 있다). **`knn_optical`은 0이 아니다**: **50–3,000개**가 바뀌고(어두운 행의 색 오차 > 0.2) Chandra 제1형 22 ≤ r < 24 재현이 **상대 5 % 이상** 떨어진다 | `knn_optical`이 0에 가깝다 |
| L9 | T4 거친 벤치마크: `knn_imaged`, `prior_z`, `zonly_independent`는 **≤ 5개**(SDSS 9,999개 중 18개가 r 없는 브릭에 있다), `knn_optical`은 그보다 많다 | 5 초과 |
| L10 | T1–T4를 만족하는 가장 작은 묶음은 **`knn_imaged` 하나**가 아니고 `zonly_independent`와 함께다(kNN만 막으면 다른 투표와 AllWISE 규칙이 남아서 라벨이 절반 안으로는 안 내려간다) | `knn_imaged` 하나로 충분 |

**이 측정이 정하지 않는 것.** 남는 라벨이 진짜 퀘이사인지(분광 0개). 이 변형들은 "근거가 모자란 라벨을 UNKNOWN으로 둔다"이지 "그 라벨이 틀렸다"가 아니다. 변형의 값(0.2 색 오차, z ≥ 20, 2개 탐사)은 새로 정한 것이 없고 기존 상수를 쓴다.
