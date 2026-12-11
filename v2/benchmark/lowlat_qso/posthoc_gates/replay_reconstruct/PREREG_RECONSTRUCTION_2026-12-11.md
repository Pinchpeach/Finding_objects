# 오프라인 재구성 시험 사전 등록 (값 전)

이 문서는 저장된 파일의 값을 열기 전에 쓴다. 값은 이 문서를 ES가 확인한 뒤에 낸다. 이 시험은 가능성 시험이며 후보 시험이 아니다. 결과에 판정·해석은 붙이지 않고 개수·비율·경로만 적는다. 요청은 ES가 연구 방향 세션(RS)의 항목과 ES의 보탬을 함께 전한 것이다(작업 세션이 받은 메시지 그대로가 아니라 이해한 대로 적는다. 다르면 고친다).

## 0. 값을 본 적이 있는가

* 연 것: 파일 이름·크기·블롭 번호(스냅숏 커밋 `b8b02a83493c1f779cf294a42fd67e43ff1e4546`의 트리 목록), 열 이름(앞선 `replay_facts/`의 열 목록 표), `validation-data`의 커밋·트리 이력, 그 이력의 코드 트리(Stage 5 코드), Actions 실행 목록 2건과 작업 로그 1건의 `pip install` 줄.
* 열지 않은 것: 저장 파일(`objects*`, `*_evidence`, `qso_options_blind`)의 셀 값. 받아 본 것은 한 영역(`sfr_chai`)의 파일 5개의 바이트 수(262,564 B 합계)뿐이고, 내용은 구문분석하지 않았고 받은 팩은 지웠다.
* 사고 하나: 코드 트리를 풀려고 `git archive <커밋> v2/Preprocess`를 부분 복제본에서 돌렸더니 경로를 무시하고 그 커밋 트리의 블롭 6,080개(1.3 GB)를 받았다. 임시 저장소 안의 팩만 지웠고(디스크 여유 0.7 GB까지 줄었다가 1.9 GB로 복구) 이후 `archive`는 쓰지 않는다. 코드 파일은 블롭 번호로 하나씩 읽는다.

## 1. 물음

validation-data에 저장된 열만으로, 저장된 확률(`p_*_training_prior`, `p_*`)과 저장된 최종 라벨(`primary_class`, `classification_status`)을 다시 만들 수 있는가.

## 2. 입력 범위

* 쓰는 것: 영역 폴더의 `objects_blind.csv.gz`(저장 열 111개, 모든 행), `objects.csv.gz`(전체 실행, 정답 위치 5″ 안 행), `objects_blind_evidence.csv.gz`·`objects_evidence.csv.gz`(근거 표, 정답 위치 3″ 안 행: `object_id`, `evidence_json`, `p_*`, `p_*_training_prior`), `qso_options_blind.csv.gz`(`object_id`, `ra`, `dec`, `r`, `base_class`; 아래 용도만), 그리고 코드 트리의 모형 파일(`fusion_weights.json`, `fusion_weights_gbm.npz`, `ls_gbm_model.npz`)과 사전 표.
* 열지 않는 것: 정확도·정밀도·재현율·옵션 비교, 정답 열, `truth/`. 비교 대상은 근거 파일의 모든 행이다. 채점 짝만 고르지 않는다.
* 입력 파일의 블롭 번호는 `facts/input_blobs.csv`에 고정한다(스냅숏 b8b02a83, 영역 400개 × 5종).
* 근거 파일이 없는 영역(A 1개, B 7개)은 행이 없어 분모에 들지 않는다(앞선 표의 같은 8개).

## 3. 코드 판 (ES (가))

