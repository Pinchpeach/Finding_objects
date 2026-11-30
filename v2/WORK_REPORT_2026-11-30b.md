# 작업 보고서 2026-11-30b — 과제 서: 분할 고정 B (`benchmark/split_key/split_frozen.csv`)

버전 제안 **2.62.15 (PATCH)**: 기존 객체의 분할은 하나도 안 바뀌고(0개 이동) 벤치마크 출력은 바이트 단위로 같다. 바뀌는 것은 분할을 **어떻게 찾는가**와 새 객체·renumber에서의 동작뿐이다.

## 0. 내가 이해한 요청

설계(`SPLIT_KEY_DESIGN_2026-11-28.md`)의 선택지 B를 구현한다: 안정 키 → 분할을 커밋된 표로 두고 `validate_catalog_truth.py`와 다른 `split_for` 사용처(`train_validate_star_wd.py`, `train_validate_wd_subtype.py`, `server_fill_dependence.py`)가 먼저 읽게 한다. 표에 없는 새 객체만 안정 키의 해시로 정한다. "행을 섞거나 더해도 기존 객체의 분할이 안 변한다"는 시험을 붙이고 현재 분할과 0개 이동임을 증명한다. 벤치마크 수치는 바이트 단위로 같아야 한다.

## 1. 결과

* **0개 이동**: 5개 표 17,046개 객체 전부 새 조회와 옛 규칙(`SHA-256(소금 + benchmark_id)`)이 같다(`results_2026-11-30/frozen_vs_old_rule.csv`). SDSS test 1,991, DESI 외부 test 962로 README가 인용하는 수치와 같다.
* **바이트 동일**: `validate_catalog_truth.py`의 옛 판(HEAD에서 꺼낸 사본)과 새 판을 SDSS·DESI 외부·radio/X-ray 세 표에 돌려 `benchmark_manifest.csv`, `catalog_validation.csv`, `model_validation_catalogs.json`, `split_counts.csv`, `validation_summary.json` 15개 파일이 모두 SHA-256까지 같다(`byte_identity_validate_catalog_truth.csv`; `run_info.json`은 시각이 있어 뺐다). 이 매니페스트를 읽는 `evaluate_rule_baseline.py` 이후 수치는 같은 입력이라 같다(다시 돌리지 않았다).
* **별·WD 스크립트**: `Classifier`의 특징 파일은 저장소에 없고(워크플로 산출물) 전체 학습은 돌리지 못했다. 대신 두 스크립트의 옛 `split_for`와 새 `split_frozen`을 커밋된 truth 표 전체(별 1,000, WD 300개)에서 비교해 같음을 시험으로 고정했다(`test_the_classifier_scripts_split_the_committed_tables_as_before`).
* **불변성 시험**(`test_frozen_split.py`, 13개): 섞기·행 지우고 번호 다시 매기기·중간과 끝에 행 더하기에서 기존 객체의 분할이 그대로이고, 옛 규칙은 같은 상황에서 지운 행 뒤쪽 객체의 3분의 1 넘게 옮겼다(대비). 새 객체는 안정 키의 해시. 안정 키가 없거나 중복이거나 실수로 읽히면 멈춤. `--append`가 기존 항목을 다시 쓰지 않음. 파일 SHA-256 고정. 등록 표가 설계 연구(`split_key_impact.py`)의 표와 같음. 옛 raw 해시 사용이 새로 생기면 막는 검사.

## 2. 왜 이렇게 짰나

### 2.1 키 → 분할 표 (옵션 B) 그리고 안정 키의 선택

