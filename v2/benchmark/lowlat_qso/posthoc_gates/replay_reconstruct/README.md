# 오프라인 재구성 시험 도구 (`replay_reconstruct`)

물음(`PREREG_RECONSTRUCTION_2026-12-11.md` §1): `validation-data`에 저장된 열만으로 저장된 확률(`p_*_training_prior`, `p_*`)과 최종 라벨을 다시 만들 수 있는가. 천문 서비스 요청 0건, GitHub REST 호출 0건(도구가 하는 호출은 없다). 이 폴더의 도구는 가능성 시험 도구이며 후보 시험이 아니다. 판정·해석은 하지 않고 개수·비율·경로만 낸다.

상태: 도구·합성 시험·변이 시험(145개 모두 잡힘)이 끝났다. 값 단계: 통제를 통과했고, 영역 실행 중 결함 하나를 찾아 고쳤으며(사전 등록 §16.5, 12번), 도구 커밋 `bc74933` 하나로 400개 영역을 era·now·D3 두 다리(CI 무렵 패키지, 기본 패키지) 모두 다시 돌렸다(오류 없음). 결과표는 `results/values/`이고 읽기·해석은 ES·RS가 한다. 이 폴더의 문서는 도구와 실행 절차를 적은 것이며 재생 판정 수치의 해석을 담지 않는다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `recon_lib.py` | 엔진. 비트 비교(`same_bits`, `compare_float`, `same_str`), 판(`Version`: 코드 트리를 새로 적재), "지금 판"의 코드 증명(`tree_id_of_dir`, `verify_code_identity`), 열 접근 기록기(`Recorder`, `RecordingFrame`), `fuse_many` 바꿔 끼움(`FuseInjection`), 밀도 함수 바꿔 끼움(`DensityInjection`), 표 만들기(`build_table`, `apply_arm`), 한 번의 실행(`run_stage5`), 깨끗한 환경 검사, 부동소수 읽기 방식 측정(`exact_float_kwargs`) |
| `recon_field.py` | 한 영역·한 근거 종류의 계수(`compare_kind`), 8칸 표, 사유 표지, 영역 안 저장 열만의 교차표(`cross_tables`), 읽는 말(`words`) |
| `recon_run.py` | 팔 실행(`run_arm`: 자체 융합 실행과 저장 P 주입 실행 두 번), 한 영역 처리(`process_field`), 속도 경로 대조(`control_compare`) |
| `recon_io.py` | `validation-data`의 블롭 읽기(`BlobStore`: fetch → `cat-file` → 팩 삭제), 디스크 보호(`DiskStop`), 저장 표 읽기 |
| `reconstruct.py` | 실행기: `controls`, `fields`, `aggregate`, `compare-env`(D3), `compare-cache`(두 캐시의 영역 파일이 같은 바이트인가). 지금 판은 `--now-commit`의 코드 증명이 있어야 돈다(`code_identity`). 영역마다 그 영역을 계산한 도구 코드의 기록을 곁파일(`<캐시>/<판>/tool/`)에 남긴다 |
| `picked_columns.py` | 도구가 저장 표에서 이름으로 고르는 열을 AST로 모아(문자열 상수 + 만들어지는 이름) `replay_facts`의 열 목록(`columns_by_kind.csv`)과 맞춘 표를 쓴다(`results/picked_columns/`) |
| `strip_compare.py` | 증거 도구(영역 계산 코드가 아님): 새 캐시의 영역 파일에서 `ref.absent.*` 키를 빼면 옛 캐시의 바이트와 같은가 |
| `mutation_check.py` | 변이 시험(145개). 도구 파일은 건드리지 않고 임시 복사본에만 변이를 넣는다 |
| `facts_probe.py`, `facts/` | 값 전 사실 확인(이력·트리·정적 열 이름). 사전 등록 문서에 묶여 있다 |
| `results/rest_ledger.txt` | REST 장부(11/100) |
| `results/mutation/`, `results/mutation_history/` | 변이 시험 결과표(최종 145개: 145 잡힘)와 앞선 실행 기록(`NOTE.txt`) |
| `results/picked_columns/` | 도구가 이름으로 고르는 열 25개와 저장 파일 안의 개수(조건 1) |
| `results/condition2/` | 조건 2: 고친 도구로 통제 10개 영역을 다시 돌려 옛 캐시와 비교한 표(`compare-cache` 12개 중 2개 같음, `strip_compare` 10/10 같음) |
| `results/values/` | 값 단계 둘째 실행(도구 커밋 `bc74933`, 400개 영역): era·now 집계표, D3 비교표, 통제 결과, 첫 실행과의 교차 확인, 실행 명령과 걸린 시간(`NOTE.txt`) |
| 시험 | `v2/Preprocess/tests/test_replay_reconstruct.py`(122개), `test_replay_strip_compare.py`(8개), `test_replay_facts_probe.py`(6개) |

