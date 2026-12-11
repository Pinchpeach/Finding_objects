# 작업 보고서 2026-12-11 (사후 분해): C10 P·주 칸의 최종 분기와 사전 요인, C13 8개를 05 단계 출력에서 다시 계산해 표로 냈다

* **사후(post-hoc) 분석이다.** C10·C13 값이 나온 뒤의 일이며, 두 측정의 숫자·판정·문턱은 바뀌지 않았다. 이 보고서에는 판정·원인 문장이 없다. 이름과 개수만 적는다.
* 새 외부 요청 0건. 이 세션은 요청을 보내지 않는다. 장부(295/1,400)는 그대로다. 잠긴 파일(05, `evaluate_rule_baseline.py`, `make_our_label.py`, `Get_data/*`, 저장 라벨 등)은 하나도 고치지 않았다.
* train 행 5,848개만 쓴다. test 행은 점수를 내지도 열지도 않았다. 예측표(05 출력)와 객체별 중간 표는 scratch에만 있고 커밋하지 않았다(C13 8개는 id가 이미 커밋돼 있어 객체별 값을 적었다).
* 기준 문서: `benchmark/lowlat_qso/posthoc_gates/PREREG_POSTHOC_GATES_2026-12-11.md` (1판 `c3c90c25` → 2판 `250811c6` → 3판 `23d1616a`; 모두 값을 열기 전). 결과: `benchmark/lowlat_qso/posthoc_gates/results_2026-12-11/` (표와 읽는 법은 그 폴더의 `README.md`).

## 1. 이해한 요청

