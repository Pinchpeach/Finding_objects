# 작업 보고서 2026-11-30 (specz): 분광 적색이동 판정 규칙을 한 곳으로(2.62.30, 스위치 `V2_SPEC_Z`, 기본값 그대로)

검토 세션의 요청(2.62.29 뒤): NED 적색이동 표시의 기법 글자 P(측광)·U(불명)가 분광으로 읽히는 결함을 #74보다 먼저 고친다.

1. NED 원문대로 기법 S만 분광으로 읽고, `?`는 다른 분광 목록의 경고 처리와 같은 원칙으로 다룬다.
2. 같은 문제를 가진 곳을 전수로 찾는다.
3. 수정 전후와 N36.1 내용 차이를 갈라 측정한다.
4. 사용자 승인 묶음 2.63.0의 후보로 둔다. 승인 전에는 기본값을 바꾸지 않는다.

## 1. 무엇을 했나

- **`Preprocess/spec_z.py`(신규)**: "어떤 적색이동을 분광으로 치나"를 한 곳에 모았다. 스위치는 `V2_SPEC_Z`이고, 쉼표로 고침 이름을 나열한다. 비워 두면 2.62.29와 같다.

| 고침 | 규칙 | 근거 |
|---|---|---|
| `ned` | NED 적색이동은 기법 글자가 S이고 품질이 `?`가 아닐 때만 분광으로 친다. | About NED 원문: P = PHOT "a photometric redshift estimate", `?` = "an uncertain (questionable, tentative, noisy) value as indicated by the authors" |
| `warnings` | SDSS는 `zwarning` = 0, DESI는 `ZWARN` = 0이고 `DELTACHI2` ≥ 25일 때만 분광으로 친다. | 파이프라인의 Stage 3 신뢰도 정의(03_extract_features.py). SDSS: Bolton et al. 2012, AJ 144, 144. DESI DR1 신뢰 적색이동 기준: DESI Collaboration 2025, arXiv:2503.14745 |
| `simbad` | host_groups가 SIMBAD `rvz_redshift`를 쓰지 않는다. | 수집기가 측정 방법(분광/측광)을 싣지 않는다. subclass는 이미 쓰지 않는다(COSMOS에서 불가능한 광도가 나왔기 때문). |
| `secure` | 위 셋을 모두 켠다. | |

- **쓰는 곳 세 군데가 이 규칙 하나를 읽는다.**
  - `units.std_z_spec`
  - `subclass.spectroscopic_z`: 고침이 켜지면 `spec_z.row_spec_z`를 쓴다. 이렇게 해야 units가 거른 값을 원 열에서 다시 집어 오지 않는다.
  - `host_groups._redshift`: 숙주 적색이동과, 1500 km/s 넘게 다른 구성원을 따로 남기는 시험에 쓰인다.
- **`host_groups._inherit`**: `warnings`가 켜지면 숙주가 핵·동일체 항목에서 물려받는 SDSS/DESI z에 경고 열도 같은 행에서 함께 붙인다. 순서가 consolidate → subclass이기 때문이다. 경고 열이 없으면 물려받은 z가 경고 미확인으로 버려진다.
- 스위치가 비어 있으면 세 곳 모두 예전 코드를 그대로 탄다.
  - 확인: 로컬 원자료(COSMOS, NGC 4522)로 main과 이 브랜치 출력을 비교했다. 모든 결과 파일이 바이트 단위로 같았고, 다른 것은 `pipeline_summary.csv`의 단계별 소요 시간뿐이었다.
- `run_info`의 effective 값에 `SPEC_Z`를 넣었다. 측정 기록에 어떤 판정으로 돌렸는지 남는다.
- **시험** `Preprocess/tests/test_spec_z.py`(9개)
  - 토큰 해석(오타는 멈춤).
  - 기본값의 옛 판정(PUN·UUN·`S1L?`도 분광).
  - `ned` 판정: About NED 표의 코드들과 연습 영역에 나온 코드 전부.
  - 세 쓰는 곳이 모드마다 같은 값을 내는지.
  - SIMBAD 토큰.
  - 상속에 경고 열이 따라오는지.
  - run_info 기록.

