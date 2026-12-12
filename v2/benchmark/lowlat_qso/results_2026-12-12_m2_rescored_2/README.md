# M2 다시 채점 (2026-12-12, 도구 결함 수정 4단계) — 새 열만 덧붙은 표

`results_2026-12-10_m2_scored`(옛 채점)와 **같은 입력**으로, 4단계(R1: 글자 그대로 읽은 k, mid-p, Wilson)를 넣은 `score_m2.py`를 다시 돌린 결과다. 옛 폴더와 `results_2026-12-12_m2_rescored_1`은 그대로 두었다(잠긴 결과이고 이 폴더가 대체하지 않는다). 숫자만 담고 판정은 적지 않았다. 판정 문구(예: "C2를 이어 간다")는 이 도구의 어느 표에도 쓰이지 않는다.

## 실행
- 커밋 `b4814dd`의 깨끗한 트리(`run_info.json`: `dirty` false, `dirty_files` 0)에서 외부망을 막고(`unshare -n`) **한 번** 돌렸다. 종료 코드 0, 2026-12-12T04:50:35Z–04:50:47Z(12초), `status ok`, `stderr.txt`는 비어 있다.
- 명령은 `command.sh`다. `results_2026-12-12_m2_rescored_1/command.sh`와 **`--out` 한 줄만** 다르다(`diff`로 확인).
- 입력 20개의 SHA-256(`run_info.json`의 `inputs`)이 `_rescored_1`의 것과 모두 같다(옛 채점과도 같다. §3단계 README).
- 새 천문 서비스 요청은 0건이다(장부 295/1,400 그대로).

## 새 열 (사후, post hoc)
`m2_rates.csv` 12 → 20열, `m2_paired.csv` 22 → 35열, `m2_tests.csv` 31 → 33열. 새 열은 **각 표의 오른쪽 끝에만** 붙었고 옛 열과 그 순서는 그대로다. 정의는 `score_m2.py` 머리글과 `v2/WORK_REPORT_2026-12-12_m2_tool_fixes.md` §4.2에 있다.

| 표 | 덧붙은 열 |
|---|---|
| `m2_rates.csv` | `wilson_lo` `wilson_hi` `k_literal` `rate_literal` `lo_literal` `hi_literal` `wilson_lo_literal` `wilson_hi_literal` |
| `m2_paired.csv` | `mcnemar_midp` `disc_wilson_lo` `disc_wilson_hi` `both_literal` `a_only_literal` `b_only_literal` `neither_literal` `rate_b_literal` `diff_literal` `diff_lo_literal` `diff_hi_literal` `mcnemar_p_literal` `mcnemar_midp_literal` |
| `m2_tests.csv` | `mcnemar_midp` `holm_midp` |

- **`*_literal`은 사후(post hoc)이고 사전 등록 §2("목록의 영역 밖 객체는 놓친 것")의 문자 읽기다.** 분모 (b)에서 창 밖 목록 소속을 놓친 것으로 센다(목록 쪽 깃발 = 소속 그리고 창 안). `_literal`이 없는 열은 저장된 표가 쓴 읽기(창 밖 소속도 소속)를 그대로 쓴다. 두 읽기는 분모 (b)의 칸 중 창 밖 목록 소속이 있는 칸에서만 다르다. 분모 (a)에서는 모든 `_literal` 열이 짝 열과 같다(이 폴더에서 확인: 분모 (a)에서 `k != k_literal`인 행 0, 짝 표에서 분모 (a)의 개수가 다른 행 0).
- **mid-p 열**: 양쪽 mid-p = `2·P(X < k) + P(X = k)`. 판정 열(`mcnemar_p`, `holm_p`)은 바뀌지 않았다. `mcnemar_midp`·`holm_midp`·`mcnemar_p_literal`·`mcnemar_midp_literal`은 유효숫자 6자리(`%.6g`)로 쓴다(옛 `%.6f` 열은 1e-19 미만을 0.000000으로 보인다).
- **Wilson 구간**은 CP 옆의 열이다. Newcombe 짝 차이 구간(`diff_lo`, `diff_hi`)은 방법 10 그대로다.
- 작은 칸(분모 < 30)은 개수(`k_literal`, `both_literal` 등)만 있고 비율·구간·p는 비어 있다(작은 칸 1,486행에서 새 값 모두 빈 칸, 큰 칸 2,618행에서 빈 칸 0).

## 옛 표와 비교
**줄 접두 검사**(`python v2/benchmark/lowlat_qso/m2_prefix_check.py --old-dir results_2026-12-10_m2_scored --new-dir results_2026-12-12_m2_rescored_2`; `_rescored_1`과도 같은 결과): 새 표의 각 줄이 옛 표의 같은 줄 + `,`로 시작하고 줄 수·순서가 같으며 각 줄의 필드 수가 새 머리글과 같다.

