# 200개 영역 재생 사실 확인: 입력·도구·저장 파일·열 (질문 1–4)

ES가 전한 연구 방향 세션의 요청이다("급하지 않고, AllWISE 분모 세기 뒤에 해도 됨"; 읽기만, 천문 서비스 요청 0건, 원자료 저장 없음, 판정 없음). 아래는 개수·열 이름·파일 경로·코드 줄 번호만 적는다. 값 판정·해석은 없다. 이 저장소의 GitHub REST(블롭·커밋 조회)만 썼고 천문 서비스에는 요청하지 않았다(장부 295/1,400 그대로).

검사한 것은 `validation-data` 가지의 두 묶음이다. 가지의 커밋은 두 묶음 모두 `b8b02a83493c1f779cf294a42fd67e43ff1e4546`이다(블롭을 읽은 커밋과 커밋 조회가 본 가지 끝이 같다, `source.json`).

* **묶음 A** `v2/benchmark/independent_fields/<영역>/`: 영역 200개. CHANGELOG 2.39.0의 "200개 독립 영역 재생(정답 14,498개)"이 이 묶음이다.
* **묶음 B** `v2/benchmark/independent_fields_b/<영역>/`: 영역 200개. CHANGELOG 2.40.2의 "처음 보는 200개 영역"(세트 B)이다. 같은 8종 파일 구성이라 함께 셌다.

## 파일

| 파일 | 내용 |
|---|---|
| `independent_fields/`, `independent_fields_b/` | 묶음별 표 7개(아래). 두 묶음의 표 이름이 같다 |
| `per_field_files.csv` | 영역 × 파일 종류 5종(1,000행): 있는지, 행 수, 열 수, `prior_*` 열 수, 2.52.0 열 묶음 유무, Stage 5가 이름으로 읽는 열 12개의 유무, 재생 파일의 옵션 이름 |
| `file_summary.csv` | 파일 종류별: 파일이 있는 영역 수, 행 합계, 열 묶음별 영역 수, Stage 5 열별 영역 수 |
| `columns_by_kind.csv` | 파일 종류별 모든 열 이름과 그 열이 있는 영역 수 (머리줄만 읽어 센다) |
| `flags_by_commit_date.csv`, `per_field_file_commit_dates.csv` | 파일마다 마지막으로 커밋된 날(UTC)과, 열 묶음 유무별 영역 수·가장 이른/늦은 날 |
| `field_dir_files.csv` | 영역 폴더에 바로 들어 있는 파일 이름과 가진 영역 수 (`truth/`는 폴더) |
| `source.json` | 블롭을 읽은 `validation-data` 커밋, 커밋 조회가 본 끝, 같음 여부 |
| `field_files_scan.py`, `drive_files_scan.py` | 표를 만드는 함수와 실행 스크립트(합성 시험은 `test_posthoc_gates.py`의 `test_scan_*`, `test_summarize_*`, `test_header_*`, `test_column_inventory_*`, `test_replay_facts_*`) |

저장 파일 5종: `objects`(전체 실행, 정답 위치 5″ 안 객체만), `objects_blind`(블라인드 실행, 모든 객체), `objects_evidence`·`objects_blind_evidence`(Stage 5 출력의 `evidence_json`·`coarse_probabilities_json`·`p_`/`prob`/`fused`/`prior_`로 시작하는 열, 정답 위치 3″ 안 객체만), `qso_options_blind`(재생 출력).

## 질문 1. "200개 영역 재생"의 입력·도구·정답