## 2. 왜 이렇게 했나

- **스위치 뒤에 두고 PATCH로 병합한다.**
  - 작업 브랜치는 하나뿐이다. PR을 열어 둔 채 승인을 기다리면 #74를 포함한 다른 작업이 모두 막힌다.
  - 기본값이 그대로라 결과가 같다(PATCH). 승인되면 기본값을 `secure`(또는 `ned`)로 바꾸는 MINOR가 2.63.0 묶음에 들어간다.
  - 스위치 이름은 처음에 `V2_NED_Z_FLAGS`로 알렸다. 전수 조사에서 NED 말고도 두 갈래가 나와 `V2_SPEC_Z`로 넓혔다.
- **고침을 셋으로 나눈 이유**: 검토 세션이 "결함 수정만의 효과"를 따로 보자고 했다. `ned`만 켠 결과와 `secure`의 차이로 NED 결함과 나머지 두 갈래를 가를 수 있다.
- **`?`를 분광에서 빼는 이유**
  - 지금 파이프라인은 경고 붙은 SDSS/DESI 스펙트럼의 *분류 라벨*은 신뢰도만 낮춰(1.0 → 0.5/0.75) 남긴다.
  - 하지만 적색이동 *값*을 "Spectroscopic z = …"로 내보내면 확정된 분광 측정이라고 말하는 셈이다.
  - 저자 스스로 "uncertain"이라 한 값과 파이프라인 경고가 붙은 값은 그 말을 할 수 없다. 그래서 둘 다 분광 z에서 뺀다(`ned`, `warnings`).
  - 값 자체는 원 열에 그대로 남는다.
- **P(측광) 값**: 분광 근거로는 쓰지 않는다. `spec_z.ned_photometric`으로 가려낼 수 있게만 두었다.
  - 측광 z를 따로 보여 주는 출력(예: "Photometric z = …" 꼬리표)은 이번에 만들지 않았다. 필요하면 다음 작업으로 제안한다.
- **LAMOST**: 수집한 열에 적색이동 경고가 없어 그대로 두었다.

## 3. 전수 조사: 적색이동을 "분광"으로 판정하는 곳

| 곳 | 읽는 값 | 문제 | 이번 처리 |
|---|---|---|---|
| `units.std_z_spec` | SDSS/DESI/LAMOST z, NED z(PHOT/PZ 글자가 없으면) | NED P·U·`?`가 분광으로 들어간다. SDSS/DESI 경고를 보지 않는다. | `ned`, `warnings` |
| `subclass.spectroscopic_z` | `std_z_spec`, 없으면 원 SDSS/DESI/LAMOST z, NED z | 같음 | `ned`, `warnings` |
| `host_groups._redshift` | SDSS → DESI → LAMOST → NED(표시 무시) → SIMBAD rvz | NED 측광 z와 SIMBAD z(방법 모름)를 "분광 적색이동"으로 써서 1500 km/s 시험을 한다. 측광 z의 오차(≈0.05(1+z), 1만 km/s 이상)로는 이 시험이 의미가 없다. | `ned`, `warnings`, `simbad` |
| `host_groups._inherit` | 핵·동일체의 SDSS/DESI z를 숙주에 복사 | 경고 열이 따라오지 않는다. | `warnings`일 때 같은 행에서 복사 |
| `units.std_z_catalog` | SIMBAD rvz | 이름 그대로 "방법 모름". 읽는 곳이 없다. | 없음 |
| `axes/extragalactic.py` | Roma-BZCAT z | 증거 설명에 싣기만 하고 판정에 쓰지 않는다. | 없음 |
| `galaxy_clusters` `cluster_z_spec` | 성단 z의 분광 여부(목록 열) | 분류 코드에서 읽는 곳이 없다. | 없음 |

`Preprocess/04_build_evidence.py`, `05_likelihood_vectors.py`, `03_extract_features.py`에는 적색이동을 분광으로 판정하는 곳이 없었다. 분광 *분류 라벨*의 경고 처리만 있다.

## 4. 측정

(작성 중)
