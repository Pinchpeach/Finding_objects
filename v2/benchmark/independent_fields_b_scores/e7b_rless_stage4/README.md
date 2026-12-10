# E7b 새 수집: 도구와 실행 구조 (0파 준비, 실행 전)

잠금 문서는 `PREREG_E7B_RLESS_STAGE4_2026-12-10.md`(승인 커밋 `e155f7b3`, C\* = `d6de991dd12038608a70f648a085b163a998b7c3`)이다. 이 문서는 잠금 규칙을 바꾸지 않는다. 수집 도구가 규칙을 어떻게 기계로 지키는지, 그 구조를 적는다. 새 수집은 아직 0건이다(요청 0).

## 도구

| 파일 | 하는 일 |
|---|---|
| `v2/benchmark/e7b_wave_plan.py` | `wave_caps/wave<N>.md`를 잠금·앞 파의 보고서와 대조해 그 파를 시작해도 되는지 판단한다(누적 1,400건 이내). 파 하나만 시작하며 다음 파를 시작하지 않는다. |
| `v2/benchmark/e7b_collect.py` | 영역 하나를 방식 A 또는 B로 수집한다. 영역 상한 하나를 모든 호출이 나눠 쓰고, 호출 직전마다 코드 동일성 검사기를 돌리며, 요청 수를 요약 줄에서 센다. |
| `v2/benchmark/e7b_run_pipeline.py` | **실행기.** `pipeline.py`를 요청 계수기를 먼저 설치한 채로 돌리고, 끝나기 전에 계수기의 요약 줄을 쓴다(아래). |
| `v2/benchmark/e7b_code_identity.py` | 이 체크아웃의 코드가 C\*인지 검사한다(다르면 종료 코드 1). |
| `v2/benchmark/e7b_g1_early.py` | 0파 G1 사전 점검(허용 열만 읽는다). |
| `.github/workflows/v2_e7b_stage4.yml` | 위를 한 파씩 돌리는 워크플로(수동 실행만). |

## 실행기는 계산 장치이며 잠금 규칙은 그대로

실행기는 분류 값·수집 내용·라벨에 영향을 주는 어떤 것도 바꾸지 않는다. 바꾸는 것은 **요청 계수기가 언제 설치되고 언제 요약 줄을 쓰는가** 하나뿐이다. 그래서 코드 동일성 경로(`e7b_code_identity.PATHSPEC`: `v2/pipeline.py`, `v2/*.py`, `Preprocess`, `Classifier`, `Get_data`, `reference_objects`, `rawdata`, 고정 의존성) 밖인 `v2/benchmark/`에 있다. 잠금 규칙(영역 상한 하나, 호출마다 남은 상한, 요약 줄이 없는 호출은 상한만큼으로 센다, 하나라도 상한·실패에 걸리면 그 영역은 불완전)은 그대로다.

왜 필요한가(평가 세션이 코드를 읽고 확인한 두 사실, 커밋 `f23f6b08` 검토):

1. `pipeline.py`는 `main(); exit_now(0)`로 끝나고 `exit_now`는 `os._exit`다. `throttle.install()`이 등록한 종료 때 요약 줄 쓰기(`atexit`)는 **성공한 실행에서는 돌지 않는다.** 그래서 성공한 호출에 요약 줄이 없었고, 드라이버는 규칙대로 그 호출을 상한만큼으로 세어 영역을 불완전으로 처리했을 것이다.
2. 방식 A의 세 번째 호출(`pipeline.py --raw-dir`)은 컨트롤러를 가져오지 않으므로 `throttle.install()`이 한 번도 불리지 않았다(대기·상한·요약 줄 없음).

실행기가 하는 일은 순서대로 세 가지다. (1) `throttle.install()`을 먼저 부른다(멱등: 컨트롤러가 다시 불러도 같은 모듈을 찾고 한 겹 더 감싸지 않는다). (2) `pipeline.py`를 `__main__`이 아닌 이름으로 `runpy`로 읽고(파일 끝의 `main(); exit_now(0)`은 돌지 않음), `sys.argv`·`sys.path[0]`을 `python pipeline.py ARGS`와 같게 둔 채 그 파일의 `main()`을 부른다. (3) 돌아오면 `throttle._cap_write_summary()`로 줄을 쓰고 그 파일의 `exit_now(0)`을 부른다.

