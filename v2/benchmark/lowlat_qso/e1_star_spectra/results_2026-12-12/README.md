# E1 별 분광 확인 — 조회 3건과 측정 (2026-12-12): 숫자만, 해석은 연구 방향 세션·평가 세션

`PREREG_E1_STAR_SPECTRA_2026-12-12.md`(5판, 잠금 사본 `4e29b07`)의 §3 요청 3건을 평가 세션 확인(03:48Z) 뒤에 컨테이너에서 보내고, §4–5의 측정을 요청 없이 돌린 기록이다. 도구는 `fetch_spectra.py`·`measure_spectra.py`(커밋 `47131cc`), 실행 트리는 `dd45841`(`dirty` false). 이 폴더는 판정·해석을 적지 않는다.

## 요청 (SDSS 호스트 둘만, 세어진 요청 3건 / 상한 3건)
| # | 무엇 | 경로 | 상태 | 바이트 | 시간(초) |
|---|---|---|---|---|---|
| 1 | SKY000187 7166-56602-109 lite FITS | DR17 `data.sdss.org/sas/dr17/…/v5_13_2/spectra/lite/7166/` | 200, 리다이렉트 0 | 218,880 | 2.628 |
| 2 | SKY002168 9139-58038-378 lite FITS | DR17 `…/lite/9139/` | 200, 리다이렉트 0 | 216,000 | 1.512 |
| 3 | SpecObjAll 두 상자 질의(`SELECT *`) | `skyserver.sdss.org/dr18/…/SqlSearch` | 200, 리다이렉트 0 | 166,004 | 0.381 |
- 모두 첫 시도에서 성공했다(404·DR18 대체 경로·재시도·프록시 거부 없음, 종료 코드 3 없음).
- 요청 1은 `--max-new 1`로 먼저 보냈고(종료 코드 5 = 도구의 정상 멈춤), 장부를 확인한 뒤 같은 `--out`으로 요청 2·3을 이어서 보냈다(종료 코드 0). **같은 `--out`이라 첫 호출의 `run_info.json`은 둘째 호출의 것으로 덮어써졌다.** 이 폴더의 `fetch_run_info.json`은 둘째 호출(04:23:10Z–04:23:12Z)의 것이고, 첫 호출(04:22:57Z–04:23:00Z)은 `requests.jsonl`의 `attempt 1`(`t_start`)과 `fetch_stdout_request1.txt`에 남아 있다.
- `fetch_run_info.json`의 `argv`의 `--out`은 저장소 밖 폴더다(FITS를 저장소 밖에 두기 위해).
- 두 FITS의 헤더(HDU2)는 truth의 plate·mjd·fiberid·run2d·class·subclass와 같다(`measurements.json`의 `header_vs_truth`가 두 객체 모두 빈 목록).

## 측정 결과 (`verdicts.csv`, 요청 0건)
| 천체 | truth class/subclass | 읽는 말 | 선군 | 넓은 선 쌍 | QSO 분광 | 전체 S/N |
|---|---|---|---|---|---|---|
| SKY000187 | STAR / CalciumWD | 분광으로 가릴 수 없음 | 검출 | 판단 불가 | 없음 | 5.37 |
| SKY002168 | STAR / A4V | 별 분류가 분광으로 뒷받침됨 | 검출 | 없음 | 없음 | 4.54 |
- SKY000187: 선군 CaK W/σ 3.74·CaH 5.62(둘 다 검출, 2개 필요), 넓은 선 쌍 k = 5(하나의 z로 설명되지 않음), 상자 안 SpecObjAll 행 1(자기 자신, STAR/CalciumWD), QSO 분류 행 0.
- SKY002168: 선군 Hδ 5.27·Hγ 4.03·Hβ 3.18 검출·Hα 미검출(2개 필요), 넓은 선 쌍 k = 0, 상자 안 행 1(자기 자신, STAR/A4V), QSO 분류 행 0.
- 자세한 수치(선별 W·σ·검출, 방출 창 봉우리, 보조 변형, 파일 머리글 값)는 `measurements.json`에 있다.

## 파일 (SHA-256은 각 파일의 `sha256sum`)
| 파일 | 내용 |
|---|---|
| `requests.jsonl` | 요청 장부(3줄) |
| `fetch_run_info.json` | 조회 run_info(둘째 호출) |
| `fetch_stdout_request1.txt`, `fetch_stdout_requests2_3.txt` | 조회 두 호출의 표준 출력 |
| `specobjall_boxes.csv` | 요청 3의 답 원본(`#Table1` 줄 + 열 머리글 + 데이터 2행) |
| `measurements.json`, `verdicts.csv`, `measure_run_info.json`, `measure_stdout.txt` | 측정 출력 |
| `fits_files.csv` | 받은 FITS의 크기·SHA-256 |
| `fits/spec-7166-56602-0109.fits`, `fits/spec-9139-58038-0378.fits` | 요청 1·2로 받은 lite FITS 원본(218,880 B + 216,000 B = 약 0.43 MB). 2026-12-13에 사용자 결정("Fits 파일은 저장해둬", 작업 세션에 직접 확인)으로 커밋했다 |
| `command.sh` | 실행한 명령(경로 두 곳은 자리표시) |
- **FITS 커밋 경위(2026-12-13)**: 조회 당시(2026-12-12)에는 FITS를 저장소 밖 폴더에 두고 크기·SHA-256만 커밋했다(위 요청 절). 사용자가 2026-12-13에 저장을 정해, 그 폴더의 파일을 **바이트 그대로 복사**해 `fits/`에 넣었다. **다시 받지 않았다**(새 요청 0건): 복사본의 크기와 SHA-256이 `fits_files.csv`와 같음을 커밋 전에 확인했고, `Preprocess/tests/test_e1_committed_fits.py`가 같은 점검을 매번 한다. `measure_spectra.py`의 측정 출력(`measurements.json` 등)은 이 파일들로 만든 것이며 다시 계산하지 않았다.
