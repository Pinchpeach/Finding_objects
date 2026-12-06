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
