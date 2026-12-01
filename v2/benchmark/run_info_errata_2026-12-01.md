# `run_info.json` 정오표 (2026-12-01, 2.65.0; 작업 가지에서는 2.65.2로 적었다)

`run_info_errata_2026-12-01.csv` = `run_info_reader_audit/run_info_errata.csv`의 사본(`python benchmark/run_info_reader_audit.py --out benchmark/run_info_reader_audit`가 만든다): **커밋된 기록 36개 중 21개**(`mismatch` 11, `multi_setting` 10)의 `effective`가 그 기록이 읽은 입력의 설정을 말하지 않는다. 이 기록들은 **고치지 않았다**(고치면 입력 실행의 설정을 증명할 수 없는 채로 새 기록을 만드는 것이다). 읽는 법:

* **무엇이 틀렸나**: 입력 실행을 읽기만 하는 도구는 `effective`에 **자기 프로세스가 코드에서 읽은 기본값**을 적는다(2.65.0 이전 기록은 `effective_scope`가 없다). 입력이 다른 설정으로 만들어졌으면 그 값은 입력의 설정이 아니다. **결과 표의 숫자는 영향이 없다**(읽기 도구는 CSV만 읽는다). 틀리는 것은 출처 기록뿐이다.
* `verdict = mismatch`(11): 입력 폴더·인자 이름이 기본값 아닌 설정(`fixed_same_nearest`, `sns2`, `surveys2`, `litkeep`)을 가리키는데 `effective`는 `legacy`이고 기록에 `V2_*` 설정이 없다. 입력은 그 이름의 설정으로 만들어졌다고 읽는다(이름이 근거이고 입력 실행의 기록이 아니다).
* `verdict = multi_setting`(10): 설정이 다른 입력(기본 팔 `run_base`와 묶음 팔)이 한 기록의 `effective` 하나로 적혔다. 기본 팔에는 그 값이 틀리다.
* 점검에서 `no_evidence`인 15개는 **맞다는 증명이 아니다**(기록 자체가 모순을 보이지 않을 뿐이다).
* **2.65.0 이후의 기록**은 `effective_scope`(`process` / `pipelines` / `given`)와 `input_runs`(입력 폴더마다 그 실행의 `run_info.json` 경로·SHA-256·`effective`)를 가진다. 입력의 설정은 `input_runs`에서 읽는다. 입력 폴더에 기록이 없으면 `run_info: null`(알 수 없음)이라고 적힌다.
* 점검 도구의 읽기 도구 수가 24에서 23이 되었다: `measure_services`는 이전 실행이 아니라 진실표·참조 표를 읽으므로 `NOT_RUN_READERS`로 뺐다(새 `paint_redraw`도 같다).