* 주석: `v2/Preprocess/05_likelihood_vectors.py` L638("200-field replay (2.39.0)": 마젤란 QSO 예측 5,657 → 3,162), L691–692("200-field replay: Stage-5 accuracy 96.12 -> 96.16 %"), L704–707("2.39.0 200-field replay: Stage-5 accuracy 96.21 -> 96.31 %, QSO precision 79.5 -> 86.9 %, recall 94.4 -> 90.9 %"). CHANGELOG 2.39.0(2026-10-25, "200개 독립 영역 재생(정답 14,498개)")·2.40.0(2026-10-26).
* 도구: `v2/benchmark/compare_qso_options.py`. `field WORK OUT`(L151–166)은 `WORK/evidence.csv`(Stage 4 표)를 읽어 `SETS`(L39–41: `base`, `c1a`, `c2`, `c3b`, `c4`, `c8`, `c1a+c3b`)의 옵션마다 `stage5(evidence, opt)`(L55–64; 안에서 `05_likelihood_vectors.run(evidence, out, model, options=...)`)를 부르고, `object_id, ra, dec, r(QSO_OPT.r_mag), <옵션>_class, <옵션>_conf`를 쓴다. `score`(L170~)는 영역마다 `score_independent_fields.field_matches(영역 폴더, "blind", bench_pos)`로 영역의 `truth/` 파일과 짝지어 채점한다.
* 입력: **블라인드 실행의 Stage 4 `evidence.csv`**. 워크플로 `.github/workflows/v2_independent_truth.yml` L296–316: 분광·문헌 수집기 14종(`lamost_spectroscopy_*`, `sdss_spectroscopy_*`, `desi_spectroscopy_*`, `desi_fastspec_*`, `simbad_*`, `ned_*`, `bzcat_*`, `pn_spectroscopy_*`, `hash_pn_*`, `asas_sn_supernova_*`, `asiago_supernova_*`, `agb_suh2021_*`, `atnf_pulsar_*`, `galaxy_clusters_*`)의 원시표를 뺀 `/tmp/blindraw`를 `v2/pipeline.py --raw-dir /tmp/blindraw ... --work /tmp/blind`에 넣고, 그 `/tmp/blind`에서 `compare_qso_options.py field /tmp/blind "$out/qso_options_blind.csv.gz"`를 돈다.
* 정답: 영역 폴더의 `truth/` 파일(영역당 A 1–19개, B 1–18개). 점수표는 main에 있다: `v2/benchmark/qso_options/qso_options_fields.csv`(n=14,498, 옵션 17개), `qso_options_fields_2.39.0.csv`(n=14,503, 옵션 8개), `qso_options_field_density.csv`, `qso_options_field_density_2.39.0.csv`, `qso_options_bench.csv`.

## 질문 2. 그 입력과 도구는 아직 있나

* 도구: 있다(위 경로, 현재 `SETS`가 위 7개).
* 입력 `evidence.csv`(Stage 4)·`features.csv`·`likelihood_vectors.csv`·원시 수집표(`raw/`): **두 묶음 어디에도 저장돼 있지 않다.** 영역 폴더에 바로 있는 파일은 `field.json`, `objects.csv.gz`, `objects_blind.csv.gz`, `objects_coverage.json`, `objects_blind_coverage.json`, `qso_options_blind.csv.gz`, `objects_evidence.csv.gz`, `objects_blind_evidence.csv.gz` 8종이 전부다(`field_dir_files.csv`: 앞의 6종은 영역 200/200, 뒤의 둘은 A 199/200·B 193/200). `git ls-tree -r origin/validation-data` 전체에서 `evidence.csv`·`features.csv`·`likelihood_vectors`·`/raw/`가 들어간 경로(근거 파일 `*_evidence.csv.gz` 제외)는 코드 파일 `v2/Preprocess/05_likelihood_vectors.py` 하나뿐이다(다른 과제의 `raw_archive/<과제>/<실행 번호>/`는 따로 있고 이 영역들의 것이 아니다). 워크플로가 올리는 아티팩트는 `/tmp/field/*.csv`(전체 실행)뿐이고 보관 7일이다(같은 파일 L322–327); `/tmp/blind`는 올리지 않는다.
* 저장된 재생 출력: `<영역>/qso_options_blind.csv.gz`, 영역 200개(A 3,424,286행, B 3,169,979행). 열 18개: `object_id, ra, dec, r`와 옵션 7개 × (`_class`, `_conf`). 옵션 이름은 `base|c1a|c2|c3b|c4|c8|c1a+c3b`로 200/200개 영역에서 같다(A·B 모두). 커밋된 점수표의 옵션 집합(17개, 8개)과는 다르다.
* 마지막 커밋일(UTC, 5종 모두): A는 2026-10-30–10-31, B는 2026-10-31. CHANGELOG 2.44.0(2026-11-01)에 "독립 영역(400개 재수집)"이 있다. 2.39.0·2.40.0의 재생일은 2026-10-25·26이다. 저장된 `qso_options_blind.csv.gz`가 2.39.0 재생과 같은 실행의 출력인지는 확인하지 않았다(날짜가 다르다는 사실만 안다).
* 행 수: `qso_options_blind`와 같은 영역 `objects_blind`의 행 수가 같은 영역은 A 54개·B 77개, 다른 영역은 A 146개·B 123개다(다른 영역에서는 재생 파일이 더 많다: 차이 최대 A 18·B 20, 합계 A +831·B +574). 이유는 확인하지 않았다. 코드로 확인한 것은 두 표의 출발점이 다르다는 것뿐이다: `compact`는 `classified_objects.csv`에서(`.github/scripts/independent_truth_field.py` L197), 재생은 Stage 4 `evidence.csv`에서 만든다.

