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
