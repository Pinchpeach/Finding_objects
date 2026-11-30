# 작업 보고서 2026-11-30 (64비트 정수 키는 실수를 거치지 않는다: 공용 검사 `benchmark/int_keys.py`, 2.62.21)

## 0. 요청

2.62.20에서 다중 위치 Gaia 묶음의 `source_id`가 실수로 바뀌어 자릿수를 잃는 결함이 나왔다. 그 뒤 검토 세션이 제안했다(지시 아님).

- 같은 일이 다른 경로에서도 잡히게 한다.
- WD 교차 매칭 표와 정답 표를 읽고 쓸 때 `source_id`·`specobjid`·`targetid` 같은 64비트 정수 키가 실수형이면 멈추는 검사를 공용으로 둔다.
- 2.62.15의 "정수 키가 실수로 읽힌 프레임 거부"와 같은 계열로 한다.

## 1. 근거

- **배정밀도 실수의 한계**: 배정밀도 실수의 가수는 53비트다. 그래서 2**53 = 9,007,199,254,740,992보다 큰 정수는 모두 나타낼 수 없다. 그런 정수가 실수를 거치면 다른 정수로 돌아온다.
- **이 프로젝트의 키는 모두 비트를 채운 64비트 정수이고 2**53보다 훨씬 크다.**
  - Gaia DR3 `source_id`(VizieR 열 이름 `Source`): HEALPix 12단계 번호 × 2**35에 처리 센터 코드와 일련번호를 더한 값이다. 2**35로 나누면 12단계 번호가 나온다. 이 저장소의 표에서 최대 6.34e18이다.
    - 출처: Gaia DR3 문서, `gaia_source` 데이터 모델(https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html)
  - SDSS `specobjid`: plate를 비트 50–63, fiberID를 38–49, MJD−50000을 24–37, run2d를 10–23에 둔다. DR8 이후의 정의다. `bestobjid`는 측광 천체 번호다(~1.24e18).
    - 출처: pydl `sdss_specobjid` 문서와 SDSS 자료 문서(https://pydl.readthedocs.io/en/latest/api/pydl.pydlutils.sdss.sdss_specobjid.html)
  - DESI `TARGETID`(여기서는 `desi_targetid`): Legacy Surveys의 OBJID와 BRICKID, RELEASE, 깃발 비트를 64비트에 채운 값이다. 이 저장소의 표에서 최대 3.96e16이다.
    - 출처: Myers et al. 2023, DESI target-selection pipeline(https://arxiv.org/abs/2208.08518)
- **이 저장소에서 두 번 일어났다.**
  - 2.62.15: DESI targetid 4,795개 가운데 4,199개가 실수를 거치며 바뀌었다(검토). `frozen_split.key_strings`가 그런 프레임을 거부하게 했다.
  - 2.62.20: VizieR 다중 위치 요청의 plain 형식 답을 astroquery가 다시 합치며, `source_id` 2679476512239443328이 2.6794765122394435e+18이 되었다(경로 탐침 46427442037). 병합 전에 잡았다.

## 2. 왜 이렇게 짰나

### 2.1 공용 모듈 하나, 규칙 하나

- `v2/benchmark/int_keys.py`를 두었다. `run_info.py`처럼 Classifier와 benchmark 양쪽이 `sys.path`로 읽는다.
  - `problems(frame)`: 어긋난 열마다 한 줄을 낸다.
  - `check(frame, where)`: 어긋나면 `InexactKeyError`를 낸다. 오류에 어디서 읽었는지(파일, 서비스)와 열이 나온다.
- **규칙**(키 이름의 열마다):
  - 정수형(`int64`, `uint64`, pandas `Int64`)은 통과한다.
  - 실수형은 모든 값이 비었거나 2**53 이하의 정수일 때만 통과한다.
    - 이유: pandas는 빈 칸이 있는 정수 열을 실수로 읽는다. 2**53 이하면 정확하다(LAMOST obsid처럼 작은 번호). 2.62.15의 규칙과 같다.
    - 2**53을 넘는 값은 이미 자릿수를 잃은 것이다. 소수는 키가 아니다.
  - 글자형은 비지 않은 값이 모두 `-?[0-9]+`일 때만 통과한다.
    - 이유: 키를 글자로 읽는 곳(`read_truth`의 STABLE_KEYS)에서는 실수 검사가 소용없다. `2.6794765122394435e+18`이나 `456082951227074560.0` 같은 글자는 실수를 거쳐 글로 쓰인 숫자다.
  - 그 밖의 형(불, 날짜)은 키가 아니므로 거부한다. 잘못된 형이 조용히 지나가지 않게 한다.
- **키 이름**(대소문자 무시): `source_id`, `Source`, `gaia_source_id`, `dr3_source_id`, `dr2_source_id`, `specobjid`, `bestobjid`, `objid`, `targetid`, `desi_targetid`.
  - 뺀 것: `external_id`. LAMOST obsid는 작은 정수이고, wd_subtype의 `external_id`는 J-이름 글자다.
  - 뺀 것: Gaia `SolID`. 모든 행이 같은 해법 번호이고, 키로 쓰지 않는다.

### 2.2 검사를 거는 곳: 읽고 쓰는 경계

| 곳 | 무엇을 막나 |
|---|---|
| `benchmark/collect_catalog_truth.from_vizier_batch` (VizieR 다중 위치 답을 읽은 직후: `collect_star_gaia`의 묶음과 `vizier_multi` 둘 다) | 2.62.20 같은 해석 결과(`Source` 실수) |
| `collect_star_gaia.run`의 CDS XMatch 답 | 같은 것, XMatch 쪽 |
| `collect_star_gaia._read_block` (묶음 캐시) | 캐시에 들어간 깨진 블록이 다음 실행으로 넘어가는 것 |
| `collect_star_gaia.read_truth` (정답 목록) | 글자로 읽는 STABLE_KEYS에 실수 글이 섞인 것 |
| `collect_star_gaia.run`의 표 쓰기 직전 | 깨진 키의 표가 커밋되는 것 |
| `wd_hr_gates_gaia.check` (커밋된 표 확인) | 워크플로의 기본 경로가 깨진 표로 평가하는 것 |
| `evaluate_wd_hr_gates` (표 읽기) | 같은 것, 평가 도구 쪽 |
| `benchmark/split_key/frozen_split.key_strings` | 2.62.15 규칙을 공용 규칙으로(64비트 키 이름은 글자 규칙도) |

- **오류의 형 `InexactKeyError`**: `ValueError`의 하위 형이다. `collect_star_gaia._unreadable_answer`는 `ValueError`를 "답이 길어 읽지 못했다"로 보고 묶음을 반으로 나눈다. 키가 자릿수를 잃은 답은 묶음을 나눠도 돌아오지 않는다. 그래서 그 형은 "읽지 못한 답"에서 뺐다. 요청 하나로 멈춘다(시험).
- `ValueError`를 잡던 호출자에게는 그대로 `ValueError`로 보인다.

### 2.3 버린 대안

- **모든 곳에서 키를 글자로 읽는다**: 읽는 곳이 많고, 몇 곳은 정수로 계산한다(분할 해시, 병합). 바꾸는 범위가 크다. 또 VizieR·XMatch 답처럼 해석 결과로 오는 경우는 막지 못한다.
- **실수를 정수로 되돌린다(반올림)**: 잃은 자릿수는 돌아오지 않는다. 다른 천체의 키가 된다.
- **쓰기 직전에만 검사한다**: 깨진 블록이 캐시와 병합을 거친 뒤에야 멈춘다. 오류가 엉뚱한 곳을 가리킨다. 경계마다 검사하면 처음 깨진 곳에서 멈추고 그 곳을 이름으로 알린다.
- **pandas 널 허용 정수 `Int64`로 읽기만 바꾼다**: 읽기는 고치지만, 해석된 답(astroquery `to_pandas`)에서 생기는 실수는 막지 못한다.

### 2.4 속도

검사는 키 열마다 벡터 연산 한 번이다. WD 표(최대 8,736행)와 정답 표(최대 9,999행)에서 밀리초 단위다. 수집과 평가의 시간에는 보이지 않는다.

## 3. 결과

- **커밋된 표는 모두 통과한다**(9개 파일, 시험 `test_every_committed_truth_and_crossmatch_table_has_exact_keys`).
  - WD 교차 매칭 셋: `source_id`, `specobjid` int64
  - 정답 셋: star_truth, lamost_star_external, ground_truth
  - wd_subtype, desi_external, radio_xray
- **WD HR-gates 기본 경로**: `check` OK. 평가 27개 행이 커밋된 `wd_hr_gates.json`과 같다(로컬).
- **시험**:
  - `Preprocess/tests/test_int_keys.py` 11개: 규칙, 2.62.20의 값, 빈 칸 있는 실수, 글자, 다른 형, frozen_split, 커밋된 표.
  - `Classifier/tests/test_collect_star_gaia.py` 2개.
    - VizieR 답의 `Source`가 실수면 요청 하나에서 멈추고 반으로 나누지 않는다. 고치기 전 코드에서는 실패한다.
    - 정답 목록과 커밋된 표가 읽기 검사를 통과한다.
  - 전체 `cd v2 && python -m pytest -q Preprocess/tests Classifier/tests app/tests`: 828 통과.
  - `ci_test_inventory.csv`: 존재 832 = CI 832.
- **출력**: 바뀌지 않는다. 검사는 통과하는 프레임을 그대로 돌려준다.

## 4. 한계

- **이름으로 찾는다.** 다른 이름의 64비트 키(예: 새 카탈로그의 `ID`)는 검사하지 않는다. 그런 표를 더하면 `INT64_KEYS`에 이름을 더한다.
- **건 곳만 막는다.** 앱(`v2/app`)과 전처리(`Preprocess`)의 읽기에는 걸지 않았다. 그쪽 키는 `source_id`를 글자로 다루는 연관 단계가 따로 있다(2.62.16의 `ls_id` 검사 등). 같은 계열의 사고가 나오면 그 경계에 `int_keys.check`를 건다.
- **`external_id`는 검사하지 않는다.** LAMOST obsid는 작고, wd_subtype은 이름이다.