* 파일을 만든 무렵의 판: 각 영역 데이터 커밋(영역당 하나, 5종 파일이 같은 커밋에서 갱신됨)의 첫 부모 트리다(`facts/code_versions.csv`, 400행). `v2/Preprocess` 트리는 둘뿐이다.
  * `85d43fbe8aa6…`: 묶음 A 200 + B 152 영역.
  * `0623fb24f65b…`: B 48 영역(데이터 커밋 2026-10-31 20:41Z 이후의 `58a1d254` 코드 커밋을 이은 것).
  * 두 트리는 `tests/test_vizier_mirrors.py` 하나만 다르다. Stage 5가 읽는 파일 10개(`05_likelihood_vectors.py`, `qso_options.py`, `nir_star.py`, `bgs_galaxy.py`, `sparse_priors.py`, `table_io.py`, `ls_gbm.py`, `fusion_weights.json`, `fusion_weights_gbm.npz`, `ls_gbm_model.npz`)의 블롭 번호가 두 트리에서 같고, `tests/`를 뺀 트리 항목의 합계도 같다(`facts/era_stage5_files.csv`). 그래서 판별 분할은 두 판 모두 같은 코드를 쓴다. 영역별 표지는 그대로 남기고 결과표에 `preprocess_tree` 열을 둔다.
  * 교차 확인: 두 워크플로(`v2_independent_truth.yml`, `v2_independent_truth_b.yml`)의 실행 목록에서 완료된 실행 6건의 `head_sha`가 가리키는 `v2/Preprocess` 트리도 위 둘 중 하나다(`facts/ci_runs.csv`; 취소된 실행 2건과 코드가 다른 실행 1건(`4c9e2e6d`)은 이 데이터와 무관하다: 영역 데이터 커밋은 모두 그 뒤다). 실행 목록 요청은 2회였다.
* 지금 판: 이 저장소 작업 가지의 `HEAD`(시험 실행 시점의 커밋과 `v2/Preprocess` 트리 번호를 `run_info.json`에 적는다). Stage 5 코드는 파일을 만든 무렵의 판보다 크게 다르다(2.44.0 개발본 → 현재). 어긋난 행은 사유를 따로 세되 해석하지 않는다.
* 모형·사전 표: 각 판의 트리에 있는 것을 쓴다(파일 무렵의 판은 위 10개 파일과 같은 트리의 `fusion_weights*`, 사전 표 파일).
* 파이썬 패키지: 당시 Actions는 `pip install pandas numpy scipy requests astropy astroquery pyvo`(고정 없음, Python 3.11.17)였고, 영역 작업 로그 1건(2026-10-30, 묶음 A, 작업 124358947270)의 `pip` 줄에 numpy 2.4.6, pandas 3.1.0, scipy 1.17.1이 적혀 있다(`facts/ci_packages.txt`). 같은 날 다른 작업의 버전이 같은지는 확인하지 않았다. 이 컨테이너의 기본 파이썬은 3.13.18, numpy 2.5.3, pandas 3.0.5, scipy 1.18.1이다. 주 실행은 numpy 2.4.6 / pandas 3.1.0 / scipy 1.17.1을 설치한 별도 가상환경(Python 3.13.18)에서 한다(Python 3.11은 쓰지 못한다). 기본 환경과의 차이는 진단 D3에서 따로 센다. 버전은 `run_info.json`에 남긴다.

## 4. 단계 (ES 1)

코드 위치는 파일을 만든 무렵의 판(`85d43fbe`)의 `05_likelihood_vectors.py` 줄 번호다.

