# WD HR-gates 정답 목록의 Gaia DR3 교차 매칭 (2.62.18, 커밋된 표)

`evaluate-wd-hr-gates.yml`이 읽는 표다. 세 정답 목록을 Gaia DR3에 교차 매칭했다.

| 표 | 정답 목록 | 평가 이름 | 대응 행 | 크기 (바이트) |
|---|---|---|---:|---:|
| `sdss_star.csv.gz` | `Classifier/star_truth.csv` (SDSS STAR 1,000) | `sdss_star` | 974 | 87,570 |
| `lamost_star.csv.gz` | `Classifier/lamost_star_external_truth.csv` (LAMOST 1,000) | `lamost_external` | 977 | 81,613 |
| `sdss_mixed.csv.gz` | `benchmark/truth_data/ground_truth.csv`에서 만든 혼합 목록 (SDSS STAR/GALAXY/QSO 9,999) | `sdss_mixed_classes` | 8,736 | 720,500 |

- 수집: 실행 46386851026(2026-11-30 09:06–11:07 UTC). XMatch가 시간 초과여서 모든 행을 VizieR I/355 IDIA 미러가 답했다.
- 같은 폴더의 `wd_hr_gates.json`은 이 표들로 낸 평가다. 마지막 외부 질의 실행(43582951066, 2026-11-14)과 27개 (목록, 게이트) 행이 모두 같다(`WORK_REPORT_2026-11-30_wd_gaia.md` 1.3).

## 왜 커밋했나

목록과 Gaia DR3는 고정이므로 교차 매칭의 답도 고정이다. 그런데 2.62.17까지는 실행마다 같은 11,999개 위치를 외부 서비스에 다시 물었다.

- CDS XMatch와 Strasbourg VizieR가 답하지 않는 날에는 남은 미러의 그날 속도가 실행 시간을 정했다(IDIA 0.9 위치/s, 2026-11-30: 약 4시간).
- 그래서 실행 46108906185, 46119429444, 46353153882가 90분·150분 한도에서 취소되었다.

검토 세션의 결정(2026-11-30)은 동결 정답 목록(2.62.9)·참조 목록(2.62.11)과 같은 방식이다.

- 결과를 커밋한다.
- 재수집은 명시적으로 할 때만 하고, 묶음 캐시는 그 경로에만 쓴다.

## 열 (평가에 쓰는 것만)

- **식별자**: `benchmark_id`, `star_truth_class`, `truth_source`, `truth_quality`, `origin_class`(혼합 목록).
- **안정 키**: `specobjid` / `external_id`. 글자로 저장한다. `specobjid`는 2⁵³보다 커서 실수로 읽으면 자릿수를 잃는다.
- **Gaia 쪽**:
  - `source_id`
  - `_sep_arcsec`: 정답 위치에서 Gaia `RA_ICRS`/`DE_ICRS`(2016.0)까지의 거리. 2″ 안의 가장 가까운 행.
  - `gaia_service`: 행마다 어느 사본이 답했는지. `CDS XMatch vizier:I/355/gaiadr3`, 또는 `VizieR I/355/gaiadr3 <미러>`.
- **게이트가 읽는 16열** (`branches/star.py` `_wd_hr_signal`의 모든 게이트, `collect_star_gaia.EVAL_INPUTS`):
  - `parallax`, `parallax_error`
  - `pmra`, `pmra_error`, `pmdec`, `pmdec_error`
  - `ruwe`
  - `phot_g_mean_mag`, `phot_bp_mean_mag`, `phot_rp_mean_mag`, `bp_rp`
  - `phot_bp_mean_flux(_error)`, `phot_rp_mean_flux(_error)`
  - `phot_bp_rp_excess_factor`

이 열만으로 모든 게이트의 평가가 전체 열의 표와 같다(시험 `test_the_slim_table_gives_the_evaluation_of_the_full_table_for_every_gate`).

## 출처 (`<표>.provenance.json`)

- Gaia 사본과 서비스·미러별 행 수
- 매칭 반경 2″ (VizieR 경로의 질의 반경은 12″: 시점 여유 10″)
- 수집기: `collect_star_gaia.py`의 SHA-256, v2 판, 커밋
- 묶음별 수집 시각의 처음과 끝
- 정답 목록 경로와 SHA-256 (혼합 목록은 만드는 규칙과 그 파일의 SHA-256도)
- 표의 SHA-256과 열 목록

`run_info.json`은 수집 실행의 기록이다.

## 확인 (워크플로 기본 경로)

1. `python v2/benchmark/truth_manifest.py verify --only wd_hr_gates_gaia star_truth lamost_star_external_truth sdss_ground_truth`: 이 표와 정답 목록이 `truth_tables_manifest.json`의 SHA-256과 같다.
2. `python v2/Classifier/wd_hr_gates_gaia.py check`: 다음 중 하나라도 어긋나면 실패한다.
   - 표가 그 provenance가 말하는 표다.
   - provenance의 정답 목록 SHA-256이 지금의 목록과 같다(목록이 바뀌면 다시 만든다).
   - 평가 열이 다 있다.

## 다시 만드는 규칙

- **언제**:
  - Gaia DR4로 바꿀 때. 그때는 표의 내용이 달라진다.
  - ESA Gaia 보관소가 돌아와도(2026-12-02) 다시 만들지 않는다(검토 세션 결정, 2026-11-30). VizieR I/355는 Gaia DR3 `gaia_source`의 사본이라, 같은 `source_id`면 값이 같다. 달라질 수 있는 것은 대응 방식(XMatch 대 VizieR 원뿔, 반경, 가장 가까운 행 고르기)뿐이다. 그것은 `gaia_service`와 provenance의 반경으로 이미 기록된다. 그래서 ESA 업로드 조인 경로는 만들지 않았다.
  - 정답 목록이 바뀔 때(`check`가 알린다).
- **어떻게**:
  - `evaluate-wd-hr-gates.yml`을 `recollect=true`로 디스패치한다.
  - 끝난 500개 묶음은 `actions/cache`에 남아, 취소·시간 초과된 실행의 진행이 다음 디스패치로 이어진다.
  - 세 목록이 다 모이면 `Classifier/wd_hr_gates_gaia_regenerated/<run id>/`에 한 번 커밋한다. 이 실행은 그 표의 평가와 커밋된 표와의 게이트별 비교(`compare_with_committed.csv`)도 남긴다.
- **바꾸는 것은 사람의 결정이다**:
  1. 새 표를 이 폴더로 옮긴다.
  2. `python v2/benchmark/truth_manifest.py build`
  3. 같은 커밋에 넣는다.
  4. 평가가 바뀌면 CHANGELOG에 적는다.
