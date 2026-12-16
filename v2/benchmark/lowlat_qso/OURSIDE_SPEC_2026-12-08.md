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

---

# 추가 1 — LS 강제 측광 W1·W2가 채울 수 있는 결측의 개수 (2026-12-08 20:2xZ; 값을 보기 전에 커밋)

연구방향 세션이 E4·E3·E2 값(f01c7ad)을 받은 뒤 부탁했다(20:20Z, "연구방향 세션이 전한 것"; **M2 우선, 급하지 않음**). 목적: 후보 C10(AllWISE 행이 없는 천체에 LS 강제 측광 W1·W2를 쓴다)이 채울 수 있는 결측의 크기. **우리 라벨을 읽지 않는다**(정답 클래스 × 특징 개수뿐). 새 네트워크 조회 없음. 색(W1−W2)의 등급별 분포는 **내지 않는다**(정답별 색 분포를 보고 규칙을 만들게 되므로; 연구방향 세션 요청). 개수와 S/N만.

## 코드 읽기 (연구방향 세션의 질문: "`ls_forced_wise`는 AllWISE 행이 없으면 돌아가므로 지금은 이 값이 쓰이지 않는다")
✔코드 읽음(`Preprocess/02_integrate_objects.py` 83–101행·282행, 시험 `test_association_profiles.py::test_ls_forced_wise_replaces_allwise_photometry`):
* **맞다, 그리고 한 가지가 더 있다.** `ls_forced_wise(rec)`는 맨 앞에서 `"allwise__W1mag" not in rec or "desi_legacy_surveys_dr10__flux_w1" not in rec`이면 돌아간다(= AllWISE 행이 연관되지 않은 천체에는 아무것도 하지 않는다. 시험도 "no AllWISE row: nothing is added"를 못박는다). 즉 이 값은 C10이 채우려는 바로 그 천체에서는 **지금 쓰이지 않는다**. 그리고 호출 자체가 `V2_WISE_FROM_LS=1`(기본 0)일 때만이다(282행): 기본 경로에서는 AllWISE 행이 있는 천체에서도 쓰이지 않는다.
* 키 판정은 "행이 연관됐는가"다: 연관된 행의 모든 열은 값이 NaN이어도 `allwise__<열>` 키로 들어가므로(`rec[f"{pre}__{col}"] = val`), AllWISE 행이 있으나 W1mag이 NaN이어도 가드는 통과하고 함수는 돌아간다(그 경우 LS 강제 측광이 AllWISE 값을 *대체*한다). C10의 "행이 없는 천체"와는 다른 집합이다.
* 강제 측광 값이 쓸 수 있는 조건은 밴드마다 `flux > 0`이고 `ivar > 0`(둘 다 유한)이다. S/N = `flux·√ivar`. W1/W2 Vega 환산은 AB − 2.699 / 3.339(함수 주석의 Jarrett+2011).

## 정의 (값 전에 고정)
* **표본·범위**: `sdss_sky` train 5,848개. 범위 `g_none_highb`와 `highb`(위 spec의 정의 그대로). 칸: 정답 클래스(QSO/STAR/GALAXY) × LS r 세밀 칸(`<19`, `19-20`, `20-21`, `21-22`, `22-23`, `>=23`, `none`) + 칸 전체(`all`). r 정의는 위 spec의 것(관측 AB, 소광 보정 없음, 가장 가까운 LS 행).
* **저장된 행 기준**: "AllWISE 행이 있다" = `catalog_features/allwise_trd.csv.gz`에 그 `benchmark_id`의 행이 있다(한 id에 한 행뿐이다: ✔측정). **이것은 파이프라인의 연관 결과가 아니다**: 파이프라인은 저장된 행 가운데 연관 규칙(보정된 분리 컷 등)을 통과한 것만 `allwise__*`로 올리므로, 파이프라인에서 "AllWISE 행 없음"인 천체는 이 정의의 "행 없음"보다 **같거나 많다**(이 개수는 C10이 채울 수 있는 결측의 **하한**). 가장 가까운 AllWISE 행의 분리각(`_sep_arcsec`) 분포를 범위·클래스와 무관하게 한 줄로 적어 둔다(서술).
* **(a)** 칸마다: `n`, AllWISE 행이 있는 수, 그 가운데 `W1mag`·`W2mag`가 **둘 다 유한**한 수.
* **(b)** 칸마다: LS 행(가장 가까운 `_sep_arcsec`, r과 같은 행)에서 W1·W2 각각 `flux_w<b>`와 `flux_ivar_w<b>`가 유한하고 `ivar > 0`인 수(`ivar_w1`, `ivar_w2`, `ivar_both`), 그리고 강제 측광이 실제로 쓸 수 있는 수(`flux > 0` 이면서 `ivar > 0`; `usable_w1`, `usable_w2`, `usable_both`). 둘째 묶음(usable)은 부탁에 없던 것을 **덧붙인 것**이다(`ls_forced_wise`의 사용 조건과 같은 수라서; 같은 종류의 개수).
* **(c)** (b) 가운데 **AllWISE 행이 없는**(위 저장된 행 기준) 천체: 칸마다 위 여섯 수를 같은 이름 앞에 `noaw_`를 붙여 낸다. 이들 중 밴드마다 `ivar > 0`인 천체의 S/N(`flux·√ivar`) 분포: 10·50·90 백분위, S/N > 2·> 3·> 5인 몫, `flux ≤ 0`인 몫(분모는 그 밴드 `ivar > 0`인 AllWISE 행 없는 천체의 수). **n < 30인 칸은 개수만**(백분위·몫을 비운다; 위 E3과 같은 규칙).
* **(d)** 저장된 특징 표에 LS `flux_w1`·`flux_w2`·`flux_ivar_w1`·`flux_ivar_w2` 열이 있는지와 train 객체 중 값이 유한한 수. ✔열 이름 확인(측정 전): `desi_legacy_trd.csv.gz`에 네 열 모두 있다(56열). 파이프라인의 `desi_legacy_surveys_dr10__flux_w1` 이름으로 올라오는 경로는 이 개수에서 확인하지 않는다(열이 표에 있다는 사실만).
* 하지 않는 것: W1−W2 색·W1·W2 등급의 분포, 우리 라벨, 목록 자료, 새 규칙·문턱 제안, 판정 문장.

## 파일 (`results_2026-12-08_ourside/wise_counts/`)
`wise_counts.csv`(열: scope, truth_class, r_bin, n, allwise_row, allwise_w1w2_finite, ivar_w1, ivar_w2, ivar_both, usable_w1, usable_w2, usable_both, noaw_n, noaw_ivar_w1, noaw_ivar_w2, noaw_ivar_both, noaw_usable_w1, noaw_usable_w2, noaw_usable_both), `wise_snr.csv`(열: scope, truth_class, r_bin, band, n, p10, p50, p90, share_gt2, share_gt3, share_gt5, share_flux_le0, status), `wise_columns.csv`(d), `wise_info.json`(AllWISE 가장 가까운 행의 분리각 분위수, 입력 SHA), `run_info.json`, `README.md`.
