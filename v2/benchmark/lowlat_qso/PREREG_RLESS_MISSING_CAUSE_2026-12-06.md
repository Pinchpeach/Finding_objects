# r 결측 원인 분해 — 규칙과 예측 (측정 전, 2026-12-06)

요청: 연구 방향 세션(`ccr-f5e362a7-736icf`, 동료 세션; 사용자 지시 아님)과 평가 세션이 정한 순서(M3b → DR4 값 정하기 도구 → **r 결측 원인 분해** → M2). 요청 문장: "r 결측 원인을 나눠 주세요: `nobs_r`=0 / 관측됐으나 S/N<3 / 마스크·기타, 팔별 개수와 z 등급 분포, 형태(PSF/REX/기타) 구성. C3(결측 원인별 규칙)의 재료로 써요. 값을 보고 규칙을 고르지 않도록 표만 주시면 돼요." 그리고 "천체별 비교 표에 ra/dec를 넣어 달라".

**이 문서는 표의 규칙·정의·예측만 적는다. 값을 고르거나 규칙을 제안하지 않는다(C3은 연구 방향 세션의 몫).** 측정 전에 커밋한다(분류 시작 전).

## 1. 자료 (새 수집 없음)
* 세 번째 표본 120개 원뿔(`rless_third/arms.csv`: A_rless 60, B_control 60)의 저장 원자료(`validation-data` 브랜치 `raw_archive/rless_third`, 읽기 전용; 재판정 때 받은 그대로). **재판정의 Q 설정**(`V2_POSERR_UNITS=legacy V2_ASSOC_AMBIG=none V2_SPEC_Z=legacy`, 변형 `none`)으로 현재 코드가 다시 분류한 `classified_objects.csv`의 독립 천체(`parent_object_id` 비어 있음). Q를 고른 이유: 재판정 README의 "A 미관측 83,363 / B 미관측 13,447"이 Q 대 이전 비교의 맞춘 천체 수이므로 같은 천체 집합에서 숫자가 그대로 나와야 한다.
* **재판정 Q 결과와의 일치 확인**(`results_2026-12-06_rejudge/Q/objects_slim.csv.gz`): (구역, `object_id`)로 합치고 z_AB, `ls_type`, `ivar_r`와 `none` 라벨이 모두 같은지 센다. 다른 천체는 숨기지 않고 센다(예측 C5). `pzr_rc` 라벨과 "바뀐" 여부(`none` ≠ `pzr_rc`)는 Q의 `objects_slim`에서 가져온다(다시 분류하지 않는다).
* 대조 팔 B는 이름만 "대조"이고 이 분해에서는 같은 표를 만든다. 팔 사이를 비교하는 문장은 쓰지 않는다(표만).

## 2. 정의 (모두 천체 하나에 대해 정확히 하나)
LS 행의 열은 분류 표의 `desi_legacy_surveys_dr10__*` 열이다(`dissect_rless_labels.third`와 같은 읽기). `ivar_r` = `flux_ivar_r`, `S/N_r` = `flux_r × sqrt(ivar_r)`(`ivar_r > 0`일 때).

재판정의 "r 관측" 정의를 그대로 쓴다(`dissect_rless_labels.third`: `robs = ivar_r > 0`). 그 안과 밖을 각각 나눈다:

| 묶음(재판정) | 원인(`cause`) | 정의 (위에서부터 처음 맞는 하나) |
|---|---|---|
| r 미관측 | `no_ls_row` | 분류 표의 `catalogs`에 "DESI Legacy Surveys DR10"이 없다 |
| r 미관측 | `nobs_r_zero` | LS 행이 있고 `nobs_r == 0` (그리고 `ivar_r`는 0 또는 NaN) |
| r 미관측 | `nobs_r_missing` | LS 행이 있고 `nobs_r`가 NaN (그리고 `ivar_r` ≤ 0 또는 NaN) |
| r 미관측 | `masked_ivar0` | LS 행이 있고 `nobs_r > 0`인데 `ivar_r` ≤ 0 또는 NaN, **`maskbits` ≠ 0** |
| r 미관측 | `other_ivar0` | 위와 같되 `maskbits == 0` 또는 NaN |
| r 관측 | `low_sn` | `ivar_r > 0`이고 `S/N_r` < 3 (음의 플럭스 포함) |
| r 관측 | `detected` | `ivar_r > 0`이고 `S/N_r` ≥ 3 |