## 쓰는 법

```
reconstruct.py controls  --version era --pre-dir <그 판의 v2/Preprocess> --git-dir vd.git --input-blobs facts/input_blobs.csv --scratch DIR --cache DIR
reconstruct.py controls  --version now --pre-dir <origin/main의 v2/Preprocess를 푼 폴더> --now-commit <40자리 커밋 번호> [--repo <그 커밋이 있는 저장소 안의 경로>] (나머지 인수는 era와 같음)
reconstruct.py fields    (같은 인수 + --code-versions facts/code_versions.csv [--arms N,S3,S2,O] [--full-path] [--dump-p DIR] [--only controls|태그,태그])
reconstruct.py aggregate --version era --cache DIR --input-blobs ... --out DIR [--columns-by-kind ... --static-columns ...] [--unrecorded-tool-commit <40자리>]
reconstruct.py compare-cache --version era --old-cache DIR --new-cache DIR --input-blobs ... [--only controls|태그,태그] --out DIR
picked_columns.py --replay-facts <replay_facts 폴더> --out DIR
strip_compare.py --version era --old-cache DIR --new-cache DIR --input-blobs ... [--only controls|태그,태그] [--prefix ref.absent.] --out DIR
reconstruct.py compare-env --version era --dump-a DIR --dump-b DIR --input-blobs ... --out DIR
```

* `controls`: 등록된 대조 영역 10개(A 5 + B 5)에서 속도 경로와 전체 표 경로의 출력을 비트까지 비교한다. 비교 방법은 아래 "속도 경로 대조"에 있다. 판정 파일 `speed_path_ok.txt`는 "1"(모든 열이 모든 행에서 같고 비교한 행이 1개 이상)일 때만 쓰인다.
* `fields`: 400개 영역을 하나씩 처리한다(블롭 받기 → 읽기 → 실행 → 계수를 영역별 JSON으로 저장 → 파일과 팩 지우기). `controls`가 통과하지 않았으면 거부한다(`--full-path`는 전체 표 경로).
* `aggregate`: 400개 영역이 모두 있을 때만 표를 쓴다. 하나라도 빠지면 아무것도 쓰지 않는다(RS의 디스크 규칙: 일부 값은 보고하지 않는다).
* `fields --only`: `controls`(통제 영역 10개) 또는 쉼표로 이은 태그(`A__gc_m13`); 모르는 태그는 거부한다. 도구를 고친 뒤 통제 영역만 새 캐시에 다시 돌릴 때 쓴다.
* `fields`는 영역 파일을 쓰기 전에 곁파일 `<캐시>/<판>/tool/<태그>.json`을 쓴다: 도구 폴더의 git `HEAD`(밖이면 null), 도구 파일 5개가 그 커밋과 다른가(`dirty`), 파일 5개의 sha256, 끝난 시각. `aggregate`는 영역마다 이 기록이 있어야 하고(없으면 `--unrecorded-tool-commit <40자리>`로 "이 커밋이 계산했다고 본다"를 주어야 하며 `source: assumed`로 표시된다), `run_info.json`에 커밋별 영역 수(`tool_commit_counts`), 영역별 커밋(`tool_commit_by_field`), 가정한 영역(`tool_commit_assumed_fields`), 도구 파일이 커밋과 달랐던 영역(`tool_dirty_fields`)을, `fields_<판>.csv`에 `tool_commit`·`tool_commit_source`·`tool_dirty` 열을 쓴다.
* `compare-cache`: 같은 영역의 영역 파일(과 있으면 `control.csv`, `speed_path_ok.txt`)의 sha256을 두 캐시에서 비교해 표로 쓴다. 모두 같을 때만 종료 코드 0.
* `compare-env`(D3): 같은 코드·같은 입력을 두 환경에서 돌려 얻은 ① 단계 P(팔 N)를 비트 단위로 비교한다. 각 환경에서 `fields --arms N --dump-p DIR`을 한 번씩 돌린다(빈 캐시). 덤프는 로컬 파일이며 커밋하지 않는다.