그 밖의 끝남은 계수기 원래 동작 그대로다: 예외·`SystemExit`는 정상 종료라 종료 때 훅이 줄 하나를 쓰고, 상한에 닿으면 `_cap_stop`이 자기 줄을 쓰고 `os._exit(87)`한다(두 번 쓰지 않는다). 어느 끝남에서도 이 프로세스의 줄은 하나이며, 없는 것은 프로세스가 죽임을 당한 경우뿐이다(그러면 드라이버가 상한만큼으로 센다).

방식 A의 진실 호출(`independent_truth_field.py truth`)은 실행기를 거치지 않는다. 그 도구는 가져올 때 스스로 `throttle.install()`을 부르고 정상 종료하므로 종료 훅이 줄을 쓴다.

## 오프라인 산출물이 오프라인임을 확인한다

`independent_truth_field.py compact`(라벨 표)는 요청을 보내지 않아야 한다. 드라이버는 이 호출에 `V2_HTTP_CAP=1`, 자기 상한 파일, 모든 프록시 변수를 닫힌 지역 포트(`127.0.0.1:9`)로 돌린 환경을 주고, 그 호출의 요약 줄이 `sent == 0`인지 읽는다. 줄이 없거나 0이 아니면 그 영역은 불완전이다(보낸 것은 그 수만큼 누적에 넣는다). 자기 시간 제한은 `--compact-timeout-minutes`(기본 20분)다.

## 코드와 데이터는 체크아웃이 둘이다

`validation-data` 가지에는 C\*가 조상으로 없고 위 도구도 없다. 코드 가지에는 `field.json`이 없다. 어느 한쪽만으로는 파를 돌릴 수 없다(평가 세션이 시험 병합으로 확인: 충돌 경로 293개). 그래서 워크플로의 모든 작업은 같은 두 폴더를 만든다.

* `code/` = 실행을 지시한 커밋(전체 이력: C\*가 조상이어야 한다). 드라이버·실행기·계획기·파 파일·기대값 파일이 여기 있다.
* `data/` = `validation-data`. 저장된 `field.json`, 앞 파의 보고서, 새 수집 산출물이 여기에만 있다. 산출물의 커밋·push는 여기서, **가지 이름을 `validation-data`로 적어서** 한다(실행을 지시한 가지가 아니다).

두 폴더는 나란히 있어서 동일성 검사의 `git status`가 `data/`에 쓴 것에 오염되지 않는다. `main`에서의 실행은 계속 거부한다(수집 산출물은 main에 가지 않는다). 계획기의 행렬은 `field_json`·`out`을 `data/` 기준, `expected`를 `code/` 기준 상대 경로로 준다.

## 알아 둘 점

* **방식 A 진실 원뿔 중심.** 저장된 워크플로(`v2_independent_truth_b.yml` 280행)는 진실 원뿔을 영역 표(`RA0/DEC0`)의 중심에서 받은 뒤 `centre`로 중심을 다시 잡았다. 이 도구는 `field.json`의 중심(이미 다시 잡은 값)에서 받는다. 요청 수에만 영향을 주며 분류 입력은 같다.
* **작업 가지의 `independent_truth_field.py`는 `validation-data`의 것과 다르다.** 작업 가지판(git blob `703afc6f`)의 `compact` 단계는 `prior_*`·`p_*` 열을 더 쓴다(평가 세션이 `validation-data` 판을 blob `4d84b295`로 전한 것). 어느 판으로 산출물을 만들었는지 `collect_report.json`의 `tool_files`(드라이버·실행기·`pipeline.py`·진실 도구·동일성 검사기의 git blob과 SHA-256)에 남는다.
* 드라이버는 요청 수와 상태만 출력한다. 파이프라인 자기 출력(클래스 개수가 들어 있다)은 러너의 파일로 가고 올리지 않는다.

## 불완전 영역이 남기는 수집기 진단 (0파 뒤 보강)

