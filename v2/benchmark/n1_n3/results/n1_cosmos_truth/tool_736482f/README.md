# N1 COSMOS 정답 짝 측정: 도구 점검 결과 (값 전, 2026-12-21)

커밋 `736482f`의 도구(`n1_cosmos_lib.py`, `n1_cosmos_truth.py`)에 대한 값 없는 점검 결과다. **이 폴더에는 정답 짝 값(정답·오답·모름·p)이 없다.**

- `mutation_check_result.json`(+ `.run_info.json`): 변이 시험. 176개 중 175개를 시험이 잡았고, 1개(T05)는 결과가 같을 수밖에 없는 변경이라 사유를 적었다. 살아남은 것 0, 적용 안 된 것 0. 체크아웃의 도구 파일은 시작·끝 SHA-256이 같다.
- `identity_check/identity_check.json`(+ `run_info.json`): `deep_cosmos_1` … `9`에서 `unshare -n`으로 돌린 동일성 점검. 영역마다 단계 1을 두 번 돌려 표가 같은지, 앵커 행·위치, 규칙 행과 `m_rows`의 동일성, 플럭스 파일과 매니페스트의 일치, 요청 0건, 합성 정답으로 판정 경로의 구조 불변식을 확인한다. COSMOS2020의 광원은 어떤 개수에도 들어가지 않는다. `fields[]`에는 영역별 앵커 수와 단계 1 짝 수(판정 없음)가 들어 있다.
- `inputs/`: 플럭스 표(행 수·SHA-256), 워크플로 산출물 id와 zip SHA-256(실행 46556110303, 1–9만), 원시 묶음 tar의 SHA-256과 git blob(`validation-data` 가지 `deep_cosmos1/45325505343/`).

도구가 정의를 읽는 방식: `../../OPERATIONAL_DEFINITIONS_N1_COSMOS.md`.
