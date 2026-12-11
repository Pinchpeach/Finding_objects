# M2 우리 라벨 L (2026-12-08) — 수집 결과를 보기 전에 만들었다 (평가 세션 동의 2026-12-08)

**수집 결과를 보기 전에 만들었다(평가 세션 동의 2026-12-08).** 이 표는 목록 값을 읽지 않는 도구가 만든다. 이 세션은 M2 본 수집(검토 세션 run 48070237844, 13:26:49Z 시작)의 결과를 라벨을 만들 때까지 받지 않았고, 이 표를 목록 소속과 붙이지 않았다.
PREREG_M2_SCORING §10 순서(수집 4–5 → 라벨 5)를 앞당긴 것이다. 앞당긴 이유(평가 세션이 전한 것): 목록 값이 도착하기 전에 라벨을 고정하면 블라인드가 더 강해지고, 연구 세션 §5.4 대비안의 조건 (ii)(라벨을 한 번 만들고 SHA-256을 커밋)도 이것으로 채워진다.

## 만든 방법 (한 번만 실행)
* 코드: 푸시된 커밋 **2aebc29d779514b5d29e32879fa902712b575a3d**의 깨끗한 worktree(`git worktree add --detach … 2aebc29`)에서 실행. `run_info.json`: `commit` = 그 해시, `dirty` = false, `status` = ok. (`branch`가 `HEAD`인 것은 분리된 worktree라서다.)
* 명령(잠금 문서 그대로, 다른 옵션 없음; 환경에 `V2_*` 변수 없음 = 기본 스위치):
  `python v2/benchmark/lowlat_qso/make_our_label.py --truth v2/benchmark/sdss_sky/truth.csv --catalog-root v2/benchmark/sdss_sky/catalog_features --manifest v2/benchmark/sdss_sky/manifest.csv --out OUT --models fusion gbm --prereg-commit fda5135fc7360aeb52cc9f396f4fa0b17efa32fa`
* 대상: `sdss_sky` train 5,848개(`make_our_label_info.json`: `train_rows` 5,848, `label_rows` 5,848). 기권 문턱: `fusion_weights.json`의 `min_confidence` = 0.5(`fusion_weights_min_confidence`).
* 가드(도구가 강제, 모두 통과해야 표를 씀): train 밖 id 거부, 예측 id = train id, `Preprocess/` 파일 SHA-256이 실행 전후 같음(`pipeline_files_sha256`), 잠금 커밋이 HEAD의 조상이고 `v2/`가 깨끗함.
* 코드 변화: 2aebc29는 잠금 커밋 L 이후 `make_our_label.py`와 `Preprocess/`(시험 제외)를 바꾸지 않았다(✔ `git diff L 2aebc29` 확인). N1·N2(e8e36a0)는 라벨과 무관하다.

## 파일
| 파일 | 내용 |
|---|---|
| `our_label.csv` | 5,848행. 열: `benchmark_id`, `fusion_class/status/confidence/margin`, `prior_gaia_density`, `fusion_argmax_class`(융합 단계만, 보조), `gbm_class/status/confidence/margin`(보조) |
| `our_label.sha256` | `our_label.csv`의 SHA-256: **e9ede0e215386833ff8afcedc385dce4919a71815d59e29f36a40ba51a44b32c** |
| `make_our_label_info.json`, `run_info.json` | 가드 값, `Preprocess/` 파일 SHA-256, 입력 해시, 유효 설정 |
| `label_counts.csv` | 라벨 표의 열별 값 개수(아래) |

커밋하지 않은 것: 파이프라인(`evaluate_rule_baseline.py`)이 진실표와 맞춰 train 혼동행렬을 찍은 로그 두 개(`evaluate_rule_baseline_fusion.log`, `…_gbm.log`)는 읽지 않았고 올리지 않았다(PREREG §3.1: 혼동행렬은 로그로만). `run_info.json`의 `argv`에는 이 세션의 스크래치 경로가 그대로 있다.

## 클래스별 라벨 개수 (`label_counts.csv`; 진실·목록과 붙이지 않음)
| 열 | STAR | GALAXY | QSO | UNKNOWN(기권) |
|---|---:|---:|---:|---:|
| `fusion_class` (비교의 우리 라벨) | 2,145 | 2,007 | **1,647** | 49 |
| `gbm_class` (보조) | 2,114 | 1,993 | 1,714 | 27 |
| `fusion_argmax_class` (보조, 융합 단계만) | 2,062 | 1,961 | 1,825 | — |

`fusion_status`: CLASSIFIED 5,799 · LOW_CONFIDENCE 24 · NO_EVIDENCE 17 · CONFLICT 8 (UNKNOWN 49 = 24 + 17 + 8). 기권(UNKNOWN)은 QSO가 아니다.

## 한계
PREREG §3.1·한계 1–14가 그대로 적용된다: 벤치마크 경로의 라벨(여섯 탐사, 단계 1–2 연관 없음)이고 사용자가 얻는 라벨이 아니며, 이 경로의 단계 4 표에는 `ra`·`dec` 열이 없어 c1b·위도·마젤란 사전이 어느 행에도 적용되지 않는다(`make_our_label.py` 머리글, 잠금 전 측정). 이 표를 만든 뒤 다시 만들지 않는다.
