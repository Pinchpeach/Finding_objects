# 사후 분석 기준 (값 전): 최종 분기와 사전 요인의 분해 — C10 P·주 칸, C13 8개

* **사후(post-hoc) 분석이다.** 판정·문턱·채택·"원인" 판단이 없다. 숫자와 이름만 쓴다.
* 상태: **기준 문서 2판, 값 전.** 작성 2026-12-11(작업 세션). 1판 c3c90c25를 평가 세션(ES)이 코드와 대조해 네 곳을 고치라고 전했고(§12), 2판을 커밋한 뒤에는 ES 확인을 기다리지 않고 진행해도 된다고 전했다. 2판 커밋 전에는 예측표를 만들지 않았고 객체별 값을 열지 않았다.
* 출처: 평가 세션이 전한 요청과 조건(연구 세션 요청 포함). 사전 등록이 아니다(C10·C13 값이 이미 나온 뒤의 분석이다).
* 코드 줄 번호는 아래 blob 기준이며, C10 팔 실행 커밋 `efc3bd47044b9613035eae0ac4457e784fb376f7`과 C13 팔 실행 커밋 `e0ca87a2d5137fc871fedfd536c4934cd52c038f`에서 같다(`git rev-parse <커밋>:<경로>`로 확인).

| 파일 | blob |
|---|---|
| `v2/Preprocess/05_likelihood_vectors.py` (이하 05) | `5e88c250c0b03c2b24a95dba8b88c36354f28dbd` |
| `v2/benchmark/evaluate_rule_baseline.py` | `0b08537b23177e92e34726451b452cac2d2054f9` |
| `v2/benchmark/lowlat_qso/make_our_label.py` | `eb3be6d21db201a3c41c0551cd3f045e4c8ba614` |
| `v2/Preprocess/qso_options.py` | `0d3bfb1e9cfd3e2404d43ef0dab25f520b94016e` |
| `v2/Preprocess/lowlat_qso.py` | `7c0054098b8ecd5e52ad3232939af32547adf6fd` |
| `v2/Preprocess/class_prior.py` | `233008eff0ddf6190f93f1e53a3a8c01b7c1d8be` |
| `v2/Preprocess/faint_class_prior.py` | `27580bb6fd81fd6412e0266781f433333da5f19b` |

## 0. 값을 본 것과 보지 않은 것

* **본 것**(기존 `our_label.csv` 11열만; 예측표는 아니다). 이미 ES에 알렸다.
  * C10 D의 P(497): `fusion_argmax_class`가 QSO이고 최종이 QSO가 아닌 67개 = STAR 38 / GALAXY 12(모두 CLASSIFIED) / UNKNOWN 17(모두 LOW_CONFIDENCE, `fusion_confidence` < 0.5). F1에서 같은 정의로 47개(GALAXY 15 / STAR 19 / UNKNOWN 13).
  * 주 칸 STAR(147)·GALAXY(1,296)의 막힌 수와 `fusion_status`, C13 8개의 D·U 분류·상태·신뢰도·마진.
  * `fusion_confidence`·`fusion_margin`은 **최종 라벨**의 값이다(`make_our_label.py` `LABEL_COLUMNS`). argmax의 값이 아니다(ES가 바로잡음). D의 QSO 값과 U의 STAR 값을 서로 비교하지 않는다.
* **보지 않은 것**: `p_*`(사전 전·후), 사전 요인 값, `classification_basis`, 사전 요인 벡터, 반사실, 두 팔의 분기 비교. 이 문서는 그것들을 열기 전에 고정한다.

## 1. 조건 (ES가 전한 것)

