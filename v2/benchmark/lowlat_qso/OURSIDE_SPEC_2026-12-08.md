# 우리 쪽만 쓰는 실험 E4 · E3(우리 부분) · E2 — 정의 (2026-12-08; 값을 보기 전에 커밋)

연구방향 세션이 대비안(보고서 §5.4)을 발동하며 요청했고(20:01Z, "연구방향 세션이 전한 것"), 평가 세션이 같은 조건으로 동의했다(20:01Z, "평가 세션이 전한 것"). M2 채점(PREREG_M2_SCORING_2026-12-07.md)보다 **먼저** 우리 라벨과 정답을 붙이는 일이므로, 이 문서가 값을 보기 전에 무엇을 어떻게 세는지를 고정한다. 순서: **정의(이 문서) → 코드 → 라벨 없는 개수표 → (연구방향 세션 확인) → 값**.

## 조건 (지키는 것)
* 입력은 `sdss_sky` train 5,848개의 정답(`truth.csv`)·특징(`catalog_features/*_trd.csv.gz`)·`manifest.csv`와 **고정된** `results_2026-12-08_m2_label/our_label.csv`뿐이다. 라벨 파일의 SHA-256이 `our_label.sha256`(e9ede0e2…)과 같아야 하고 id 집합이 train과 같아야 한다. 아니면 도구가 멈춘다.
* **목록 소속 자료(`lists/`, CatNorth·CatSouth·CatGlobe·Quaia·Shu 수집 결과, `membership_*`)는 열지 않는다.** 도구는 그런 경로를 입력으로 받으면 거부한다. **T1–T3의 짝 통계는 계산하지 않는다.** M2 입력·잠긴 파일(`score_m2.py`, `list_membership.py`, `make_our_label.py`, `m2_coverage_v1.json`, `m2_tests_v1.json`)은 바꾸지 않는다(`score_m2.build_frame`·`clopper_pearson`을 불러 쓰기만 한다).
* 새 네트워크 조회 없음. 결과는 `results_2026-12-08_ourside/`(M2 결과 폴더와 다름)에 깨끗한 트리에서 낸다(`run_info.json`: 커밋·dirty·입력 SHA-256).
* **판정 문장 없이 값과 구간만 낸다.** 예측(Q2–Q4, P4)에 대한 "적중/틀림" 문장은 쓰지 않는다.

