# Gaia DR4 `gaia_source` 기원 열 값별 행 수 (Q1·Q2) — 2026-12-07

`PREREG_DR4_CRITERIA_2026-12-06.md` ADDENDUM 5f 4번(c)·5g 4번이 정의한 집계 질의 2개의 결과다. 별 값은 오지 않고 (`g_photometry_origin`, `colour_origin`, `astrometry_origin`) 조합별 행 수만 온다. 기본값은 바꾸지 않았다(보고 전용).

## 실행 사실 (✔로그·산출물에서 읽음)

| 항목 | 값 |
|---|---|
| 실행 | `v2_gaia_dr4_origin_counts.yml` 실행 47793411522 (검토 세션이 09:46:41Z에 시작, 잡 146541068734, 산출물 `origin-counts` id 16048036232) |
| 실행 트리 | 검토 가지 `bac004e0` = 작업 가지 `1cdef44` + 임시 push 트리거 파일 2개. `git diff 1cdef44 bac004e0`로 확인(✔재현): 워크플로 `on:`에 3줄과 `RUN_DR4_ORIGIN_COUNTS` 1줄뿐이고 도구·질의 코드는 같다 |
| Q1 | status ok, 시도 1회, 37.2 s, 결과 28행(그룹), `NULL` 그룹 0, 합 n = 2,000,000 |
| Q2 | status ok, 시도 1회, 14.3 s, 결과 21행(그룹), `NULL` 그룹 0, 합 n = 405,191 (기대 405,191, 차이 0) |
| 실패·재시도 | 없음. 두 질의 모두 한 번에 성공 |

- Q2의 합이 D3 `gc_omegacen`의 DR4 행 수 405,191과 **같다**(ADDENDUM 5g 4번의 독립 확인). 이 일치는 D3 수집이 이 원뿔에서 행을 빠뜨리거나 겹쳐 세지 않았다는 쪽을 지지한다(✔ 합계만 비교; 행 수준 일치는 ✗미시험).
- Q1의 합이 한도 2,000,000과 정확히 같다. `random_index`가 0부터 한 번씩 나오는 순열이면 그렇게 되지만, 중복과 공백이 서로 상쇄했을 가능성은 배제하지 못한다(✗미확인). 5g 4번의 약속대로 **합 n을 하늘 전체에 대한 비율의 분모로 쓰지 않는다**; 아래 비율은 **이 표본 안의** 비율이다.
- 실행 기록 `run_info.json`의 `commit`은 `bac004e0…`, `dirty = false`다(검토 가지의 임시 트리거 트리).

## 파일

| 파일 | 내용 |
|---|---|
| `q1_counts.csv` | Q1 값별 행 수(28행) |
| `q2_counts.csv` | Q2 값별 행 수(21행) |
| `origin_counts.json` | 질의문·시작 시각·시도·소요 시간·상태·합·Q2 대조 |
| `run_info.json` | 실행 기록(검토 세션 실행의 것을 그대로) |
| `summarize.py` / `summary.txt` | 위 표에서 기원별 표본 안 비율을 내는 스크립트와 그 출력(새 질의 없음) |

(SHA-256은 아래 "무결성" 절.)

## 요약 (✔표에서 센 값; `python -I summarize.py`)

**astrometry_origin별 표본 안 비율과 `colour_origin`이 빈 값인 비율**

| `astrometry_origin` | Q1 n | Q1 표본 안 % | Q1에서 `colour_origin` 빈 값 | Q2 n | Q2 표본 안 % | Q2에서 `colour_origin` 빈 값 |
|---|---:|---:|---:|---:|---:|---:|
| `all_source_astrometry` | 1,901,279 | 95.06 | 6.8 % | 35,046 | 8.65 | 20.3 % |
| `gaia_source_environment` | 81,293 | 4.06 | 21.6 % | 7,297 | 1.80 | 24.3 % |
| `crowded_field_source` | 10,260 | 0.51 | **90.0 %** | 362,846 | 89.55 | **93.5 %** |
| `nss_two_body_orbit` | 4,087 | 0.20 | 0.0 % | 1 | 0.00 | 0.0 % |
| `nss_acceleration_astro` | 3,059 | 0.15 | 0.0 % | 1 | 0.00 | 0.0 % |
| `nss_multiple_orbits`, `nss_vim_fl` | 21, 1 | 0.00 | 0.0 % | 0 | | |

- `colour_origin`이 빈 값인 행은 Q1의 7.79 %(155,829), Q2의 85.91 %(348,090)다.
- CF(`crowded_field_source`) 원천의 90–94 %가 `colour_origin`이 빈 값이고, 반대로 빈 값의 대부분은 `all_source_astrometry`(Q1)·CF(Q2)에서 나온다. 즉 **`colour_origin` 하나로는 CF·환경·보통 원천이 갈리지 않고, 이 셋은 `astrometry_origin` 하나로 갈린다**(✔표). NSS 기원은 색 출처가 거의 항상 있다.
- `g_photometry_origin`: Q1은 `all_source_photometry` 98.54 %, `gaia_source_environment` 0.88 %, `crowded_field_source` 0.35 %, 나머지(변광 요약 기원 등) 0.23 %; Q2는 `crowded_field_source` 76.04 %, `all_source_photometry` 23.50 %.
- Q2는 한 원뿔(ω Cen)이고 Q1은 `random_index` 표본이다. 둘 다 **하늘 균일 면적 표본이 아니고**(Q1은 임의 표본이라 별 수 가중), 영역·G 구간별 일반화에는 쓰지 않는다.

## 이 표가 말하지 않는 것 (✗)

- `colour_origin`이 빈 값일 때 `bp_rp`가 실제로 `NULL`인지는 이 표로 알 수 없다(✗미확인). 5g (e)의 D2·D3 채움 비율에서 확인한다.
- 기원이 다른 원천의 **밝기·위치별 분포**(G 구간별 몫)는 이 두 질의로는 나오지 않는다. 하늘 전체를 G로 나누려면 새 질의가 필요한데 승인 범위 밖이다.
- 기본값(분류기·수집 코드)은 바꾸지 않았다. 이 표는 결정 5(C11·C8·`crf_error_scale`)나 `colour_origin` 규칙의 근거로 읽으려면 평가 세션 판정이 먼저 필요하다.

## 무결성

```
ba6455f8de0b4f0b4d773f089b593ee98c35a92c297c108ca28cf44298b9277f  q1_counts.csv
893e390b538cf92d302e9279bb76b20eff4ffd1efc5eb4ad0d1f8c1d2faa7059  q2_counts.csv
f708f7a53b1bbf381c1796fa89986ad1a30116e98cc434ea3f73d6cbd6f7d7b1  origin_counts.json
6c16ab70732751e11eca7be27456a55b6515cdfd38ed7b8a85179ff3d21ff4b7  run_info.json
```

받은 경로(✔재현): `gh api repos/pinchpeach/finding_objects/actions/artifacts/16048036232/zip`; 같은 표가 잡 로그의 `=== q1_counts.csv ===`, `=== q2_counts.csv ===` 표지 사이에도 있고 내용이 같다(✔대조).