**무엇이 빠져 있었나.** 0파 방식 B에서 수집기 9개(twomass, allwise, nvss, tgss, vlass, xmm, chandra, ztf_periodic, galaxy_zoo_desi)가 `error`로 끝났는데, 저장된 것은 `incomplete.json`의 `collectors_failed`(`{이름: "error"}`)뿐이다. 오류 문구, 걸린 시간, 행 수, 나머지 수집기의 상태가 없어서 VizieR 쪽 장애인지 우리 쪽 문제(제약된 astroquery, 미러 순환, 질의 형식)인지 가를 수 없다.

**왜 그랬나(우리 쪽 설계 누락, 사실만).** (1) 드라이버는 `pipeline.py`의 출력을 실행기 VM의 `--scratch/logs/<호출>.log`에만 쓰고 올리지 않았다. 그 출력에 분류기의 클래스 개수(`primary classes {...}` 같은 줄)가 들어 있기 때문이다(위 "알아 둘 점"). 올리지 않는 것은 맞지만, 같은 출력에서 클래스와 무관한 부분(수집기 결과 줄·예외)만 가려 올리는 길을 만들지 않았다. (2) 컨트롤러가 쓰는 `collection_summary_*.csv`에는 오류 문구(`error`)와 `elapsed_seconds` 열이 있는데, 드라이버의 `collector_failures()`는 이름과 상태만 읽고 나머지 열을 버렸고 CSV도 올리지 않았다(완전한 영역에서만 복사했다). (3) 잠금 규칙은 "error·timeout이면 불완전" 하나뿐이어서 상태만으로 규칙이 돌아갔고, 실패한 뒤 원인을 봐야 한다는 필요를 설계 때 따져 보지 않았다. 이 세 가지가 겹쳐 원인 정보가 어디에도 남지 않았다.

**0파 방식 B의 오류 문구는 복원할 수 없다.** 저장된 산출물(`incomplete.json`, `code_identity_job.json`, 요청 수 줄)에는 수집기 이름과 `error`라는 단어, 호스트별 요청 수만 있다. 오류 문구가 있던 실행기의 작업 폴더는 job이 끝나면서 버려졌고, 새 수집은 잠금과 ES의 지시로 하지 않는다. 호스트별 요청 수(B: cds 12, cfa 21, china-vo 9, idia 9, iucaa 9, nao 9)에서 읽은 것은 **추정**이다: 실패한 수집기 9개가 VizieR 미러 여섯을 한 번씩 시도한 모양이다(꼬리 네 미러가 정확히 9씩). 이 추정은 오류 문구가 아니며 원인을 말해 주지 않는다.

**보강한 것(`e7b_collect.py`, 이 보강 이후의 호출부터).** 수집 호출이 어떻게 끝났든(성공, 수집기 오류, 시간 초과, 상한에서 멈춤) 수집 호출 바로 뒤에 한 번 읽는다.

