# M2 채점 도구의 행 순서 의존성 점검 (2026-12-10) — 숫자만

질문: `score_m2.py`의 출력이 입력 표의 **행 순서**에 기대는가. 채점 결과(`../results_2026-12-10_m2_scored/`)가 순서가 우연히 정해준 것이 아님을 보이는 점검이다. 이 문서와 폴더의 표는 숫자만 담고 해석·판정은 적지 않았다(판정은 연구 방향 세션).

## 실행
- 깨끗한 트리 `9badb72`(`run_info.json`: `dirty` false)에서 한 번 돌렸고 종료 코드 0, 2026-12-10T14:17:24Z–14:18:39Z.
- 명령(저장소 루트):

```
python v2/benchmark/lowlat_qso/m2_order_check.py \
  --command v2/benchmark/lowlat_qso/results_2026-12-10_m2_scored/command.sh \
  --reference v2/benchmark/lowlat_qso/results_2026-12-10_m2_scored \
  --out v2/benchmark/lowlat_qso/results_2026-12-10_m2_order_check
```

- 입력: 채점 명령(`command.sh`)과 그 결과 폴더(`run_info.json`의 `inputs`에 SHA-256). 채점에 쓰인 입력 표는 이미 train 천체만 담은 표이고 test 분할의 행은 열지 않는다.

## 방법
도구가 `command.sh`를 그대로 되풀이하되 행이 있는 입력 표 **18개 전부**(manifest·truth·Gaia 특징·우리 라벨 + 소속 표 14개)의 데이터 행 순서를 바꾼 사본을 쓴다.
무작위 섞기 2회(시드 1, 2)와 역순 1회이고, 줄 단위로 섞어서 각 행은 바이트 그대로이며 머리글은 유지한다. 출력 8개 파일마다 SHA-256을 커밋된 결과와 비교한다.
검정·영역 JSON(`--tests`, `--coverage`)과 옵션은 바꾸지 않는다.

## 결과 (✔측정)
| 실행 | 종료 코드 | 같은 파일 | 다른 파일 |
|---|---|---|---|
| shuffle:1 | 0 | 8 | 없음 |
| shuffle:2 | 0 | 8 | 없음 |
| reverse:0 | 0 | 8 | 없음 |

세 순서 모두 출력 8개 파일(`m2_abstain`·`m2_agreement`·`m2_class_counts`·`m2_info`·`m2_missed_inputs`·`m2_paired`·`m2_rates`·`m2_tests`)이 커밋된 결과와 **바이트 동일**.
섞은 행 수: manifest·truth 각 9,999, Gaia 6,388, 우리 라벨과 소속 표 14개 각 5,848.

## 대조군 (점검이 실제로 걸릴 수 있다는 증거)
같은 섞인 입력(시드 1)에 `score_m2.py` 사본을 의도적으로 순서 의존으로 바꿔 돌렸다.

| 대조군 | 바꾼 것 | 달라진 출력 | 필수 | 검출 |
|---|---|---|---|---|
| `pos_membership` | 소속 표를 id가 아니라 표 순서(위치)로 붙임 | `m2_missed_inputs`·`m2_paired`·`m2_rates`·`m2_tests` (4개) | 예 | 예 |
| `pos_label` | 우리 라벨을 위치로 붙임 | `m2_paired`·`m2_rates`·`m2_tests` (3개) | 예 | 예 |
| `no_sort` | `build_frame`의 `sort_values("benchmark_id")` 삭제 | 없음 | 아니오 | 아니오 |

`no_sort`가 달라지지 않은 것은 모든 붙이기가 id 키라서 정렬이 방어용이기 때문이다. 이 점검으로는 그 정렬의 있고 없음을 가를 수 없다(보고만, 요구하지 않음).
필수 대조군 둘이 모두 걸렸으므로 "동일했다"가 "점검이 못 걸러서 동일했다"가 아니다.

## 이 점검이 말하지 않는 것 (✗미시험)
- 소속 표를 만드는 단계(`list_membership.py`)를 실제 목록으로 다시 돌려 행 순서를 바꾸는 점검은 하지 않았다(목록 원본 FITS는 보관하지 않았고 SHA-256·md5만 있다). 그 단계의 순서 무관은 단위 시험(동점은 목록 행 번호로 가름)에만 고정돼 있다.
- 우리 라벨을 만드는 파이프라인(`make_our_label.py`)의 행 순서 의존성은 다시 돌리지 않았다.
- 검정·영역 JSON의 항목 순서와 명령 옵션의 순서는 바꾸지 않았다.

## 파일
- `order_check.json`: 실행·대조군별 같은/다른/누락 파일, 섞은 행 수, 명령과 기준 출력의 SHA-256, 판정(`order_independent_on_these_runs` true, `required_controls_detected` true).
- `order_check.csv`: 실행 × 파일의 동일 여부 표.
- `run_info.json`: 커밋·dirty·입력 SHA-256·유효 설정.