* ① 융합(`evidence_json` → P): L518–520(마젤란 구름 안의 DSC-001 제거, `magellanic_region`은 `ra`·`dec`) → `fuse_many`(L220: 선형 로짓 + 나무 `ls_gbm`) → `P`(L539). 저장 열 `p_*_training_prior`(L707)와 비교한다.
* ② 사전 적용(P → Q): `Q = P × (훈련 사전/훈련 사전)`(L554, 영역 사전 미적용), 위치 사전(L563–564: 영역 안 Gaia G가 유한한 모든 행으로 10번째 이웃 밀도, `RHO_REF = 5.0e3`; 밀도가 없으면 위도·마젤란 인자), 등급 사전(L576), DESI WISE 컷(L581), X선 별 쪽 컷(L588), QSO 곱(L589), 행 합 1로 정규화(L617). 저장 열 `p_*`(L706)와 비교한다. 파일을 만든 무렵의 판에서 `p_*`는 Q와 같다(통일된 사전 층은 2.52.0부터).
* ③ 결정 가지(Q → 라벨): L618~L700. 가지의 순서: 큰 은하 안(`in_host`), 젊은 별 구성원, NIR 밝은 점원, BGS 은하 시험, 근거 없음 + 희박 사전, 근거 없음, 큰 운동(`moving`), 근거 충돌, 낮은 신뢰, 그 밖의 분류. 저장 열은 `primary_class`·`classification_status`(`objects_blind.csv.gz`; 전체 실행 행은 `objects.csv.gz`).
* 단계별 입력 분리:
  * ①: 실행 결과의 P.
  * ②: 융합 함수 `fuse_many`를 저장된 `p_*_training_prior`로 바꿔 끼우고(`used` 개수는 원래 함수가 돌려준 것을 쓴다) 같은 `run()`을 돈다. 결과 `p_*`를 저장된 `p_*`와 비교한다.
  * ③: ②와 같은 실행(저장된 P를 넣은 것)의 라벨을 저장된 라벨과 비교하되, ②에서 `p_*`가 저장값과 비트까지 같은 행에서의 일치율을 주 수치로 하고 전체 행의 일치율도 적는다.
  * 보조로 끝에서 끝까지 실행(바꿔 끼움 없음: `evidence_json` → 라벨)의 ①②③ 일치도 같은 표에 적는다.

## 5. 재구성 방식

* 표: 영역마다 `objects_blind.csv.gz` 전체(저장 열)에 `evidence_json`을 `object_id`로 붙인다(근거 파일에 있는 행만, 나머지는 `"[]"`). 비교는 근거 파일 행에서만 한다. 근거 파일에 있으나 표에 짝이 없는 행은 "짝 없음"으로 세고 버리지 않는다.
* 실행: 각 판의 `05_likelihood_vectors.run()`을 수정하지 않고 돈다. 예외 둘: (i) ②의 바꿔 끼움(위), (ii) 전체 실행 근거 행의 밀도(§9). 환경변수 `V2_*`는 모두 지운 깨끗한 환경에서 돈다(당시 워크플로 둘과 `independent_truth_field.py`에는 `V2_*`가 하나도 없다: `facts/ci_workflow_env.txt`; 저장소 수준 변수가 있었는지는 알 수 없다. 현재 판의 기본값은 그대로).
* 속도 경로: 근거 행만 모은 작은 표와 밀도 기준표를 따로 주는 경로(§9의 밀도 함수 바꿈)를 쓰되, 영역 5개(영역 이름 순서로 앞의 5개: 묶음 A에서 정렬한 첫 5개)에서 전체 표 경로의 출력과 비트까지 같음을 확인한 뒤에만 쓴다. 다르면 전체 표 경로를 쓴다.
* 다 쓴 원자료는 영역 단위로 지운다(§12).

## 6. "같다"의 기준 (ES (나))

* 라벨·상태: 문자열이 정확히 같아야 같다.
* 확률: 비트까지 같음(64비트 부동소수 비트 패턴 비교; NaN과 NaN은 같음)의 행 비율, 최대 절대 차이(둘 다 유한한 행), NaN이 한쪽에만 있는 행 수를 적는다. 허용 오차로 통과시키지 않는다. 설명용으로 차이가 1 ulp 이내인 행 수와 ulp 단위 최대 차이를 따로 적는다(통과 기준이 아니다).
* 저장값 읽기: 저장 파일의 확률은 `float_precision="round_trip"`으로 읽어 저장 텍스트가 뜻하는 정확한 실수를 쓴다. 입력 열도 같은 방식으로 읽는다. 원 실행은 이 값을 기본 구문분석기로 여러 단계를 거쳐 읽었으므로(Stage 4 → 5 → 분류기 → compact) 입력이 마지막 비트에서 다를 수 있다. 그 영향은 이 시험에서 따로 가를 수 없고 한계로 적는다.

