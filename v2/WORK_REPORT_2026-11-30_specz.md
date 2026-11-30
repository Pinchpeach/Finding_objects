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
| `warnings` | SDSS는 `zwarning` = 0, DESI는 `ZWARN` = 0일 때만 분광으로 친다. | SDSS: Bolton et al. 2012, AJ 144, 144(ZWARNING 비트마스크). DESI 원문(아래 "DESI 기준")은 `literature-excerpts.yml` 실행 46527503369에서 읽었다. |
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
- **DESI 기준**(검토 세션 질문: 종류마다 문턱이 다르지 않나): 원문은 다음과 같다.
  - DR1(arXiv:2503.14745): "a value of ZWARN=0 indicates that there are no known problems with either the input spectroscopic data nor with the corresponding redshift fit". Δχ² 25는 "the best fit is 5σ "better" than the next best fit"라는 설명일 뿐 기준이 아니다.
  - EDR(arXiv:2306.06308): "Most analyses should require ZWARN==0 to obtain good quality results, which implicitly include the requirement that DELTACHI2 > 9".
  - 종류별 기준(DESI 2024 II, arXiv:2411.12020)
    - BGS: "Spectroscopic success: ZWARN==0, ∆χ2 > 40"
    - ELG: "log10(S[OII]) + 0.2 log10(∆χ2) > 0.9"
    - QSO: Redrock·MgII·QuasarNET 가운데 하나라도 QSO로 판정하면 성공
    - LRG: Δχ² > 15(검색 결과; 이번 발췌에는 없음)
  - 우리 DESI 수집 열(VizieR V/161)에는 표적 종류 비트도 [OII] S/N도 없어 종류별 기준을 적용할 수 없다.
  - 하나의 Δχ² 문턱은 DESI의 권고가 아니다. 또 [OII] 이중선만 보이는 고적색이동 ELG의 맞는 z를 버린다(Raichoor et al. 2023).
  - 그래서 DESI가 일반 권고로 내는 ZWARN = 0 하나로 둔다. 초안의 Δχ² ≥ 25는 지웠다.
  - 한계: BGS·LRG처럼 더 엄격한 순도가 필요한 쓰임에는 이 기준이 느슨하다.
- **SIMBAD**: `rvz_type`(v/z/c), `rvz_qual`(A–E), `rvz_nature` 열이 있다는 것까지만 확인했다(검색). 탐침(`v2_simbad_rvz_probe.yml`, 46527503576)은 CDS 404·Harvard 504로 열 설명도 분포도 받지 못했다. 그래서 `simbad`(전부 제외)는 스위치로만 두고, 2.64.0 기본값에는 넣지 않는다(§5).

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

## 4. 측정 (`v2_ned_pin_compare.yml`, 실행 46536129635)

**방법**

- 실사용 3개 영역(cosmos 2′, ngc4522 2′, plane_l30_bm2 1′)의 같은 원자료를 쓴다(`validation-data` `practical_probe/46494872563`).
- NED 답 두 가지(저장된 옛 NED / N36.1) × `V2_SPEC_Z` 네 가지(기본, `ned`, `ned,warnings`, `secure`)로 분류했다.
- 천체를 1:1로 맞춘 뒤(0.3″) 바뀐 열을 셌다.
- 표: `benchmark/ned_pin_compare/spec_z_per_object_changes.csv`(비교별 객체 행), `spec_z_redshift_source_audit.csv`(분광 z 출처별 수).

**바뀐 천체 수 (세 영역 합, 맞춘 천체 1,956개 중)**

