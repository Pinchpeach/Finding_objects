# 작업 보고서 2026-12-01 (bundle): 2.64.0 묶음 기본값 (작업 #78)

## 1. 요청과 결정

- 사용자 승인(검토·계획 세션이 2026-11-30에 전함, 선택지 "1. 묶음 승인"): 기본값 다섯 가지를 한 MINOR(2.64.0)로 바꾼다. 그다음 함께 켠 측정, 세트 C 한 번 채점, 통과하면 문서 갱신과 앱 재배포를 한다.
- 바꾸는 기본값

| 스위치 | 2.63.x 기본 | 2.64.0 기본 | 예전 동작으로 돌리는 값 |
|---|---|---|---|
| `V2_POSERR_UNITS` | `legacy` | `fixed` | `legacy` |
| `V2_ASSOC_AMBIG` | (없음) | `same,nearest` | `none` 또는 빈 값 |
| `V2_LOWLAT_QSO` | (없음) | `surveys2,lit_keep` | `off` 또는 빈 값 |
| `V2_SPEC_Z` | (없음) | `ned,warnings` | `legacy` 또는 빈 값 |
| astroquery(NED) | `<0.4.12` (0.4.11) | `<0.4.13` (0.4.12, NED N36.1) | 0.4.11을 설치 |

- 예전 값은 모두 남겼다. 네 스위치를 예전 값으로 주면(`benchmark/run_info.py`의 `PRE_2_64`) 2.63.0과 출력이 바이트 단위로 같다(§4).
- 묶음에 넣지 않은 것
  - `rchain_clean`, `pzr_rc`: 사용자 답이 오기 전에는 넣지 않는다(검토 세션 지시).
  - `V2_SPEC_Z`의 `simbad`: SIMBAD 적색이동의 품질(분광인지 측광인지)을 확인하지 못했다(CDS 404, Harvard 504). SIMBAD z를 숙주 판정에서 빼면 근거가 줄어드는 쪽이라, 확인 없이 기본값에 넣지 않는다(검토 세션 동의, 2026-11-30).
  - `V2_LOWLAT_QSO`의 `spectro_keep`: `same,nearest`와 함께면 분광 QSO가 막히는 경우가 0/32다(결정표 9절). 넣을 이유가 측정되지 않았다.

## 2. 무엇을 했나

- 파서 네 곳
  - `association_model.POSERR_UNITS`: 기본 `fixed`. 빈 값도 기본값이다(다른 단일 값 스위치와 같은 규칙).
  - `association_model.AMBIG_FIX`: 변수가 없으면 `AMBIG_DEFAULT = "same,nearest"`. 새 낱말 `none`(다른 낱말과 섞으면 오류).
  - `lowlat_qso.options()`: 변수가 없으면 `DEFAULT = "surveys2,lit_keep"`. 새 낱말 `off`(섞으면 오류).
  - `spec_z.options()`: 변수가 없으면 `DEFAULT = "ned,warnings"`. 예전 별칭 `legacy`는 그대로다.
- `v2/constraints.txt`: `astroquery<0.4.12` → `<0.4.13`. `DEPENDENCIES.md`에 2.64.0 절을 붙였다(2026-11-30 표는 그대로 둠). `app/requirements.txt` 주석 한 줄.
- 측정 도구
  - `benchmark/run_info.py`에 `PRE_2_64`·`BUNDLE_2_64`(네 변수의 두 값 묶음)를 두었다.
  - `lowlat_qso/faint_cost.py`(결정표의 깊은 COSMOS 열을 만드는 도구): 모든 변형 밑에 `PRE_2_64`를 깐다. 그래서 `base`와 기존 변형은 커밋된 표의 뜻을 그대로 가진다. 새 변형 `bundle_2_64`(위도 한계 기본 20°)와 `bundle_2_64_alllat`(한계 해제)을 더했다.
  - `experiment-ab-fields.yml`(세트 B A/B): 새 변형 `pre264`(네 변수의 예전 값). `base`는 이제 묶음이다. 변형 사이에 지우는 변수 목록에 세 변수를 더했다.
- 문서: `ALGORITHM.md`의 해당 문단 네 곳과 새 문단 하나(어떤 적색이동을 분광으로 보나). 코드 주석과 docstring.
- 시험
  - 바꾼 것: 기본값을 단언하던 시험 4개(새 기본값과 예전 값을 둘 다 단언하도록), 기본값에 기대던 시험 2개(`V2_LOWLAT_QSO=off`를 명시), 이름이 "기본값"이던 시험 1개(`none`을 시험한다는 이름으로).
  - 고정물: 세부 분류·숙주 판정 시험 고정물 9곳에 SDSS `zwarning = 0`·DESI `ZWARN = 0`을 넣었다. 실제 수집기는 이 열을 늘 낸다(`sdss_spectroscopy.py`의 `zwarning`, DESI `ZWARN`; 저장된 COSMOS 원자료에도 있다). 그래서 이 고정물은 "경고 없는 분광 적색이동"이라는 뜻을 분명히 한 것이다.
  - 새 시험: 네 스위치 각각의 기본값과 예전 값(`test_the_default_*`, `test_unset_is_ned_warnings_*`, `test_parse_ambig`의 `none`), `run_info` 상수가 코드가 읽는 값과 같은지(`test_the_2_64_bundle_constants_match_what_the_code_reads`).

## 3. 왜 이렇게 했나