1. **train만 쓴다.** `make_our_label`과 똑같이 잘라 낸 표에만 돌리고 test 행은 점수를 내지도 열지도 않는다. 자르는 일은 `make_our_label`의 함수를 import해 그대로 쓴다. 코드는 고치지 않는다.
2. **팔 실행 때와 같은 고정 커밋**을 쓴다: C10은 `efc3bd47…`, C13은 `e0ca87a2…`. 깨끗한 worktree에서 `env -i`(PATH, HOME, PYTHONDONTWRITEBYTECODE=1)와 `unshare -n`으로 돌린다. C13 U 입력은 `c13_make_upper_limit_table.run`(잠금 고정 blob)으로 다시 만들고, `c13_run_arms.check_tables`로 표 여섯 개의 SHA-256이 `TABLE_HASHES`의 U 열(= 저장된 `variant_table_record/table_hashes.json`)과 같은지, `upper_limit_rows.csv`(293행)의 SHA-256이 `UPPER_LIMIT_ROWS_SHA256`과 같은지 확인한 뒤 쓴다. C13 D 입력은 저장된 표 여섯 개(`TABLE_HASHES`의 D 열)다.
3. **먼저 검사한다.** 다시 만든 예측표에서 `make_our_label`의 함수로 11열 라벨을 만들어 SHA-256이 저장 라벨과 같은지 본다. 전체 값은 각 팔 폴더의 `our_label.sha256`과 같다:
   * C10 D (`c10_forced_wise/results_2026-12-11_c10_arms/arms/arm_D`): `e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c`
   * C10 F1 (`…/arm_F1`): `6f65747caea72cd51c1d27aef448caeb8612b91b147270d2b34797e2a8f50934`
   * C13 D (`c13_upper_limits/results_2026-12-11/arms/arm_D`): `e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c` (C10 D, 저장 라벨 L과 같다)
   * C13 U (`…/arm_U`): `4f5fb4477bf1dc24bb6620666a51629478f4e0ec4379728b8544ecda8cb18e7a`
   네 팔의 `--prereg-commit`은 각 팔을 만든 실행 기록(`c10_arms_run.json`, `c13_arms_run.json`)에 적힌 값과 같게 준다. **하나라도 다르면 그 자리에서 멈추고 사실만 알린다.** 같을 때만 다음으로 간다.
4. 예측표와 객체별 중간 표는 scratch에만 둔다. 커밋은 집계표와 보고서뿐이다. 예외로 C13 8개는 id가 이미 커밋돼 있어 객체별 값을 표로 적는다.
5. 사후 분석이라고 표시한다. 수치·판정·문턱을 바꾸지 않는다. **이 표본으로 문턱을 고르지 않는다.**

## 2. 순서와 확인 지점

1. 이 문서(2판) 커밋 → 해시를 ES에 알림. ES가 2판 커밋 뒤에는 확인을 기다리지 말고 진행해도 된다고 했으므로, 커밋 뒤에 도구를 만들고 예측표를 만든다. ES는 diff를 결과와 함께 본다.
2. 도구와 시험을 만든다(캡처 래퍼, 집계 도구, 합성 시험). 값을 연 뒤에는 도구를 고치지 않는다. 고쳐야 하면 고친 사실과 이유를 보고서에 적는다.
3. 네 팔의 예측표를 다시 만들고 SHA를 검사한다(조건 3). 불일치면 정지.
4. 분류와 집계(아래 §4–§9).
5. 집계표·보고서 커밋, 해시 보고.

## 3. 예측표를 다시 만드는 방법과 이유

