# 하늘 비교 사실 확인 (가)–(라): 영역별 집계표와 만든 스크립트

ES가 요청한 "하늘 비교가 가능한가"의 사실 확인에서 나온 영역별 집계다. 값 판정·해석은 없다. 새 천문 서비스 요청은 0건이다(원자료는 `validation-data` 브랜치의 `v2/benchmark/independent_fields/<영역>/objects_blind.csv.gz`를 GitHub blob API로 읽기만 했다).

| 파일 | 내용 |
|---|---|
| `per_field_facts.csv` | 200개 영역 각각: 행 수, 열 수, 머리줄 SHA-256(앞 16자), 필요한 열의 유무(`has_col__*`), 목록 토큰별 행 수, LS 플럭스·ivar 유효 행 수, AllWISE 열별 비null 수, AllWISE 행 없음 수, Gaia 없는 행 수와 `|b|≥20`·LS·PSF·AllWISE 없음으로 나눈 수 |
| `per_field_fill.csv` | 200개 영역 각각(LS 열이 있는 영역은 158개, 나머지는 채울 근거가 없어 0): 저장소의 `v2/Preprocess/wise_fill.py`를 고치지 않고 `apply(df, "F1")`에 넣었을 때 채워지는 행 수, 이유별 수(`reason__*`), 가려진 수, 채워진 행 중 Gaia 없음·`|b|≥20`·PSF 수, 채워진 행의 `std_mag__wise_w1/w2` 유한 수 |
| `per_field_stratum_wise.csv`, `stratum_wise_summary.csv` | 층 **Gaia 없음 ∧ \|b\| ≥ 20° ∧ LS PSF**(전체 772,393행)을 AllWISE 행이 있는 행과 없는 행으로 나눈 개수. 영역별 200행 표와 합계 표. 없는 행은 `wise_fill.apply(df, "F1")`가 붙이는 사유별(`absent_reason__*`)과 LS W1·W2 ivar>0 밴드 수별(`absent_ls_ok_*`)로 센다. 분류 열은 읽지 않았다 |
| `field_stratum_wise.py`, `drive_stratum_wise.py` | 위 표를 만드는 함수와 실행 스크립트(합성 표 시험은 `test_posthoc_gates.py`의 `test_stratum_wise_*`) |
| `field_facts.py`, `field_fill.py` | 영역 하나(원시 바이트)에서 위 표의 한 줄을 만드는 함수. 분류 열은 읽지 않는다 |
| `drive_fields.py`, `drive_fill.py` | 200개 영역을 순서대로 읽어 위 두 함수에 넣고 표로 쓰는 실행 스크립트 |

## 층 분할의 정의와 합계 (`stratum_wise_summary.csv`)

* 정의는 `field_stratum_wise.py` 머리말에 있다. Gaia 없음 = `catalogs`에 "Gaia DR3" 토큰이 없음, |b| = 객체별 `gal_b(ra, dec)`, LS PSF = `catalogs`에 "DESI Legacy Surveys DR10" 토큰이 있고 `desi_legacy_surveys_dr10__type`이 "PSF"(공백 제거), AllWISE 행 없음 = `wise_fill.apply`의 `no_row`(`catalogs`에 "AllWISE" 부분 문자열이 없고 `allwise__W1mag`·`allwise__W2mag`가 모두 NaN).
* 200개 영역, 3,423,455행, 오류 0. 층 772,393행(`per_field_facts.csv`의 `n_gaialess_tok_highb_ls_PSF` 합과 같고 영역별로도 같다; LS 토큰 조건을 빼도 같은 772,393). 층에 행이 있는 영역은 146개.
* AllWISE 행 있음 42,545(행이 있는 영역 137개), 없음 729,848(146개). 합 772,393.
* 없는 729,848행의 F1 사유: `filled` 108,647, `snr_below_listing_threshold` 620,446, `no_ls_forced_photometry` 755, 그 밖 0. LS W1·W2 ivar>0인 밴드 수: 둘 다 729,093, 하나만 0, 둘 다 아님 755. `filled` 108,647은 `per_field_fill.csv`(다른 코드 경로)의 `filled_gaialess_highb_PSF` 합 108,647과 같다.

## 주의

* 스크립트는 만든 세션의 임시 폴더 경로(`SC`)와 `origin/validation-data` 가지를 그대로 쓴다. 다시 돌리려면 그 두 곳을 바꿔야 하며, 이 저장소의 표는 바꾸기 전 스크립트로 만든 것이다.
* `field.json`의 `n_objects` 합(3,483,913)과 압축 표 행 수 합(3,423,455)은 **서로 다른 실행의 수**다. `n_objects`는 `.github/scripts/independent_truth_field.py`의 `compact()`가 이름이 `objects`일 때(전체 실행, 워크플로의 `--work /tmp/field`)만 적는다(`if name != "objects": return` 뒤의 `info = {…, "n_objects": …}`, L253–254). 이 표의 `objects_blind.csv.gz`는 분광·문헌 목록을 뺀 별도 실행(`--work /tmp/blind`, `v2_independent_truth.yml` L305)에서 나온 `objects_blind`라 `field.json`에 수가 없다. 행 단위로는 두 실행의 행을 맞춰 보지 않았다(191개 영역에서 압축 표가 더 작고 9개는 같다). 이 사실은 평가 세션이 전했고 같은 줄을 이 저장소에서 확인했다.
* 영역 경로와 벤치마크 경로 사이에는 `catalogs` 태그 이름 차이가 있어(영역 경로는 긴 이름, 벤치마크 `wide()`는 짧은 이름) 벤치마크 경로에서 `sparse_priors.wise_only_galaxy`가 LS·PS1 행을 "중적외선만"에서 빼지 않는다. 이 차이는 **벤치마크 라벨에 영향이 0**이다. 벤치마크 경로의 3단계 입력에는 `ra`·`dec`가 없고 `wise_only_galaxy`는 위치(|b| ≥ 20°)를 읽으므로 이 경로에서 출력이 언제나 거짓이다(C13 잠금 `PREREG_C13_LOCK_2026-12-11.md` §2.5). 영역 경로 쪽 영향은 세지 않았다.
* 위 표만으로 영역 경로와 벤치마크 경로의 열 이름·토큰 이름 차이가 모두 드러나는 것은 아니다. 읽은 범위는 `per_field_facts.csv`의 `has_col__*`와 `n_short_name_tokens`다.
* 이 표는 사후 사실 확인이며 어떤 수치·문턱·판정도 바꾸지 않는다.