판은 `--version era`(파일 무렵 코드, 밀도 사본 3개를 기대)와 `--version now`(지금 코드 = 시험 실행 시점의 `origin/main`의 `v2/Preprocess`; 사전 등록 §16.4)로 나눈다. 각 판은 자기 `--pre-dir`의 `05_likelihood_vectors.run()`을 고치지 않고 돈다.

지금 판을 돌리는 순서: `git fetch origin main` → `git archive <커밋> v2/Preprocess`로 빈 폴더에 풀기 → 그 커밋의 40자리 번호를 `--now-commit`으로 주기. 도구는 `--pre-dir`의 파일 바이트가 그 커밋의 `v2/Preprocess`와 같은 git 트리 번호를 내는지 확인하고 아니면 멈춘다. `--version era`에 `--now-commit`을 주면 거부한다. 증명된 커밋·트리 번호는 캐시(`now/code_identity.json`), 영역 JSON(`preprocess_tree`), `run_info.json`(`code_commit`, `code_preprocess_tree`)에 남고, `aggregate`는 증명이 없거나 영역 JSON의 트리가 다르면 표를 쓰지 않는다.

## 설계 이유와 버린 대안

1. **판의 코드를 그대로 돌린다(재구현하지 않는다).** 물음이 "저장된 열로 다시 만들 수 있는가"이므로 도구가 확률 계산을 자기 식으로 다시 쓰면 도구의 사본을 시험하게 된다. 바깥에서 바꾸는 것은 셋뿐이다: (i) `fuse_many`, (ii) 밀도 함수, (iii) `TABLE_IO.read_table`(열 접근 기록, 값은 그대로). 시험이 도구 파일에 `fuse(`·`_softmax`·`estimate_field_prior` 정의와 `cKDTree(` 호출이 없음을 확인한다(`test_the_tool_files_are_not_a_copy_of_stage5_code`). 버린 대안: 식을 옮겨 쓴 빠른 재현 — 틀려도 알 수 없고 판마다 다시 써야 한다.
2. **세 단계를 따로 센다.** ① 근거 → P(`p_*_training_prior`), ② 저장된 P를 `fuse_many`에 넣었을 때의 `p_*`, ③ 그때의 라벨. ②③은 저장된 P를 주입한 실행에서, 끝에서 끝까지(`e2e_*`)는 자체 융합 실행에서 읽는다. 버린 대안: 끝에서 끝까지만 비교 — 어긋났을 때 어느 단계인지 가를 수 없다. 주입은 첫 호출만 바꾸고 `used`는 원래 함수의 것을 그대로 둔다(현재 코드는 두 번째로 라벨 없이 융합하는데 그것은 건드리지 않는다). 주입한 P를 그대로 되돌리면 모든 출력 열이 같다는 항등 시험이 있다.
3. **밀도 함수를 모든 `qso_options` 사본에서 바꾼다.** 파일 무렵 코드에는 사본이 셋이다(`QSO_OPT`, `BGS.QSO_OPT`, `SPARSE.QSO_OPT`). 하나만 바꾸면 나머지는 근거 행만으로 밀도를 계산해 속도 경로가 전체 표 경로와 다른 라벨을 낼 수 있다. 사본은 속성 걷기와 적재 전후 비교(`Version`이 적재 직전·직후의 `qso_options` 모듈을 센다)로 찾고, 개수가 기대와 다르면 멈춘다. 바꾼 함수 바깥에서 k-d 트리가 만들어지면 멈추고(`trees_outside`), 실행 중에 새 사본이 적재돼도 멈춘다. 버린 대안: 속도 경로를 쓰지 않고 항상 전체 표로 계산 — 근거 행이 몇 개뿐인 영역에서도 팔 4개 × 실행 2번마다 표 전체를 다시 계산하게 된다(시간 이득은 도구 단계에서 재지 않았고 값 단계에서 잰다). 그래서 전체 표 경로는 `--full-path`로 남겨 두고, 속도 경로는 대조 영역 10개에서 비트 일치가 확인될 때만 쓴다.
4. **같음은 비트 단위다.** 64비트 부동소수의 비트 패턴(int64 보기)을 비교하고 NaN은 NaN과 같다. 허용 오차는 쓰지 않는다. 설명용으로 1 ulp 이내 행 수와 최대 ulp 차이를 따로 적는다. 버린 대안: `np.isclose` — 1 ulp 차이를 숨긴다. 변이 시험이 `isclose`로 바꾼 도구를 잡는지 본다(등록 변이 `bits_become_tolerance`, `control_compare_tolerance`).
5. **저장된 텍스트를 정확히 읽는다.** 저장 파일의 확률은 텍스트가 뜻하는 그 실수로 읽어야 비트 비교가 뜻을 가진다. 시험으로 알게 된 사실: pandas 3.0.5의 기본 CSV 구문분석기는 비트까지 정확하지 않다(무작위 배정밀도 수의 약 36–40%가 1 ulp 틀림, 40만 개 중 159,956개(x)·144,887개(p), `float_precision="round_trip"`은 0개). pandas 3.1.0(당시 CI가 쓴 판)은 기본이 정확하고 `float_precision` 옵션을 폐기 예고한다. 그래서 도구는 옵션을 가정하지 않고 읽기 전에 40,000개 무작위 수로 측정해(`exact_float_kwargs`) 정확한 옵션을 고르고, 어떤 옵션도 정확하지 않으면 멈춘다. 사전 등록 §6의 `round_trip`은 pandas 3.0.5에서 이 측정이 고르는 것과 같다.
6. **열 접근 기록.** `TABLE_IO.read_table`이 표를 돌려줄 때 열 이름 접근(`__getitem__`, `__contains__`, `get`)을 기록하는 표로 감싼다. 사본·부분 표(`.loc`로 행을 고른 표 등)가 기록기를 물려받는지 시험한다. 시험으로 알게 된 사실: 속성 접근(`df.a`)과 `.loc[:, "이름"]`도 `__getitem__`을 거쳐 기록된다(pandas 3.0.5·3.1.0에서 관찰). 기록되지 않는 접근(`.loc[:, [목록]]`, `filter`, `iloc`, `columns`, `items`, `to_numpy`, `apply`, `to_dict`, `itertuples`)은 시험이 못박아 둔다. `facts/unrecorded_access_*.csv`(정적 AST 훑기)는 속성·`.loc` 자리도 "기록 안 됨"으로 올리므로 실제보다 넓은 상한이다. 읽을 때 이 점을 적는다.
7. **영역 단위 계수 + 캐시 + 전부 있을 때만 표.** 영역마다 계수(개수·최대값)를 JSON으로 저장하고 `aggregate`가 합친다. 객체 단위 값은 어디에도 쓰지 않는다. 캐시에는 팔 집합과 경로(속도/전체)가 기록되며, 다른 인수로 이어 돌리거나 섞인 캐시를 합치면 멈춘다(서로 다른 계수가 한 칸에 더해지는 것을 막는다). 디스크 규칙: 다음 영역을 받을 공간이 없으면(받을 크기의 3배 + 여유 300 MiB) 영역을 줄이지 않고 멈추며, 아무 표도 쓰지 않는다.
8. **블롭은 git 프로토콜로 영역 단위로 받는다.** `git fetch --filter=blob:none`로 만든 복제본에서 한 영역의 블롭 번호를 한 번에 fetch → `cat-file`로 파일에 쓰기 → 그 영역이 만든 팩만 삭제. `git archive`는 쓰지 않는다(부분 복제본에서 경로를 무시하고 트리 전체를 받은 사고가 사전 등록 §0에 있다). 디스크가 가득 차는 쓰기 오류(ENOSPC)는 `DiskStop`으로 바꿔 멈춘다.
9. **팔.** N(저장 열 그대로), S3·S2(없는 r 열을 저장된 `std_mag__*_r`로 채움), O(`ls_r_mag`를 `qso_options_blind.r`로). O는 블라인드 근거에서만 돌린다(전체 실행 근거에는 그 r이 없어 `apply_arm`이 거부한다). "닿음" 축은 팔 N과 S3의 r 체인이 달라지는 행이다.
10. **D3(패키지 판 영향).** ① 단계 P만, 같은 입력·같은 코드로 CI 무렵 패키지(가상환경)와 기본 패키지에서 각각 `--dump-p`로 저장하고 `compare-env`로 비트 비교한다. 덤프는 영역마다 완료 표지(`.done`)가 있어야 하고(실패한 시도의 흔적은 다시 돌릴 때 지운다), 환경 기록(`env.json`: python·numpy·pandas·scipy 판)이 다르면 다른 환경으로 기록하며 같은 덤프 폴더에 다른 환경이 쓰는 것은 거부한다. 버린 대안: P를 캐시 JSON에 넣기 — 계수만 남기는 규칙에 어긋난다.
11. **지금 판은 말이 아니라 코드로 증명한다.** 처음 도구는 `--pre-dir`의 내용이 어느 커밋의 것인지 확인하지 않고 저장소의 `HEAD`만 `run_info.json`에 적었다. 게다가 작업 가지에는 main에 병합되지 않은 코드(C10·C13·E7b)가 있어 그 `HEAD`는 "지금 판"이 아니다(사전 등록 §16.4). 그래서 폴더의 파일 바이트를 git 트리 번호로 계산하고(`tree_id_of_dir`: 임시 빈 저장소에서 `git add -A -f`, `core.autocrlf=false`, `__pycache__`·`*.pyc`는 제외 — 바이트코드는 코드가 아니고 `.gitignore`는 따르지 않는다) 40자리 커밋 번호의 `v2/Preprocess` 트리 번호와 같을 때만 돌린다(`verify_code_identity`). 커밋 번호는 40자리 전체만 받고(`rev-parse --verify <번호>^{commit}`이 같은 글자를 돌려줘야 하므로 짧은 번호·`HEAD`·가지 이름·대문자·트리·태그 번호는 거부), 가지 이름은 받지 않는다(실행 중에 움직이기 때문이다). 버린 대안: (a) 운영자의 말을 믿고 `run_info`에 적기만 — 잘못 풀어도 모른다. (b) 작업 트리에서 `git rev-parse HEAD:v2/Preprocess` — 폴더가 아니라 저장소를 증명하고, 디렉터리를 따로 푼 경우를 못 잡는다. (c) 파일마다 해시 목록을 사전 등록 — 트리 번호 하나가 같은 일을 하고 git이 이미 가진 값과 바로 대조된다. 변이 시험 15개가 이 증명의 각 갈래(트리 비교 생략, 짧은 번호·태그 허용, 바이트코드 포함, `.gitignore` 따름, 모드 무시, era에 커밋 허용, 증명 없이 실행, 캐시의 다른 증명 허용, 영역 JSON에 era 트리 기록, `aggregate`의 증명·트리 검사 생략, `run_info`에 커밋 누락)을 잡는다.