* `evaluate_rule_baseline.py`가 남기는 `rule_baseline_test_predictions.csv`에는 `classification_basis`, `likelihood_*`(= Q), `lowlat_qso_hold`가 없다(`evaluate_rule_baseline.py` 병합 줄: `primary_class`·`classification_status`·`primary_confidence`·`primary_margin`·`p_star*`·`p_galaxy*`·`p_qso*`·`prior_*`·`std_mag__ls_r`만). 그 값들은 05 단계의 출력 파일(`likelihood.csv`)에만 있고, 그 파일이 든 임시 폴더는 실행 끝에 지워진다.
* 그래서 `evaluate_rule_baseline.main()`을 **고치지 않고 그대로** 실행하되, 05 모듈의 `run`이 끝날 때 그 출력 파일을 scratch로 복사하는 래퍼(`load_script`를 감싸는 얇은 파일)를 자식 프로세스의 진입점으로 쓴다. 래퍼 밖의 모든 것(표 자르기, 라벨 열 고르기, `fusion_argmax`, 라벨 파일 쓰기)은 `make_our_label.main`이 그대로 한다. 버린 대안: (a) `evaluate_rule_baseline`의 흐름을 내 스크립트에 복사해 쓰는 것 — 복사본이 원본과 달라질 위험을 시험으로만 막아야 한다. (b) 05 단계 코드에 열을 더하는 것 — 잠긴 파이프라인을 고치는 일이다.
* `make_our_label.main`은 `--models fusion gbm`로 모델마다 `evaluate_rule_baseline`을 한 번씩 돌리므로 05 출력이 팔마다 둘 생긴다(`V2_COARSE_MODEL` = fusion, gbm). 분해는 `fusion` 것만 쓴다. `gbm` 것은 열어 보지 않고, SHA 검사에는 `gbm_*` 열이 이미 11열 라벨에 들어 있어 함께 검사된다.
* 라벨은 새로 만들지 않는다. 만드는 것은 같은 코드의 같은 입력에서 같은 라벨이 다시 나오는지 보는 검사(조건 3)와, 그 실행이 남기는 05 출력이다.

## 4. 사전 요인 목록 (05 기준 줄 번호; 열로 읽히는지 함께)

P = `p_star/galaxy/qso_training_prior`(`fuse_many` 출력, L642; GBM 대체 L643–649는 `gbm` 모델에만). 최종 = P에 아래를 곱하고 정규화한 Q의 결정(L786–868).

| # | 요인 | 코드 | 적용 대상 | 예측표 열 | 읽는 법 |
|---|---|---|---|---|---|
| F1 | 훈련 사전 대 현장 사전 비 | L677, L685–686 (`adjust = estimable and bool(field_prior)`, `Q = P * (prior if adjust else train_prior) / train_prior`; `field_prior` 기본 False) | 세 클래스 | `field_prior_*`, `coarse_prior_adjusted` | 열. 꺼짐이면 비는 정확히 1 |
| F2 | 위치 사전 `lat` (밀도 `min(1, rho_ref/rho)`가 측정되면 그것, 아니면 위도×마젤란) | L695–697; `position_prior` L607–614 | GALAXY, QSO | `prior_position`; 입력 `prior_gaia_density` | 열 |
| F3 | QSO 등급 사전 `qmag` (`faint_share_factor`가 있으면 대체) | L708–712; `qso_options.py` `magnitude_prior` L362, `faint_share_factor` L185 | QSO | `prior_qso_magnitude` | 열 |
| F4 | DESI WISE 컷 VETO(0.1) | L717; `qso_options.desi_wise_cut` L433 | QSO | `prior_qso_veto`에 F6과 **곱으로** 합쳐짐 | 같은 함수를 캡처 표에 호출해 분리하고, F4×F6가 열과 정확히 같은지 확인 |
| F5 | Quaia VETO (`c4`) | L718–719; `quaia_fail` L445 | QSO | (합쳐짐) | 기본 꺼짐(`V2_QSO_OPTIONS` 비어 있음, `V2_*`는 자식 환경에서 제거). 꺼짐 확인 |
| F6 | X선 별쪽 VETO(0.1) | L724; `xray_star_side` L455 | QSO | `prior_qso_veto`에 F4와 곱으로 | F4와 같음 |
| F7 | QSO 열에 곱하는 `qf = qmag × F4 × F5 × F6` | L712, L717–724, `Q[:, QSO] *= qf` L725; `qveto = qf/qmag` L726 | QSO | `prior_qso_veto` | 열 |
| F8 | 행 정규화 | L771 | 세 클래스 | — | 계산 |
| F9 | 흐린 STAR:GALAXY 사전(unified 층) | L772, L777–778; `class_prior.faint_split` L73; `faint_class_prior.star_galaxy_factors` L177 | STAR:GALAXY 비만(QSO 질량 불변) | `prior_faint_star`, `prior_faint_galaxy`, `prior_layer` | 열 |