* `collectors`: 컨트롤러 CSV의 **모든 행**(ok·empty 포함)을 파일 순서대로 `incomplete.json`과 `collect_report.json` 둘 다에 담는다. 키는 `collector, status, rows, elapsed_seconds, cache, error, error_chars, file`뿐이다. `error`는 앞 500자, `error_chars`는 원래 길이다. 클래스·라벨 열은 읽지 않는다.
* `collection_summary`: 찾은 파일(`files`), 읽지 못한 파일(`unreadable`), 허용 열 밖의 열 이름(`unexpected_columns`), 어느 호출이었는지(`call`, `call_exit_code`, `call_timed_out`), CSV 복사 결과(`copy`)를 적는다.
* `collection_summary.csv`: 컨트롤러가 쓴 CSV를 **바이트 그대로**(오류 문구를 자르지 않고) 완전한 영역과 불완전 영역 모두에 복사한다. 헤더가 컨트롤러의 열(`collector, status, rows, elapsed_seconds, cache, error, output_file`) 안일 때만 복사하고, 그 밖의 열이 있으면 복사하지 않고 열 이름을 `unexpected_columns`와 `copy.why`에 적는다(값은 어디에도 옮기지 않는다).
* **한계: 상한에서 멈춘 호출에는 CSV가 없다.** 컨트롤러는 수집이 끝날 때 CSV를 쓰는데 상한 도달은 `os._exit(87)`로 그 전에 끝난다(시간 초과로 죽인 호출도 같다). 이때 `collectors`는 빈 목록, `collection_summary.found`는 false이고 `limitation`에 이 사실이 적힌다. 대신 `collector_log_lines.txt`에 그 호출 로그에서 (a) 수집기 결과 줄(`[이름] ok|empty|error|timeout|outside_footprint: ...`), (b) `[preload]` 줄, (c) 트레이스백의 마지막 줄(`모듈.예외클래스: 메시지`)만 남긴다. 앞쪽 200줄, 줄당 500자까지이며 `log_supplement`에 남긴 줄 수·맞은 줄 수·버린 줄 수·한도가 적힌다. 분류·클래스를 가리키는 줄(`primary class`, `classification`, `p_qso`, `prior_`, `lsgbm`, `class counts`, 대문자 `QSO`·`GALAXY`·`STAR`로 시작하는 낱말: QSOs, STARTUP, GALAXIES 포함)은 위 규칙에 맞아도 버리고 `denied`에 센다(줄을 잘못 버리는 쪽으로 기운 규칙이다). 로그의 그 밖의 줄은 읽어 내지 않는다. 이 필터는 시험이 고정한다(규칙 표 시험, 클래스 개수 줄이 섞이지 않는지).
* 진단을 쓰다 실패하면 `diagnostics_error`에 적고 `incomplete.json`은 그대로 쓴다(진단 실패가 불완전 사실을 가리지 않는다). 영역이 수집 호출에 닿기 전에 멈춘 경우(진실 호출 실패, 동일성 검사 실패)에는 진단이 없다.

**알아 둘 점(한계).** 수집기 행의 `error`와 CSV 복사본의 `error` 열은 컨트롤러가 쓴 수집기 예외 문구 그대로다(보고서는 500자까지). 위의 금지 규칙은 **로그 줄에만** 적용하고 `error` 문구에는 적용하지 않는다: 문구를 걸러 내면 원인을 지우게 되기 때문이다. 수집기 예외 문구가 천체의 클래스 값을 담을 길은 (분광 수집기가 켜진 방식 A의 수집 호출에서 값 해석 예외 문구에 값이 찍히는 경우 등) 이론상 있으나, 이름·행 수·시간·오류 문구 열 어디에도 천체 식별자와 클래스가 함께 가는 열은 없다.

잠금 규칙(영역 상한, 호출마다 남은 상한, 불완전 판정, 요청 수 세기)은 바꾸지 않았다. 이 보강은 요청을 보내지 않는다.

**트레이스백 마지막 줄 규칙의 보강(평가 세션 지적, 2026-12-10 18:19Z).** 규칙의 두 번째 모양을 더했다: 이름에 `error`·`exception`·`timeout` 같은 낱말이 없어도 **`exceptions.`라는 이름의 패키지를 지나는 점 경로**(예: `astropy.io.votable.exceptions.E19: File does not appear to be a VOTABLE`, VizieR가 표 아닌 답을 줄 때 `astropy`가 내는 마지막 줄)는 예외 줄로 읽는다(`(?:\w+\.)+exceptions\.\w+`, 소문자만). 이 줄이 빠지면 "표가 아닌 답"이 로그 보충에서 사라져 0파의 오류 원인을 가르는 데 필요한 줄을 잃기 때문이다. 분류·클래스를 가리키는 줄은 이 모양도 똑같이 버린다(`LOG_DENIED`).

**`error` 문구에는 금지 규칙을 적용하지 않는다는 판단(평가 세션 수락, 같은 시각).** 위 "알아 둘 점(한계)"에 적은 대로, 금지 규칙은 로그 줄에만 걸고 수집기 `error` 문구(보고서 500자·CSV 복사본)에는 걸지 않는다. 문구를 걸러 내면 오류 원인을 지우게 되고, 이 문구가 천체의 클래스를 천체 식별자와 함께 나를 열이 없기 때문이다. **아직 모르는 것:** 이 로그 규칙은 컨트롤러의 출력 문장과 합성 줄로만 시험했고 실제 실행의 출력과는 아직 맞춰 보지 않았다. VizieR 진단이 끝난 뒤 그 실제 로그로 한 번 비교하는 시험을 더한다(평가 세션 요청).