## 7. 보고 범위 (ES (다), (바))

* 보고하는 것: 묶음(A, B)별 × 근거 파일 종류(`objects_blind_evidence` = 블라인드 실행, `objects_evidence` = 전체 실행)별 × 판(파일 무렵 / 지금)별로, 단계 ①②③의 재현된 행의 비율, 어긋난 행 수와 사유 표지(§8, §10의 표지), 위 §6의 확률 통계.
* 영역별 표(영역, 행 수, 단계별 재현 행 수)도 커밋한다. 영역 수준 값만이고 객체 단위 값은 커밋하지 않는다.
* 열지 않는 것: §2. 묶음 A와 B는 합치지 않는다.

## 8. 저장되지 않은 열 (ES (라))

정적으로(코드의 문자열 상수로) 뽑은 목록이며 하한이다(`facts/static_columns_era.csv`, `static_columns_now.csv`: 열 이름, `objects_blind`에 그 열이 있는 영역 수, 읽는 파일).

* ES가 든 다섯 개의 사정:
  * `ls_r_mag`, `pan_starrs1_dr2_meanobject__rMeanPSFMag`: 저장돼 있지 않다(0/400). 둘 다 r 등급 체인(`MAG_COLUMNS`: 이 둘, `sdss_dr18_photoobj__r`, `gaia_dr3__phot_g_mean_mag`; 앞에서부터 첫 유한한 값, 마지막에 5 < r < 30 검사)의 첫 두 칸이다.
  * `sdss_dr18_photoobj__r`: 저장돼 있지 않을 뿐 아니라 코드 주석(`qso_options.py`, 2026-11-30 `results_2026-11-30_rless_cause`)에 따르면 어떤 표에도 없는 열이다. 즉 원 실행에서도 체인에 기여하지 않았다.
  * `host_elliptical_radius`: 저장돼 있지 않다. 없으면 `in_host`가 모두 거짓이 된다(L497–L500, L642).
  * `gaia_dr3__gaia_release`: 파일을 만든 무렵의 판은 읽지 않는다(상수 `RHO_REF`). 지금 판만 읽고, 없으면 DR3로 읽는다.
* 정적 목록이 더한 것: 파일 무렵의 판이 읽는데 저장돼 있지 않은 열은 X선 4개(`chandra_csc_2_0__Fluxb`, `xmm_4xmm_dr13__Flux8`, `erosita_erass1__EXTLike`, `erosita_erass1__MLFlux1`; `xray_star_side`), `association_confidence__gaia_dr3`와 `catalog_confidence_gaia_astrometry`(마젤란 인자; 밀도를 못 잴 때만 쓰임), `gaia_dr3__phot_bp_mean_mag`(옵션 c4, 끔)이다. 지금 판은 이 밖에 `gaia_dr3__pmra_pmdec_corr`, `gaia_dr3__unreliable_astrometry`, `wise_footprint`, `wise_second` 등을 더 읽는다. 대신할 열이 없으므로 두 팔 모두에서 없는 채로 둔다. 어느 행이 이 값을 실제로 가졌는지 저장 파일로는 알 수 없고, 그 행이 몇 개인지도 모른다. 한계로 적는다.
* 두 판의 팔(ES가 정한 둘 + 진단 하나):
  * N("대신하지 않음"): 위 열이 없는 채로 둔다. r 체인은 Gaia G만 남는다.
  * S3("std_mag__*_r로 대신함", ES의 문구 그대로): `ls_r_mag` ← `std_mag__ls_r`, PS1 ← `std_mag__ps1_r`, SDSS ← `std_mag__sdss_r`. 이 세 열은 `objects_blind`에 200/200 있다. 이 열들이 대신하는 열과 같은 양이라는 증거는 없다(`std_mag__*`는 Stage 3의 표준화 등급). SDSS 칸은 원 실행에 기여하지 않았으므로 원본과 일부러 다르다.
  * S2(보조): S3에서 SDSS 칸을 뺀 것(원 실행에 있던 두 칸만 대신함).
  * O(진단, 블라인드 행만): `ls_r_mag` ← `qso_options_blind.csv.gz`의 `r`(같은 `object_id`). 이 `r`은 원 실행의 Stage 5 입력 표에서 `r_mag()`가 낸 값이다. 값 후보가 아니라 "r 체인이 빠진 입력의 전부인가"를 보는 진단이다. 전체 실행 행에는 짝이 되는 `r`이 없어 쓰지 않는다.
