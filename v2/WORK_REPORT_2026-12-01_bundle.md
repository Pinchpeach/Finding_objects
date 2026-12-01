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

## 5. 함께 켠 측정 (작업 #79)

다섯 가지를 함께 켠 실행은 이전에 없었다. 비교마다 두 팔이 같은 원자료를 쓴다. 결과 폴더는 `benchmark/bundle_2_64/`(README에 폴더별 상태)와 `benchmark/experiments/bundle_2_64/`. **판정: 개별 측정과 어긋나는 상호작용은 없다.** 상호작용의 정의(측정 전에 정함): `only_bundle`(묶음만 바꿈), `only_singles`(단일 스위치만 바꿈), `disagree`(단일 하나와 묶음이 다른 라벨).

### 5.1 실행 시각 (Gaia ESA 복귀 12-02 전, 모두 2026-12-01 UTC)

| 부분 | 실행 | 시작 | 끝 |
|---|---|---|---|
| 세트 B A/B | `experiment-ab-fields.yml` 46555410414 | 01:42 | 03:06 |
| 실사용 3곳 | `v2_bundle_2_64_practical.yml` 46557916944 (첫 실행 46556110330은 대체됨) | 02:01 | 02:08 |
| 깊은 COSMOS 26 | `v2_bundle_2_64_deep.yml` 46556110303 | 01:47 | 02:45 |
| 저위도(저장 원자료) | `v2_bundle_2_64_lowlat_offline.yml` 46559835997 | 02:16 | 02:55 |
| 다시 채점 | `v2_bundle_2_64_rescore.yml` 46565797271 | 03:04 | 03:06 |

- 저위도 원자료는 결정표(11-27·11-28)를 만든 바로 그 파일이다(작업 세션이 ebdcd44로 올리고 `validation-data raw_archive/lowlat_*`로 옮김). 그래서 기존 수치와 바로 견줄 수 있다.
- 다시 수집하는 저위도 실행 두 개(46556110310, 46556197530)는 아무것도 모으지 않았다. 건너뛸 수집기 목록에 수집기가 아닌 이름(`pn_spectroscopy`)이 들어 있었고, 가드가 그것을 거부했다. 서비스 부담은 없었고, 재수집 재현성 자료도 없다. 목록은 고쳤다.

### 5.2 결과

| 부분 | 묶음의 효과 | 기존 개별 측정과 | 상호작용 |
|---|---|---|---|
| 실사용 3곳(문헌 포함) | cosmos 1,771개 중 71개 바뀜(1차 라벨 49: NED 새 답 60, `same,nearest` 10, 둘 다 1). ngc4522 8개, plane 3개는 조각 합침뿐. `V2_SPEC_Z`는 1차 라벨 0, cosmos 세부 분류 417개. | NED 비교(`ned_pin_compare`)와 같은 방향 | 0 / 0 / 0 |
| 깊은 COSMOS 26(블라인드) | 위도 한계 해제 시 1차 라벨 199개 / 짝 252,780(결정표의 세 스위치 행도 199). 기본 한계(\|b\| = 42°)에서는 166. 1형 AGN 잃음 0/123, 1형의 QSO 라벨 123 → 124. | 같음 | 0 / 3 / 0 |
| 깊은 COSMOS 연관 지표(METRICS.md) | AllWISE `right_object` +14, `wrong_object` 0, `shared` −45, 우연 연결 +0.01 %p. GALEX `right_object` +29, `shared` +18, 우연 +0.12 %p. 2MASS `right_object` 0, `shared` −8. 위치 잔차 0.5″ 밖 4.51 → 4.52 %(전파 앵커 11개 나아짐, 2개 나빠짐). 라벨 `exists_both_near`: 보정 0/0, 시험 깨뜨림 1/고침 0(p = 1.0). | `same,nearest` 단독 값(NEXT_RELEASE_DOCS 18번: AllWISE +14, GALEX +29)과 같음. `fixed`는 Stage 1에 더하는 것이 없음 | — |
| 저위도 보정 169 | 표본 퀘이사 86 → 89/150, 표본 아닌 QSO 라벨 144.3 → 78.9 deg⁻² (n 170 → 93), 위치 짝 교환 잃음 77 / 얻음 0, 표본 퀘이사 잃음 0 | base는 결정표 base와 같고(86/150, n = 170), 묶음은 결정표 "fixed + same,nearest + surveys2" 행과 같음(89/150, n = 93) | 0 / 3 / 0 (두 확인과 합쳐 셈) |
| 저위도 확인 140 | 표본 퀘이사 95 → 96/143, 159.2 → 73.7 deg⁻² (n 175 → 81), 교환 잃음 94 / 얻음 0 | 결정표와 같음(base 95/143·159/deg²·n 175, 세 스위치 행 96/143·74/deg²·n 81·94/0) | (위와 합침) |
| 분광 QSO(분광 원뿔 203개) | 묶음이 막는 분광 QSO 0/32 (`surveys2` 단독은 기존 연관에서 5/32) | 결정표(`same,nearest`와 함께 0/32)와 같음 | — |
| 세트 B A/B(78영역, 정답 3,428) | 정확도 99.067 → 99.008 %, 고침 1 / 깨뜨림 3, McNemar p = 0.625. 균형 정확도 97.33 → 96.65 %, QSO 재현율 96.0 → 94.0 %(1개: WiggleZ QSO → GALAXY). 4개 모두 \|b\| ≥ 20°: 연관 변화 | 세트 B 단독 측정은 없음. 크기(0.12 %)는 연관 스위치의 다른 측정(0.06–0.08 %)과 같은 수준 | — |

