# 2.64.0 묶음의 함께 켠 측정 (작업 #79)

2.64.0은 기본값 다섯 가지를 한꺼번에 바꾼다(`v2/WORK_REPORT_2026-12-01_bundle.md`). 다섯 가지를 함께 켠 실행은 이전에 없었다. 이 폴더는 같은 원자료를 예전 기본값(`base` = `run_info.PRE_2_64`)과 묶음, 그리고 스위치 하나씩 켠 팔로 분류해 비교한 결과다.

## 무엇을 재나 (측정 전에 정한 것)

| 부분 | 워크플로 | 원자료 | 팔 | 지표 |
|---|---|---|---|---|
| 실사용 3곳(문헌 포함) | `v2_bundle_2_64_practical.yml` | validation-data `practical_probe/46494872563` (cosmos, ngc4522, plane_l30_bm2; NED는 0.4.11 답) | base, fixed, ambig, lowlat, specz, n36(NED만 N36.1), bundle(N36.1 NED) | 1차 라벨 변화, 상호작용 |
| 깊은 COSMOS 26(블라인드) | `v2_bundle_2_64_deep.yml` | validation-data `deep_cosmos1`, `deep_cosmos2` | base, bundle_2_64, bundle_2_64_alllat, fixed_only, same_nearest, surveys2_litkeep (`faint_cost.py`) | 결정표 깊은 COSMOS 열(1형 AGN 손실, 주장의 순도·재현율), 1차 라벨 변화, 상호작용, METRICS.md 연관 지표, 위치 잔차, 라벨 정확도 `exists`·`exists_both_near`와 McNemar |
| 저위도 보정 169·확인 140 | `v2_bundle_2_64_lowlat.yml` | 이번에 한 번 수집(예전 결정표의 원자료는 보관되지 않았다) | base, bundle, fixed, same_nearest, surveys2_litkeep / 분광 포함 base_spec, bundle_spec, surveys2_litkeep_spec | `combos_table.py`(표본 퀘이사 QSO, 표본 아닌 QSO 라벨 밀도, 위치 짝 교환), `spectro_held.py`, 상호작용 |
| 세트 B A/B | `experiment-ab-fields.yml` (experiment `bundle_2_64`, variants `pre264 base`) | 세트 B 영역을 한 번 수집 | pre264, base(= 묶음) | 정확도, McNemar (`compare_ab_fields.py`) |

- `V2_SPEC_Z`와 NED는 블라인드 원자료(분광·문헌 제외)에서는 효과가 없다. 그래서 깊은 COSMOS·저위도 블라인드 팔에는 그 스위치 팔이 없다. 실사용 3곳에서만 보인다.
- **상호작용의 정의**(`compare_arms.py`): `only_bundle` = 묶음이 바꾸고 어느 단일 팔도 바꾸지 않은 천체, `only_singles` = 어떤 단일 팔이 바꾸고 묶음은 바꾸지 않은 천체, `disagree` = 단일 팔 하나만 바꾸고 묶음도 바꿨는데 라벨이 다른 천체. 짝은 위치로 짓는다(서로 가장 가까운 0.3″).
- 이 셋이 0이 아니면 그 천체를 열어 원인을 적는다. 설명되지 않는 상호작용이 있으면 멈추고 보고한다(검토 세션 지시).
- 실행 시각(`times.txt`)과 Gaia 출처(저위도 `gaia_source.txt`)를 남긴다. Gaia ESA 복귀(12-02)·12-03 기준선과 섞이지 않게 하기 위해서다. 각 비교의 두 팔은 같은 원자료를 쓰므로 Gaia 출처가 팔 사이 차이를 만들지는 않는다.

## 결과

각 실행이 `<부분>_<run id>/`에 결과를 커밋한다. 해석은 `v2/WORK_REPORT_2026-12-01_bundle.md`에 적는다.

## 결과 폴더의 상태

- `practical_46556110330/`: **대체됨.** 이 실행의 `compare_arms.py`는 위치가 완전히 같은 천체(COSMOS의 NED 전용 행 세 개: GALAXY·QSO·QSO)를 임의의 쌍둥이와 짝지었다. 그래서 모든 팔에서 4개가 "짝 없음"으로 세어졌고, `ambig` 팔의 GALAXY→QSO 1개가 `only_singles`로 나왔다. 로컬에서 그 천체들을 열어 보니 세 행의 라벨은 모든 팔에서 같았다(가짜 변화). 같은 위치의 행을 라벨로 먼저 짝짓도록 도구를 고쳤고(`pair_rows`, `Preprocess/tests/test_bundle_compare_arms.py`), 다시 실행한 결과가 대신한다. 이 폴더는 기록으로 남긴다.
- `practical_46557916944/`: 실사용 3곳, 고친 짝짓기. 상호작용 0.
- `deep_46556110303/`: 깊은 COSMOS 26. `faint_cost/`, `assoc/`, `position/`, `labels.csv`는 유효하다. `arms_*`는 옛 짝짓기로 셌으므로 `rescore_46565797271/deep_arms_*`가 대신한다.
- `lowlat_offline_46559835997/`: 저위도 보정 169·확인 140(결정표의 원자료). `combos_*.csv`와 `arms/`는 유효하다. `spectro_held.csv`는 id로 짝지어 묶음의 분류를 잘못 셌으므로(5/32, 실제 0/32) `rescore_46565797271/lowlat_spectro_held.csv`가 대신한다.
- `rescore_46565797271/`: 위 두 실행의 아티팩트를 고친 도구로 다시 채점(분류·수집 없음).
- `lowlat_46556110310/`, `lowlat_46556197530/`: 다시 수집하는 실행. 건너뛸 수집기 목록에 수집기가 아닌 이름이 들어 있어 가드가 거부했고, 아무것도 모으지 않았다(결과 0개; 서비스 부담 없음). 목록은 고쳤다.
- 세트 B A/B는 `../experiments/bundle_2_64/`(`pre264` 대 `base`).
- 해석과 판정은 `v2/WORK_REPORT_2026-12-01_bundle.md` §5.

