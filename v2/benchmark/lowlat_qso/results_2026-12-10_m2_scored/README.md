# M2 채점 결과 (2026-12-10) — 숫자만, 판정은 연구방향 세션(§6)

`PREREG_M2_SCORING_2026-12-07.md` ADDENDUM 2 B4·B5의 순서대로 **`score_m2.py`를 한 번** 돌린 결과다. 평가 세션이 승인했다(채점 입력·소속 개수 확인 뒤, 10:29Z·10:30Z 메시지).
이 문서와 폴더의 표는 숫자만 담고, 판정(T1–T3의 통과·실패, 해석)은 적지 않았다.

## 실행
- 깨끗한 트리 `a3c8cc3`(`dirty` false, `git status` 0개 파일)에서 **한 번** 돌렸고 종료 코드 0, 2026-12-10T10:31:43Z–10:31:57Z(`run_info.json`: `status ok`). 다시 돌리지 않았다. `stderr.txt`는 비어 있다.
- 입력은 모두 작업 가지에 커밋된 파일이고 `run_info.json`의 `inputs`에 SHA-256이 있다(22개: manifest, truth, gaia, 우리 라벨, 소속 표 14개, coverage, tests).
  - 우리 라벨 `results_2026-12-08_m2_label/our_label.csv` SHA-256 `e9ede0e215386833…44b32c` = 잠금 L 때 값(`our_label.sha256`)과 같다.
  - `--coverage` = `results_2026-12-10_m2_scoring_inputs/scoring_inputs/m2_coverage_scoring.json`(`m2_coverage_v1_noglobe.json`과 바이트 동일), `--tests` = 같은 폴더의 `m2_tests_scoring.json`(잠긴 `m2_tests_v1.json`과 바이트 동일). catglobe는 넣지 않았다.
  - 소속 표 경로는 가져온 두 폴더(`m2_collect_48070237844/`, `m2_collect_48521721940/`; 검토 가지 `2e551c5`·`20c7ca3`과 blob 동일)다.
- 명령 전문(`command.sh`와 같다; 저장소 루트에서 실행):

```
python v2/benchmark/lowlat_qso/score_m2.py \
  --manifest v2/benchmark/sdss_sky/manifest.csv \
  --truth v2/benchmark/sdss_sky/truth.csv \
  --gaia v2/benchmark/sdss_sky/catalog_features/gaia_dr3_trd.csv.gz \
  --our-label v2/benchmark/lowlat_qso/results_2026-12-08_m2_label/our_label.csv \
  --our-cols fusion=fusion_class gbm=gbm_class fusion_argmax=fusion_argmax_class \
  --coverage v2/benchmark/lowlat_qso/results_2026-12-10_m2_scoring_inputs/scoring_inputs/m2_coverage_scoring.json \
  --tests v2/benchmark/lowlat_qso/results_2026-12-10_m2_scoring_inputs/scoring_inputs/m2_tests_scoring.json \
  --membership catnorth=v2/benchmark/lowlat_qso/m2_collect_48070237844/membership_sdss_train/membership_catnorth.csv.gz \
  --membership catnorth@0.5=v2/benchmark/lowlat_qso/m2_collect_48070237844/membership_sdss_train/membership_catnorth@0.5.csv.gz \
  --membership catnorth@2=v2/benchmark/lowlat_qso/m2_collect_48070237844/membership_sdss_train/membership_catnorth@2.csv.gz \
  --membership catnorth_allrows=v2/benchmark/lowlat_qso/m2_collect_48070237844/membership_sdss_train/membership_catnorth_allrows.csv.gz \
  --membership catsouth=v2/benchmark/lowlat_qso/m2_collect_48070237844/membership_sdss_train/membership_catsouth.csv.gz \
  --membership quaia=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_quaia.csv.gz \
  --membership quaia@0.5=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_quaia@0.5.csv.gz \
  --membership quaia@2=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_quaia@2.csv.gz \
  --membership quaia_g20=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_quaia_g20.csv.gz \
  --membership quaia_g20@0.5=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_quaia_g20@0.5.csv.gz \
  --membership quaia_g20@2=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_quaia_g20@2.csv.gz \
  --membership shu_c75=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_shu_c75.csv.gz \
  --membership shu_c75@0.5=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_shu_c75@0.5.csv.gz \
  --membership shu_c75@2=v2/benchmark/lowlat_qso/m2_collect_48521721940/membership_sdss_train/membership_shu_c75@2.csv.gz \
  --out v2/benchmark/lowlat_qso/results_2026-12-10_m2_scored
```

## T1–T3 (`m2_tests.csv`의 값; 6자리로 반올림된 값 그대로)
| id | 비교(a vs b) | G / 위도 층 | n_qso | a만 / b만 맞춤 | 재현율 a / b | 차이 [95 % 구간] | McNemar p | Holm p | in_family |
|---|---|---|---|---|---|---|---|---|---|
| T1 | our_fusion vs catnorth | 20-20.5 / highb | 304 | 17 / 9 | 0.9572 / 0.9309 | 0.0263 [-0.0078, 0.0621] | 0.168638 | 0.168638 | True |
| T2 | our_fusion vs catnorth | 20.5-21 / highb | 319 | 115 / 18 | 0.8652 / 0.5611 | 0.3041 [0.2397, 0.3652] | 0.000000 | 0.000000 | True |
| T3 | our_fusion vs quaia | 20-20.5 / highb | 304 | 34 / 8 | 0.9572 / 0.8717 | 0.0855 [0.0447, 0.1290] | 0.000069 | 0.000138 | True |

