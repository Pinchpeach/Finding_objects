# 재생 불일치 진단 (측정 밖, 2026-12-17)

N3 보고 2의 호출 지점 재생이 저장된 출력과 다른 천체가 무엇인지 보려고 같은 도구 함수(`n1n3_measure.run_pipeline`, `n1n3_replay`)로 두 집합을 한 번 더 오프라인으로 돌렸다. 측정 결과(`../rless_third/`, `../lowlat_cal/`)는 이 진단에서 바꾸지 않았다. 외부 요청 0건, `unshare -n`, `V2_HTTP_CAP=1`.

- 도구 커밋: `7b405ae`(깨끗한 트리). 입력: `regions_third.csv`(SHA-256 `3009d00b639c969f…`), `fields_lowlat.csv`(`8b0f52e28ea3819f…`; `name`, `ra`, `dec`만 읽음), 원자료 tar(`bc66d831f8f8b273…`, `fc2db01f2981a763…`).
- 실행: `PYTHONHASHSEED=0 unshare -n python diag_replay_mismatch.py <원자료 폴더> <목록 csv> <반경′> <작업 폴더> <출력 json>`. 올려 둔 스크립트는 `V2` 경로 한 줄만 실행한 사본과 다르다(실행한 사본은 체크아웃의 절대 경로).
- 출력: 재생이 저장된 `subclass_code/tags/rule`, `phenomenon_class/status`, `physical_status`를 못 맞춘 분류기 입력 행 전부. `stored_primary`가 `null`이면 그 행에 해당하는 천체가 최종 표(`classified_objects.csv`)에 없다.
- 읽은 것: 저장된 출력과 재생 출력의 위 필드뿐(정답·라벨 파일은 열지 않았다).