- **상호작용 `only_singles` 6개의 설명**(로컬에서 원자료로 다시 돌려 확인).
  - 깊은 COSMOS의 QSO 1개: `surveys2` 단독은 이 QSO를 막는다(한 탐사뿐). 묶음에서는 `same,nearest`가 두 번째 탐사를 붙여 막지 않는다. 결정표가 적은 "연관 규칙이 퀘이사를 한두 개 돌려준다"와 같은 효과다.
  - 나머지 5개(깊은 COSMOS 2, 저위도 3): 모두 VLASS·NVSS 행 옆이다. `fixed`가 전파 행의 위치 오차와 처리 순서를 바꿔 묶음의 그룹이 `fixed`의 그룹과 같아지고, `same,nearest`가 다른 후보 묶음을 보게 된다. 그 위치의 라벨은 모든 팔에서 같다(GALAXY, UNKNOWN).

### 5.3 측정 중 고친 도구 (결과 해석에 영향)

- `compare_arms.py`: 위치가 완전히 같은 천체(COSMOS의 NED 전용 행 셋: GALAXY·QSO·QSO)를 임의의 쌍둥이와 짝지었다. 첫 실사용 실행에서 가짜 `only_singles` 1개와 모든 팔의 "짝 없음" 4개가 나왔다. 같은 위치의 행을 라벨로 먼저 짝짓게 고쳤다(시험 2개). 깊은 COSMOS는 다시 채점했다.
- `spectro_held.py`: 변형의 천체를 객체 id로 찾았다. `same,nearest`가 LAMOST 단독 분광을 측광 천체에 붙이면 id가 다시 매겨진다. 그래서 첫 저위도 채점은 묶음이 분광 QSO 5/32를 막는다고 셌다. 로컬에서 그 다섯 원뿔을 다시 돌려 보니 다섯 모두 4–7개 탐사의 QSO 천체에 붙어 막히지 않았다. 위치로 짝짓게 고쳤다(`--match id`는 결정표처럼 연관이 같은 변형끼리에 남김, 시험 1개).
- `compare_arms.py`(Codex 검토, c626c41): 모든 팔이 가진 영역만 비교하고, 한 팔이라도 빠진 영역은 `excluded_fields.csv`와 INCOMPLETE 줄로 남긴다. 빠진 팔이 설명할 변화를 상호작용으로 세거나 숨기지 않기 위해서다. 커밋된 결과에는 빠진 영역이 없었다(실사용 3/3, 저위도 309/309, 깊은 COSMOS 26/26). 그래서 위 수치는 그대로다.
- 측정 워크플로는 모두 디스패치 전용이다. 2.63.0의 북쪽 LS 비교 워크플로도 그렇게 바꿨다(브랜치 제한 없는 push 트리거 때문에 2.63.0 병합 때 main과 다른 세션 브랜치에서 다시 돌았음).

## 6. 남은 것

- 작업 #80 세트 C: 사전 등록(`benchmark/LOCKED_TEST_SET_C_PREREG_2.64.0.md`, 채점 전 커밋)대로 한 번 채점한다. 통과하면 문서와 앱 릴리스.
- 2.64.0 다음: 과제 로(2.64.1), 과제 모(2.64.2), 작업 #83(위치 오차 열이 빠진 LS TAP 응답).