평가 세션(ES)이 전한 요청(연구 방향 세션 요청 포함)은 두 가지다. (가)–(라) 하늘 비교 사실 확인과, C10 P·주 칸의 사후 분해(#27)·C13 8개의 단계별 분해다. 앞의 것은 이미 ES에 알렸고 표·스크립트는 `sky_facts/`에 있다. 이 보고서는 뒤의 것이다. 보고 뒤에 ES가 전한 부탁(연구 방향 세션 요청) 하나, 곧 "Gaia 없음 ∧ |b| ≥ 20° ∧ LS PSF 층(772,393행)을 AllWISE 행 있음/없음으로 나눈 개수"도 같은 폴더에 표(`per_field_stratum_wise.csv`, `stratum_wise_summary.csv`)와 스크립트(`field_stratum_wise.py`)로 두었다. 정의와 합계는 `sky_facts/README.md`에 있고, 이 분해와는 별개의 사실 확인이다. 같은 날 연구 방향 세션의 사실 확인 요청("200개 영역 재생"의 입력·도구, 저장 파일과 2.52.0 열의 유무)도 `replay_facts/`에 표(묶음 A·B 각 200개 영역)와 `README.md`로 두었다. 이것도 이 분해와는 별개의 사실 확인이다.

* **C10**: D 팔에서 `fusion_argmax_class`가 QSO인데 최종이 QSO가 아닌 객체(S1, 67개)와 F1에서 같은 정의의 객체(S1p, 47개), F1 이득 전체(S2, 27개), 주 칸 STAR(S3)·GALAXY(S4)의 같은 정의 객체, F1 손실(S6, 2개)을 대상으로, 두 팔의 **최종 분기**와 **사전 요인**이 어디서 갈리는지 센다.
* **C13**: fusion 라벨이 바뀐 8개(SKY003332, SKY004989, SKY007116, SKY008122, SKY008324, SKY008437, SKY008687, SKY008825)를 D·U 두 팔에서 객체별로 적는다.
* 조건(ES): train만; 팔 실행 때와 같은 고정 커밋(C10 `efc3bd47…`, C13 `e0ca87a2…`)의 깨끗한 worktree에서 `env -i`와 `unshare -n`으로; **다시 만든 라벨의 SHA-256이 저장 라벨과 네 팔 모두 같을 때만** 분해로 간다(하나라도 다르면 그 자리에서 멈추고 사실만 보고); 예측표는 scratch에만; 사후 표시; 수치·판정·문턱 불변; "원인" 낱말 없음; "요인 하나를 1로 두기"는 서술일 뿐이라는 문장을 표 머리에 붙인다.

## 2. 결과 한눈에

| 항목 | 결과 |
| --- | --- |
| 라벨 SHA-256 (네 팔) | **4/4 같음** (C10 D `e9ede0e2…44b32c`, C10 F1 `6f65747c…f50934`, C13 D `e9ede0e2…44b32c`, C13 U `4f5fb447…cb18e7a`). 팔당 59.6–60.6 s, 실행 뒤 두 worktree 모두 깨끗함 |
| 재생이 05 출력과 맞는 정도 | 네 팔 × 5,848행 모두에서 라벨·상태·분기·신뢰도·마진·P·Q·위치·등급·흐린 사전이 정확히 같다. 어긋난 행 0 |
| 집합 크기 | S1 67, S1a 26, S1p 47, S2 27, S6 2, S5 8, S3 4/4, S4 8/10 (D/F1): 모두 저장 라벨에서 미리 알려진 크기와 같다 |
| 범주 (i) 분기 같고 요인 다름 | **0개** (모든 집합, 두 쌍). 그래서 교차 사전 반사실 표는 행이 없다 |
| 범주 (iii) 분기 다름 | S1 14, S1a 7, S1p 7, S2 7, S4 2 (모두 최종 라벨도 다름). 분기 쌍은 `abstain:conf↔evidence`뿐이다 |
| 범주 (ii) 분기·요인 같고 P만 다름 | S1 53 (최종 라벨 다름 19 / 같음 34), S1a 19, S1p 40 (다름 2 / 같음 38), S2 20, S3 4 (같음), S4 8 (같음), S5 8 (다름), S6 2 (다름) |
| 사전 요인 | 네 팔 5,848행에서 두 팔 사이 요인 열은 **모두 같다**. F2 위치 사전은 전 행 1.0, 위치 밀도 값 없음, F9(흐린 STAR:GALAXY) 값 없음, F6 표지 0행, F4 표지 405행, F3 < 1은 5,829행(최솟값 0.0374) |
| 결정성 | 시험 실행(도구 커밋 전)과 공식 실행(커밋 뒤)의 라벨·캡처 내용·집계표가 바이트 단위로 같다 |

### 2.1 시험

| 항목 | 결과 |
| --- | --- |
| `test_posthoc_gates.py` | 70개 통과 (소켓 차단; 어떤 시험도 연결을 열지 않고 test 행을 읽지 않는다) |
| 변이 시험 | 도구 4개 파일에 변이 86개를 넣어 **85개 죽음, 1개 생존**(§5.1). 그 뒤 추가한 표 함수에 8개를 더 넣어 7개 죽음, 1개 생존(같은 종류) |
| 결과 일관성 변이 | 커밋된 표·기록을 일부러 어긋나게 한 10개 모두 시험이 잡음 |
| 전체 시험 | `Preprocess/tests Classifier/tests app/tests` **3,725개 통과**, 978초 (`env -i`, 이 커밋과 같은 내용의 작업 트리에서 실행, `test_run_info.py` 포함; 직전 전체 시험은 61개 시험 시점의 3,716개) |

## 3. 숫자 (표에서 옮김; 이름과 개수만)

모든 값은 `results_2026-12-11/committed/*.csv`다. 아래 표현은 그 표의 열을 풀어 쓴 것이고 해석이 아니다.

### 3.1 C10 D↔F1 (S1: D의 argmax QSO ∧ 최종 비QSO, 67개)

* D의 최종 분기·클래스: `evidence` GALAXY 12, `evidence` STAR 38, `abstain:conf` UNKNOWN 17. F1에서 같은 67개: `evidence` QSO 26, `evidence` GALAXY 13, `evidence` STAR 15, `abstain:conf` UNKNOWN 13.
* 두 팔의 분기·요인 비교: (iii) 분기 다름 14 (`abstain:conf→evidence` 9, `evidence→abstain:conf` 5), (ii) 분기·요인 같음 53 (최종 라벨 다름 19, 같음 34). (i)는 0.
* (ii) ∧ 라벨 다름 19개(= S1a의 19개; F1에서 QSO가 된 26개 중 (iii) 7개를 뺀 것): D의 `p_qso/p_star` 1.88–34.65, `p_qso/p_galaxy` 12.48–120.30, `b_star` 8.03–21.31, `b_galaxy` 8.03–21.31, 신뢰도 0.502–0.774, 마진 0.041–0.593. F1에서 같은 19개: `p_qso/p_star` 9.41–162.46, `p_qso/p_galaxy` 62.23–726.71, `b_star`·`b_galaxy` 8.03–21.31, 신뢰도 0.523–0.868, 마진 0.077–0.746. 두 팔의 `b_c` 범위는 같고, F1의 P의 비 범위(최솟값·최댓값)가 D보다 위에 있다(`boundary_ii.csv`).
* (ii) ∧ 라벨 같음 34개: D의 `p_qso/p_star` 1.21–188.86, `p_qso/p_galaxy` 1.09–1118.89, `b_star` 8.03–213.08. F1의 `p_qso/p_star` 1.22–188.86, `p_qso/p_galaxy` 1.09–1118.89, `b_star` 8.03–213.08.
* S1p (F1 자신의 같은 정의, 47개): (iii) 7 (`evidence→abstain:conf` 5, `abstain:conf→evidence` 2), (ii) 40 (다름 2, 같음 38). S2 (F1 이득 27개): (iii) 7, (ii) 20 (모두 다름). S6 (F1 손실 2개): (ii) 2 (모두 다름).
* 전체 5,848행에서 D→F1: `evidence` QSO 1,647→1,688, STAR 751→712, GALAXY 2,007 그대로, `abstain:conf` 24→22, `conflict` 8, `no_evidence` 17, `moving` 1,394 (`branch_counts_all_rows.csv`).
* 두 팔의 05 출력에서 사전 열(`prior_position`, `prior_qso_magnitude`, `prior_qso_veto`, `prior_faint_*`, `prior_layer`, `coarse_prior_adjusted`, `prior_gaia_density`)은 5,848행 모두 같고, `p_*_training_prior`(P)는 651행에서 다르다(scratch에서 센 값; 표에는 없다).

### 3.2 C10 주 칸 (S3 STAR 4개, S4 GALAXY 8개(D)·10개(F1))

* S3: D·F1 모두 `evidence` STAR 3, `abstain:conf` UNKNOWN 1. 두 팔 비교는 (ii) 같음 4.
* S4: D `evidence` GALAXY 7·STAR 1; F1 `evidence` GALAXY 7·STAR 1·`abstain:conf` UNKNOWN 2. 합집합 10개 중 (ii) 같음 8, (iii) 다름 2 (`evidence→abstain:conf`).

### 3.3 C13 8개 (S5, D↔U)

* 8개 모두 두 팔에서 분기 `evidence`, 요인 열 같음, P 다름 → 범주 (ii), 최종 라벨 다름 8. D의 라벨은 QSO 6·GALAXY 2, U의 라벨은 STAR 8 (`branch_counts.csv`).
* 객체별 값(`c13_eight.csv`): QSO 정답 6개는 D에서 `p_qso` 0.914–0.962, U에서 0.760–0.892; `F3_qmag` 0.1061, F4·F6 표지 0.0(걸리지 않음); `b_star`·`b_galaxy` 9.4226. SKY003332(정답 STAR)·SKY004989(정답 GALAXY)는 D에서 `p_qso` 0.0077·0.0857, U에서 0.0032·0.0652. SKY004989는 `F3_qmag` 0.04693, F4 표지 1.0(걸림), `b_star`·`b_galaxy` 213.08이다.
* 두 팔의 05 출력에서 사전 열은 5,848행 모두 같고, `p_*_training_prior`는 167행에서 다르다(scratch에서 센 값).

### 3.4 요인 하나를 1로 두고 재생한 최종 라벨 (서술; 원인 귀속이 아니다)

**이 표는 "그 요인 때문에 막혔다"를 뜻하지 않는다.** 요인들이 곱으로 겹쳐 있고, 한 요인을 1로 두는 입력은 실제로 일어난 적이 없다. `counterfactual_single.csv` 머리에 같은 문장이 있다.

| 집합(팔) | 대상 수 | 요인 그대로(`none`) | F2→1 | F3→1 | F4→1 | F6→1 | F9→1 | F2·F3·F4·F6→1 | 다섯 모두→1 |
|---|---|---|---|---|---|---|---|---|---|
| S1 (C10 D) | 67 | 0 | 0 | 62 | 4 | 0 | 0 | 66 | 66 |
| S1p (C10 F1) | 47 | 0 | 0 | 42 | 4 | 0 | 0 | 46 | 46 |
| S3 (C10 D) | 4 | 0 | 0 | 2 | 0 | 0 | 0 | 4 | 4 |
| S3 (C10 F1) | 4 | 0 | 0 | 2 | 0 | 0 | 0 | 4 | 4 |
| S4 (C10 D) | 8 | 0 | 0 | 8 | 1 | 0 | 0 | 8 | 8 |
| S4 (C10 F1) | 10 | 0 | 0 | 10 | 1 | 0 | 0 | 10 | 10 |

칸의 값은 재생한 최종 라벨이 QSO인 객체 수다. 실제 라벨과 달라지는 객체 수(`n_label_differs_from_actual`)는 S1 F3→1이 63, S1p F3→1이 43이고 나머지는 위 수와 같다(`n_replay_not_ok`는 전부 0). F2·F6·F9를 1로 두어도 라벨이 하나도 달라지지 않는다. `factor_activity.csv`에서 이 세 요인은 모든 행에서 이미 1(F2), 걸리지 않음(F6), 값 없음(F9)이다: F2≠1은 0행, F6 표지는 0행, F9 값은 0행.

## 4. 왜 이렇게 짰나 (설계 이유, 버린 대안, 성능·정확도 영향)

### 4.1 예측표를 어떻게 다시 얻었나 — 래퍼가 `evaluate_rule_baseline`을 부르게 하고 05 출력만 복사

`rule_baseline_test_predictions.csv`에는 `classification_basis`, `likelihood_*`(Q), `lowlat_qso_hold`가 없다. 그 값은 05 단계의 출력 파일에만 있고, 그 파일이 든 임시 폴더는 실행 끝에 지워진다. 그래서 `make_our_label.py`를 **고치지 않고** 그대로 돌리되, 자식 프로세스의 진입점(`make_our_label.BENCH` 폴더의 `evaluate_rule_baseline.py`)을 얇은 래퍼로 바꿔 두었다. 래퍼는 checkout의 진짜 `evaluate_rule_baseline`을 import하고 `load_script`를 감싸 05의 `run`이 끝날 때 출력 파일(fusion 모델 것만)을 gzip으로 scratch에 복사한다. 표 자르기, 라벨 열 고르기, `fusion_argmax`, 라벨 파일 쓰기는 `make_our_label.main`이 그대로 한다.

* 버린 대안 (a) `evaluate_rule_baseline`의 흐름을 내 스크립트에 복사해 쓰기: 복사본이 원본과 달라질 위험을 시험으로만 막아야 한다. 라벨 SHA 검사가 같은 위험을 한 번에 막는다.
* 버린 대안 (b) 05 단계에 열을 더해 내보내기: 잠긴 파이프라인을 고치는 일이다.
* 정확도·속도 영향: 파이프라인 계산은 그대로이므로 라벨이 같다(4/4 SHA 같음). 팔당 시간은 60초 안팎(복사 13.8 MB gz 추가).

### 4.2 05의 결정 흐름을 열이 아니라 다시 계산으로 읽는다

열로 읽을 수 없는 것이 있다. 결정 변수 `used`, `conflict`, `moving`, `settled`, `ll_i`는 열로 나오지 않고, `prior_qso_veto`는 F4와 F6의 곱이며, 열 `lowlat_qso_hold`는 결정에 쓰인 `ll_held`와 정의가 같다는 보장이 없다(`LOWLAT.held_readings`가 "라벨 UNKNOWN ∧ LOW_CONFIDENCE ∧ 최고 후보 QSO"인 행에만 사유를 남긴다). 그래서 05 모듈의 같은 함수(`fuse_many`, `_strong_classes`, `decisive_gate`, `qso_options.*`, `CLASS_PRIOR.faint_split`)를 캡처 표에 불러 변수를 다시 만들고, 루프(L786–868)의 분기 순서를 `decide`로 다시 썼다. 루프가 `run` 안에 인라인이라 함수로 부를 방법이 없다는 것이 다시 쓰는 이유다.

이 방식은 재생이 틀리면 분해가 통째로 틀리므로, 재생을 **모든 행·네 팔**에서 05 출력 열과 비교한다(`replay_agreement.csv`): 비교 항목 18개 중 17개가 5,848행 모두 같고, F4×F6 곱 열 하나만 5,825행이 같다(§4.4). `ll_held` 재계산은 열과 비교해 비어 있지 않은 행이 0이고 재계산 참도 0이다.

### 4.3 읽을 때 `float_precision="round_trip"`이 필수다

처음 400행으로 맞춰 보니 재생과 05 열이 행의 40–60%에서 **1 ulp** 어긋났다(`P_STAR_equal` 150/400). pandas의 기본 CSV 파서가 쓴 값의 마지막 자리를 정확히 읽지 못하는 것이었다. `round_trip` 파서로 읽으면 어긋남이 0이 된다. 허용 오차를 두는 대안은 버렸다. 오차를 두면 경계 근처에서 "분기가 갈린다"는 판정이 오차 크기 선택에 따라 달라진다. 이 사실은 `load_arm`의 주석과 시험(`default parser not exact`)으로 고정했다.

### 4.4 비교는 정확 일치

두 팔의 요인·분기가 "같다"는 값이 정확히 같음이다(양쪽 NaN은 같음). 같은 코드의 결정적 값이므로 허용 오차를 두지 않는다. 정확 일치가 깨지는 것이 부동소수점 잡음뿐인 경우는 `float_noise_only` 열로 따로 센다(이번에는 두 팔 사이에 어긋남이 없어 0). 재생과 05 열의 비교에서는 F4×F6 곱 열(`qveto_equal__f4_times_f6`)만 5,848행 중 5,825행이 정확히 같고 23행은 최대 절대 차 1.39e-17이다. 열 `prior_qso_veto`는 05에서 `qf/qmag`로 계산한 값이고 내 쪽은 `veto·veto`로 계산한 값이며 두 계산은 연산 순서가 다르다. 결정에 쓰이는 `qf`는 05의 것과 정확히 같다(`qveto_equal__qf_over_qmag` 5,848).

### 4.5 쌍별 경계값 `b_c`

행 정규화는 같은 행의 두 클래스 비에서 상쇄되므로 `Q_qso/Q_c = (P_qso/P_c)·(r_qso/r_c)`이고 `b_c := (Q_c/P_c)/(Q_qso/P_qso)`로 정의했다. `faint_split`이 STAR·GALAXY 질량을 그 행의 `P_S:P_G`에 따라 다시 나누므로 `b_c`는 그 팔 자신의 `P_S:P_G`에서의 유효 경계다. 그래서 두 팔의 `b_c`를 따로 적는다. 이 벤치마크에서는 F9 값이 없어(§3.4) `faint_split`이 행을 바꾸지 않고, 두 팔의 `b_c` 범위가 같게 나왔다.

### 4.6 반사실은 순수 함수

반사실은 재생의 입력(P, F2·F3·F4·F6·F9, `ll_i`, `conflict`, `moving`)에서 요인만 바꿔 곱·정규화·`faint_split`을 05의 함수로 다시 한다. 요인을 그대로 둔 변형(`none`)이 모든 객체에서 실제 라벨을 되돌려 주는지를 표에 함께 적는다(전부 0 달라짐). F9 값이 없는 행은 "흐린 사전 없음"으로 두고, "1로 둔다"는 그 사전을 건너뛰는 것과 같다.

### 4.7 실행 가드

`posthoc_regen.py`는 (1) 네트워크 인터페이스가 loopback뿐인지(`/proc/self/net/dev`), (2) 환경에 `V2_*`가 없는지, (3) checkout이 팔의 고정 커밋이고 깨끗한지(전·후), (4) 출력 폴더가 checkout 밖인지, (5) 다시 만든 라벨의 SHA가 저장값과 같은지를 확인하고, 하나라도 어긋나면 `RegenStopped`(종료 코드 2) 또는 SHA 불일치(종료 코드 3)로 멈춘다. 분해 도구는 팔 폴더의 라벨 SHA를 다시 확인하고, 캡처 표의 id가 scope 표의 train id와 일치하지 않으면(test 행 또는 빠진 행) 멈춘다. 공식 실행에서는 가드가 한 번도 걸리지 않았다.

### 4.8 결과 폴더는 집계만

객체별 값(예측표, 쌍별 행, 반사실 행)은 scratch에만 둔다. 커밋하는 것은 집계표 13개, 팔 기록 8개, `run_info` 1개와 README다. 집계표에는 `benchmark_id` 열이 없고(`c13_eight.csv`만 예외), 첫 줄에 사후 표시가 있다. `test_posthoc_gates.py`가 이 둘과 표 사이의 합계 일치(분기 표의 합 = 집합 크기, 범주 표의 합 = 집합 합집합 크기)를 확인한다.

## 5. 오류와 정정

### 5.1 변이 시험에서 살아남은 것과 고친 시험

첫 전체 변이 시험(도구 4개 파일, 변이 76개 중 하나는 원문과 같은 문장으로 바꾼 대조)에서 **7개가 살아남았다**: 출력 폴더 검사 호출 제거(R27), 위치 사전을 STAR에 적용(P04), `conflict_resolved_p` 무시(P19), 비QSO top의 보류 사유(P20), 문헌 분기 표시(P23), 교차 표의 `equals_y`가 다른 팔 라벨을 보는 것(D11), 대조(D19). 대조를 뺀 6개를 시험으로 고쳤다. R27은 출력 폴더가 checkout 안이면 모듈을 읽기 전에 거절하는 시험, P04·P19·P20·P23은 05 모듈을 쓰는 합성 분기 표(충돌이 해소되는 행과 기권 사유 행 포함)와 `q_of` 단위 시험, D11은 두 열이 다른 개수를 주는 자료다. 고친 뒤 다시 돌린 6개는 모두 죽었다.

값을 연 뒤의 도구 변경 때 추가한 표 함수(`factor_activity` 9개, 빈 교차 표 2개, `branch_counts_all_rows` 8개)에도 같은 방식으로 변이를 넣었다. 첫 판에서 A06(F6 표지 열을 F4 열로 바꿈)이 살아남아 자료를 고쳐 죽였다.

**최종 전체 변이 시험: 86개 중 85개 죽음, 1개 생존(A09)**, 그 뒤 추가한 표 함수 8개 중 7개 죽음, 1개 생존(C08). 두 생존은 모두 `run()` 안에서 표 한 개를 파일로 쓰는 줄을 지운 변이다. 단위 시험은 `run()`(네 팔 폴더와 정답표를 요구하는 접착 코드)을 부르지 않는다. 이 줄의 산출물이 있는지는 커밋된 결과 일관성 시험이 파일 목록으로 확인한다.

### 5.2 값을 연 뒤의 도구 변경 (기준 문서 §2.2 "고쳐야 하면 사실과 이유를 적는다")

값(집계표)을 연 뒤 도구를 네 번 고쳤다. 어느 것도 이미 낸 표의 값을 바꾸지 않았다(고친 뒤 다시 돌려 나머지 표가 바이트 단위로 같음을 확인).

| 커밋 | 변경 | 이유 |
|---|---|---|
| `2b10401` | `factor_activity.csv` 추가 | 열 해석(F2·F9가 이 벤치마크에서 값이 없는지)을 표로 뒷받침하려고 |
| `e887ae5` | `branch_counts.csv`에 사후 표시 줄, 빈 교차 표에 머리줄 | 표시 줄을 빠뜨렸다. 범주 (i)가 없을 때 파일이 머리줄도 없이 비어 읽을 수 없었다 |
| `b8c892d` | `branch_counts_all_rows.csv` 추가 | 재생이 데이터로 검증된 분기(5개)와 합성 시험으로만 검증된 분기(5개)를 가르는 근거를 표로 두려고 |

(첫 커밋 `fa0a3f3`은 값을 열기 전의 도구다. 공식 팔 재생성은 이 커밋에서 했고, 재생성 도구는 그 뒤로 바뀌지 않았다. 공식 집계는 `b8c892d`의 깨끗한 checkout에서 돌렸다.)

### 5.3 시험 실행에서 쓴 도구는 커밋 전 것이었다

도구를 커밋하기 전에 시험 삼아 네 팔을 한 번 돌렸다(라벨 SHA 4/4 같음, 재생 정확). 이 실행의 `run_info`는 dirty였으므로 값으로 쓰지 않았고, 커밋 뒤의 깨끗한 checkout에서 다시 돌렸다. 두 실행의 산출물이 바이트 단위로 같다.

### 5.4 전역 git 설정이 커밋 서명을 요구하는 환경에서 시험 10개가 실패했다 (평가 세션이 찾음)

`test_posthoc_gates.py`의 `make_repo`는 임시 저장소에서 `git commit`을 한다. 전역 설정이 `commit.gpgsign=true`이고 서명 프로그램이 네트워크를 필요로 하는 환경(평가 세션 컨테이너, `unshare -n` 아래)에서는 이 시험 10개가 실패했다(128). 작업 세션 컨테이너에는 같은 전역 설정이 있지만 서명 프로그램이 동작해서 드러나지 않았다. 서명이 실패하는 전역 설정(`GIT_CONFIG_GLOBAL`로 `gpg.program=/bin/false`)을 주면 같은 10개(2개 실패, 8개 오류)가 재현된다. 임시 저장소의 로컬 설정에 `commit.gpgsign=false`를 두는 쪽으로 고쳤다(저장소 로컬 값이 전역 값을 이기고, 환경 변수나 임시 설정 파일에 기대지 않는다). 고친 뒤 같은 전역 설정에서도, `unshare -n` 아래에서도 75개가 모두 통과한다. 도구와 결과표는 바뀌지 않았다. 같은 설정에서 다른 시험 파일도 실패한다(`test_e7b_code_identity.py` 오류 31, `test_e1_derive_probs.py`·`test_m2_collect_workflow.py`·`test_make_our_label.py` 각 1). 이 파일들은 이번 작업 범위 밖이라 고치지 않았고 사실만 적는다.

## 6. 하지 않은 것과 한계

* **재생이 데이터로 검증된 분기와 아닌 분기.** train 5,848행(네 팔)은 `evidence`, `moving`, `abstain:conf`, `no_evidence`, `conflict`만 택했다. `host`, `member`, `nir`, `bgs`, `sparse`와 `+literature` 표시는 한 행도 택하지 않았다(`branch_counts_all_rows.csv`의 n=0 행). 이 다섯 분기의 재생은 합성 자료 시험으로만 검증했다(분기마다 조건·라벨·상태·신뢰도 확인).
* **F2 위치 사전은 이 표에서 전 행 1.0**(저장된 벤치마크 표에 ra·dec 열이 없다)이고 위치 밀도 값이 없으며, F9 값도 전 행 없다. F6 표지는 0행이다. 따라서 이 벤치마크의 두 팔 사이에서 갈릴 수 있는 사전 요인은 F3·F4뿐이었고, 실제로는 그것도 두 팔에서 같았다. 영역 경로(실제 하늘)에서는 다른 변수(`catalogs` 이름 등)와 위치 사전이 쓰일 수 있다.
* 재생은 05의 결정 흐름을 다시 쓴 것이다. 05가 바뀌면 `decide`를 다시 맞춰야 한다. 05의 blob(`5e88c250…`)을 두 커밋과 시험이 확인한다.
* 반사실은 입력이 실제로 일어난 적이 없다는 점에서 인과 주장이 아니다.
* 범주 (i)가 0개이므로 교차 사전 반사실(§7(b))은 표가 비었다. 도구가 그 경로를 부르는 것은 합성 시험으로만 확인했다.
* 하늘 비교는 하지 못한다(별도 보고: 추가 단계 2 저장 112–138 MB가 필요하며 사용자 결정 사항이다). C10·C13 코드는 E7b가 끝나거나 사용자가 정하기 전에는 검토 가지·main에 합치지 않는다.
* 이 폴더의 어떤 수치로도 문턱을 고르지 않았다.

## 7. 재현

```
# 네 팔 재생성 (팔 실행 때의 커밋의 깨끗한 worktree 필요; C10 efc3bd47…, C13 e0ca87a2…)
env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/root PYTHONDONTWRITEBYTECODE=1 unshare -n \
  python3 -B v2/benchmark/lowlat_qso/posthoc_gates/posthoc_regen.py --arm C10_D --worktree <C10 worktree> --out <폴더>/C10_D
#   (C10_F1, C13_D, C13_U도 같게; 라벨 SHA가 저장값과 다르면 종료 코드 3)
# 집계
env -i … unshare -n python3 -B v2/benchmark/lowlat_qso/posthoc_gates/posthoc_decompose.py --preprocess-dir <C10 worktree>/v2/Preprocess \
  --truth v2/benchmark/sdss_sky/truth.csv --manifest v2/benchmark/sdss_sky/manifest.csv --catalog-root v2/benchmark/sdss_sky/catalog_features \
  --arm-dir C10_D=<폴더>/C10_D --arm-dir C10_F1=<폴더>/C10_F1 --arm-dir C13_D=<폴더>/C13_D --arm-dir C13_U=<폴더>/C13_U --out <폴더>/decomp
# 시험
cd v2 && python -m pytest -q Preprocess/tests/test_posthoc_gates.py
```

## 8. 전체 시험과 커밋

전체 시험: 3,725개 통과(§2.1). 커밋: 기준 문서 3판 `23d1616a`, 도구·시험·하늘 사실 표 `fa0a3f3`, `2b10401`, `e887ae5`, `b8c892d`, 결과·보고서는 이 보고서를 담은 커밋.

## 9. 다음

평가 세션이 diff와 결과를 함께 읽는다. 평가 세션이 요청하면 하는 것: 범주별 객체 목록(scratch에만 있음) 중 일부를 표로, `(ii) ∧ 다름` 객체의 경계 통과 방향 개수, 영역 경로(ra·dec가 있는 표)에서의 같은 분해. 새 외부 요청이나 E7b 도구·재실행 준비는 하지 않는다(보류).
