# 하늘 비교 사실 확인 (가)–(라): 영역별 집계표와 만든 스크립트

ES가 요청한 "하늘 비교가 가능한가"의 사실 확인에서 나온 영역별 집계다. 값 판정·해석은 없다. 새 천문 서비스 요청은 0건이다(원자료는 `validation-data` 브랜치의 `v2/benchmark/independent_fields/<영역>/objects_blind.csv.gz`를 GitHub blob API로 읽기만 했다).

| 파일 | 내용 |
|---|---|
| `per_field_facts.csv` | 200개 영역 각각: 행 수, 열 수, 머리줄 SHA-256(앞 16자), 필요한 열의 유무(`has_col__*`), 목록 토큰별 행 수, LS 플럭스·ivar 유효 행 수, AllWISE 열별 비null 수, AllWISE 행 없음 수, Gaia 없는 행 수와 `|b|≥20`·LS·PSF·AllWISE 없음으로 나눈 수 |
| `per_field_fill.csv` | 200개 영역 각각(LS 열이 있는 영역은 158개, 나머지는 채울 근거가 없어 0): 저장소의 `v2/Preprocess/wise_fill.py`를 고치지 않고 `apply(df, "F1")`에 넣었을 때 채워지는 행 수, 이유별 수(`reason__*`), 가려진 수, 채워진 행 중 Gaia 없음·`|b|≥20`·PSF 수, 채워진 행의 `std_mag__wise_w1/w2` 유한 수 |
| `field_facts.py`, `field_fill.py` | 영역 하나(원시 바이트)에서 위 표의 한 줄을 만드는 함수. 분류 열은 읽지 않는다 |
| `drive_fields.py`, `drive_fill.py` | 200개 영역을 순서대로 읽어 위 두 함수에 넣고 표로 쓰는 실행 스크립트 |

## 주의

* 스크립트는 만든 세션의 임시 폴더 경로(`SC`)와 `origin/validation-data` 가지를 그대로 쓴다. 다시 돌리려면 그 두 곳을 바꿔야 하며, 이 저장소의 표는 바꾸기 전 스크립트로 만든 것이다.
* `field.json`의 `n_objects` 합(3,483,913)과 압축 표 행 수 합(3,423,455)이 다르다(191개 영역이 더 작다). 원인은 확인하지 않았다.
* 위 표만으로 영역 경로와 벤치마크 경로의 열 이름·토큰 이름 차이가 모두 드러나는 것은 아니다. 읽은 범위는 `per_field_facts.csv`의 `has_col__*`와 `n_short_name_tokens`다.
* 이 표는 사후 사실 확인이며 어떤 수치·문턱·판정도 바꾸지 않는다.