* "관측됐으나 S/N<3"(요청의 둘째 원인)은 재판정의 정의로는 **r 관측** 묶음 안에 있다(`ivar_r > 0`). 그래서 표는 두 묶음 전체를 같은 열에 놓는다: 요청한 세 원인이 한 표에서 나란히 보인다. 83,363 / 13,447은 위 표의 위 다섯 행의 합이다.
* `ivar_r > 0`인데 `nobs_r == 0`인 천체(정의상 모순)는 `low_sn` / `detected`에 들어가지만 따로 `ivar_pos_nobs0` 열로 센다(예측 C4).
* `masked_ivar0` / `other_ivar0`의 `maskbits` 비트 번호별 개수를 따로 낸다. **각 비트의 뜻은 이번 작업에서 원문을 읽지 않았다(✗미확인)**; 번호만 적는다.
* `S/N_r`의 3은 M3·M3b의 검출 기준과 같은 값이다(근거와 한계는 `PREREG_M3_STAND_IN_ACCURACY_2026-12-06.md`).
* 근거 문장: LS DR10 문서는 밴드가 없는 행의 `flux`, `flux_ivar`, `nobs`의 값을 적지 않았고, 받은 행에서 직접 읽으면 0이다(`LITERATURE_LS_BANDS_2026-11-30.md` §1, `results_2026-11-30_ls_residual`의 z-only 행). `maskbits`의 정의는 이번 작업의 근거가 아니다.

## 3. 표 (값을 고르지 않는다; 개수와 비율만)
1. `cause_by_arm.csv`: 팔(A_rless, B_control, 합계) × `cause`: 천체 수, 팔 안 비율, `none` → `pzr_rc`(Q) 라벨이 바뀐 천체 수와 비율(재판정과 같은 정의), 묶음(r 미관측 / r 관측) 합계 행. 합계가 재판정 README의 (3,818 / 83,363 / 112,615 / 13,447; 바뀐 1,022 / 10)과 같은지는 도구가 대조해 `reconcile.csv`에 적는다.
2. `cause_by_z.csv`: 팔 × `cause` × z_AB 구간(고정: <20, 20–21, 21–21.5, 21.5–22, 22–22.7, 22.7–23.5, ≥23.5, z 없음): 개수. 구간은 재판정의 REX 구간(21.5–22, 22–22.7)을 포함하도록 정했고 값을 본 뒤 바꾸지 않는다. z_AB는 재판정과 같은 식(`flux_z / mw_transmission_z`, 투과율 (0, 1.2] 밖은 1).
3. `cause_by_morph.csv`: 팔 × `cause` × 형태(`PSF`, `REX`, 기타 = 나머지 LS `type` 값과 없음; 원래 값별 표는 `cause_by_type.csv`).
4. `cause_changed_matrix.csv`: `cause` × (`none` 라벨 → `pzr_rc` 라벨) 행렬(개수만).
5. `maskbits_bits.csv`: `masked_ivar0`에서 비트 번호별 개수.
6. `objects_cause.csv.gz`: **천체별 표**: 구역, `object_id`, **ra, dec**, 팔, `cause`, z_AB, `ls_type`, `nobs_r`, `flux_r`, `ivar_r`, `maskbits`, `none`, `pzr_rc`, 바뀜. (원자료 사본이 아니라 위 열만; 스펙트럼 없음.)
7. `reconcile.csv`: 재판정 Q와의 일치(키로 합친 개수, z/형태/ivar/라벨이 다른 개수), 재판정 README 숫자와의 대조.