* 어느 쪽을 본 결과로 하는가: N이다. 물음이 "저장된 열만으로"이고 S2·S3·O는 저장 열이 아닌 것을 쓰거나 다른 열을 대신 쓰기 때문이다. S2·S3·O는 같은 표 옆에 적는다.
* "만들지 못함"(N): 단계 ②와 ③에서 행의 출력(②는 `p_*` 세 개, ③은 라벨·상태)이 N과 S3에서 서로 다르면 그 행은 N에서 "만들지 못함"으로 센다. 이유: 없는 열을 채우는 방식에 따라 출력이 달라지는 행은 저장 열만으로는 값이 정해지지 않는다. 나머지 행은 N의 출력이 저장값과 같으면 "재현됨", 다르면 "어긋남(대체와 무관)"이다. 단계 ①(P)은 이 열들을 읽지 않으므로 "만들지 못함"이 없다. 이 기준은 N≠S3라는 기계적 규칙이고 어느 행이 실제로 그 열을 필요로 했는지는 말해 주지 않는다(대체값이 우연히 같으면 놓친다). 표에는 (N이 저장값과 같음/다름) × (N=S3 / N≠S3)의 네 칸을 모두 적어 다른 정의로 다시 셀 수 있게 한다.

## 9. 밀도 입력 (ES (마))

* 위치 사전의 밀도(`density_prior`)는 영역의 Gaia G가 유한한 모든 행으로 트리를 만든다. 원 실행의 표는 Stage 4 증거 표이고, 저장된 `objects_blind`는 분류기 이후의 표라서 둘의 행 집합이 같지 않다(`qso_options_blind`가 영역당 최대 20행 더 많은 영역이 A 146·B 123개; 앞선 사실 확인).
* 주 계산: 기준표 = `objects_blind`의 행(블라인드·전체 실행 모두). 전체 실행(`objects_evidence`)의 근거 행은 `objects.csv.gz`(5″ 안 행만)에서 오므로 질의 위치는 그 행의 `ra`·`dec`이고 트리는 `objects_blind`의 Gaia G가 유한한 행으로 만든다. 이 한 군데만 밀도 함수 `QSO_OPT.density_prior`를 같은 코드의 입력만 바꾼 것으로 바꿔 끼운다(트리를 만드는 표와 질의 표를 분리). 블라인드 실행에서 이 바꿈이 원래 함수와 비트까지 같은 밀도를 낸다는 것은 합성 시험과 §5의 5개 영역 대조로 먼저 본다.
* 밀도에 주는 영향(상·하한): 행을 더하면 10번째 이웃 거리는 줄기만 하므로 밀도는 더 높아질 수만 있다. 하한 = `objects_blind` 행 + (없음), 상한 = `objects_blind` 행 + `qso_options_blind`에만 있는 행 전부(그 행들의 G가 모두 유한하다고 본 경우; 위치는 `qso_options_blind`의 `ra`·`dec`). 원 실행의 밀도는 이 둘 사이에 있다(그 행들의 G를 알 수 없다). 영역·묶음별로 (a) 밀도가 두 기준표에서 다른 근거 행 수와 상대 차이의 최대, (b) 하한 기준표와 상한 기준표 각각에서 `p_*` 비트 일치율을 적는다. 주 결과는 하한이다.
* 한계: 전체 실행의 행 집합은 블라인드와 다를 수 있다(분광 수집기가 더하는 행). 전체 실행의 밀도에 `objects_blind`를 쓰는 것은 ES가 정한 근사다. 두 실행의 Gaia G가 유한한 행이 같은 천체들이라는 확인은 이 시험의 범위 밖이다.