옵션 A(키만 바꿈)는 객체의 55–59 %를 옮기고 융합 가중치·색 참조 집합을 새 test로 평가하면 누설이라 모든 옛 수치를 다시 내야 한다. B는 같은 일을 하되 기존 분할을 표에 못 박는다. 파일 하나와 몇 줄의 코드이고 이력이 이어진다. 안정 키는 설계의 제안대로 목록 자신의 식별자로 했다(`specobjid`, `desi_targetid`, `external_id`). 좌표 해시는 같은 크기의 이동을 만들고 같은 좌표의 두 id가 갈라질 수 있어서 버렸다. 등록된 5개 표에서 좌표를 공유하는 객체는 0개다(`results_2026-11-28/coord_collisions.csv`; 같은 좌표 쌍이 있는 `lamost_star_external`은 소비자가 분할하지 않아 등록하지 않았다. 설계 문서의 결정 (2)는 그래서 현실에서 일어나지 않는다).

### 2.2 `benchmark_id`만 가진 특징 파일: `splitter(table)`가 truth 표에서 키를 찾는다

별·WD 스크립트는 `--features` 파일과 `benchmark_id`만 본다. 안정 키는 truth 표에 있다. 선택지: (가) 특징 파일에 안정 키 열을 넣는다 — 워크플로 산출물 형식과 수집기를 바꿔야 한다. (나) `splitter(table)`가 커밋된 truth 표를 읽어 `benchmark_id → 분할` 사전을 만든다 — 스크립트 안의 `.map(split_frozen)` 한 줄만 바뀐다. (나)를 택했다. 대가: 특징 파일과 truth 표의 번호 체계가 같아야 한다는 가정이 남는다(README의 한계). 표에 없는 id는 `KeyError`로 멈춘다. 조용히 옛 해시로 넘어가면 이 모듈이 없애려는 문제가 그대로 돌아오기 때문이다.

### 2.3 옛 `split_for`를 남긴 이유

`evaluate_star_diverse.py`는 `DIVERSE_<해시>` id(이미 안정한 해시)를 옛 함수로 나눈다. `cell:<n>`(sky 분할)도 같다. 이 id들까지 truth 표 조회로 바꾸면 깨지고 바꿀 이유도 없다. 그래서 함수를 지우지 않고 "이미 안정한 id용"이라고 설명을 달았다. 새 사용을 막기 위해 `.benchmark_id.map(split_for)` 패턴을 찾는 시험을 넣었다(허용: `evaluate_star_diverse.py`, 그리고 `validate_catalog_truth.py`의 표시된 legacy 분기 하나).

### 2.4 등록되지 않은 truth 파일은 옛 규칙을 쓰고 말한다

`validate_catalog_truth.py`는 합성 truth로 시험에서도 쓰이고 새 벤치마크를 만들 때도 쓰인다. 등록된 표가 아니면(`--split-table legacy` 또는 경로가 레지스트리에 없음) 옛 규칙을 쓰되 "등록된 truth 표가 아니라 행 번호 해시"라고 표준 오류에 적는다. 막지 않은 이유는 새 벤치마크를 만드는 일을 이 과제가 가로막을 이유가 없어서이고, 말하는 이유는 조용히 행 번호 분할이 새는 것을 눈에 띄게 하려는 것이다. 새 분할 표는 레지스트리에 등록하는 것이 규칙이다(README).

### 2.5 파일의 보호

`split_frozen.csv`는 분할의 정의다. SHA-256 매니페스트(`truth_tables_manifest.json`)는 "서베이 표 14개"라는 구조에 묶여 있어서 거기에 억지로 넣지 않고 시험에 SHA-256을 고정했다. 새 객체를 `--append`로 더하면 같은 커밋에서 이 값을 올린다. 파일은 표·키로 정렬해 truth 행 순서가 바뀌어도 같은 바이트가 나온다. `benchmark_id_at_freeze`는 조회에 쓰이지 않는 감사 열이다(고정 시점에 이 객체가 어느 번호였는가, 그리고 시험이 "고정은 옛 규칙의 충실한 복사"임을 이 열로 검증한다).

## 3. 한계