## 4. 예측 (측정 전; 맞고 틀림을 그대로 채점한다)
* **C1** A_rless의 r 미관측 천체 중 `nobs_r_zero`가 90 % 이상이다. (근거: A는 r 영상이 없는 브릭으로 골랐다. 틀리면 "r 없는 브릭"과 "`nobs_r` = 0"이 같지 않다는 뜻이다.)
* **C2** B_control의 r 미관측 천체 중 `nobs_r_zero`가 50 % 미만이고 `masked_ivar0` + `other_ivar0`가 30 % 이상이다. (근거 약함: 대조 브릭에는 r가 있으니 r 영상 없음보다 마스크·가장자리가 더 클 것이라는 추측이다.)
* **C3** r 관측 묶음에서 `low_sn`의 비율은 A_rless에서 50 % 이상이고 B_control에서 20 % 미만이다. (근거: A에서 r가 잡힌 몇 천체는 가장자리·낮은 깊이라 S/N이 낮을 것; B는 깊은 r 영상이다.)
* **C4** `ivar_r > 0`이고 `nobs_r == 0`인 천체는 0개다(받은 행의 저장 방식에서 따라 나옴).
* **C5** 재판정 Q와의 일치: 키로 합친 천체가 213,243개 전부이고 z, 형태, `ivar_r`, `none` 라벨이 다른 천체가 0개이다(같은 코드·같은 입력의 재실행).
* **C6** `maskbits` ≠ 0인 `masked_ivar0`가 `masked_ivar0` + `other_ivar0`의 과반이다. (약한 예측; 이 값은 위 C2의 구성을 가른다.)

## 5. 하지 않는 것
* 값을 보고 규칙(C3)을 고르거나 제안하지 않는다. 표의 해석 문장은 "무엇이 몇 개"만 쓴다.
* `stand_in_r`, `STAND_IN_OFFSETS`, 기본값, `VERSION`, `CHANGELOG`를 바꾸지 않는다. 새 수집, 새 분류 변형, 새 표본을 쓰지 않는다. DESI DR1 쌍 실험 영역을 쓰지 않는다.
* 팔 사이 비교로 결론을 내지 않는다(대조 팔은 같은 표를 만들기 위한 것).

## 6. 한계 (미리)
* 이 120개 원뿔은 `pzr_rc`를 고를 때 쓴 표본이다. 표의 개수는 서술이며 일반화하지 않는다.
* 분류 표의 독립 천체만 센다(조각 천체 `parent_object_id` ≠ 빈 값은 빠짐; 재판정과 같다).
* `maskbits` 비트의 뜻은 읽지 않았다.

## 7. ADDENDUM 1 (2026-12-06, 분류와 첫 표 단계가 끝난 뒤, **그 표를 하나도 열어 보기 전**): 연구 방향 세션의 추가 요청 두 건
시점: 분류(`none`, Q 설정, 커밋 50b4944, 09:05:25–09:10:23Z)와 §3 표 단계(09:10:23–09:10:54Z)가 끝났고 `dirty=false`였다. **그 출력(표, 로그)을 아직 열어 보지 않았다.** 아래 새 표는 도구에 더해 같은 분류 결과로 다시 계산한다. 첫 표 단계의 출력은 열지 않은 채 따로 두었다가 새 출력과 §3 표가 바이트까지 같은지만 센다.