## 10. 저장된 라벨과 부모 행 (ES 2, 3)

* 저장된 라벨: 블라인드 근거 행 → 같은 영역 `objects_blind`의 `primary_class`·`classification_status`(`object_id`로 이음). 전체 실행 근거 행 → 같은 영역 `objects.csv.gz`의 같은 열.
* 먼저, 같은 영역 `qso_options_blind`의 `base_class`와 `objects_blind`의 `primary_class`가 같은 행 수를 센다(`object_id`로 이음): (a) 두 파일의 모든 행, (b) 블라인드 근거 행. `base_class`는 파일 무렵 코드의 Stage 5가 낸 라벨이고 `primary_class`는 그 뒤 후처리(`host_groups`, `detection_quality`, `radio_sources`, `clusters`)를 거친 라벨이다. 이 수가 ③의 비교에서 후처리가 만드는 차이의 크기를 준다. 라벨 비교(③)는 `primary_class`와 `base_class` 양쪽에 대해 적는다.
* 부모 분류를 받는 행: `objects_blind`(전체 실행은 `objects.csv.gz`)의 `parent_object_id`가 비어 있지 않은 행. 이 행의 라벨은 Stage 5가 자기 근거로 낸 것이 아니라 모체에서 물려받는다(`host_groups.consolidate` 등). 위 모든 표에서 부모 행은 따로 세어 두 줄로 적는다.
* 사유 표지(어긋난 행에 붙인다, 중복 허용): P 불일치(①), Q 불일치(②), N≠S3, 부모 행, `p_*`가 NaN인 행(문헌 전용), `classification_basis`가 `evidence`가 아닌 행(규칙 가지), 라벨은 같고 상태만 다른 행. 사유 표지별 행 수만 적는다.

## 11. 진단 (본 결과가 아니다)

* D1: 라벨 위치 대응. 근거 파일의 `object_id`가 `objects_blind`·`qso_options_blind`에 모두 있다는 앞선 사실을 행 수로 다시 센다(짝 없음).
* D2: O 팔(r 체인이 모자란 입력인가). 블라인드 행에서 `r`(저장된 replay 값)과 N·S3의 r 체인 결과가 비트까지 같은 행의 비율.
* D3: 패키지 판 영향. ① 단계(`fuse_many`)만, 같은 입력·같은 코드로 CI 무렵 패키지(가상환경)와 이 컨테이너의 기본 패키지에서 각각 돌려 P가 비트까지 다른 행 수.
* D4: 분류기 이후 단계에서 `p_*`가 바뀌는지 여부는 보지 않는다(저장 파일에 `p_*`는 Stage 5 출력의 것만 있다).

## 12. 운영