- **"변수 없음"과 "빈 값"을 나눈 이유**
  - 기존 측정 도구와 워크플로 몇 곳은 "스위치 끔"을 빈 값으로 넘긴다(`highlat_identity.py`, `ls_bands_variants.py`, `mask_ls_bands.py`, `dissect_rless_labels.py`, `association_truth/run_right_object_variants.sh`, `v2_ned_pin_compare.yml`의 `legacy`).
  - 빈 값을 새 기본값으로 읽으면 이 도구들이 조용히 묶음으로 돌고, 커밋된 결과를 다시 만들 수 없다.
  - 그래서 여러 낱말 스위치(`V2_ASSOC_AMBIG`, `V2_LOWLAT_QSO`, `V2_SPEC_Z`)는 변수가 없을 때만 새 기본값이고, 빈 값은 "아무 낱말도 없음"(예전 동작)이다. 명시적인 `none`/`off`/`legacy`도 두어, 스크립트가 뜻을 드러내 쓸 수 있게 했다.
  - 대안: 빈 값도 기본값으로 읽기(저장소의 단일 값 스위치 관례). 위 도구들을 모두 고쳐야 하고 하나라도 빠뜨리면 조용히 결과가 바뀌므로 버렸다. 단일 값인 `V2_POSERR_UNITS`는 빈 값이 원래 오류였으므로 관례대로 기본값으로 읽는다.
  - 위험: GitHub Actions에서 `env: V2_LOWLAT_QSO: ${{ inputs.x }}`처럼 빈 입력을 넘기면 "끔"이 된다. 지금 그런 워크플로는 없다(전수 확인). `run_info.json`의 `effective`가 실제로 읽은 값을 남긴다.
- **도구를 모두 예전 기본값에 고정하지 않은 이유**
  - V2_* 변수를 지우고 도는 도구(`run_stage1.py`, `run_pe.py`, `tie_order_interaction.py`, `faint_qso_candidates.py`)의 "base"는 "지금의 기본값"이라는 뜻이다. 2.52.0에서 사전 층 기본값이 바뀔 때도 그렇게 다뤘다.
  - 각 실행의 `run_info.json`이 실제로 읽은 값(`effective`)을 남기므로, 지난 결과가 어떤 기본값으로 나왔는지는 기록에 있다.
  - 예외는 결정표 도구 `faint_cost.py`다. 변형 이름("same_nearest" 등)이 "예전 기본값 + 이 스위치"를 뜻하므로, 기본값이 바뀌면 이름과 내용이 어긋난다. 그래서 그 도구만 `PRE_2_64`를 깔았다. 묶음 측정(작업 #79)도 이 도구의 `base` 대 `bundle_2_64`로 한다.
- **`V2_SPEC_Z=ned,warnings`의 근거**(`Preprocess/spec_z.py` docstring, `.github/literature/spec_z_2026-11-30.json`)
  - NED: About NED의 표시 코드에서 기법 S만 분광이고 P는 "a photometric redshift estimate"다. 품질 `?`는 저자가 불확실하다고 한 값이다.
  - SDSS `zwarning == 0`(Bolton et al. 2012), DESI `ZWARN == 0`(EDR: "Most analyses should require ZWARN==0"; DR1: "no known problems"). 표적 종류 비트와 [OII] S/N이 수집 열에 없어 종류별 기준은 흉내 내지 않았다(검토 세션 동의).
- **astroquery 0.4.12**: NED 옛 API는 2026년 1월부터 멈췄다. 0.4.12는 지금 NED(N36.1)를 읽는다. `ned.py`는 2.62.28부터 두 판에서 같은 열을 낸다. 고정 해제 전 비교는 `benchmark/ned_pin_compare/`(바뀐 천체 188개, 그중 169개가 P/U 적색이동과 얽힘).

## 4. 확인한 것 (이 PR, 측정 전)

- 전체 시험 905 통과(로컬, astroquery 0.4.12).
- **되돌림 확인**: 저장된 원자료 두 곳(COSMOS 2′ 1,146개, NGC 4522 673개)을 main(2.63.0)과, 이 브랜치에 `PRE_2_64`를 준 것으로 돌렸다. csv·json이 바이트 단위로 같다(다른 것은 시간 기록 `pipeline_summary.csv`뿐).
- **미리 본 변화**(같은 두 곳, 이 브랜치 기본값 대 main, 위치로 1:1 짝지음):

| 영역 | 객체(main → 묶음) | 1차 라벨 변화 | 세부 분류 변화 | 성분 수 변화 |
|---|---|---|---|---|
| COSMOS 2′ | 1,146 → 1,137 | 2 (STAR→GALAXY 1, UNKNOWN→GALAXY 1) | 4 | 4 |
| NGC 4522 | 673 → 665 | 0 | 6 | 4 |

  - 객체 수가 준 것은 `same,nearest`가 한 천체의 조각을 합친 것이다.
  - 출력 형식: `classified_objects.csv`에 `lowlat_qso_hold` 열이 늘 생긴다(저위도 스위치가 켜져 있으므로). `source_association.csv`에 `ambiguity_resolution` 열이 생긴다.
  - 이 두 영역은 |b| > 20°라 저위도 스위치가 작동하지 않는다. 묶음의 판정은 작업 #79의 함께 켠 측정으로 한다.

## 5. 남은 것

- 작업 #79 함께 켠 측정(실사용 3곳, 깊은 COSMOS 26 블라인드, 저위도 보정·확인, 세트 B A/B). 개별 측정과 어긋나는 상호작용이 있으면 멈추고 보고한다. 이 PR은 그 측정이 끝나기 전에는 병합하지 않는다.
- 작업 #80 세트 C(기대·판정 기준을 먼저 커밋), 통과하면 문서·앱 릴리스.
