# N1 COSMOS 정답 짝 측정: 도구가 정의를 어떻게 읽는지 (값 전 기록, 2026-12-21)

**이 문서는 어떤 값도 열기 전에 쓰고 커밋한다.** 정의는 연구 방향 세션의 `v2/PREREG_DRAFT_N1_COSMOS_TRUTH_PAIRS_2026-12-21.md`(가지 `ccr-f5e362a7-736icf`) **2판(`8454e70`) + 부록 A(`981a582`), 파일 blob `1a4dbfab…`** 이다. 이 문서는 정의를 바꾸지 않고, 정의의 문장을 코드가 어떻게 읽는지와 정의에 없어서 값 전에 정한 것(§4)만 적는다. 정의의 예측(P1–P5)과 읽는 규칙(§6)은 **도구가 적용하지 않는다**(§5).

도구: `benchmark/n1_n3/n1_cosmos_truth.py`(`run` / `report` / `check`), 순수 함수는 `n1_cosmos_lib.py`, 시험은 `Preprocess/tests/test_n1_cosmos_truth.py`, 변이 시험은 `mutation_check_cosmos.py`.

## 1. 무엇을 하나

물음(정의 §1): 단계 1이 적외선 앵커(AllWISE, 2MASS PSC)에 붙이는 광학 행(Legacy Surveys DR10, SDSS DR18, Pan-STARRS1 DR2) 가운데, **앵커 카탈로그의 컷(`normalized_separation > max_nsep`) 밖에 있는 짝**은 몇 %가 COSMOS2020 기준의 정답 짝인가.

- `run`: 영역마다 **단계 1만** 한 번(체크아웃의 코드, main 기본값, `_child_stage1.py`, 오프라인), 짝·앵커·판정을 작은 표로 남긴다. 천문 서비스 요청 0건.
- `report`: 멈춤 조건(§3.9)을 먼저 검사하고, 통과해야만 정의 §4의 표를 쓴다. **판정 문장은 쓰지 않는다.**
- `check`: 값을 열기 전의 동일성 점검(§6). 출력은 불리언과 불일치 개수뿐이다.

영역은 `deep_cosmos_1` … `deep_cosmos_9`뿐이다(부록 A (가): 분할 (A)). **`deep_cosmos_10` … `26`은 이름으로 거절한다**(`canonical_field`; `run`·`check`의 `--fields`, `read_field`, 플럭스 매니페스트의 영역 이름, `report`가 읽는 `fields.csv`가 모두 이 함수를 지나고, 잠근 이름이 하나라도 있으면 아무것도 읽거나 쓰지 않고 멈춘다). 5개 영역 민감도(1, 2, 4, 5, 8)는 같은 9개 영역의 부분집합이라 새로 읽는 폴더가 없다.

## 2. 입력

| 입력 | 어디서 | 확인 |
|---|---|---|
| 단계 1 원시 폴더 `deep_cosmos_N` (N = 1…9) | `validation-data` 가지 `deep_cosmos1/45325505343/deep_cosmos_{1..9}.tar.gz`를 작업 폴더에만 풀었다(main에 넣지 않았다). `truth/` 하위는 풀지 않았다 | `field.json`과 `search.json`의 위치·반경이 일치해야 한다(1e-6°, 1e-9′ 안) |
| COSMOS2020 Classic 플럭스 표 | 워크플로 실행 46556110303의 산출물 `deep-deep_cosmos_1` … `9`의 `flux/deep_cosmos_N.csv.gz`(10–26의 산출물은 받지 않았다). 산출물 1–9를 받기 위한 읽기 전용 GitHub API 호출 10건이 전부이고 천문 서비스 요청은 0건이다 | 파일 이름이 `<영역>.csv.gz`여야 하고, 행 수와 SHA-256이 `--flux-manifest`와 같아야 한다. 필요한 열(`FLUX_COLUMNS` = 위치, `HSCimagAuto`, `FIRACCH1`, `FUVISTAKs`)이 없으면 멈춘다 |
| 산출물 id와 zip SHA-256 | `--artifact-manifest` | `run_info.json`의 `extra.flux_artifacts`에 줄 그대로 적는다 |
| 문턱 `max_nsep` | `n1n3_measure.thresholds_from`(체크아웃의 main 기본값: AllWISE 1.75, 2MASS PSC 2.5) | N1 도구와 같은 함수 |

