# 오프라인 end-to-end 점검 (E7b 0파 장치, 2026-12-10)

`run_all.sh OUTDIR`는 드라이버 `v2/benchmark/e7b_collect.py`를 **실제 실행기·실제 `pipeline.py`·실제 `throttle`·실제 신원 검사기·실제 라벨표 도구**로 끝까지 돌린다. 호출마다 네트워크 없는 네임스페이스(`unshare -rn`)라서 외부로 나가는 요청은 0건이다.
요청 수는 실제 `throttle`이 `Session.send`에서 센 값이다(연결이 실패해도 센다). 이 점검은 **0파를 대신하지 않는다**: 네트워크로 수집이 끝까지 성공하는 경로는 여기서 돌 수 없고(상한에 닿는 경로까지만 실제), 0파가 그 첫 실측이다.

실행: 깨끗한 트리에서 `bash v2/benchmark/e7b_offline_e2e/run_all.sh /tmp/e7b_e2e` (신원 검사가 C*의 조상 여부와 작업 트리의 깨끗함을 본다; OUTDIR은 새 폴더여야 한다; Linux, `unshare -rn` 필요; 약 7분, 대부분 `A_real`).

| 경로 | shim | 기대하는 끝 |
|---|---|---|
| `B_real` | 없음 | 상한 105에서 멈춤: 호출 종료 87, 요약 줄 1개(`summary_line`, `stopped` true), 영역 incomplete |
| `B_skipall` | 모든 수집기를 건너뛰게 하는 래퍼(실제 `pipeline.py`) | 실제 파이프라인이 빈 raw에서 예외: 종료 1, 줄 1개(요청 1), incomplete |
| `B_complete` | 수집 호출만 `v2/rawdata` 복사로 대신 | 종료 0, 수집 줄 1개 + 라벨표 줄 1개(상한 1), 요청 0, complete |
| `A_complete` | 진실 원뿔 호출(빈 폴더)과 수집 호출만 대신; 재실행(`--raw-dir`)과 라벨표는 실제 | truth·collect·blind_rerun·라벨표 줄 각 1개, 요청 0, complete |
| `A_real` | 없음 | truth(요청 66, 정상 종료) + collect(남은 상한 92에서 멈춤, 종료 87), 합계 158 = 상한, incomplete |

shim은 `shim/`에 있고 각 파일 머리 주석에 무엇을 대신하는지 적었다(네트워크가 필요한 호출만 대신하고, 분류·종료 경로·실행기·신원 검사·재실행은 실제다). `field.json` 두 개는 **시험용 자리표시**이다: `field.json`은 G2 영역 `bsgp_354m25`의 중심·반경(RA 353.67, Dec −24.66, 12′)이고 `n_objects`는 자리표시이며, validation-data의 저장본이 아니다. `field_raw.json`은 `v2/rawdata`의 좌표다.

2026-12-10 `c755d77`에서의 결과(요청 수와 종료 코드; 작업 보고서 `WORK_REPORT_2026-12-10_m2.md` §3.12): `B_real` 105·87, `B_skipall` 1·1, `B_complete` 0·0, `A_complete` 0·0, `A_real` 66+92=158·87.