* 새 객체의 분할은 옛 규칙과 다르다(행 번호가 아니라 안정 키의 해시). 새 객체가 들어간 표의 수치와 옛 수치는 이어지지 않고, 기존 객체의 수치는 이어진다.
* 별·WD의 전체 학습을 다시 돌리지 못했다(특징 파일은 워크플로 산출물). 분할이 같음은 객체 단위로 증명했고 모델 출력이 같음은 그 결과다.
* 클래스 층화가 없는 해시 분할이라 작은 표의 클래스 비율 편차는 그대로다.
* 설계 문서 4절의 사용자 결정 (1)(표별 안정 키)은 설계의 제안을 그대로 썼고, (2)는 위 2.1처럼 해당 표가 없어 불필요, (3) `desi_external`을 다시 뽑는 경우는 새 객체가 해시로 정해지고 빠진 객체의 항목은 남는 것으로 두었다. 이 셋을 계획 세션이 다르게 정했다면 알려 달라(키를 바꾸려면 `--write`를 새 키로 다시 하되 기존 분할을 보존해야 해서 `benchmark_id_at_freeze` 기준으로 옮긴다).

## 4. 다음

과제 어(저위도 LS 깊이 원뿔의 surveys2 뒤 QSO 라벨 335 deg⁻² 해부).

## 병합 전 검토 (2.62.15로 병합)

- **반영 방식**: e3822f9는 2.62.13·2.62.14를 품은 가지다. main에는 둘이 스쿼시(#107, #108, 각 검토 수정 포함)로 들어가 있어서, 겹치는 파일은 main 판을 쓰고 서의 변경만 얹었다.
- **직접 확인**:
  - **0개 이동**: `freeze_splits.py --verify`를 다시 돌렸다. 다섯 표 17,046개 모두 옛 규칙과 같은 분할이고, 커밋된 `frozen_vs_old_rule.csv`와 셀 단위로 같다.
  - **산출물 동일**: CLAUDE.md의 coarse 벤치마크 첫 단계(`validate_catalog_truth.py`, SDSS 정답·보존된 특징)를 옛 코드(main c068942)와 새 코드로 돌렸다. 산출물 5개(`benchmark_manifest.csv`, `catalog_validation.csv`, `model_validation_catalogs.json`, `split_counts.csv`, `validation_summary.json`)가 바이트 그대로 같다.
  - **별·WD 학습 결과 동일**(검토 세션의 "그쪽 판단" 항목): `Validate STAR WD Classifier` 워크플로를 두 실행끼리 비교했다.
    - 옛 분할 코드: main 1afaf878, run 46370393877.
    - 새 분할 코드: 작업 가지 6137984, run 46372754540.
    - 두 실행 모두 Gaia 특징을 처음부터 다시 수집했다. `metrics.json`의 값 43개가 모두 같았다(시험 행 194, 정확도 0.9175, WD 정밀도 0.978 / 재현율 0.864 등).
- **고친 것**: 정수 키가 실수로 읽힌 프레임을 거부한다(`key_strings`).
  - DESI targetid는 2⁵³(약 9.0×10¹⁵)을 넘는다. 커밋된 4,795개 중 4,199개가 실수를 거치면 다른 수가 된다.
  - 그렇게 바뀐 키는 동결 파일에서 못 찾고, 조용히 다른 키의 해시 규칙으로 간다.
  - 지금 표는 정수로 읽혀서 문제가 없었다. 그러나 실수 열로 들어온 프레임은 반올림하지 않고 멈추게 했다.
  - SDSS specobjid는 비트 배치 때문에 우연히 실수를 거쳐도 그대로다.
  - 시험 `test_an_integer_key_read_as_float_is_refused_not_rounded`.
- **검토 세션 요청: 특징 파일의 안정 키 열**: `split_key/README.md` "후속" 절과 `build-catalog-truth-features.yml` 머리의 TODO로 남겼다(수동 실행 전용이라 바꿔도 돌지 않는다). `collect_star_gaia.py`는 2.62.18(WD HR-gates 교차 매칭 결과의 커밋)에서 이 열을 넘기게 한다.
- 시험: 전체 739개 통과(서 가지 + 검토 1).
