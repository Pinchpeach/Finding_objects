# E7b 워크플로 밖 요청 장부

잠금 문서 `PREREG_E7B_RLESS_STAGE4_2026-12-10.md` §A3의 누적 1,400건에는 **워크플로 밖에서 나간 요청도 센다**(평가 세션 요청, 2026-12-10 18:30Z; 연구 방향 세션 18:29Z). 이 파일은 그런 요청을 한 건씩 적는 곳이고, 계획 도구 `benchmark/e7b_wave_plan.py`가 아래 기계가 읽는 블록의 합을 매번 누적에 더한다(손으로 옮겨 적은 숫자가 아니다). **새 항목은 사람이 알게 되는 즉시 여기에 더한다**; 항목을 지우거나 줄이는 일은 없다.

이 장부에는 **응답 값(상태 코드·본문·시간)을 적지 않는다.** 이 요청들은 진단도 판단 근거도 아니고, 값은 읽는 사람이 판단에 쓰지 않도록 두지 않는 것이 이 장부의 규칙이다(평가 세션 지시: 의도하지 않은 6건의 응답 값은 VizieR 진단이 끝나기 전에는 연구 방향 세션에도 전하지 않는다). 원본은 작업 세션이 따로 보관한다.

## 항목

### O1 — 평가 세션, 2026-12-10T15:40:35Z(명령 시작 시각, 평가 세션이 전한 값), 2건
* 누가: 평가 세션(`session_01UbDfvSkB4YcELWFzSuCWo3`). 워크플로 밖, 로그 없이 나갔다가 뒤에 평가 세션이 스스로 알려 왔다.
* 어디로: VizieR `vizier.cds.unistra.fr` 1건, `vizier.cfa.harvard.edu` 1건. 요청은 정확히 아래 두 개이고 질의 문자열은 없었다(평가 세션이 18:46Z 메시지로 정정해 전한 것): `GET https://vizier.cds.unistra.fr/viz-bin/VizieR`, `GET https://vizier.cfa.harvard.edu/viz-bin/VizieR`. `curl -s -o /dev/null -m 20`으로 미러마다 한 번씩 보냈다(응답 본문은 버렸다).
* 목적: 이 컨테이너가 미러에 닿는지 확인하는 것이었다(평가 세션이 전한 바).

### O2 — 작업 세션, 2026-12-10 18:27Z, 6건 (절차 이탈)
* 누가: 작업 세션(`session_01UbDfvQ5tQDkDSFH6AKgsJj`).
* 어디로: VizieR 미러 여섯 곳에 **한 건씩**(`vizier.cds.unistra.fr`, `vizier.cfa.harvard.edu`, `vizier.nao.ac.jp`, `vizier.iucaa.in`, `vizier.china-vo.org`, `vizier.idia.ac.za`). 요청: `GET /viz-bin/votable?-source=I/239/hip_main&-c=353.57611 -24.22222&-c.rm=5&-out.max=1`(히파르코스 본 목록, 반지름 5′, 최대 1행). 보조 도구 `e7b_vizier_diag.py`의 미러 확인 자식 프로세스를 손으로 시험하다가 나갔다.
* 원인: 요청을 막으려고 대문자 `HTTPS_PROXY`만 닫힌 포트로 돌렸는데, 이 컨테이너에는 소문자 `https_proxy`(에이전트 프록시)가 따로 있고 `requests`가 그것을 먼저 읽는다. 컨테이너가 VizieR 미러 일부에 **실제로 닿는다**는 점을 몰랐다.
* 조치: 곧 멈추고 평가 세션·연구 방향 세션에 알렸다(18:29Z 무렵). 이 6건은 **진단 상한(50건)과 합치지 않고** 별도 항목으로 누적에 센다. 응답은 어떤 판단에도 쓰지 않는다. 그 뒤 이 도구의 시험은 모두 **소켓 수준 차단 아래**에서만 자식 프로세스를 띄운다(차단이 안 되면 시험이 99로 끝난다). 요청을 보내는 실제 호출 경로는 워크플로에서만 돈다.
* 원본 보관: 작업 세션의 임시 폴더(`diag_try/m.json`, `m.jsonl`)에 두며 지우지 않는다.

## 기계가 읽는 부분

```json outside_requests
{
 "entries": [
  {"id": "O1", "when": "2026-12-10T15:40:35Z", "session": "evaluation", "requests": 2,
   "by_host": {"vizier.cds.unistra.fr": 1, "vizier.cfa.harvard.edu": 1},
   "summary": "GET https://<mirror>/viz-bin/VizieR with no query string, one per mirror, curl -s -o /dev/null -m 20, started 2026-12-10T15:40:35Z (as corrected by the evaluation session); purpose: check that the container reaches the mirrors"},
  {"id": "O2", "when": "2026-12-10T18:27Z", "session": "work", "requests": 6,
   "by_host": {"vizier.cds.unistra.fr": 1, "vizier.cfa.harvard.edu": 1, "vizier.nao.ac.jp": 1, "vizier.iucaa.in": 1, "vizier.china-vo.org": 1, "vizier.idia.ac.za": 1},
   "summary": "GET /viz-bin/votable?-source=I/239/hip_main&-c=353.57611 -24.22222&-c.rm=5&-out.max=1, one per mirror; procedure deviation while hand-testing the mirror-check child (lowercase https_proxy reached the mirrors)"}
 ],
 "total": 8
}
```