요청(연구 방향 세션 동료 메시지 2건, 사용자 지시 아님; 모두 표만, 판정 아님, 저장된 자료만):
(a) 팔 A의 r 미관측 천체에서 g·i·z 각각의 상태(검출 S/N≥3 / 관측됐으나 미검출 / 미관측)별 개수, 그리고 `prior_gi` 세 단 T1/T2/T3에 해당하는 몫(형태별, z 등급 구간별).
(b) `nobs` 진단: 대조 원뿔 120개에서 g·i·z 각각 `nobs>0`인데 `flux_ivar=0`, `nobs=0`인데 `flux_ivar>0`인 천체 수(전체와 T2 조건 천체 중). 팔 A r 미관측 천체에서 i가 관측된 몫과 T1/T2/T3 몫.
연구 방향 세션이 **수를 보기 전에** 정한 기준(그대로 옮김): (i) "T2의 'g 관측 = nobs_g>0'은 그대로 두되 불일치가 T2 천체의 1 %를 넘으면 '두 조건 모두'로 좁힌다", (ii) "T1+T2 몫이 20 % 미만이면 `prior_gi`를 후보에서 내린다(실제 r 없는 하늘에 i가 없으면 쓸모가 없어서)". 이 기준은 내가 정한 것이 아니고 판정도 내가 내리지 않는다. 표에는 값, 기준 문장, 단순 산술 비교(`below_threshold` / `above_threshold`)만 적는다.

### 7.1 정의 (밴드 b ∈ g, i, z; M3b와 같은 정의, `m3b_pattern_constants.photometry_b`를 그대로 부른다)
* `det_b` = `flux_ivar_b > 0`이고 `flux_b × sqrt(flux_ivar_b)` ≥ 3. `seen_b` = `flux_ivar_b > 0`.
* 밴드 상태: `det`(검출) / `obs_undet`(검출이 아니고 `nobs_b > 0`; ivar가 0이어도 `nobs>0`이면 여기) / `unobs`(검출이 아니고 `nobs_b`가 0 또는 NaN).
* **T1** = g 검출이고 i 검출. **T2** = T1이 아니고, z 검출, i 검출, g `obs_undet`(= g가 `nobs_g>0`인데 미검출; 연구 방향 세션의 "g 관측 = nobs_g>0"). **T3** = 그 밖 전부. 보충으로 `T2_strict` = g가 `nobs_g>0`이고 `flux_ivar_g>0`(두 조건 모두)인 T2. T1/T2/T3는 `prior_gi` 세 단의 입구 조건만 옮긴 것이고 상수·보간은 계산하지 않는다.
* 형태·z 구간은 §3과 같다.

### 7.2 새 표 (모두 개수와 몫)
8. `band_status.csv`: 팔(A_rless, B_control, 합계) × 묶음(r_not_observed, r_observed, all) × 층(전체; `cause`별; 형태별; z 구간별) × 밴드(g, i, z) × 상태: 개수, 층 안 몫, "관측됨"(det + obs_undet) 몫.
9. `band_status_joint_A.csv`: 팔 A의 r 미관측 천체의 (g 상태, i 상태, z 상태) 조합별 개수.
10. `tier_share.csv`: 같은 팔 × 묶음 × 층에서 T1, T2, T3, T2_strict 개수와 몫, T1+T2 몫(그리고 T1+T2_strict 몫).
11. `nobs_diag.csv`: 표본(`m3_control` = M3·M3b와 같은 대조 원뿔 120개의 독립 천체, `rless_third_A_rless`, `rless_third_B_control`) × 밴드: 천체 수, (`nobs>0`, ivar>0), (`nobs>0`, ivar≤0 또는 NaN), (`nobs=0`, ivar>0), (`nobs=0`, ivar≤0 또는 NaN), (`nobs` NaN, ivar>0), (`nobs` NaN, ivar≤0 또는 NaN).
12. `t2_nobs_diag.csv`: 표본별로 T2 조건 천체(z 검출, i 검출, g 미검출)를 g의 (`nobs`, ivar)로 나눈다: A(`nobs>0`, ivar>0), B(`nobs>0`, ivar≤0 또는 NaN), C(`nobs=0`), D(`nobs` NaN); 불일치 몫 = B / (A + B).
13. `criteria.csv`: 연구 방향 세션의 두 기준에 해당하는 값(팔 A r 미관측의 T1+T2 몫, T2 불일치 몫), 기준 문장과 출처, 산술 비교.