## 질문 3. 새 팔을 같은 방식으로 재생하려면 무엇이 필요하고, 무엇이 저장돼 있나 (사실만)

Stage 5 `run()`(`05_likelihood_vectors.py` L617)은 `TABLE_IO.read_table(evidence)`로 필드 전체 표를 읽는다(L624). 이름으로 읽는 열 가운데 위 질문과 관련된 12개와, 그 열이 있는 영역 수(`file_summary.csv`; 열 전체 목록은 아니다. 다른 모듈의 열은 세지 않았다):

| 열 (코드 위치) | objects | objects_blind | objects_evidence | objects_blind_evidence | qso_options_blind |
|---|---|---|---|---|---|
| `evidence_json` (L625) | 0 | 0 | A 199·B 193 | A 199·B 193 | 0 |
| `ra`, `dec` (`local_density`, `qso_options.py` L377–396) | 200 | 200 | 0 | 0 | 200 |
| `gaia_dr3__phot_g_mean_mag` (같은 함수; 사슬 `MAG_COLUMNS`, L92) | A 200·B 199 | A 200·B 199 | 0 | 0 | 0 |
| `ls_r_mag` (사슬 첫 칸) | 0 | 0 | 0 | 0 | 0 |
| `pan_starrs1_dr2_meanobject__rMeanPSFMag` (사슬) | 0 | 0 | 0 | 0 | 0 |
| `sdss_dr18_photoobj__r` (사슬, 기본) | 0 | 0 | 0 | 0 | 0 |
| `std_mag__sdss_r` (`MAG_COLUMNS_CLEAN`, L98) | 200 | 200 | 0 | 0 | 0 |
| `host_elliptical_radius` (L627) | 0 | 0 | 0 | 0 | 0 |
| `gaia_dr3__gaia_release` (L421·L575, `qso_options.rho_ref`) | 0 | 0 | 0 | 0 | 0 |
| `prior_layer` (Stage 5 **출력** 열, L933) | 0 | 0 | 0 | 0 | 0 |

(수는 A·B가 같을 때 하나만 적었다. `coarse_probabilities_json`은 `05_likelihood_vectors.py`에 이름이 없고 `compact`의 근거 표 열 선택(`independent_truth_field.py` L251)에만 있다. 이 열은 근거 파일 어디에도 없다: 0/199, 0/193.) 이 밖에 `objects`·`objects_blind`에는 `std_mag__ls_r`, `std_mag__ps1_r`가 200/200개 영역에 있다. `ls_r_mag`와 같은 열인지는 확인하지 않았다. `ls_r_mag`는 `03_extract_features.py` L156에서 만들어지고 S/N ≥ 3일 때만 값이 있다(`qso_options.py`의 `RSN_SNR` 줄 주석).

