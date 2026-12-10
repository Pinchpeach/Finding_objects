# E7b 0파: 영역별 요청 상한·시작 조건

잠금 문서 `PREREG_E7B_RLESS_STAGE4_2026-12-10.md` §A3의 규칙을 0파에 적용한 것이다(승인 커밋 `e155f7b3`, C\* = `d6de991dd12038608a70f648a085b163a998b7c3`). **새 규칙은 없다.** 값(분류 결과·라벨·G1/G2 수치)은 이 파일을 쓸 때 본 것이 없다.

| 영역 | 방식 | 호출(한 작업 안에서, 이 순서) | 영역 상한(모든 호출의 합) | 기대값 파일 |
|---|---|---|---|---|
| `bsgp_354m25` | A | `independent_truth_field.py truth` → `pipeline.py`(`V2_SKIP_COLLECTORS=ned`) → `pipeline.py --raw-dir`(분광·문헌 원자료를 뺀 블라인드 재분류) | 158 | `expected_effective/collect_A.json` |
| `bsgp_354m25` | B | `pipeline.py` 한 번(`V2_SKIP_COLLECTORS=blind`) | 105 | `expected_effective/collect_B.json` |

`pipeline.py` 호출은 모두 실행기 `benchmark/e7b_run_pipeline.py`를 거친다. **실행기는 계산 장치이며 잠금 규칙은 그대로다**: 값·수집 내용·라벨은 바꾸지 않고, 요청 계수기를 먼저 설치하고 `pipeline.py`의 `os._exit` 앞에서 그 요약 줄을 쓰기만 한다(성공한 호출에 줄이 없던 것, `--raw-dir` 재분류에 계수기가 없던 것을 고친다; 이유와 구조는 같은 폴더의 `README.md`). 코드 동일성 경로(C\*) 밖인 `v2/benchmark/`에 있다.

방식 A와 B는 **서로 다른 작업**(다른 러너, 빈 캐시)이다. 각 호출의 `V2_HTTP_CAP`은 `영역 상한 − (앞 호출들이 보낸 요청 수)`이고 1 미만이면 다음 호출을 돌리지 않는다. 각 호출 직전에 코드 동일성 검사기가 그 호출의 상한을 담은 기대값 파일로 먼저 돈다(틀리면 그 작업은 거기서 멈춘다).

워크플로의 작업은 체크아웃을 둘 만든다: `code/`(실행을 지시한 커밋, 전체 이력)와 `data/`(`validation-data`: `field.json`·앞 파 보고서·새 산출물). 산출물은 `data/`에서 커밋하고 가지 이름 `validation-data`로 push한다. `main`에서는 실행하지 않는다.

## 시작 조건 (§A3)

* 이 파의 상한 합: **158 + 105 = 263건**(최악). 앞선 파가 없어 잰 누적은 0이다. 조건 `263 ≤ 1,400 − 0`은 참이다.
* 누적 1,400건(천문 자료 서비스로 실제 나간 HTTP 요청)은 어떤 경우에도 넘기지 않는다. 0파 뒤 1파의 최악은 945건이며 `945 ≤ 1,400 − (0파에서 잰 누적)`일 때만 시작한다(0파 최악 기준으로 `945 ≤ 1,137`).
* **파는 자동으로 이어지지 않는다.** 워크플로는 `wave` 입력 하나만 받아 그 파만 시작하며(`e7b_wave_plan.py`), 1파는 별도 `wave_caps/wave1.md`(G2·0파 G1 사전 점검 `pass`, 잰 누적, 2·3파는 잰 값 × 1.2)가 커밋된 뒤에만 시작할 수 있다.

## 끝난 뒤 (값을 열기 전)

1. 두 방식 모두 `complete`인지(`collect_report.json`)와 요청 수를 보고한다(수집 상태이며 라벨 값이 아니다).
2. **0파 G1 사전 점검**: `bsgp_354m25` 방식 B의 새 `objects_blind` 표에서 G1a′·G1c·G1d를 `benchmark/e7b_g1_early.py`로 계산한다(허용 열만 읽는다; 라벨 열은 열지 않는다).
3. G2(방식 A와 B의 일치)는 두 표가 있어야 계산할 수 있으며 그 도구는 이 뒤에 쓴다.
4. 하나라도 떨어지면 1파를 시작하지 않고 연구방향 세션과 평가 세션에 알린다.

## 기계가 읽는 부분

```json wave_plan
{
 "wave": 0,
 "budget_total": 1400,
 "entries": [
  {"field": "bsgp_354m25", "method": "A", "cap": 158},
  {"field": "bsgp_354m25", "method": "B", "cap": 105}
 ],
 "sum_caps": 263
}
```
