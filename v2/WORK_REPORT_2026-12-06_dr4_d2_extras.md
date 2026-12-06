# 작업 보고서 — D2 부속(extras)이 불완전한 원뿔과 `fix_dr4_values.py`의 ADDENDUM 5d 구현 (2026-12-06)

작성: 작업 세션. 근거 표시: ✔원문(코드·로그 문구를 직접 읽음) / 보고(다른 세션의 보고) / ✗설계 선택 / ✗추정 / ✗미시험. **이 글을 쓸 때까지 d2의 별 값(C*, RUWE, 시차 등)은 한 번도 열지 않았다.**

## 1. 한 일과 결과 한 줄

d2 수집 도중 검토 세션이 보고한 두 가지(은하 중심 방향 두 원뿔 `crit_l000_bm05`·`crit_l000_bp05`에서 `nss_two_body_orbit`는 ok=False, `cstar_udf`는 정확히 50,000행인데 ok=True)를, 평가 세션의 판정(ADDENDUM 5d, 값을 보기 전에 커밋 `150b34f`)대로 값 정하기 도구에 넣었다.

- `fix_dr4_values.py sigma`: `cstar_udf`가 불완전한 원뿔을 §3.2의 A·B 목록에서 **읽기 전에** 빼고, 뺀 목록(이름·분할 A/B·|b| 층·사유)을 출력과 `sigma.json`에 적는다.
- `fix_dr4_values.py ruwe`: 기본 표만 읽으므로 원뿔을 빼지 않고, 세 부속의 불완전 원뿔을 기록만 한다.
- 시험: 합성 상태 시험 15개(`test_fix_dr4_values.py`), 규칙을 하나씩 부러뜨린 4가지에서 각각 3–4개가 실패하는 것을 확인했다(✔측정).

## 2. 왜 이렇게 짰나 (설계 이유)

**원뿔 단위로, 읽기 단계에서 뺀다.** 대안은 병합 뒤 C*가 NaN인 행을 버리는 것이었다. 버린 이유: (가) 50,000행에서 잘린 `cstar_udf`는 아카이브가 돌려준 순서로 잘린 것이라 무작위 부분집합이 아니다. 남은 행으로 σ_C*를 맞추면 어느 별이 빠졌는지 모르는 채 값이 편향된다. (나) `merge(how="left")`는 빠진 행을 NaN으로 조용히 남기므로 "얼마나 빠졌는지"가 출력에 없다. 원뿔 단위로 빼면 개수(`n_removed`, `n_kept`)와 이름이 그대로 보고에 들어간다. (다) DR3 쪽은 B 목록에서 원뿔을 따라 빼면 되므로 DR3 기준 점유율이 같은 원뿔 집합을 쓴다(시험에서 `dr3_cones_B.used == cones_B.used`를 확인했다).

**읽기 전에 빼는 이유.** 5σ 표지 DR4/DR3 비교는 도구에 아직 구현이 없다(✗). 제외를 원뿔 목록을 읽는 자리에 걸어 두면 나중에 구현하는 계산이 같은 원뿔 목록을 받는다.

**상태 파일의 `ok`·`rows`로 판정한다.** 규칙(ADDENDUM 5d 1)이 상태 기록에 대해 정의돼 있고, 상태 파일은 원자료와 함께 저장된다. 대안(저장된 CSV의 행 수를 직접 세기)은 기록과 어긋날 때 어느 쪽이 맞는지 정할 수 없어서, 기록을 기준으로 두고 대조는 한계로 적었다(§4).

**청크별 상태 파일도 읽는다.** 워크플로는 청크마다 `collection_state.json`을 tarball 안에 넣고, `<chunk>.collection_state.json`을 tarball 옆에 따로 둔다. 12개 청크 tarball을 한 폴더에 풀면 `collection_state.json`은 마지막 것 하나만 남는다. 그래서 둘 다 읽어 합친다. 같은 원뿔이 두 파일에 다른 기록으로 있으면 멈춘다(어느 쪽이 맞는지 추측하지 않는다).