* 필드 전체 표가 필요한 곳(코드): `local_density(df)`는 같은 표에서 `gaia_dr3__phot_g_mean_mag`가 유한한 모든 행으로 트리를 만들고 10번째 이웃 거리로 밀도를 낸다(`qso_options.py` L377–396, 호출 `05_likelihood_vectors.py` L695). 저장된 `evidence_json`은 정답 위치 3″ 안 객체뿐이다: A `objects_blind_evidence` 37,942행(같은 영역 `objects_blind` 3,423,455행, 1.1 %), B 24,419행(3,169,405행, 0.8 %). 근거 파일에는 `ra`·`dec`·등급 열이 없다(0/199, 0/193).
* 2.52.0이 낸 사전확률 인자 열 `prior_*`(`prior_gaia_density`, `prior_position`, `prior_qso_magnitude`, `prior_qso_veto`, `prior_faint_star`, `prior_faint_galaxy`, `prior_layer`)는 5종 모두 0/200이다(질문 4).
* Stage 3 입력을 바꾸는 후보(C10 F1, C13 U 같은 것)에 필요한 Stage 2·3 표와 원시 수집표는 저장된 곳이 없다(질문 2). `allwise__qph`, `e_W*mag`, `snr1`/`snr2`도 어느 파일에도 없다(앞선 사실 확인과 같다). 저장된 AllWISE 열은 `allwise__W1mag`, `allwise__W2mag`, `allwise__W3mag`, `allwise__snr3`(`objects`·`objects_blind`에서 A 199/200, B 200/200)뿐이다.
* 저장 파일에서 Stage 5를 다시 돌려 보지 않았다. 저장 열만으로 저장된 `p_*`를 되살리는지는 시험하지 않았다.

## 질문 4. 2.52.0 열이 있는 영역과 없는 영역 (파일별)

`prior_*`는 2.52.0의 Stage 5(`16cfdc3c12`, 2026-11-13)에서 처음 쓰인다. `p_*_training_prior`는 2.51.0(`a08d813bfc`, 2026-11-11)의 `05_likelihood_vectors.py` L750에 이미 있다. `compact`의 `KEEP`(objects 표)은 둘을 2.52.0에서 처음 받았다(`.github/scripts/independent_truth_field.py`의 `# 2.52.0: the Stage 5 prior factors` 줄, 2.51.0의 같은 줄에는 없다). 근거 표의 열 선택은 `p_` 접두를 2.52.0 전부터 받았고 `prior_` 접두를 2.52.0에서 더했다. 그래서 두 묶음을 따로 센다.

| 파일 | 묶음 | 영역 수 | 행 합계 | `prior_*` 있음 | `p_*_training_prior` 있음 | `p_star/p_galaxy/p_qso` 있음 |
|---|---|---|---|---|---|---|
| objects | A | 200 | 78,818 | 0 | 0 | 0 |
| objects | B | 200 | 123,809 | 0 | 0 | 0 |
| objects_blind | A | 200 | 3,423,455 | 0 | 0 | 0 |
| objects_blind | B | 200 | 3,169,405 | 0 | 0 | 0 |
| objects_evidence | A | 199 | 40,959 | 0 | 199 | 199 |
| objects_evidence | B | 193 | 25,976 | 0 | 193 | 193 |
| objects_blind_evidence | A | 199 | 37,942 | 0 | 199 | 199 |
| objects_blind_evidence | B | 193 | 24,419 | 0 | 193 | 193 |
| qso_options_blind | A | 200 | 3,424,286 | 0 | 0 | 0 |
| qso_options_blind | B | 200 | 3,169,979 | 0 | 0 | 0 |

* "있음"은 그 열 묶음이 영역 파일 머리줄에 모두 있다는 뜻이다(`prior_*`는 하나라도). 영역별 값은 `per_field_files.csv`에 있다. `prior_layer`는 0/200이다.
* 근거 파일이 없는 영역: A `sb_m82`; B `blam_249p51`, `blam_311p22`, `bs82_300p01`, `oc_m50`, `sb_ngc2146`, `sfr_ngc6334`, `sfr_ngc7000`. 이 8개 영역의 `truth/`에는 `truth_log.json` 하나만 있다. `compact`는 정답 위치가 있을 때만 근거 파일을 쓴다(`.github/scripts/independent_truth_field.py` L240–243).
* 5종 모두 마지막 커밋일이 2026-11-13보다 앞이다(A 2026-10-30–31, B 2026-10-31; `flags_by_commit_date.csv`). 2.52.0 열이 하나라도 있는 영역이 0이므로 날짜별로 갈린 영역은 없다.
* `p_*_training_prior`가 없는 `objects`·`objects_blind`·`qso_options_blind`에는 `p_star/p_galaxy/p_qso`도 없다(위 표의 마지막 열).