```
OK   m2_rates.csv: lines 4105 -> 4105, columns 12 -> 20, 4105 line(s) start with the old line
OK   m2_paired.csv: lines 10369 -> 10369, columns 22 -> 35, 10369 line(s) start with the old line
OK   m2_tests.csv: lines 4 -> 4, columns 31 -> 33, 4 line(s) start with the old line
3 of 3 table(s) pass
```

나머지는 바이트까지 같다(`cmp`): `m2_agreement.csv` `m2_abstain.csv` `m2_missed_inputs.csv` `m2_class_counts.csv` `m2_info.json` `stdout.txt`.

| 파일 | 줄 수(머리글 포함) | SHA-256 |
|---|---|---|
| `m2_tests.csv` | 4 | `6fcefba8bc33089b845b23feb23ea7f1e4e585a502bf3ea40727b40c909b592f` |
| `m2_rates.csv` | 4,105 | `ad39a3c8c93f659933e8812ce174d92c5033258abb05041b6e8df12bcccce4ab` |
| `m2_paired.csv` | 10,369 | `c6d7bbe3d7fb791cf5f4d2e5a06be7f5bd1ee70d7383409262dd291e77e4876b` |
| `m2_agreement.csv` (옛 폴더와 같음) | 94 | `ffaf0015e4fdda6f23b7673e1fd96845c49416b60fafa98ba9f0e20ecb9fe557` |
| `m2_abstain.csv` (같음) | 730 | `313eac03bc4a9806672b5e9738c00258c073824e99bdc188a601a840039d53dd` |
| `m2_missed_inputs.csv` (같음) | 99 | `675e3bd462bfe168aa3d1e8a58a7cec98ab13b2cca78ad77aae5b66dc3fd889c` |
| `m2_class_counts.csv` (같음) | 406 | `9a9376b4fe5fc31c40894b7a0b41a2987f6f52e25593da655ebac8dab834f5b5` |
| `m2_info.json` (같음) | 47 | `eb7e098462ee1eaf32fa6588aae358c4786e4c8576e6d78bc48f2407e480bc16` |

## 값 확인 (평가 세션이 정한 기대값)
시험 세 개(분모 (a)): 정확 p와 Holm 정확 p는 옛 표와 같고(줄 접두 검사), 새 열은 다음과 같다.

| 시험 | 비교 | 칸 | n_qso | a_only / b_only | 정확 p | Holm 정확 p | mid-p | Holm mid-p |
|---|---|---|---|---|---|---|---|---|
| T1 | our_fusion 대 catnorth | 분모 a, G 20-20.5, highb | 304 | 17 / 9 | 0.168638 | 0.168638 | 0.122078 | 0.122078 |
| T2 | our_fusion 대 catnorth | 분모 a, G 20.5-21, highb | 319 | 115 / 18 | 0.000000 | 0.000000 | 9.93646e-19 | 2.98094e-18 |
| T3 | our_fusion 대 quaia | 분모 a, G 20-20.5, highb | 304 | 34 / 8 | 0.000069 | 0.000138 | 4.19342e-05 | 8.38683e-05 |

- mid-p: T1 0.1221, T2 9.94e−19, T3 4.19e−5. Holm mid-p: T1 0.122, T2 3.0e−18, T3 8.4e−5. 기대값과 같다.
- 세 시험 모두 분모 (a)이므로 `_literal` 열은 짝 표의 같은 행에서 옛 열과 같다.

## 글자 그대로 읽은 k가 달라지는 칸 (모두 분모 (b), QSO)
`m2_rates.csv`에서 `k != k_literal`인 행은 **24개**이고, 예상한 24개 칸과 정확히 같다(비교: 칸 키 일치). 비교 대상 비교기는 `catnorth` 계열 3개(`catnorth`, `@0.5`, `@2`)와 `shu_c75` 계열 3개이고, 각각 4칸(`>=21`·`all` × `all`·`highb`, 또는 G `none` 칸)이다. `k_literal > k`인 행은 0이다.

| 계열 | 달라지는 칸 | k → k_literal |
|---|---|---|
| `catnorth`, `@0.5`, `@2` | G `>=21` (`all`, `highb`) | 1 → 0 (n = 55) |
| `catnorth`, `@0.5`, `@2` | G `all` (`all`, `highb`) | 1,079 → 1,078 / 1,070 → 1,069 (`catnorth`, `@2`); 1,076 → 1,075 / 1,067 → 1,066 (`@0.5`) (n = 1,929 / 1,904) |
| `shu_c75`, `@0.5`, `@2` | G `none` (`all`, `highb`) | 2 → 0 (n = 609 / 598) |
| `shu_c75`, `@0.5`, `@2` | G `all` (`all`, `highb`) | 1,190 → 1,188 / 1,180 → 1,178 (`shu_c75`, `@2`); 1,187 → 1,185 / 1,177 → 1,175 (`@0.5`) (n = 1,929 / 1,904) |