* `p_*`(접두어 `_training_prior` 없음)는 쓰지 않는다. unified 층에서 라벨과 맞도록 바뀐 값이다(L939 `CLASS_PRIOR.consistent`). Q는 `likelihood_*`(L915)다.
* `fusion_argmax_class` = P의 argmax(`make_our_label.fusion_argmax`; 동점은 `FUSION_CLASSES` 순서의 첫째).

## 5. 라벨을 정하는 분기 (L786–868; 결정은 위에서부터 첫 일치. 루프 안에서 `conf`·`margin`·`top`은 Q의 정렬 값이다)

`settled`(L794–800) = `used > 0` ∧ ¬(`conflict` ∧ (¬model ∨ conf < 0.99)) ∧ conf ≥ max(`min_conf`, `BGS_KEEP_P` 0.9) ∧ margin ≥ `min_margin` ∧ ¬(top = QSO ∧ (conf < `qmin` ∨ `qfaint`)). `bgs` 분기가 이것을 읽는다.

| # | 분기 | 조건(코드 그대로) | 줄 | 예측표에서 읽는 법 |
|---|---|---|---|---|
| 1 | `host` 큰 은하 안 | `in_host` | L803 | status = WITHIN_LARGE_GALAXY |
| 2 | `member` MYStIX 소속 | `member_i` ∧ ¬`moving` | L806 | basis = `MEMBER_BASIS` (L107) |
| 3 | `nir` 2MASS 밝은 점원 | `nir_i` ∧ (`used`=0 ∨ (`star_conflict` ∧ ¬`moving` ∧ (¬model ∨ conf < 0.99))) | L812 | basis = `NIR.BASIS` |
| 4 | `bgs` BGS Gaia 시험 | `bgs_i` ∧ ¬`moving` ∧ ¬`settled` | L818 | basis = `BGS.BASIS` |
| 5 | `sparse` 희박 사전 | `used`=0 ∧ (`gstar_i` ∨ `wgal_i`) | L824 | basis = `SPARSE.GAIA_BASIS` / `SPARSE.WISE_BASIS` |
| 6 | `no_evidence` | `used`=0 | L830 | status = NO_EVIDENCE |
| 7 | `moving` 움직임 | `moving` | L833 | **열로 나오지 않는다**(status CLASSIFIED, basis `evidence`, 라벨 STAR, conf = max(Q_STAR, 0.99), margin = max(0, conf − 다른 클래스 최댓값)). 05의 `decisive_gate`(L412)·`_decisive_motion`(L383)를 캡처 표에 호출해 재계산 |
| 8 | `conflict` 충돌 | `conflict` ∧ (¬model ∨ conf < `CONFLICT_RESOLVED_P` 0.99) | L844 | status = CONFLICT |
| 9 | `abstain` 기권 | conf < `min_conf` ∨ margin < `min_margin` ∨ (top = QSO ∧ (conf < `qmin` ∨ `qfaint` ∨ `ll_i`)) | L847 | status = LOW_CONFIDENCE. 세부 어느 조건인지는 `likelihood_*`에서 conf·margin을 다시 계산해 `conf<min_conf` / `margin<min_margin` / `QSO·hold`(= 아래 재계산한 `ll_i`가 참)로 나눈다. 둘 이상 겹치면 겹친 이름 전부를 적는다. `min_conf`·`min_margin`은 `fusion_weights.json`(0.5, 0.0; L620–623). `qmin`(c3b)·`qfaint`(c8)는 기본 꺼짐(`V2_QSO_OPTIONS` 비어 있음). **`ll_i`는 열에서 읽지 않는다**: `lowlat_qso_hold` 열은 `LOWLAT.held_readings`(`lowlat_qso.py` L234; L979)가 "라벨 UNKNOWN ∧ LOW_CONFIDENCE ∧ best 후보 QSO"인 행에만 사유를 남긴 것이라 결정에 쓰인 `ll_held`와 정의가 같다는 보장이 없다. 아래 재계산 목록에 따른다 |
| 10 | `evidence` 증거 분기 (label = top) | 위가 모두 아님 | L850 | status = CLASSIFIED, basis = `evidence`. unified 층(기본)에서는 `FAINT.apply`(L853–858)가 돌지 않는다 |