### 7.3 예측 (§4와 같이, 측정 전)
* **E1** 팔 A r 미관측 천체의 T1+T2 몫은 20 % 이상이다. (근거: 팔 A 브릭 60개 중 52개가 `giz`, 곧 r만 없고 g·i·z가 있는 브릭; 검출은 깊이에 달려 있어 낮출 수 있으나 20 %는 낮은 문턱.)
* **E2** 같은 천체 중 i가 관측된(`det` 또는 `obs_undet`) 몫은 80 % 이상이다.
* **E3** 대조 원뿔 120개의 T2 조건 천체에서 불일치 몫(B / (A + B))은 1 % 미만이다. (근거 약함: DR10 문서가 `nobs`를 "중심 픽셀에 기여한 영상 수"로 정의한다고 연구 방향 세션이 전했으나 나는 이 문장을 원문에서 확인하지 않았다. ✗미확인.)

### 7.4 도구와 측정 순서
`rless_missing_cause.py`에 위 표를 더한다(분류는 다시 하지 않는다: 같은 `var/none` 표를 읽는다). 새 도구는 깨끗한 푸시된 커밋에서 표 단계만 다시 돌리고(분류 단계의 코드는 50b4944와 같다는 것은 `git diff 50b4944..<새 커밋>`이 `lowlat_qso` 도구·시험·문서 밖을 바꾸지 않았다는 것으로 확인해 README에 적는다), 대조 원뿔 표본은 M3b와 같은 `--control-cones density=<root> confirm=<root> --control-arms density=rless_density/arms.csv confirm=rless_confirm/arms.csv`로 읽는다.

## 8. ADDENDUM 2 (2026-12-06): "바뀐" 정의 정정 — 내 규칙 문서(§3 표 1, §3 표 4, §1)의 오류
**무엇이 틀렸나.** §3 표 1·4와 §3 표 7에서 "바뀐 천체"를 "`none` ≠ `pzr_rc`(Q) 라벨(재판정과 같은 정의)"로 적었다. 재판정 README(§2)의 "바뀐 1,022 / 10"은 그런 것이 아니라 **같은 변형 `pzr_rc`의 라벨이 이전 판정(`rless_third/results/objects_slim.csv.gz`)과 Q 사이에서 바뀐 천체**의 수다. "같은 정의"라는 문장이 틀렸고, 도구가 계산한 `none` 대 `pzr_rc`(같은 Q 안의 변형 효과)는 다른 양이다.
**어떻게 알았나.** 도구를 끝까지 돌린 뒤 `cause_by_arm.csv`와 `reconcile.csv` 두 파일을 열었을 때, 개수(3,818 / 83,363 / 112,615 / 13,447)는 정확히 맞았으나 "바뀐" 열이 39,708 / 494로 README의 1,022 / 10과 달랐다. 이 두 표와 `cause_by_arm`의 원인별 개수만 열었다. **ADDENDUM 1의 새 표(밴드 상태, T1/T2/T3, nobs 진단, criteria)와 z·형태·maskbits 표는 아직 열지 않았다.** 정정은 README 숫자가 쓰는 정의로 맞추는 것이고 값을 보고 고르는 것이 아니다(두 정의를 모두 낸다).
**정정.**
* `--old-slim`(이전 판정 `objects_slim.csv.gz`)을 받는다. 재판정과 같은 규칙(구역·`object_id`가 같고 z_AB, LS 형태, `ivar_r`가 모두 같은 천체만 맞춘 것으로 인정)으로 이전 판정과 이 재실행(= Q `objects_slim`)을 맞춘다. `changed_old_to_Q_pzr_rc` = 맞춘 천체에서 `pzr_rc` 이전 라벨 ≠ Q 라벨. 이것이 README의 1,022 / 10의 정의이고 `reconcile.csv`가 그 숫자와 대조한다.
* 같은 Q 안의 `none` ≠ `pzr_rc`는 지우지 않고 이름을 `differs_none_pzr_rc`로 바꾼다(변형이 이 천체들의 라벨을 얼마나 다르게 만드는가; README의 "바뀐"이 아님).
* 표 1에 두 열을 모두 낸다(`n_changed_old_to_Q_pzr_rc`, `n_differs_none_pzr_rc`). 표 4는 둘로 나눈다: `cause_changed_matrix.csv`(이전 → Q `pzr_rc`; 재판정의 `label_change_matrix.csv`를 원인별로 나눈 것)와 `cause_differs_none_pzr_rc_matrix.csv`.
* 천체별 표(`objects_cause.csv.gz`)에 `old_pzr_rc`, `changed_old_to_Q_pzr_rc`, `differs_none_pzr_rc`를 둔다.
* 예측 C5는 그대로(재실행이 Q와 같은지)다. 새 예측 **C7**: 도구가 계산한 `changed_old_to_Q_pzr_rc`의 팔·묶음별 개수가 README의 0 / 1,022 / 0 / 10과 같다.
첫 표 단계(커밋 be80cd8)의 출력은 이 정정으로 바뀌는 열이 있는 표를 제외하고 새 출력과 바이트까지 같아야 한다; 같은지 센다.

