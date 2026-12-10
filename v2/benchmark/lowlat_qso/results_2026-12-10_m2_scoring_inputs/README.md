# M2 채점 입력 (2026-12-10) — 채점 전, 개수·무결성만

`PREREG_M2_SCORING_2026-12-07.md` ADDENDUM 2 B4·B5의 순서: 수집 결과 → **채점 입력 도구 → 무결성 개수 → 평가 세션 확인** → `score_m2.py` 한 번.
이 폴더는 앞의 세 단계다. 채점은 하지 않았고, 정답·우리 라벨·예측·천체별 소속 표·VizieR 행 표는 **열지 않았다**.

## 입력 (검토 세션이 낸 것; 사본과 SHA-256)
| 파일 | 출처 | SHA-256 |
|---|---|---|
| `inputs/collect_info_main_48070237844.json` | 본 수집(run 48070237844, 검토 가지 커밋 `2e551c5`) | `ef782f14…d30ba` |
| `inputs/collect_info_zenodo_48521721940.json` | Zenodo 전용 실행(run 48521721940, 결과 커밋 `20c7ca3`, 정리 커밋 `8c4ab90`) | `20c8dc66…27860` |
| `inputs/lists_info_zenodo_48521721940.csv` | 같은 실행 | `6e139626…cf3` |

## Zenodo 실행 사실 (`collect_info.json`; 검토 세션이 전한 것과 내가 직접 읽은 값이 같다)
- `status` ok, `missing` [], `only` zenodo, 실행 시각 2026-12-10T10:08:32Z–10:16:19Z.
- `zenodo_requests` 5 (레코드 2 + 파일 3), `zenodo_limit` 8, `zenodo_retry_budget` 3, `zenodo_retries_used` 0, 모든 항목 시도 1회에 오류 없음, `vizier_requests` 0, `requests_before` 201, `requests_cumulative` **206**(= 201 + 5; 상한 209 안).
- 받은 바이트 987,249,600(= 171,020,160 + 99,786,240 + 716,443,200), 바이트 상한 1.5e9.
- 세 목록 모두 크기와 md5가 **설정(`m2_list_columns_v1.json`의 `zenodo`)과 같다**: quaia 1,295,502행(md5 `98659ac4…`), quaia_g20 755,850행(`72531bc6…`), shu_c75 2,734,464행(`ce373f31…`); `rows == rows_used`.
- 본 수집과 같은 설정(`config` 전체가 JSON 정렬 기준으로 같음)이고 위치 10,643개·`positions_sha256` `62eab860…`도 같다.
- 실행한 트리는 `9816b40`에 트리거 파일(`RUN_M2_COLLECT`, 워크플로 한 곳)만 더한 것이다(`git diff --name-status 9816b40 4533f3c`: 그 두 파일만). 도구·잠긴 파일은 그대로다. 정리 커밋 `8c4ab90`이 두 파일을 지웠다(−6줄).

## 소속 개수 (1″; 정의 = `list_membership.py`; 개수표만 열었다) — `counts/membership_counts_zenodo_lists.csv`
| 표본 | 목록 | 소속 | 비소속(neither) | 비소속(no_id) | 비소속(id_only) | 합 |
|---|---|---|---|---|---|---|
| sdss_train | quaia | 870 | 2,915 | 2,063 | – | 5,848 |
| sdss_train | quaia_g20 | 600 | 3,185 | 2,063 | – | 5,848 |
| sdss_train | shu_c75 | 1,196 | 4,652 | (없음) | – | 5,848 |
| desi_external | quaia | 431 | 1,314 | 3,049 | 1 | 4,795 |
| desi_external | quaia_g20 | 292 | 1,453 | 3,049 | 1 | 4,795 |
| desi_external | shu_c75 | 658 | 4,137 | (없음) | – | 4,795 |

0.5″·2″ 개수표도 모두 합이 5,848(sdss_train)이다(전체는 CSV). desi_external의 quaia·quaia_g20에 있는 `id_only` 1개씩(소속 표에서 id는 목록에 있으나 위치가 반경 밖인 천체)은 서술 표에서만 쓰이고 채점(T1–T3)에는 들어가지 않는다(평가 세션이 전한 것). `no_id`는 표본 천체에 Gaia source id가 없어 id 일치를 볼 수 없는 수다.