## 왜 이렇게 짰나 (설계 이유, 버린 대안)

* **머리줄과 `object_id` 열만 읽는다.** 요청이 열의 유무와 개수라서 분류 값·정답을 열 이유가 없다. 이름으로 한 열만 지정해 읽으면 값 판정에 쓰일 열은 구조적으로 열리지 않는다(처음에는 위치 `[0]`로 지정했다가 이름으로 바꿨고, 표는 바이트까지 같았다). 압축 해제·구문 분석도 최소다.
* **`prior_*`와 `p_*_training_prior`를 따로 센다.** 두 묶음이 처음 쓰인 시점이 다르다(2.52.0과 2.51.0 이전). 처음에는 한 묶음으로 세어 `n_fields_all_2_52_0` 같은 이름을 붙였다가, `p_*_training_prior`가 2.51.0 코드에 이미 있다는 것을 이력에서 확인하고 이름을 바꿨다.
* **열 이름 전체 표(`columns_by_kind.csv`)를 남긴다.** Stage 5가 읽는 열의 전체 목록을 기계적으로 뽑는 길은 둘 다 완전하지 않아 버렸다. 합성 표로 Stage 5를 돌려 열 접근을 기록하는 방법은 데이터 경로에 따라 읽는 열이 달라 하한만 주고(`col in df.columns` 같은 접근은 가로챌 수 없다), 문자열 상수를 모으는 방법은 다른 모듈과 f-문자열 열을 놓친다. 저장된 열 이름을 모두 적어 두면 누구든 새 코드가 읽는 열과 직접 맞춰 볼 수 있다. README 질문 3의 12개 열은 코드에서 이름으로 확인한 것이다.
* **날짜는 커밋 조회로 얻는다.** 이 저장소 클론이 얕아서 로컬 `git log`의 날짜는 의미가 없다. 경로별 마지막 커밋 시각은 파일 내용이 그날 또는 그 전에 만들어졌다는 상한만 준다.
* **재실행을 되풀이해 확인했다.** 표는 함수(`summarize`, `by_commit_date`, `column_inventory`)의 출력이라 커밋된 표끼리의 일관성을 시험이 다시 계산해 검사한다(표 7종을 하나씩 바꿔 시험이 잡는지 확인했다).

## 만든 방법과 한계

* `drive_files_scan.py OUT_DIR [SET]`가 `git ls-tree -r origin/validation-data`로 파일 블롭 번호를 얻고, `gh api repos/<이 저장소>/git/blobs/<번호>`로 영역마다 5종 파일을 한 번씩 읽어 머리줄과 `object_id` 열(행 수용)만 메모리에서 센 뒤 버린다. 날짜는 `gh api .../commits?sha=validation-data&path=<파일>&per_page=1`의 마지막 커밋 시각이다. 한 묶음당 블롭 1,000회와 커밋 조회 약 1,000회다. 분류 열·정답은 읽지 않는다. 원자료를 저장하지 않는다. 스크립트는 `origin/validation-data` 참조가 로컬에 있어야 하고 `gh`가 이 저장소에 닿아야 한다.
* 이 확인에서 GitHub REST 호출을 되풀이해(묶음 A 스캔 5번, B 4번(그중 한 번은 날짜 단계에서 중단)) 사용자 계정의 시간당 한도(15,000회)를 소진했다(2026-12-11 09:11Z에 0, 09:22Z 초기화). 다른 세션의 `gh api` 호출이 그동안 막혔을 수 있다.
* 두 번째 스캔부터 `p_*_training_prior`의 소속 설명을 바로잡고 열 이름 표를 더했다. 바로잡은 이름: `n_fields_all_2_52_0` → `n_fields_all_three_groups`, `n_fields_none_of_2_52_0` → `n_fields_no_prior_no_training`.
* 커밋된 표 7종(묶음마다)은 최종 코드로 다시 돌린 표와 같은 바이트다(A·B 모두). `per_field_files.csv`는 A 5번, B 4번의 스캔 모두에서 같았다.
* 이 표는 사후 사실 확인이며 어떤 수치·문턱·판정도 바꾸지 않는다.