**상태가 없으면 멈춘다(`sigma`).** 규칙 1(가)가 "기록이 없다"를 불완전으로 세므로, 파일이 통째로 없으면 모든 원뿔이 불완전이 된다. 그렇게 전부 조용히 빼는 것보다, 이유를 적고 멈추는 것이 안전하다. `ruwe`는 상태 없이도 값을 낼 수 있으므로 "no state file: not reported"라고 적고 계속한다.

**`ruwe`는 원뿔을 빼지 않는다.** 규칙 2: §3.3 RUWE (b)와 N1 개수는 기본 표(와 기본 열 `astrometry_origin`)만 읽으므로, 기본 표가 완전한 72개 원뿔이 모두 쓰인다. 규칙 4의 "NSS 표를 읽는 보고 항목"은 이 도구에 없다(NSS 양성은 `astrometry_origin`으로 센다). 같은 함수(`without_incomplete(..., "nss_two_body_orbit")`)로 구현·시험만 해 두었다.

**`b_rows`는 기록만 한다.** 규칙 3·4에 없고 이 도구가 읽지 않는다. 빼야 하는지는 평가 세션의 판정 몫이다(✗).

**버린 대안.** (1) G 띠로 쪼개 다시 묻기: 공유 수집기(`collect_gaia_pair.py`)를 바꿔야 하고, 실행 도중 수집기가 바뀌면 원뿔마다 어느 커밋으로 받았는지가 갈린다(평가 세션 판정으로 d2·d3가 끝난 뒤 따로 고친다). (2) 잘린 행을 그대로 쓰기: 위 이유로 버렸다.

## 3. 원인 (코드와 로그)

- ✔`collect_cstar_udf`(`collect_gaia_pair.py:325-333`)는 행 수 검사도 조각 질의도 없고 질의에 ORDER BY도 없다. 익명 TAP은 50,000행에서 조용히 자르므로 잘려도 ok=True가 된다.
- ✔`collect_nss`(`:310-311`)는 `all_source_astrometry` 원뿔이 50,000행 이상이면 RuntimeError를 낸다. 검토 세션이 d2-00 로그에서 읽은 문구(보고): `all_source_astrometry cone: 50000 rows, possibly cut at the anonymous limit of 50000`이 세 번 모두 같았다. 같은 질의가 같은 곳에서 잘리므로 다시 묻지 않는다.
- ✔둘째 패스 `retry_failed_once.region_complete`(`:27-29`)는 `DR3`·`DR4` 기록만 본다. 부속이 실패해도 원뿔은 "완료"로 세어져 다시 묻지 않았다. **도구 결함**이다. 결과 보고서의 한계 절에 적는다(ADDENDUM 5d 규칙 5).

## 4. 이 결과가 말하지 않는 것

- 5σ 표지 DR4/DR3 비교는 도구에 없다(✗). 구현할 때 같은 원뿔 목록을 받는다는 것만 보장한다.
- 상태가 적은 `rows`가 저장된 CSV의 실제 행 수와 같은지는 대조하지 않는다(✗미시험).
- 두 원뿔을 뺀 손실은 작다는 평가 세션의 계산(5″ 고립 별 기대 수 약 5개와 190개)은 행 수만 쓴 Poisson 추정이다(✗추정).
- 이 도구는 실제 d2 파일로 돌려 본 적이 없다. 시험은 모두 합성 상태·합성 별이다(✗미시험: 실제 상태 파일의 키 이름은 수집기 코드(`collect_one`, `collect_extra`, `main`)와 시험으로 맞췄다).
- 시간: 상태 JSON 몇 개를 읽는 일이라 §3.2 계산 시간에 비해 무시할 만하다고 보지만 재지 않았다(✗미측정).

## 5. 재현

```
cd v2 && python -m pytest -q Preprocess/tests/test_fix_dr4_values.py Preprocess/tests/test_run_info.py
python benchmark/gaia_dr4/fix_dr4_values.py sigma --d2 DIR --out OUT   # DIR에 collection_state.json 또는 <chunk>.collection_state.json
```