## 채점 입력 도구 출력 (`scoring_inputs/`; 깨끗한 트리 `21ec064`에서 실행, `dirty` false)
- 쓸 수 있는 목록: catnorth, catsouth, quaia, quaia_g20, shu_c75. 영역 파일에서 빠진 것: `catglobe`(본 수집 24/43 블록; 빠진 블록 24–42). 검정에서 빠진 것: 없음(T1·T2·T3 모두 남음).
- `m2_coverage_scoring.json`은 `m2_coverage_v1_noglobe.json`과 **바이트가 같고**(`cmp`), `m2_tests_scoring.json`은 잠긴 `m2_tests_v1.json`과 **바이트가 같다**(`cmp`). 잠긴 두 파일의 SHA-256은 `c4884204…e14`, `cb776e04…8aa` 그대로다.

## 결과 폴더 가져오기 (평가 세션 요청) — 검토 가지의 파일을 **바이트 그대로**
- `v2/benchmark/lowlat_qso/m2_collect_48070237844/` (44개 파일, 1.1 MB) ← 검토 가지 커밋 `2e551c5`
- `v2/benchmark/lowlat_qso/m2_collect_48521721940/` (42개 파일, 0.5 MB) ← 검토 가지 커밋 `20c7ca3`
- `git checkout <커밋> -- <폴더>`로 가져왔고, 가져온 트리의 목록(모드·blob SHA·경로)이 원본과 같다(두 폴더 모두 SHA-256 요약 일치: `d4e9665c…`, `d68165ca…`). 두 폴더의 `collect_info.json`은 위 `inputs/` 사본과 `cmp`로 같다. **이 가져오기에서 어떤 파일도 열어 보지 않았다.**

## 계획과 다른 점 (결과 README에 적으라는 요청)
1. **수집이 두 번 돌았다.** 본 수집(run 48070237844, 2026-12-08T13:27:33Z–14:45:20Z, 종료 코드 1, `status: incomplete`)은 이 실행에서 VizieR 요청 170건을 썼고(이전 31건 + 170 = 201, 상한 200 도달) CatGlobe 24/43블록만 받고 Zenodo 세 목록은 상한 때문에 못 받았다(`CapReached`). 그다음 Zenodo 전용 실행(run 48521721940, `--only zenodo`)이 5건을 썼다.
2. **누적 요청 206.** 201 + 5 = 206이고, 사용자가 승인한 최대 209(질문 문구 "최대 209건") 안이다. 처음 계획의 "상한 200"과 다르다(ADDENDUM 2 B2).
3. **`vizier_rows/`가 결과 커밋에 들어 있다**: 본 수집 폴더에 `catnorth_rows.csv.gz`, `catsouth_rows.csv.gz` 둘(각각 표 행 전체). CatGlobe의 부분 행(0–23블록)은 커밋되지 않았고 artifact `m2-collect`에만 있다. Zenodo 실행 폴더에는 행 표가 없다(FITS 원본도 남기지 않았다; SHA-256·md5만 `collect_info.json`에 있다).
4. 소속 표 파일이 두 폴더에 나뉘어 있다: catnorth·catsouth는 `m2_collect_48070237844/membership_*/`, quaia·quaia_g20·shu_c75는 `m2_collect_48521721940/membership_*/`.

## 알아 둘 것
- 검토 가지 머리(`8c4ab90`)의 트리에는 본 수집 폴더 `m2_collect_48070237844/`가 **없다**: Zenodo 실행의 트리거 커밋 `4533f3c`가 `9816b40`의 트리를 바탕으로 만들어져 그 폴더(`2e551c5`에서 들어옴)가 빠졌다. 자료는 `2e551c5`(검토 가지의 조상)에 그대로 있다. T1·T2의 CatNorth 소속 표는 거기서 읽어야 한다.
- 결과 커밋 `20c7ca3`의 메시지는 "M2 main collection … (run 48521721940)"인데 이 실행은 Zenodo 전용이다(`only: zenodo`). 이름만 다르고 값에는 영향이 없다.
  **정정: 검토 가지의 커밋 `20c7ca3`은 "main collection"이 아니라 "Zenodo 전용 실행(`only: zenodo`)"의 결과다.** 본 수집은 `2e551c5`(run 48070237844)다.