창 밖 목록 소속인 QSO는 CatNorth에서 1개(SKY008121, Gaia G 21.005), Shu C75에서 2개(SKY007207, SKY008401, 둘 다 Gaia G 없음)이다(`score_m2`의 `list_flags`·`coverage_mask`로 이 폴더를 만든 뒤 직접 센 값이고, 이 객체 수가 `k − k_literal`과 같다). `m2_paired.csv`에서 개수가 다른 행은 **72개**(여섯 비교기 × 우리 라벨 3개 × 4칸)이고 모두 분모 (b)이다. 분모 (a)에서는 0개다. 전체 QSO 칸의 짝 비교는 다음과 같다(우리 라벨 × `catnorth`·`shu_c75`, 분모 (b), QSO, G `all`, |b| `all`).

| 우리 | 목록 | n | (both, a_only, b_only, neither) 저장된 읽기 | 같은 칸, 글자 그대로 | diff | diff_literal | 정확 p | 정확 p (literal) | mid-p | mid-p (literal) |
|---|---|---|---|---|---|---|---|---|---|---|
| our_fusion | catnorth | 1929 | (1034, 606, 45, 244) | (1033, 607, 45, 244) | 0.290824 | 0.291343 | 0.000000 | 8.93637e-127 | 8.93637e-127 | 4.79826e-127 |
| our_fusion | shu_c75 | 1929 | (1138, 502, 52, 237) | (1136, 504, 52, 237) | 0.233281 | 0.234318 | 0.000000 | 5.53825e-94 | 1.00429e-93 | 3.05358e-94 |
| our_gbm | catnorth | 1929 | (1056, 641, 23, 209) | (1055, 642, 23, 209) | 0.320373 | 0.320892 | 0.000000 | 3.00024e-158 | 3.00024e-158 | 1.55369e-158 |
| our_gbm | shu_c75 | 1929 | (1166, 531, 24, 208) | (1164, 533, 24, 208) | 0.262830 | 0.263867 | 0.000000 | 3.44176e-126 | 6.58751e-126 | 1.79807e-126 |
| our_fusion_argmax | catnorth | 1929 | (1069, 727, 10, 123) | (1068, 728, 10, 123) | 0.371695 | 0.372214 | 0.000000 | 1.74216e-200 | 1.74216e-200 | 8.83013e-201 |
| our_fusion_argmax | shu_c75 | 1929 | (1179, 617, 11, 122) | (1177, 619, 11, 122) | 0.314152 | 0.315189 | 0.000000 | 6.50665e-167 | 1.27865e-166 | 3.31095e-167 |

(`diff`·`mcnemar_p`의 앞 값은 저장된 읽기, `_literal`은 글자 그대로의 읽기. 정확 p 열의 `0.000000`은 `%.6f` 서식 때문이다.)

## 다른 도구의 재실행 (같은 깨끗한 트리 `b4814dd`, `unshare -n`, 새 폴더는 스크래치로 잠시 옮겨 두고 돌렸다)
| 도구 | 비교한 파일 | 같음 | 다름 |
|---|---|---|---|
| `score_m2.py` (대조) | 8 + `stdout` | 이 폴더와 8/8 + 같음 | 0 |
| `c10_score_arms.py` | 36 | 36 | 0 |
| `c13_score_arms.py` | 27 | 27 | 0 |
| `e1_e3_lists.py` (`--prereg-commit 5805c34`) | 7 | 7 | 0 |
| `our_side_experiments.py` | 12 | 12 | 0 |

`run_info.json`은 이름만 본다(커밋·시각이 실행마다 다르다). 다섯 도구 모두 종료 코드 0이고 `stderr` 0바이트다. 이 폴더의 표 8개는 이 재실행의 `score_m2.py` 출력과도 바이트까지 같다(같은 입력으로 두 번 돌려 같은 결과).

## 알려 둘 한계
- `_literal`은 사후 열이다: 사전 등록의 판정은 이 열로 바꾸지 않았고, 어느 읽기가 맞는지는 이 폴더가 정하지 않는다.
- mid-p는 정확 검정보다 작거나 같은 값이고 판정 열이 아니다(옆에 놓은 값).
- 이 폴더의 `run_info.json`은 `score_m2.py`가 쓴 것이다. `m2_prefix_check.py`는 결과 폴더를 쓰지 않으므로 그 실행 기록은 위 출력이다.