* `literature` 문헌 전용(L909–912)은 **라벨을 바꾸지 않고** status만 `LITERATURE_LABEL`(L85), basis를 `LITERATURE_BASIS`로 바꾼다. 분기 이름 쌍에서는 원래 분기 + `+literature` 표시로 적는다.
* `primary_without_catalog`(L871–907)는 11열 라벨에 들어가지 않는다. 분기가 아니다.
* `ll_i` 재계산(결정에 쓰인 `ll_held`, 05 L731–741): `LOWLAT.hold_details(df)`(`lowlat_qso.py` L202)를 캡처 표에 부르고, `LOWLAT.spectro_keep()`이면 `exempt_spectroscopic(…, [_spectroscopic_qso(items)…])`(L178; 05 L427), `LOWLAT.lit_keep()`이면 `exempt_literature(…, [_literature_qso(items)…])`(L190; 05 L435)를, `QSO_OPT.rless_hold_on()`이면 `QSO_OPT.rless_hold_details(df)`와 05 L736–739의 결합 식을 그대로 적용한다. `items`는 캡처 표의 `evidence_json`에서 05의 같은 읽기 코드로 만든다. 환경은 재생성과 같은 `env -i`(`V2_*` 없음)라 기본값(`surveys2,lit_keep`)이 적용된다. `ll_held_meas`(L741–745 `lowlat_raw`; 결정이 아니라 `primary_without_catalog`에만 쓰임)는 쓰지 않는다. 재계산한 `ll_held`가 열 `lowlat_qso_hold`의 비어 있지 않음과 일치하는지는 정의가 달라 어긋날 수 있으므로 **`replay_agreement.csv`에 따로 센다**(어긋남은 오류가 아니라 정의 차이의 수; 결정에는 재계산 값을 쓴다).
* 파생 변수 중 열로 나오지 않는 것: `used`, `conflict`, `star_conflict`, `moving`, `in_host`(status로는 보임), `nir_pi`, F4·F6의 분리, `settled`, `ll_i`. **처리**: 05의 같은 모듈 함수(`fuse_many`(L287), `_strong_classes`(L209), `_decisive_motion`, `decisive_gate`, `qso_options.*`)를 캡처 표에 호출해 다시 계산한다. 재계산이 열과 같은지(F4×F6 = `prior_qso_veto` 정확 일치; 재계산한 분기·라벨·상태 = 실제 값)를 **모든 행에서** 센다. 어긋나는 행은 수를 보고하고 그 행의 분류를 "재계산 불일치"로 둔다.

## 6. 두 팔 비교 규칙 (C10 D↔F1, C13 D↔U)

셀 집합(§8)의 객체마다, 두 팔의 **분기**(§5의 이름, 기권은 세부까지)와 **사전 요인 벡터**(F2의 값과 입력 `prior_gaia_density`, F3, F4, F6, F9의 두 열; F1·F5는 상수)를 비교해 셋 중 하나로 나눈다.