같은 칸의 STAR·GALAXY 거짓 양성 차이(a − b; 단위 pp는 "천체 하나의 크기", ±2 pp 선은 한두 개 천체로 넘는다):

| id | STAR n | STAR 차이 [구간] | STAR 거짓 양성 a만/b만 | 1개=pp | GALAXY n | GALAXY 차이 [구간] | GALAXY 거짓 양성 a만/b만 | 1개=pp |
|---|---|---|---|---|---|---|---|---|
| T1 | 134 | 0.0000 [-0.0310, 0.0310] | 0 / 0 | 0.746 | 99 | 0.0000 [-0.0374, 0.0374] | 0 / 0 | 1.010 |
| T2 | 149 | 0.0134 [-0.0135, 0.0476] | 2 / 0 | 0.671 | 145 | 0.0000 [-0.0258, 0.0258] | 0 / 0 | 0.690 |
| T3 | 134 | 0.0075 [-0.0211, 0.0411] | 1 / 0 | 0.746 | 99 | 0.0000 [-0.0374, 0.0374] | 0 / 0 | 1.010 |

p값 표기: CSV는 소수 6자리로 반올림해서 T2의 McNemar p와 Holm p가 `0.000000`으로 보인다. 도구가 낸 값은 아니고, 같은 a만/b만 수(115/18)로 내가 따로 다시 계산한 정확 양측 McNemar는 1.72e-18이다(T1 17/9 → 0.168638, T3 34/8 → 6.877e-05로 CSV와 같다). Holm은 작은 p부터 3·2·1을 곱한다(T2 1.72e-18 × 3, T3 6.877e-05 × 2 = 1.375e-04, T1 × 1; CSV의 T3 `0.000138`과 맞는다).

## 출력 파일(SHA-256)
| 파일 | 줄 수(머리글 포함) | SHA-256 |
|---|---|---|
| `m2_tests.csv` | 4 | `7dbe1399ec85de21d6cc967577fa3c7ffc088c6f72bf031c0f05c616d74d9f86` |
| `m2_rates.csv` | 4,105 | `d949386a203563fdd403a5ef7e8e59e68f776b5a69be6b6854e8a25da7954ffe` |
| `m2_paired.csv` | 10,369 | `8a3b1ac44ddf6b69d6d994564a17d8f19c93d28579df7c1ec6cc96893db759b5` |
| `m2_agreement.csv` | 94 | `ffaf0015e4fdda6f23b7673e1fd96845c49416b60fafa98ba9f0e20ecb9fe557` |
| `m2_abstain.csv` | 730 | `313eac03bc4a9806672b5e9738c00258c073824e99bdc188a601a840039d53dd` |
| `m2_missed_inputs.csv` | 99 | `675e3bd462bfe168aa3d1e8a58a7cec98ab13b2cca78ad77aae5b66dc3fd889c` |
| `m2_class_counts.csv` | 406 | `9a9376b4fe5fc31c40894b7a0b41a2987f6f52e25593da655ebac8dab834f5b5` |
| `m2_info.json` | – | `eb7e098462ee1eaf32fa6588aae358c4786e4c8576e6d78bc48f2407e480bc16` |

`m2_info.json`: 표본 5,848개(STAR 1,989 / GALAXY 1,930 / QSO 1,929), 비교 대상·영역 정보는 그 파일에 있다. `m2_class_counts.csv`에는 `catglobe` 영역 행이 없다(B4: 채점 입력 규칙에서 catglobe가 빠졌다).

## 알아 둘 것(채점 결과가 아니라 절차의 사실)
- 이 채점 전에 우리 쪽 실험 값(E2·E3·E4와 WISE 개수; `results_2026-12-08_ourside/`)을 이 세션이 **먼저 봤다.** 우리 라벨 표는 잠금 L 이후 바뀌지 않았고(SHA 동일), 채점 입력 파일은 잠긴 파일이거나 `m2_scoring_inputs.py`의 규칙 출력이며, 명령 인자는 PREREG와 평가 세션의 지시대로이고 우리 쪽 실험 값을 본 뒤에 고르지 않았다.
- 계획과 다른 점(수집 두 번, 누적 요청 206, `vizier_rows` 커밋)과 소속 개수·무결성 사실은 `../results_2026-12-10_m2_scoring_inputs/README.md`에 있다.
- 채점 뒤 아직 안 한 것: 연구방향 세션의 §6 판정, 작업 보고서(설계 이유·버린 대안·한계), 점수 표본 sdss_train 중 목록에 든 천체의 클래스 분포(서술), M2 도구의 행 순서 의존성 점검.