| 비교 | 1차 라벨 | 출처 | 상태·근거·2차 | 하위 분류 | 꼬리표 | 조각 수 | 숙주 z |
|---|---|---|---|---|---|---|---|
| (a) 결함 수정만: 옛 NED, 기본 → `ned` | **0** | 0 | 0 | 330 | 481 | 0 | 0 |
| 옛 NED, 기본 → `ned,warnings` | 0 | 0 | 0 | 331 | 483 | 0 | 0 |
| 옛 NED, 기본 → `secure` | 0 | 0 | 0 | 331 | 483 | 0 | 0 |
| N36.1 내용, 옛 판정(2.62.29와 같음) | 5 | 4 | 0 | 131 | 174 | 26 | 0 |
| (b) N36.1 내용, 수정 뒤(`ned`) | 5 | 4 | 0 | 44 | 50 | 26 | 0 |
| (b) N36.1 내용, `ned,warnings` / `secure` 뒤 | 5 | 4 | 0 | 45 | 51 | 26 | 0 |

**(a) 결함 수정만의 효과**

- 1차 라벨은 하나도 바뀌지 않는다. 하위 분류 330개가 바뀐다.
  - 328개: "Spectroscopic z = …" → 하위 분류 없음.
  - 2개: → "X-ray source".
- 바뀐 행의 NED 표시는 P 472, U 8이다. 모두 측광이거나 불명인 z였다.
- QSO 하위 분류의 변화는 0이다.
- COSMOS의 `std_z_spec`은 1,118개에서 353개로 줄고, 그중 NED 출처는 1,082개에서 317개로 준다(P 740개가 빠짐). ngc4522는 6개에서 5개다.
- `warnings`를 더하면 COSMOS에서 경고 붙은 DESI z 3개가 더 빠진다(DESI 35 → 32). 그중 하나는 다음 출처(NED S)의 z로 값만 바뀐다.
- 숙주 적색이동(`host_redshift`) 변화는 0이다. 세 영역에서 숙주 시험에 걸린 측광 z가 없었다.

**(b) 수정 뒤에 남는 N36.1 내용 차이**

- 1차 라벨 5개(STAR → GALAXY)는 그대로 남는다. NED 유형이 VisS/IrS에서 G로 바뀐 데서 온다.
- 하위 분류 변화는 131개에서 44–45개로 준다. 옛 판정에서 보이던 변화의 3분의 2가 측광 z 때문이었다.
- 남는 하위 분류 변화
  - 새 NED 항목이 조각으로 접혀 "(large, resolved)"가 붙은 것: 11개
  - N36.1에서 새로 생긴 분광 z: 10개
  - N36.1에서 분광 z가 사라진 것: 12개
  - 분광 z 값이 바뀐 것: 7개
  - 별 → 은하: 3개
  - "X-ray source": 2개

**세트 C**

- 블라인드 채점은 분광·문헌 목록(`ned_*`, `sdss_spectroscopy_*`, `desi_spectroscopy_*` 등)을 빼고 분류한다. 그래서 `V2_SPEC_Z`도 NED 고정 해제도 세트 C 블라인드 점수에는 나타나지 않는다.

## 5. 2.64.0 기본값 제안

- **`ned,warnings`**
  - `ned`는 결함 수정이다. 1차 라벨은 바뀌지 않고, 측광 z에 붙던 "Spectroscopic z" 라벨 328개가 사라진다.
  - `warnings`는 DESI가 스스로 권하는 ZWARN = 0과 SDSS ZWARNING = 0만 분광 z로 인정한다. 효과는 작다(COSMOS에서 DESI 3개).
- **`simbad`는 넣지 않는다.** SIMBAD가 오늘 응답하지 않아(CDS 404, Harvard 504; 탐침 46527503576) `rvz_nature`·`rvz_qual`로 측광을 가를 수 있는지 확인하지 못했다. 숙주 판정의 근거를 줄이는 쪽이라 확인 없이 기본값에 넣지 않는다(검토 세션 동의). 확인되면 `simbad`나 품질별 규칙을 따로 제안한다.

## 6. 시험

- 로컬 전체 시험(CLAUDE.md 명령): 879개 통과(새 `test_spec_z.py` 9개 포함).
- 스위치가 비어 있을 때 main과 출력이 같다. 로컬 COSMOS·NGC 4522 원자료에서 결과 파일 전부가 바이트 단위로 같았고, 다른 것은 `pipeline_summary.csv`의 단계별 소요 시간뿐이었다.