`run`은 `M.require_isolated_network()`로 네트워크 인터페이스가 있으면 시작하지 않고(`unshare -n` 필요), 영역마다 요청 상한 기록(`V2_HTTP_CAP=1`)이 **정확히 한 줄(cap 1, sent 0)** 있어야 한다. `sent` 합이 0이고 기록 수가 영역 수와 같을 때만 종료 코드 0이다.

## 3. 정의의 문장을 도구가 읽는 방식

### 3.1 정답과 기준 집합 R

정의 §3은 2.60.9 `association_truth/measure_association.py` 머리말의 정의를 그대로 쓴다고 했다. 그래서 **그 모듈을 불러 쓴다**(`importlib`로 파일에서; 패키지가 아니라 `association_ambiguity/candidate_truth.py`가 쓰는 방식 그대로). 상수(`LOWRES`, `ID_RADIUS` 0.6″, `REF_MAG` 25, `BLEND_REACH` 3, `ACCEPT_FRACTION` 0.25)와 `load_truth`, `Sky`, `expected_counterparts`는 복사하지 않는다.

- 버린 대안: 정의를 이 모듈 안에 다시 쓰기. 복사본이 원본과 어긋날 수 있고, 새로 쓰는 순간 값을 보고 고를 여지가 생긴다(정의 §8의 첫 항목과 같은 이유).
- **R** = `HSCimagAuto < REF_MAG`(엄격한 부등호; i = 25인 광원은 R에 없다. 시험이 25.0 경계를 확인한다).

### 3.2 광학 행의 정답 id t(o)

단계 1 행 o **자신의** `ra`, `dec`에서 0.6″ 안의 가장 가까운 R의 광원(`Sky.nearest`). 없으면 −1(식별 안 됨). 위치가 유한하지 않은 행도 −1이다. 정답 id는 정답 표의 행 인덱스이고, 앵커의 기대 대응체와 같은 id 공간이다.

- 정의의 "행 o에서"를 행 자신의 위치로 읽었다. `catalog_object_id`로 카탈로그 원표를 다시 찾아 위치를 얻는 길은 쓰지 않았다(원표를 다시 읽을 필요가 없고, 단계 1이 실제로 쓴 위치가 판정에 쓰인다).
- 분해 카탈로그 여섯 개(LS, PS1, SDSS, Gaia, SGA, Galaxy Zoo)가 모두 t(o)를 받는다. 규칙 칸은 앞의 셋이다(§3.4).

### 3.3 IR 앵커의 기대 대응체

앵커 위치는 **묶음의 `object_ra` / `object_dec`**(묶음 안 모든 행에서 같은 값)이다. 앵커 행이 그 위치에 있다는 것은 전제로 세고 멈춤 조건에 건다(`n_anchor_not_at_position`). 첫 행의 위치를 쓰지 않은 이유: 묶음 안 행 순서에 결과가 좌우된다(시험의 G2는 광학 행이 먼저 오게 만들어 이 선택을 고정한다).

- 앵커 표(앵커 행 하나, 가장자리 조건, 앵커 행 식별)는 `n1_post_lib.anchor_table`을 **그대로** 부른다. 거기에 앵커 위치 두 열만 더한다.
- 기대 대응체는 `MA.expected_counterparts`: AllWISE는 IRAC ch1(FWHM 6.1″), 2MASS PSC는 UltraVISTA Ks(2.5″), 3 FWHM 안, w = F·exp(−r²/2s²), s = FWHM/2.355, 지배 광원 = argmax, 허용 집합 = w ≥ 0.25·최대. **정답 광원 전체**가 후보다(R만이 아니다; 정의 §3이 "정답 광원 k마다"라고 적었다). 양의 플럭스 광원이 없으면 지배 광원 −1, 허용 집합 비어 있음.
- 오답 짝의 내용 표(§4.3)에 쓰는 가중치 w는 정의의 식을 `source_weight`로 다시 계산한다(`expected_counterparts`는 argmax와 집합만 돌려준다). 플럭스가 0 이하이거나 NaN이거나 3 FWHM 밖이면 0이다(시험이 음의 플럭스를 확인한다).

### 3.4 짝과 판정

짝 (o, a) = 앵커가 AllWISE 또는 2MASS PSC인 묶음에 든 광학 행(`association_status == "matched"`). 앵커가 LS 등 광학 행인 묶음은 짝이 아니다(N1의 `m_rows`와 같다). `out` = `normalized_separation >` 앵커 카탈로그의 `max_nsep`(**엄격**; 컷과 정확히 같으면 안). 정규화 이격이 비어 있으면 `out`도 `in`도 아니고 `nsep_missing`으로 표시해 세지 않는다.