## 덧붙임 안 1(ADDENDUM1)의 출처와 바이트 확인
`ADDENDUM1_E7B_RLESS_STAGE4_2026-12-10.md`는 연구 방향 세션이 확정한 덧붙임 안 1의 문안이다. 작업 세션은 **한 글자도 바꾸지 않고 옮겼다**(머리말·해시·주석을 파일 안에 더하지 않았다: 더하면 바이트가 달라진다. 출처 기록은 이 README에만 둔다).

* 출처: 연구 방향 세션 가지 `ccr-f5e362a7-736icf`의 커밋 `e592471`, 파일 `v2/PREREG_DRAFT_E7B_RLESS_STAGE4_2026-12-10.md`(blob `92afdf48…`, 전체 SHA-256 `f728b6c180408a0c2912bf27394ed53b31b326171a18f395f766d5a42eac7814`, 93줄).
* 옮긴 범위: 그 파일의 **80–93줄**(`## 7. 덧붙임 안 1: 0파가 불완전으로 끝난 경우` 부터 끝까지, 14줄, 4,806바이트). 앞의 §0–§6은 초안 3판 본문이며 이 덧붙임이 아니다. 문서 머리 §7 자체가 "작업 세션이 잠금 폴더에 ADDENDUM으로 옮기고 평가 세션이 확인한 뒤에 효력이 있다"고 적은 그 절이라 그 절만 옮겼다.
* 옮긴 파일의 SHA-256: `507800f4ca4cb7ecd054e18511b187b1c55535bf4e82f57b2b161f017020a7c0`.
* 확인 방법(결과가 위 해시와 같고 `cmp`가 말없이 끝나야 한다):

      git show e592471:v2/PREREG_DRAFT_E7B_RLESS_STAGE4_2026-12-10.md | sed -n '80,93p' | sha256sum
      git show e592471:v2/PREREG_DRAFT_E7B_RLESS_STAGE4_2026-12-10.md | sed -n '80,93p' | cmp - v2/benchmark/independent_fields_b_scores/e7b_rless_stage4/ADDENDUM1_E7B_RLESS_STAGE4_2026-12-10.md

이 파일은 평가 세션이 확인하기 전에는 효력이 없다. 이 옮김은 판정 규칙·문턱·예측·관문을 바꾸지 않고(덧붙임 자체가 그렇게 적었다) 코드 식별 경로 밖이다.

## 덧붙임 안 2(ADDENDUM2)의 출처와 바이트 확인
`ADDENDUM2_E7B_RLESS_STAGE4_2026-12-10.md`는 연구 방향 세션이 확정한 덧붙임 안 2(VizieR 진단 실행과 그 뒤의 갈림, 2판)의 문안이다. 덧붙임 안 1과 같은 방식으로 **한 글자도 바꾸지 않고 옮겼다**(머리말·해시·주석을 파일 안에 더하지 않았다. 출처 기록은 이 README에만 둔다).

* 출처: 연구 방향 세션 가지 `ccr-f5e362a7-736icf`의 커밋 `aabad178`(`aabad17…`), 파일 `v2/PREREG_DRAFT_E7B_RLESS_STAGE4_2026-12-10.md`(blob `ccb8511d…`, 전체 SHA-256 `49bce79daaa3ebbf31d588a7271733dd773758c11e6a731c20cc11b532553b5b`, 138줄, 29,282바이트).
* 옮긴 범위: 그 파일의 **95–138줄**(`## 8. 덧붙임 안 2: VizieR 진단 실행과 그 뒤의 갈림` 부터 끝까지, 44줄, 6,828바이트). 앞의 §0–§7은 초안 본문과 덧붙임 안 1(별도 파일)이다.
* 옮긴 파일의 SHA-256: `13d2ec4ec7a1d28810e5a8edf2d468ab0db30952b9e3e3ac8bc569446bad9806` (평가 세션이 전해 준 값과 같다).
* 확인 방법(결과가 위 해시와 같고 `cmp`가 말없이 끝나야 한다):

      git show aabad178:v2/PREREG_DRAFT_E7B_RLESS_STAGE4_2026-12-10.md | sed -n '95,138p' | sha256sum
      git show aabad178:v2/PREREG_DRAFT_E7B_RLESS_STAGE4_2026-12-10.md | sed -n '95,138p' | cmp - v2/benchmark/independent_fields_b_scores/e7b_rless_stage4/ADDENDUM2_E7B_RLESS_STAGE4_2026-12-10.md