* REST 호출(GitHub API) 상한은 이 시험 전체에서 100회. 지금까지 8회(트리 목록 1, 실행 목록 2, 작업 목록 2(1회 502 실패), 작업 로그 1, 호출 한도 조회 2). 이후 호출 전에 `gh api rate_limit`을 부르고 장부에 적는다. 장부는 결과 폴더의 `rest_ledger.txt`에 둔다.
* 코드와 데이터는 git으로 읽는다(REST 아님): `validation-data`는 `git fetch --filter=blob:none`으로 한 번 받았고(`vd.git`, 커밋 2,990개, 3 MB), 파일은 `git cat-file --batch`로 블롭 번호를 하나씩 읽는다(그때그때 팩이 하나씩 생긴다). 영역 단위로 처리한 뒤 그 팩만 지운다.
* 디스크: 여유 1.7 GB. 입력 블롭 합계는 `objects_blind` 1.41 GB(A 741 MB, B 668 MB), `qso_options_blind` 207 MB, 나머지 약 70 MB다. 한 번에 한 영역의 블롭만 받고 처리한 뒤 지운다.
* 천문 서비스 요청 0건. 원자료는 커밋하지 않는다. 결과표와 도구만 작업 가지(`ccr-68f28268-l0opfu`)에 커밋한다. validation-data·리뷰 가지·main에는 올리지 않는다. 잠긴 파일(E7b)과 C10·C13 코드는 건드리지 않는다. 출력 디렉터리를 쓰는 도구는 `run_info.json`을 남긴다(`v2/benchmark/run_info.py`).
* 도구와 시험은 값 전에 합성 표로 만들고 시험한다(변이 시험 포함). 합성 시험은 값을 열지 않는다.
* 이 커밋의 내용: 이 문서, `facts_probe.py`(구조 사실 도구: 이력·트리·실행 목록·정적 열 이름만 읽고 값은 읽지 않는다. 다시 돌리면 `facts/`의 CSV 6개가 바이트까지 같게 나온다. 시험은 값 전의 도구 커밋에서 더한다), `facts/`(CSV 6개, `ci_packages.txt`, `ci_workflow_env.txt`, `run_info.json`). 재구성 도구는 아직 없다.

## 13. 한계 (RS가 정한 것 + ES 보탬 + 작업 세션)

* 결과는 10월 말 융합 확률 위의 효과이고 지금 융합의 것이 아니다.
* 독립 영역의 정답도 선택된 표본이다. 이 시험은 정답을 열지 않는다.
* 묶음 A·B는 이미 결정에 쓴 자료다. A: 2.39.0–2.40.0의 사전 선택. B: 2.41.0 `nir_star`(05 L745–750), 2.49.0 연관 반경 보정(`01_source_association.py` L292), 2.50.0 기권 문턱. 후보를 나중에 잴 때는 미리 정한 변형 하나만 잰다. 이번 시험은 그것과 별개다.
* 저장되지 않은 열(§8)은 저장 파일로는 채울 수 없다. 대신할 열이 있는 r 체인만 팔로 가른다.
* 입력 값의 마지막 비트는 원 실행의 여러 단계 텍스트 변환을 거쳤다(§6).
* 근거 행 집합은 정답 위치 3″ 안의 객체로 골라진 것이다(`compact`). 정답에 가까운 행만 들어 있다.
* 패키지 판: 당시 3.11.17 / numpy 2.4.6 / pandas 3.1.0 / scipy 1.17.1(작업 1건에서만 읽음)과 이 시험의 실행 환경(Python 3.13)은 파이썬 판이 다르다.

## 14. ES가 확인할 것 (값 전에 정한다)

1. 본 결과의 팔: N(저장 열만). S2·S3·O는 옆 열. 괜찮은가.
2. "만들지 못함"의 기계적 정의(N≠S3). 다른 정의가 있는가.
3. ES의 다섯 열 가운데 `sdss_dr18_photoobj__r`는 원래 없던 열이고 `gaia_dr3__gaia_release`는 파일 무렵의 판이 읽지 않는다. 그래서 S3(ES의 문구)와 S2(원 실행에 있던 두 칸만)를 둘 다 두었다. 진단 O는 ES가 정한 항목이 아니다(블라인드 행만, 본 결과 아님). 빼야 하면 뺀다.
4. 전체 실행 근거 행(`objects_evidence`)은 `objects.csv.gz`의 5″ 안 행만 입력으로 쓰고 밀도는 `objects_blind` 기준이다. 괜찮은가.
5. 속도 경로의 대조에 쓸 5개 영역(정렬한 앞의 5개)은 값을 보기 전에 정한 것이다.