## 정의 (**확정**: 연구방향 세션이 20:07Z에 1–6 모두 기본값대로 가라고 답했다 — "연구방향 세션이 전한 것". 구간 불일치는 그쪽이 보고서 §4.3을 기준으로 정했고, 아래 세밀한 칸이 주 표, 굵은 칸은 보조다)
* **표본**: train 5,848개(`manifest.split == train`). 정답 클래스는 `truth_class`(STAR/GALAXY/QSO).
* **"G 없음"**: M2의 `score_m2.g_bin == "none"` = Gaia 행이 없거나 `phot_g_mean_mag`가 결측. (`score_m2.build_frame`을 그대로 쓴다.)
* **범위(scope) 네 가지** (✔값 전, 라벨 없는 개수표를 본 뒤 추가): `all`(train 5,848개), `highb`(|b| ≥ 20°; `score_m2.strata`의 규칙 그대로: |b| < `LOWB_DEG`=20이 아니면 고위도, 결측 위도는 고위도), `g_none`(G 없음, 모든 |b|), `g_none_highb`(G 없음 ∩ 고위도). **왜 넷인가**: 연구방향 세션이 E4에서 말한 598/147/1,296은 M2 개수표의 *고위도(highb)* 칸 값이고, 모든 |b|의 G 없음 칸은 609/150/1,305다(차이 11/3/9 = 저위도 칸, 어느 쪽도 30 미만). 어느 읽기인지 값을 보기 전에 갈라 두지 않고 **둘 다** 낸다. E4의 주 범위는 연구방향 세션의 숫자와 같은 `g_none_highb`, `g_none`은 보조. 저위도 칸은 `all`/`g_none`에서 `highb`/`g_none_highb`를 뺀 값이다(별도 표를 내지 않는다).
* **LS r**: `desi_legacy_trd`의 `flux_r`에서 `r = 22.5 − 2.5 log10(flux_r)`(관측 AB, 소광 보정 없음). **"r 없음"** = 행이 없거나 `flux_r`이 결측이거나 `flux_r ≤ 0`. 사유를 `no_ls_row` / `nobs_r_0` / `flux_r_missing` / `flux_r_nonpositive`로 나눈 개수를 서술로 붙인다. 한 `benchmark_id`에 LS 행이 여럿이면 `_sep_arcsec`이 가장 작은 행(결측은 맨 뒤)을 쓴다. 파이프라인의 r 사슬(PS1 대체 등)은 쓰지 않는다.
* **r 구간(세밀)**: `<19`, `19-20`, `20-21`, `21-22`, `22-23`, `>=23`, `none`. **(굵은)**: `<21`, `21-22`, `22-23`, `>=23`, `none`(= 세밀한 칸의 합). 경계는 **아래쪽 포함·위쪽 제외**(M2의 G 구간과 같다).
* **z 구간(세밀)**: `<1`, `1-2.2`, `2.2-3.5`, `>=3.5`, `none`(z 결측). **(굵은)**: `<1`, `1-2.2`, `>=2.2`. 정답 QSO에만 쓴다. `zwarning`은 거르지 않는다(M2도 거르지 않는다).
* **우리 라벨**: `fusion_class`(기본; 비교의 우리 라벨). E2에서는 `fusion_argmax_class`(융합 단계 확률의 argmax, 하늘 사전·거부·기권·충돌 게이트 전)와 `gbm_class`도 같은 표로 낸다. 표에 이미 있는 열만 쓰고 새로 추론하지 않는다. `UNKNOWN`은 기권이며 QSO가 아니다.
* **지표**(칸마다): 정답 QSO 중 우리가 QSO라 한 몫(**완전도**), 정답 STAR 중·정답 GALAXY 중 우리가 QSO라 한 몫(**QSO 오판율**; r 구간별로만). 분자 k = 우리 QSO 수, 분모 n = 그 칸의 해당 정답 클래스 수. 구간은 **Clopper–Pearson 95 %**(양쪽)이고 다중 비교 보정은 하지 않는다(서술). **n < 30이면 "판정 불가"**: 개수(k, n, 우리 라벨 분포)만 쓰고 비율·구간은 비운다.
* **E4**(G 없음 칸; 주 범위 `g_none_highb`, 보조 `g_none`): 위 표를 G 없음 칸으로 제한해 내고, 놓친 QSO(정답 QSO 중 우리 라벨이 QSO가 아님)의 우리 라벨 분포(STAR/GALAXY/UNKNOWN)를 낸다. 같은 칸의 혼동행렬(정답 × `fusion_class`, 정답 QSO·STAR·GALAXY 모두). 서술: 놓친 QSO와 잡은 QSO의 LS r 구간·LS 형태(`type`)·W1−W2(AllWISE `W1mag − W2mag`, 10·50·90 백분위와 결측 몫)·탐사 수(여섯 특징 표 가운데 그 천체의 행이 있는 표의 수)·기권 여부 분포.
* **E3(우리 부분)**: 같은 표를 Gaia 유무와 무관한 범위에 대해 낸다: 주 범위 `highb`(연구방향 세션의 "고위도 분광 QSO 1,904개"와 같은 집합), 보조 `all`(5,848개 전부).
* **E2**: 세 라벨의 E3·E4 표. 보고서 §4.2의 네 단계 끄기(c1a_half 등)는 스위치로 새 라벨을 만들어야 하므로 **이번에 하지 않는다**(하지 못함으로 적는다).

## 파일 (`results_2026-12-08_ourside/`; 라벨 없는 개수표는 `counts/`에, 값은 `values/`에 둔다 — 개수표의 커밋·`run_info.json`이 값보다 앞서 남도록)
* `counts_truth_bins.csv`: **라벨 없이** 정답 클래스 × 범위(전체/G 없음) × 축(r 세밀·굵은, z 세밀·굵은) × 칸 → n. `counts_r_none_reasons.csv`. (개수표; 값 전에 먼저 커밋한다.)
* 값 단계: `rates_<label>.csv`(열: label, scope, truth_class, axis, bin, n, k, n_QSO, n_STAR, n_GALAXY, n_UNKNOWN, rate, ci_lo, ci_hi, status), `e4_confusion_<label>.csv`, `e4_missed_features_<label>.csv`(열 `scope`: g_none_highb·g_none), `ourside_info.json`, `README.md`, `run_info.json`.

## 하지 않는 것
목록과의 비교(E1, E3의 목록 쪽), M2 판정, 문턱 이동(작동점), 새 추론, 기본값·`VERSION` 변경. 이 값은 "M2 채점 전에 우리 쪽을 본다"는 사실과 함께 보고서에 적힌다(연구방향 세션 §6.7.2).