| 판정 | 관대 | 엄격 |
|---|---|---|
| 정답 | t ∈ A(a) | t == 지배 광원 |
| 오답 | t가 있고 위에 없음 | 같음 |
| 모름 | t 없음, 또는 A(a) 없음 | t 없음, 또는 지배 광원 없음 |

p = 정답 / (정답 + 오답). 모름은 분모에서 빼고 따로 센다. p_out은 컷 밖, p_in은 컷 안이다.

- **규칙 칸의 광학 카탈로그 = `n1n3_lib.OPTICAL_CATALOGS`**(LS, SDSS, PS1; N1 M_out의 정의와 같은 상수). Gaia·SGA·Galaxy Zoo 행의 짝은 `rule=False`로 표에 남기고 층(서술)으로만 낸다.
- **`rule_identity_mismatches`**: 이 도구의 짝 표에서 `rule` 행이 `n1n3_lib.m_rows`와 행 단위로 같은지(행 집합, 앵커, 문턱, `out`)를 영역마다 센다. 0이 아니면 멈춘다.
- 버린 대안: `m_rows`를 고쳐 Gaia 등을 더하기. N1 도구 파일은 고치지 않는다는 조건이고, 고치면 앞의 N1 측정의 재현이 깨진다. 짝 표를 새로 만들고 `m_rows`와의 동일성을 증명하는 쪽을 택했다.

### 3.5 컷 안팎·가장자리

컷은 3.4와 같다. 가장자리는 부록 A대로 **N1 함수의 규칙(영역 중심에서 반경 − 30″ 이내)** 이다. 정의 §3의 "6′ − 18.3″"를 포함하는 더 엄격한 조건이고, 플럭스 표 반경 6.35′이 3 FWHM 여유를 충족한다. 가장자리 밖 앵커의 짝은 표에는 남기되(`in_edge=False`) 세지 않는다.

### 3.6 구간

- 영역 부트스트랩: 영역을 복원 추출(`multinomial`로 영역별 횟수 벡터를 만들고 분자·분모에 곱한다; 영역을 하나씩 뽑는 반복문과 분포가 같다). **2,000회, 씨앗 20261221**(작업 지시일; 값과 무관하게 정했다). 모든 칸이 같은 씨앗·같은 영역 수라 칸마다 같은 재표본을 쓴다. 구간은 비율이 정의된 재표본의 2.5 %–97.5 % 백분위수이고, 분모가 0인 재표본 수(`boot_n_undefined`)를 적는다.
- Wilson 95 %: 합친 (정답, 정답 + 오답)에 대한 표준 식, 0과 1로 자른다.
- **넓은 쪽**: `wide_lo` = 두 구간 하한의 작은 쪽, `wide_hi` = 두 구간 상한의 큰 쪽(한쪽이 NaN이면 다른 쪽을 쓴다). 정의 §3·§6이 규칙에 쓰라고 한 열이고, **도구는 이 열을 적기만 하고 규칙을 읽지 않는다.**

### 3.7 보고 (정의 §4)

| 정의 | 표 (`report/`) |
|---|---|
| 1. 영역별·합계, 앵커 카탈로그별 | `counts_by_field.csv`(영역 × 앵커 범위 × 컷 안/밖 × 판정 수; 짝이 없는 칸도 0으로 채운다), `summary_pooled.csv`(범위·쪽·관대/엄격별 p, Wilson, 부트스트랩, 넓은 쪽, 모름 비율) |
| 2. 층(서술) | `strata_opt_catalog.csv`(Gaia·SGA·Galaxy Zoo 포함, `in_rule_scope` 표시), `strata_type_group.csv`, `strata_sep_bin.csv`, `strata_r_stratum.csv` |
| 3. 오답 짝의 내용 | `wrong_content.csv`: 오답 짝의 정답 광원이 앵커 지배 광원에서 떨어진 거리(″)의 분위수(5, 25, 50, 75, 95), 그 광원의 w / w(지배) 분위수 |
| 4. X1의 값어치 | `x1_value.csv`: 컷 밖을 모두 끊으면 잃는 정답 짝 수와 없어지는 오답 짝 수(관대·엄격) |
| 5. N1 대조 | `n1_contrast.csv`: M_out / M 비와 컷 밖 짝의 이격 분위수. `--n1-report DIR`(첫 N1 측정의 `rless_third` 보고서)를 주면 그 값을 **바꾸지 않고** 옆에 붙인다 |
| 6. 5개 영역 민감도 | `summary_pooled.csv`의 `fields 1,2,4,5,8 (sensitivity)` 묶음, `wrong_content_5fields.csv`, `n1_contrast_5fields.csv` |