## 9. ADDENDUM 3 (2026-12-06, 정정한 도구(커밋 1c2b6a6)의 표를 **열어 본 뒤**): 빠진 열 두 가지를 더함 — 사후 추가임을 밝힌다
**시점과 순서.** ADDENDUM 2의 정정(커밋 1c2b6a6)을 깨끗한 푸시 커밋에서 표 단계만 다시 돌렸다(`dirty=false`). `reconcile.csv`가 README의 0 / 1,022 / 0 / 10과 정확히 맞았고(C7), 바뀌지 않아야 할 표(z, 형태, 유형, maskbits, `ivar_pos_nobs0`)는 첫 표 단계의 출력과 바이트까지 같았다. 그 뒤 §3과 §7의 표(원인, z, 형태, 밴드 상태, T1/T2/T3, `nobs_diag`, `t2_nobs_diag`, `criteria`, 천체별 표)를 **열었다.** 아래 두 가지는 그 표를 본 **뒤에** 더하는 것이다.
**더하는 것 (값을 보고 고른 것이 아니라 요청 문장에서 빠진 부분을 채우는 것).**
1. 연구 방향 세션의 요청 (b)는 "`nobs>0`인데 `flux_ivar=0`, `nobs=0`인데 `flux_ivar>0`인 천체 수(전체와 T2 조건 천체 중)"였다. `nobs_diag.csv`는 전체를 주지만 `t2_nobs_diag.csv`의 C열은 `nobs_g == 0` 전체여서 T2 조건 천체 중 "`nobs=0`이고 `flux_ivar>0`"가 따로 없다. `t2_nobs_diag.csv`에 `C_nobs_zero_ivar_pos`와 `C_nobs_zero_ivar_nonpos`를 더한다(C열은 그대로, 둘의 합).
2. C4(예측: `ivar_r>0`이고 `nobs_r==0`이 0개)가 틀렸다(`ivar_pos_nobs0.csv` = 166). 어디에 있는지 세려고 `ivar_pos_nobs0_by_arm_cause.csv`(팔 × `cause` 개수, `maskbits`≠0 개수)를 더한다. `ivar_pos_nobs0.csv`는 그대로다.
기존 표의 계산은 바꾸지 않는다: 새 출력에서 위 두 가지를 뺀 모든 표는 직전 출력(커밋 1c2b6a6)과 바이트까지 같아야 하고, 같은지 센다. 판정이나 규칙 선택에 쓰이지 않는다(서술).
**C4 이후 표현:** C4는 틀린 것으로 채점하고 되돌려 고치지 않는다.
