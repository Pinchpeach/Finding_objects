# 분할 키 고정 (과제 서, 2.62.15): `split_frozen.csv`와 쓰는 법

설계와 영향 측정은 `SPLIT_KEY_DESIGN_2026-11-28.md`(선택지 A/B/C)에 있고, 여기는 **B(현재 분할을 안정 키별로 고정)를 구현한 것**의 사용 설명이다.

## 무엇이 바뀌었나

| | 전 | 후 |
|---|---|---|
| 한 객체의 분할 | `SHA-256(salt + benchmark_id)`의 앞 8자리 mod 10 (0–5 train, 6–7 calibration, 8–9 test) | 그 객체의 **안정 키**(`specobjid`, `desi_targetid`, `external_id`)로 `split_frozen.csv`에서 찾는다. 파일에 없는 새 객체만 `SHA-256(salt + 안정 키)`로 정한다 |
| `benchmark_id`가 밀리면 | 뒤쪽 객체의 약 절반이 다른 분할로 간다(행 하나를 지우면 SDSS 5,563 / 9,999개) | 아무 일도 없다 |
| 기존 객체 | | **0개 이동**(`results_2026-11-30/frozen_vs_old_rule.csv`) |

고정 대상 표 5개(`frozen_split.TABLES`): `sdss_ground_truth`(`specobjid`), `desi_external_truth`(`desi_targetid`), `radio_xray_truth`(`specobjid`), `star_truth`(`specobjid`, 소금 `star-wd:`), `wd_subtype_truth`(`external_id`, 소금 `wd-subtype:`). 분할하지 않는 표(`lamost_star_external`은 소비자가 전부 예측만 한다, `desi_fusion`은 전부 train)와 이미 안정한 id(`sdss_sky`의 `cell:<n>`, `star_diverse`의 `DIVERSE_<해시>`)는 넣지 않았다.

## 파일

* `split_frozen.csv`: `table, key, split, benchmark_id_at_freeze`(17,046줄; 마지막 열은 감사용 기록이고 조회에는 쓰지 않는다). 표와 키로 정렬해서 truth 행 순서와 무관하다.
* `frozen_split.py`: `assign(frame, table)`(안정 키 열이 있는 표), `splitter(table)` / `lazy_splitter(table)`(`benchmark_id`만 있는 Gaia 특징 파일용: 커밋된 truth 표에서 안정 키를 찾는다. 표에 없는 id는 **조용히 넘어가지 않고 `KeyError`**), `hash_split`(옛 함수 그대로), `table_for_path`.
* `freeze_splits.py`: `--write`(처음 한 번; 파일이 있으면 거부), `--append`(새 객체만 더한다, 기존 항목은 절대 안 바꾼다), `--verify --out DIR`(옛 규칙과 0개 이동 증명).
* 소비자: `benchmark/validate_catalog_truth.py`(`--truth`가 등록된 표면 자동, 아니면 `--split-table NAME|legacy`), `Classifier/train_validate_star_wd.py`·`train_validate_wd_subtype.py`(`split_frozen`; `_xp`, `fit_wd_subtype_xp_model.py`, `validate_*_external.py`가 이것을 쓴다), `benchmark/server_fill/server_fill_dependence.py`, `benchmark/doc_claims_check.py`. 옛 `split_for`는 이미 안정한 id(`DIVERSE_…`, `cell:…`)용으로 남았다.

## 새 객체를 더하거나 표를 다시 만들 때

1. truth 표를 바꾸는 것은 SHA-256 매니페스트(`truth_manifest.py build`)와 같은 커밋에서 사람이 한다.
2. 새 객체는 그대로 두면 안정 키의 해시로 분할이 정해진다(순서·개수와 무관). 분할을 파일에 못 박고 싶으면 `python benchmark/split_key/freeze_splits.py --append` 후 `test_frozen_split.py`의 `FROZEN_SHA256`을 같은 커밋에서 갱신한다.
3. 표를 다시 뽑아 객체가 빠져도 파일의 항목은 남는다(해가 없다). 그 객체가 다시 나타나면 같은 분할로 간다.
4. **새 분할 표를 만들 때** `frozen_split.TABLES`에 (파일, 소금, 안정 키)를 등록하고 `--append`로 고정한다. 안정 키가 유일하지 않거나 비어 있으면 도구가 멈춘다. `test_no_script_sends_a_row_number_benchmark_id_through_a_raw_hash`가 `benchmark_id.map(split_for)` 형태의 새 사용을 막는다(`evaluate_star_diverse.py`만 허용: id가 이미 해시다).

## 한계

* `benchmark_id`만 가진 특징 파일(`Classifier/star_gaia_features.csv` 등)은 **커밋된 truth 표와 같은 번호 체계**일 때만 맞는다. 번호가 다른 truth 표에서 만든 특징 파일을 새 truth 표로 읽으면 안정 키가 엉뚱한 객체의 것이 된다(전에도 같은 위험이었고 `KeyError`로 막히는 것은 표에 없는 id뿐이다). 막으려면 특징 파일에 안정 키 열을 넣어야 하고 이번에는 하지 않았다.
* 클래스 층화 없는 해시 분할이라 작은 표(300행)는 분할별 클래스 비율이 흔들린다. 고정은 이것을 고치지 않는다.
* 새 객체의 분할은 **옛 규칙(행 번호 해시)과 다르다**. 같은 객체를 옛 코드로 나눈 수치와 새 객체가 들어간 표의 수치는 이어지지 않는다(기존 객체의 수치는 이어진다).

## 후속 (2.62.15 검토)

* **특징 파일에 안정 키 열을 넣는다.** 지금 `benchmark_id`만 가진 특징 파일(`Classifier/star_gaia_features.csv`, `catalog_features/*.gz`)은 `splitter(table)`가 커밋된 truth 표를 거쳐 안정 키를 찾는다. 그래서 truth 표와 번호 체계가 같아야만 맞다.
  * 다음에 그 파일을 만드는 워크플로를 돌릴 때(`build-catalog-truth-features.yml`, `collect_star_gaia.py`를 쓰는 워크플로) 안정 키 열(`specobjid`, `desi_targetid`, `external_id`)을 함께 쓴다.
  * 그 뒤로는 `assign(frame, table)`로 truth 표 없이 분할을 찾는다.
  * `collect_star_gaia.py`는 2.62.18부터 이 열을 글자로 넘긴다(`STABLE_KEYS`; 시험 `test_the_slim_table_has_the_identifiers_the_stable_keys_and_the_gate_inputs_only`가 2⁵³ 넘는 `specobjid`로 확인). 커밋된 교차 매칭 표(`Classifier/wd_hr_gates_gaia/`)에도 들어 있다. `Classifier/star_gaia_features.csv`는 다음에 그 파일을 다시 만들 때 따라온다. `build-catalog-truth-features.yml`은 머리에 TODO를 적어 두었다(수동 실행 전용).
* **실수형 키 거부**: 정수 키가 실수로 읽히면 2⁵³ 위에서 자릿수를 잃는다(DESI targetid 4,795개 중 4,199개가 바뀐다). 그런 프레임은 반올림하지 않고 거부한다(`key_strings`, 시험 `test_an_integer_key_read_as_float_is_refused_not_rounded`).