층(서술)은 규칙에 쓰지 않는다. LS 형태 묶음과 LS r 구간은 N1의 `ls_type_group`, `ls_r_stratum`을 그대로 쓴다(정의 §4-2: "§12.7에서 미리 정해 둔 것").

### 3.8 N1 함수를 그대로 쓰는 곳

`run_stage1`(`n1_chance_match`), 앵커 표·전제 개수(`n1_post_lib`), `groups_table`·`m_rows`·`bin_label`·`OPTICAL_CATALOGS`·`ANCHOR_CATALOGS`(`n1n3_lib`), `ls_type_group`·`ls_r_stratum`·`sep_arcsec`·`ANCHORS`·`read_ls_info`(`n1_chance_lib`), `read_assoc`(`n1_post_hoc`), 격리·요청 상한 읽기(`n1n3_measure`). **이 파일들은 고치지 않았다**(변이 시험이 시작·끝의 SHA-256 동일을 단언하고, `run_info`가 읽은 파일들의 SHA-256을 `extra`에 적는다).

### 3.9 멈춤 조건 (`report`가 표를 쓰기 전에 검사; 하나라도 걸리면 `STOP.json`과 종료 코드 2, 표는 하나도 쓰지 않는다)

잠근 이름(10–26)이나 다른 이름이 `fields.csv`에 있음; `sent_total` ≠ 0; 요청 상한 기록 수가 영역 수나 기대 수와 다름; 상한에 걸려 멈춘 실행; 상한 값이 [1]이 아님; 전제 열 `n_anchor_rows_not_one`, `n_anchor_not_at_position`, `n_rule_identity_mismatch`, `n_rule_nsep_missing` 가운데 0이 아닌(또는 NaN인) 값; 가장자리 안 앵커 0; R이 비어 있음; 플럭스 파일이 매니페스트와 다름.

## 4. 정의에 없어서 값 전에 정한 것

- **이격 구간 경계**: 1, 2, 3, 4, 6″(`SEP_BINS`: <1, 1–2, 2–3, 3–4, 4–6, ≥6). 정의 §4-2는 "이격(″) 구간"만 적었다. 정의 P2가 컷 밖 짝의 이격 중앙값을 2.8″로 어림하므로 1–4″는 1″ 간격으로 나누고, 4–6″과 AllWISE PSF의 FWHM(6.1″) 이상을 따로 두었다. 이격은 짝의 `match_separation_arcsec`다.
- **부트스트랩 씨앗과 횟수**: 2,000회(정의), 씨앗 20261221.
- **오답 짝 내용의 분위수**: 5, 25, 50, 75, 95(N1 이격 분위수와 같은 다섯 점).
- **모름 비율의 분모**: 그 칸의 **짝 전체**(정답 + 오답 + 모름). 정의 P4와 §6의 "컷 밖 짝의 모름"을 이렇게 읽었다.
- **세지 않는 짝**: 앵커가 가장자리 밖이거나 정규화 이격이 없는 짝. 둘 다 표에는 남고(`in_edge`, `nsep_missing`), 규칙 칸 짝의 정규화 이격 결측은 멈춤 조건이다.
- **N1 대조의 앵커 범위**: 첫 N1 측정에서 복사하는 쪽은 실행 `real`, 범위 `all`, 행 `real (M_out)`뿐이다(옮긴 실행·범위가 좁은 행은 복사하지 않는다).
- **`report`의 영역 묶음 표지**: 9개 영역이면 `fields 1-9`, 그 밖이면 `N fields`(시험용 부분 실행 구별).

## 5. 도구가 하지 않는 것

- 정의 §6의 읽는 규칙, 판정("올린다/그대로/미정"), 표본 하한·모름 상한·분할 민감 조건의 적용, P1–P5 채점. 이것들은 연구 방향·평가 세션의 몫이고 도구의 표 열에는 판정 단어가 없다(시험이 `summary_pooled`의 열에 `reading`, `decision`, `verdict`가 없음을 확인한다). 보고 머리글은 "규칙을 적용하지 않았다"고 적고, 규칙이 읽을 열(`wide_lo`, `wide_hi`)만 적어 둔다.
- X1 사전등록의 설계(컷 밖 짝이 끊긴 뒤 어디로 가는지)는 보지 않는다(정의 §4-4).
- 10–26번 영역, 새 천문 서비스 요청, 앞의 N1 도구 파일의 수정, `Preprocess` / `Classifier` 코드의 수정.