* **(iii) 결정 분기가 다르다**: 분기 이름 쌍(예: `evidence→abstain:conf`)을 적는다.
* **(i) 분기는 같고 사전 요인 중 하나라도 다르다**: 다른 요인 이름을 모두 적는다.
* **(ii) 분기와 사전 요인이 모두 같다**: 두 팔의 P(사전 전 확률)가 다른 것이 남는 차이다. 이 객체들은 두 팔 각각의 `p_qso/p_star`, `p_qso/p_galaxy`와 그 팔 자신의 쌍별 경계값 `b_star`, `b_galaxy`를 적는다. 정의는 §6.1.
* **최종 라벨 축**: (iii)/(i)/(ii) 어느 쪽이든 객체마다 두 팔의 최종 라벨(`fusion_class`, UNKNOWN 포함)이 **같은지 다른지**를 같이 적고, `pair_classes`를 (iii)/(i)/(ii) × 다름/같음으로 센다. "P의 비가 경계를 넘었다"는 읽기는 **(ii) ∧ 다름**에만 붙인다. 최종 라벨이 같은 객체에서는 넘은 경계가 없다(예: S1의 67개 중 F1에서도 비QSO로 남은 41개; 셀 집합의 정의로 미리 알려진 사실이며 ES가 짚었다).
* "같다"는 **값이 정확히 같음**이다(양쪽 NaN은 같음). **허용 오차를 두지 않는다.** 같은 코드에서 결정적으로 나오는 값이기 때문이다. 정확 일치가 깨지는 것이 부동소수점 잡음뿐이면 그 사실을 따로 보고하고 기준은 바꾸지 않는다.

### 6.1 쌍별 경계값 `b_c`의 정의와 읽는 한계

* 행 정규화는 같은 행의 두 클래스 비에서 상쇄된다. 그래서 `Q_qso/Q_c = (P_qso/P_c) · (r_qso/r_c)`, `r_k := Q_k/P_k`로 쓰고 `b_c := r_c/r_qso = (Q_c/P_c)/(Q_qso/P_qso)`로 정의한다(c = STAR, GALAXY; 두 값을 모두 적는다).
* `faint_split`(`class_prior.py` L73)은 QSO 질량을 그대로 두지만 STAR·GALAXY 질량 `s`를 `odds = (Q_G/max(Q_S, ε))·(F_G/F_S)`로 다시 나눈다: `Q_S' = s − s·odds/(1+odds)`. 그래서 `r_S`, `r_G`는 상수가 아니라 **그 팔 자신의 `P_S:P_G`**에 따라 달라진다. `b_c`는 **그 팔 자신의 `P_S:P_G`에서의 유효 경계**이며, `p_qso/p_c = b_c`에서 두 클래스의 Q가 같아진다는 말도 `P_S:P_G`를 고정할 때만 성립한다.
* 따라서 **두 팔의 `b_c`를 따로 적는다.** 사전 요인 열(F2, F3, F4, F6, F9의 두 열)이 두 팔에서 같아도 두 팔의 `b_c`는 다를 수 있다(`P_S:P_G`가 다르면 STAR·GALAXY의 유효 인자가 달라진다). 이 차이는 사전 요인의 차이가 아니라 같은 요인이 다른 P에 곱해진 결과로 읽는다.

## 7. 반사실 (서술만; 원인 귀속이 아니다)

반사실은 05의 결정을 객체별 값에서 다시 계산하는 순수 함수(재생)로 만든다. 재생의 입력은 P, F2·F3·F4·F6·F9, `lowlat_qso_hold`(`ll_i`), `conflict`, `moving` 등 §5의 변수이고, 사전 곱과 정규화·`faint_split`은 05 모듈의 함수를 그대로 부른다.