이 파일은 평가 세션이 확인하기 전에는 효력이 없다. 이 옮김은 판정 규칙·문턱·예측·관문을 바꾸지 않고(덧붙임 자체가 그렇게 적었다) 코드 식별 경로 밖이다. 이 옮김은 요청을 보내지 않았다.

## 워크플로 밖 요청 장부(`outside_workflow_requests.md`)와 계획 도구의 합산
**무엇.** 누적 1,400건에는 워크플로 밖에서 나간 요청도 센다(평가 세션·연구 방향 세션, 2026-12-10). 파일 `outside_workflow_requests.md`에 한 건씩(언제·누가·호스트별 몇 건·무슨 요청) 적고, `benchmark/e7b_wave_plan.py`가 그 기계가 읽는 블록의 합을 `measured`에 더한다. 지금은 두 항목이다: O1(평가 세션, 15:40Z 무렵, 2건)과 O2(작업 세션, 18:27Z, 6건; 절차 이탈) = **8건**, 0파 측정 240건을 더하면 **248건**이다. 진단 실행이 보낸 요청(`diag_report.json`의 `sent_total`)도 같은 식으로 더한다.

**왜 이렇게 짰나.**
* *계획 도구가 합산한다*(손으로 적은 누적이 아니라): 이 숫자가 틀리면 상한 1,400을 넘길 수 있는 유일한 곳이 파 시작 판정이다. 잠금의 "잰 값만 쓴다" 원칙(`wave<N>`의 보고서만 읽는다)을 그대로 확장해, 장부 파일과 진단 보고서도 **읽어서** 더한다. 대안으로 8건을 `wave_caps/wave0.md`의 `measured`에 적어 넣는 방법은 그 파일이 "계획"이고 숫자가 손으로 적히는 자리라서 버렸다.
* *파일이 없거나 읽히지 않으면 멈춘다*: 세지 못한 요청을 0으로 치지 않는다. 항목 키는 모두 검사하고(오타·빠진 키는 오류), 호스트별 합이 `requests`와, 항목 합이 `total`과 다르면 멈춘다(반쯤 고친 항목이 누적을 조용히 줄이지 못하게).
* *진단 폴더는 `--out-root` 옆의 `e7b_diag/`를 기본으로 본다*: 워크플로(`v2_e7b_stage4.yml`, 평가 세션이 확인한 고정 파일)에 새 인자를 더하지 않으려는 선택이다. 보고서(`diag_report.json`)가 없는 진단 폴더는 파 보고서가 없는 앞선 파와 같이 계획을 멈춘다(그 실행이 보낸 요청을 셀 수 없다).
* *응답 값을 적지 않는다*: O2의 6건은 진단이 끝나기 전에는 판단에 쓰지 않는다는 지시(평가 세션 18:30Z) 때문이다. 시험(`test_the_real_outside_ledger_holds_no_response_values`)이 상태 코드·예외 이름이 장부에 들어가는 것을 막는다.

**시험 환경에 대한 알림(O2의 교훈).** 작업 세션의 컨테이너는 VizieR 미러 일부에 **실제로 닿는다**(대문자 `HTTPS_PROXY`만 막아서는 소문자 `https_proxy`가 남아 있어 막히지 않는다). 그래서 요청을 보내는 호출 경로를 시험하는 코드는 모두 소켓 수준 차단 아래에서만 자식 프로세스를 띄운다. 요청을 보내는 실제 호출 경로는 워크플로에서만 돈다.