## 6. 값 전 점검

1. **합성 시험**: `test_n1_cosmos_truth.py`. 손으로 만든 세계(정답 광원 8개, 앵커 5개, 묶음 6개, 광학 행 16개)에서 모든 판정, 개수, 가장자리, 컷 경계, 층, 부트스트랩·Wilson(독립 계산과 비교), 멈춤 조건, 영역 이름 거절(잠근 17개 × 4가지 꼴), `run` / `report` / `check` 끝까지(단계 1은 손으로 만든 표를 쓰는 대역으로 바꿈)를 확인한다.
2. **변이 시험**: `mutation_check_cosmos.py`. 한 군데만 틀리게 만든 사본 176개(영역 이름 거절 17, 상수 7, 정답 id·기대 대응체 16, 짝 14, 층 5, 판정 15, 전제 6, 세기·구간·표 35, 입력 15, 실행 11, 멈춤 조건·보고 20, 점검 15)에 시험 파일을 돌려 하나라도 실패하면 "잡힘"이다. 살아남은 것은 시험을 더하거나, 결과가 같을 수밖에 없는 변경으로 사유를 적는다(`EQUIVALENT`). **체크아웃의 도구 파일은 건드리지 않는다**(사본에서만 돌고, 시작·끝 해시를 비교한다).
3. **실제 영역 동일성 점검** (`check`, `unshare -n`): 영역마다 단계 1을 **두 번** 돌려 짝 표와 앵커 표가 같은지, 앵커 행이 묶음마다 하나이고 앵커 위치에 있는지, 규칙 행이 `m_rows`와 같은지, 플럭스 파일이 매니페스트와 같은지, 요청 0건인지를 본다. 그리고 실제 단계 1 표에 **합성 정답**(행 자신의 위치에서 만든 정답 표)을 넣어 판정 경로의 구조 불변식(관대/엄격의 모름이 같음, 엄격 정답은 관대 정답, 판정 값이 세 단어 중 하나)을 확인한다. **COSMOS2020의 어느 광원도 개수에 들어가지 않고**, 출력은 불리언과 불일치 개수뿐이다.
4. `test_run_info.py`가 이 도구의 `--out`과 `run_info` 연결을 확인한다.

점검 결과는 `v2/benchmark/n1_n3/results/n1_cosmos_truth/tool_<커밋>/`에 둔다(변이 시험 결과 JSON과 그 `run_info`, 영역별 동일성 점검).

## 7. 값 단계 절차 (값 전 점검과 평가 세션 확인 뒤에만)

```
unshare -n python benchmark/n1_n3/n1_cosmos_truth.py run --raw-root RAW --flux-root FLUX --out OUT --scratch SCR \
    --flux-manifest flux_manifest.txt --artifact-manifest artifact_manifest.txt     # 영역 1–9 (--fields 생략)
python benchmark/n1_n3/n1_cosmos_truth.py report --out OUT --n1-report <rless_third 보고서 폴더>
```

`run`의 종료 코드가 0이 아니거나 `report`가 멈추면 **표를 만들지 않고** 이유만 알린다. 값을 연 뒤 요약은 평가 세션에 먼저 보내고, 커밋·푸시 범위는 평가 세션의 규칙을 따른다. 값을 본 뒤에 더하는 계산은 "값을 본 뒤"로 표시하고 정의의 규칙에 쓰지 않는다.

## 8. 한계

- 정의 §7의 한계가 그대로다: 하늘 한 곳, 팔 B(griz)에 가까운 깊이, i ≥ 25 광원이 R에 없음, IRAC ch1이 W1의 대용, 0.25 문턱과 3 FWHM은 2.60.9의 선택.
- 이 도구는 단계 1의 **짝**만 판정한다. 최종 분류가 틀렸는지는 별개다.
- 정답 id는 행 자신의 위치로 정하므로 0.6″ 안에 R의 광원이 둘 이상이면 가장 가까운 하나만 쓴다(정의의 "가장 가까운"과 같다).
- 변이 시험은 시험이 **잡는 오류의 종류**를 보여 줄 뿐이고, 실제 단계 1 산출에 대한 판정의 옳음은 합성 시험과 위 동일성 점검(구조 불변식)까지만 증명한다. 판정이 COSMOS2020의 실제 표에서 맞는지는 값 단계의 서술 표(오답 짝의 내용)로 눈으로 보아야 한다.