* **검증 먼저**: 요인을 그대로 둔 재생이 **모든 행·네 팔**에서 실제 라벨·상태·분기를 정확히 재현하는지 센다(행 수와 어긋난 수를 표로). 어긋나면 어긋난 객체를 반사실에서 빼고 수를 적는다. 재생이 전체에서 어긋나면 반사실은 "Q의 top 클래스"까지만 보고한다(최종 라벨은 보고하지 않는다).
* **(a) 단일 요인 반사실**(ES 요청 라): 막힌 집합(`argmax QSO ∧ 최종 비QSO`)의 각 객체에서 F2, F3, F4, F6 중 **하나만 1로** 둔 재생의 최종 라벨이 QSO가 되는지, 그리고 넷을 모두 1로 둔 것도 센다. ES 요청의 "그 밖에 Q에 곱하는 것"에 맞춰 **F9 두 인자(`prior_faint_star`, `prior_faint_galaxy`)를 모두 1로 둔 열**도 따로 센다(`faint_split`은 QSO 질량을 그대로 두므로 F9는 STAR·GALAXY 비로만 최종에 닿는다; 위 넷과 합친 "다섯 모두 1" 열도 센다). 요인별·분기별 수로 적는다. 이 표는 "그 요인이 원인이다"를 뜻하지 않는다(요인들이 곱으로 겹쳐 있고, 한 요인을 1로 두는 것은 실제로 일어난 적 없는 입력이다). 이 문장을 표 머리에 붙인다.
* **(b) 교차 사전 반사실**(ES 조건 3, (i)에만): 이 팔의 P에 **다른 팔의 사전 요인 값**(F2·F3·F4·F6와 F9의 `prior_faint_star`, `prior_faint_galaxy`; `b_c`나 `r_c`가 아니다)을 넣고, 곱·정규화·`faint_split`은 05의 함수로 다시 한 재생의 최종 라벨이 (1) 이 팔의 실제 라벨과 달라지는지, (2) 다른 팔의 실제 라벨과 같아지는지를 센다. 표로만 적는다.
* C13 8개: 객체별로 D·U의 `p_QSO`, `p_STAR`, `p_GALAXY`(= P), 사전 요인 벡터, Q, `p_QSO/p_STAR`와 그 사전 아래 경계값, 요인이 두 팔에서 같은지(§6의 판정).

## 8. 셀 집합 (값 전에 고정)

| 집합 | 정의 | 알려진 크기(기존 열에서) |
|---|---|---|
| S1 | C10 P(497): D의 `fusion_argmax_class` = QSO ∧ D의 `fusion_class` ≠ QSO. 두 팔(D, F1) 모두 보고하고 F1에서 최종 QSO가 된 객체를 부분집합 S1a로 따로 센다. F1 자신의 같은 정의 집합(F1의 argmax QSO ∧ F1의 최종 비QSO)도 S1'로 따로 센다 | S1 67; S1a 26; S1' 47 |
| S2 | C10 P: F1 이득 전체 = D의 `fusion_class` ≠ QSO ∧ F1의 `fusion_class` = QSO (`paired_counts.csv`의 b) | 27 |
| S3 | C10 주 칸 STAR(147): 두 팔 중 한쪽이라도 argmax QSO ∧ 최종 비QSO인 객체 | D 4, F1 4 |
| S4 | C10 주 칸 GALAXY(1,296): 같은 정의 | D 8, F1 10 |
| S5 | C13: fusion 라벨이 바뀐 8개(SKY003332, SKY004989, SKY007116, SKY008122, SKY008324, SKY008437, SKY008687, SKY008825), D↔U | 8 |
| S6 | (작업 세션이 덧붙이는 제안; ES가 빼라고 하면 뺀다) C10 P: F1 손실 = D의 `fusion_class` = QSO ∧ F1의 `fusion_class` ≠ QSO (`paired_counts.csv`의 c). 이득과 같은 틀로 보기 위한 것이며 새 문턱이 들어가지 않는다 | 2 |

P·주 칸의 정의는 `c10_score_arms.masks_of`를 그대로 부른다(주 칸 = `g_none_highb`, P = 주 칸 QSO 중 LS 형태 PSF; n_P ≥ 200이므로 P).

## 9. 산출 표 (커밋; 이름과 수만)