12. **저장 표에 없는 열은 NaN으로 읽고 세어 둔다(값 단계에서 찾은 결함, 5ab0e55).** 세트 B 영역 `bngp_207m05`의 `objects_blind`에 Gaia G 열(`gaia_dr3__phot_g_mean_mag`)이 없어 `ref_tables`가 `KeyError`로 멈췄다(합성 시험은 모든 영역에 그 열을 두었다). 원 코드의 `_col`도 없는 열을 NaN으로 읽으므로 같은 행동으로 맞춘다: 아래 기준표(저장 표)는 `reindex(columns=…)`로 NaN 열을 얻고, 위 기준표에서 저장 표에 없는 `qso_options` 행은 G를 NaN(\"Gaia 원천 아님\")으로 둔다. 그 결과 G 열이 없는 영역은 두 기준표가 같아져 밀도가 두 경로 모두 NaN이다. 열이 없었다는 사실은 영역 계수 `ref.absent.<열>`(0/1; ra, dec, G)로 남는다. 버린 대안: (a) 그 영역을 건너뛰기 — 400개 영역 전부라는 규칙을 어긴다. (b) G를 0이나 중앙값으로 채우기 — 원 코드가 NaN으로 읽는 값과 다른 입력을 만든다. (c) 오류로 멈춘 채 두고 보고 — 가능성 시험이 도구의 구멍 하나로 닫힌다. 한계: 원 실행의 입력에도 이 열이 없었다고 보는 것은 저장본이 KEEP 열을 모아 쓴다는 점에 기댄 추론이다(원 실행의 표를 직접 보지 못했다).
13. **영역마다 도구 코드의 기록을 곁파일로 남긴다.** 결함을 고친 뒤에는 한 캐시 안에 서로 다른 도구 커밋이 만든 영역이 섞일 수 있다. 영역 파일 안에 커밋 키를 넣으면 옛 캐시와 새 캐시를 바이트로 비교할 수 없게 되고(조건 2), 한 CSV 장부는 영역 파일과 따로 어긋날 수 있으며, 같은 폴더의 접미사 파일은 `[AB]__*.json`을 세는 기존 시험과 겹쳤다. 그래서 `tool/` 폴더의 곁파일을 영역 파일보다 먼저 쓴다(곁파일 없는 영역 파일은 생기지 않는다). `dirty`는 도구 파일 5개만 커밋과 비교한다(작업 트리의 다른 파일이나 결과 폴더는 도구 코드가 다르다는 뜻이 아니다).
14. **도구를 고친 뒤에는 이미 돈 영역을 섞지 않고 모두 다시 돌린다(ES 결정).** 도구 커밋이 하나인 결과 묶음이 읽기 쉽고, \"섞여도 같다\"를 따로 증명할 필요가 없다. 옛 캐시는 비교 근거로 남기고 새 캐시에 처음부터 쓴다. 새 캐시의 영역 파일이 옛 파일과 같은 바이트인지는 `compare-cache`로, 새로 생긴 키 `ref.absent.*`만 다른지는 `strip_compare.py`로 잰다(통제 10개 영역: 바이트 같음 0/10, 키를 빼면 같음 10/10; `results/condition2/`). 값 실행은 도구 커밋에 고정한 별도 작업 폴더(sparse 체크아웃)에서 돈다: 작업 가지에 문서·결과 커밋이 더 생겨도 영역 기록의 도구 커밋과 `run_info`의 `dirty`가 바뀌지 않게 하기 위해서다.
15. **도구가 이름으로 고르는 열을 정적으로 모은다(`picked_columns.py`).** 열 접근 기록기(6번)는 실행 중 읽은 열만 말하므로, 어떤 열이 일부 영역에만 있는지는 도구의 문자열 상수와 만들어지는 이름(`P_COLS`, `PT_COLS`, 팔 N·S3·S2·O의 열 대응)을 AST로 모아 `replay_facts`의 열 목록과 맞춰야 알 수 있다. 결과: 25개 열 중 `gaia_dr3__phot_g_mean_mag`만 모든 영역 파일에 있지 않다(세트 B `objects_blind`·`objects`가 199/200). 한계: 동적으로 만든 이름은 위의 이름 규칙으로만 잡는다.

## 시험과 변이 시험

* 합성 표만 쓴다(저장 파일의 값은 열지 않는다). "저장된 세계"는 시험 대상 코드 자신의 출력으로 만들어 정확한 재현이 기대값이고, 어긋남은 일부러 넣는다(1 ulp, 라벨 바꿈, 짝 없는 행, 중복 id 등). 붐비는 영역(밀도 때문에 속도 경로와 전체 표 경로가 다른 라벨을 낼 수 있는 표)으로 §9의 문제를 시험한다.
* `test_replay_reconstruct.py` 122개, `test_replay_strip_compare.py` 8개, `test_replay_facts_probe.py` 6개. 기본 환경(Python 3.13.18, numpy 2.5.3, pandas 3.0.5, scipy 1.18.1)에서 `test_replay_reconstruct.py` + `test_replay_facts_probe.py` 128개가 정방향·역순·섞은 순서(씨앗 20261211) 모두 통과했고, 당시 CI의 패키지 판(numpy 2.4.6, pandas 3.1.0, scipy 1.17.1; 파이썬은 3.13.18이고 당시 CI는 3.11.17)을 맞춘 가상환경에서 `test_replay_reconstruct.py` 122개가 통과했다. `test_replay_strip_compare.py` 8개는 기본 환경에서 통과했다. (101개에서 21개가 늘었다: 저장 표에 G 열이 없는 영역 시험, 가져오는 열 목록표 시험 3개, 영역별 도구 기록·`--only`·`compare-cache`·`aggregate`의 도구 커밋 시험, 일부 파일이 없는 영역 시험 등.) 모든 시험은 소켓 연결·이름 풀이를 거부하는 고정 장치 아래에서 돌고(`git`은 `file` 전송만), 도구가 네트워크 모듈을 가져오지 않음을 시험이 확인한다.
* 변이 시험 119개(등록 7개: 밀도 사본 세 개 각각 바꾸지 않음, 부분 표가 기록기를 물려받지 않음, `fuse_many` 주입 빠뜨림, 비트 비교를 허용 오차로, 속도 경로 대조를 허용 오차로). 최종 실행(도구·시험 파일을 고정하고 깨끗한 커밋 `d2af1d1`에서 처음부터): 119개 모두 잡힘(killed 119, survived 0, invalid 0). 변이 없는 복사본의 기준선은 101개 통과. 결과표 `results/mutation/mutation_results.csv`(변이마다 잡은 시험 이름), 실행 기록 `results/mutation/run_info.json`(`dirty` false; 도구·시험 파일 md5). 등록 7개를 잡은 시험은 각각 밀도 사본 셋 → `test_fast_path_equals_full_table_path_in_a_crowded_field_with_few_evidence_rows`, 기록기 → `test_recorder_is_inherited_by_copies_and_partial_tables`, `fuse_many` 주입 → `test_stored_p_is_injected_exactly_used_is_kept_and_csv_keeps_every_bit`, 비트 비교 → `test_same_bits_nan_equals_nan_and_one_ulp_differs`, 대조 비교 → `test_control_compare_sees_one_ulp_a_label_and_the_stored_run_and_compares_two_different_paths`. 단계별 기록은 `results/mutation_history/`(`NOTE.txt`).
* 첫 변이 시험(85개; 66개 적발)에서 19개가 살아남았고, 시험이 빠진 곳(대조 비교의 1 ulp·라벨·저장 실행, `fuse_many`의 두 번째 호출과 행 수 검사, 단계별로 읽는 실행, 짝 없는 행, 디스크 보호, 판정 파일 조건, era 사본 수, 팔 O 인수)을 시험으로 막았다. 다시 돌려 19개가 모두 잡혔다. 그 뒤 D3 변이 13개를 더한 두 번째 전체 실행(99개)에서 1개(덤프 저장 시 반올림)가 살아남아 실행기의 덤프 콜백 시험을 더했고, 최종 실행에서 99개가 모두 잡혔다. 살아남은 것은 모두 빠진 시험이었고 동등 변이는 없었다.
* ES 검토(13:40Z) 뒤: ES가 찾은 살아남을 변이 둘(`words()`의 단계 ③ 조건 `ok3` 빼기, `compare_kind`의 N 대 S3 단계 ③ `&`를 `|`로)을 목록에 더하고(이유 칸은 "ES 검토:"로 시작) 같은 두 곳의 다른 변이 셋, 코드 증명의 변이 15개를 더해 119개가 되었다. 깨끗한 커밋 `fade9c1`에서 전체를 처음부터 돌린 결과는 118개 잡힘, 1개 생존(`identity_accepts_a_short_id_or_a_name`)이었다. 손으로 살펴보니 40자리 검사를 빼도 뒤따르는 `rev-parse` 검사가 같은 입력을 거부해 받아들이고 거절하는 것은 같았고 오류 문구만 달랐다. 동등 변이로 처리하지 않고 안내 문구까지 확인하는 시험을 더한 뒤(`d2af1d1`) 전체를 다시 처음부터 돌려 119개가 모두 잡혔다.
* 시험을 만드는 동안 시험이 도구의 실제 결함 하나를 찾았다: 한 프로세스에 같은 트리를 두 `Version`으로 적재하면 다른 `Version`의 `qso_options` 사본이 15개로 세어졌다. 적재 전후 비교로 범위를 한정하고 실행 중 늦게 적재된 사본도 멈추게 고쳤다(시험 3개).
* 값 단계에서 결함을 찾은 뒤(영역 291번째, 세트 B `bngp_207m05`: 저장 표에 G 열이 없음)와 ES 조건 1·2(16:47Z)에 맞춰 변이 26개와 시험 21개를 더했다(고침 4개, 가져오는 열 목록표·영역별 도구 기록·`--only`·`compare-cache` 22개; 이유 칸은 \"작업 세션 보탬:\"으로 시작). 모두 145개를 깨끗한 커밋 `1d63f5f`에서 처음부터 돌린 결과는 144개 잡힘, 1개 생존(`tool_commit_by_field_one_for_all`)이었다: `aggregate`가 영역마다 다른 도구 커밋을 적는지를 한 커밋만 있는 시험이 가려내지 못했다. 동등 변이가 아니라 빠진 시험이어서, 서로 다른 두 커밋(기록된 것과 가정한 것)을 한 캐시에 넣고 영역마다 커밋을 확인하는 시험으로 고쳤다(`bc74933`, 시험 파일만 바뀌고 도구 파일 5개는 `1d63f5f`와 같다). 다시 전체 목록을 깨끗한 커밋 `bc74933`에서 처음부터 돌려 145개가 모두 잡혔다(killed 145, survived 0, invalid 0; 기준선 122개 통과; `results/mutation/`, 앞의 실행은 `results/mutation_history/`). `strip_compare.py`는 영역 계산 코드가 아니어서(`TOOL_FILES` 밖) 변이 목록에 없고 자체 시험 8개만 있다.
* 2.73.0(2026-12-25): 늦게 적재된 사본의 검사가 시작 때 있던 모듈을 주소(`id`)로만 적어 두어서, 실행 중 지워진 옛 사본의 주소를 새 사본이 받으면 놓쳤다(CI 실행 51760977004에서 한 번). 이제 모듈 자체를 끝까지 붙들어 주소가 다시 쓰이지 않는다. `Version`의 적재 전후 비교도 같게 고쳤다. 시험 2개를 더해 `test_replay_reconstruct.py`는 124개다(고치기 전 도구에서는 둘 다 실패). 계산은 바뀌지 않아 저장된 결과는 다시 만들지 않았고, `results/mutation/`의 표는 고치기 전 도구의 것이다. 자세한 것은 `v2/WORK_REPORT_2026-12-25.md` §11.

## 속도 경로 대조: 10개 영역을 어떻게 비교하는가

* 영역: A `des_060m45`, `gc_47tuc`, `gc_m13`, `gc_m15`, `gc_m2` / B `blam_002p44`, `blam_003p18`, `blam_003p23`, `blam_006p41`, `blam_008p05`(값을 보기 전에 정해 사전 등록 §5에 있다). 판(era/now)마다 따로 돌린다.
* 전체 표 경로: `objects_blind` 모든 행에 `evidence_json`을 붙인 표를 밀도 바꿈 없이 실행한다. 속도 경로: 근거 행의 `object_id`를 가진 행만 모은 작은 표를, 밀도 기준표(영역의 `objects_blind` + 저장 열)를 바꿔 끼운 함수로 실행한다.
* 둘 다 팔 N, 두 번씩(자체 융합 실행, 저장 P 주입 실행). `OUT_KEEP`의 모든 열(라벨·상태·근거·확률 6개·우도 3개·확신도·여백·후보 등급·후보 확률)을 모든 근거 행에서 비교한다. 부동소수 열은 비트 비교, 문자열 열은 정확 일치. 한 영역에서 한 행이라도 어느 열이 다르면 `control.rows_any_diff`가 센다.
* 속도 경로는 10개 영역 합계에서 `rows_any_diff == 0`이고 비교한 행 수가 0보다 클 때만 허락된다. 이 판정은 `controls`가 시작할 때 이전 판정 파일을 지우고 끝에서만 쓰므로, 도중에 멈춘 실행이 이전 판정을 남기지 않는다.
* 보충: 붐비는 합성 영역에서 속도 경로 = 전체 표 경로(시험), 밀도 사본을 하나씩 바꾸지 않은 변이가 잡힘(변이 시험), 대조 함수가 1 ulp·라벨·저장 실행의 차이를 본다는 시험과 두 쪽이 실제로 다른 경로임을 호출 인수로 확인하는 시험.

## 한계

* 저장 열만으로는 만들 수 없는 입력(저장되지 않은 열)과 사본 밀도의 기준표(원 실행의 행 집합은 알 수 없다)는 사전 등록 §8·§9의 규칙대로 상·하한으로 다룬다.
* 읽는 말은 파일 무렵 판에만 붙는다(사전 등록 §15). "C12류"는 블라인드 칸에서만 쓴다.
* 열 접근 기록은 위 6번의 한계가 있다.
* 세트 B `bngp_207m05`의 저장 표에는 Gaia G 열이 없다. 도구는 그것을 NaN으로 읽고(원 코드의 `_col`과 같은 동작) 세어 둔다(12번). 원 실행의 입력에도 이 열이 없었다고 보는 것은 저장본이 KEEP 열을 모아 쓴다는 점에 기댄 추론이다.
* 가져오는 열 목록표(`results/picked_columns/`)는 문자열 상수와 이름 규칙에 기댄 정적 목록이다(15번).
* 그 무렵 CI의 pandas가 3.1.0이었다는 것은 읽은 작업 로그 한 건과 PyPI 공개 시각에 기댄 추론이다(사전 등록 §16.4). 다른 작업의 로그는 읽지 못했다.