1. `sha_check.json`: 네 팔의 저장 SHA, 다시 만든 SHA, 같은지.
2. `replay_agreement.csv`: 팔별 행 수, 재계산한 F4×F6 = 열, 재계산한 `ll_held`와 열 `lowlat_qso_hold`(비어 있지 않음)가 같은 행 수와 다른 행 수(따로), 재생한 라벨·상태·분기 = 실제인 행 수와 어긋난 수.
3. `branch_counts.csv`: (집합, 팔)별 최종 분기 × 최종 클래스의 수.
4. `pair_classes.csv`: (집합, 팔 쌍)별 (iii)/(i)/(ii) × 두 팔의 최종 라벨 같음/다름의 수, (iii)의 분기 이름 쌍 수, (i)의 다른 요인 이름 집합별 수.
5. `counterfactual_single.csv`, `counterfactual_cross.csv`: §7 (a), (b). 머리에 "원인 귀속이 아니다" 문장.
6. `c13_eight.csv`: §7 마지막 항목(객체별, 두 팔).
7. `boundary_ii.csv`: (ii) 객체의 두 팔 각각의 `p_qso/p_star`, `p_qso/p_galaxy`, `b_star`, `b_galaxy` 요약, 최종 라벨 같음/다름별(객체별 값은 scratch; 커밋은 분위수 없이 개수·최솟값·최댓값만).
8. `run_info.json`: 결과 디렉터리를 쓰는 새 도구는 `v2/benchmark/run_info.py`로 남긴다(커밋·dirty, `V2_*`, 코드가 실제로 읽은 유효값, 입력 SHA-256; CLAUDE.md 2.62.6, `test_run_info.py`가 연결 안 된 새 `--out` 도구를 실패로 잡는다). 이 분석의 도구(캡처 래퍼·집계 도구)를 연결하고 시험으로 확인한다.
9. 보고서: 설계 이유, 시험·변이 시험 수치, 한계, 사후 표지. 판정 문장 없음.

## 10. 하지 않는 것

* 코드 수정(05, `evaluate_rule_baseline`, `make_our_label`, `wise_fill` 등 잠긴 파일), 새 수집·요청(0건), test 행 열기, 문턱·기본값 선택, 채택·판정 문장, C10·C13 결과를 승격하는 말, 예측표·객체별 중간 표의 커밋(C13 8개 제외).
* "원인", "때문", "막았다" 같은 낱말로 요인을 지목하지 않는다. 표의 열 이름은 사실(분기 이름, 요인 이름, 개수)만 쓴다.

## 11. 알려진 한계 (값 전에 적는다)

* 재생은 05의 결정 흐름을 다시 쓴 것이다. §7의 검증이 통과해야 반사실을 읽는다. 통과 범위는 이 네 팔의 5,848×4행이다.
* 반사실은 한 요인을 1로 두는 입력이 실제로 존재하지 않았다는 점에서 인과 주장이 아니다.
* 팔은 벤치마크 경로(저장 표)에서만 만들어졌다. 영역 경로에서는 다른 분기 변수(`catalogs` 이름 등)가 쓰일 수 있다(하늘 비교 사실 확인 (라) 참고).

## 12. 2판에서 고친 것 (ES가 1판 c3c90c25를 대조해 전한 네 가지; 값 전)

1. §6: (ii)를 "경계를 넘었다"로 읽는 범위를 (ii) ∧ 최종 라벨 다름으로 좁히고 `pair_classes`에 최종 라벨 같음/다름 축을 더했다.
2. §6.1: `b_c`가 `faint_split` 때문에 그 팔 자신의 `P_S:P_G`에서의 유효 경계임을 적고, 두 팔의 `b_c`를 따로 적는다(§7 (b)의 곱하는 대상은 사전 요인 값이다).
3. §5: `ll_i`를 `lowlat_qso_hold` 열이 아니라 `hold_details` + 면제 함수 + `rless_hold_details`로 다시 계산하고, 열과의 일치를 `replay_agreement`에 따로 센다.
4. §9: `run_info.json`을 산출 목록에 넣었다.

ES가 확인한 것(변경 없음): blob 일곱 개가 두 커밋에서 같음, 05의 줄 번호, 분기 열 개의 조건, 래퍼 방식과 버린 대안, S6 포함.
5. §7 (a): F9 두 인자를 1로 둔 열과 "다섯 모두 1" 열을 더했다(값 전, 새 문턱 없음, ES 요청의 "그 밖에 Q에 곱하는 것" 항목에 맞춤).
