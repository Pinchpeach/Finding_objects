# NED 고정 해제 전 측정: 옛 NED(astroquery 0.4.11) 대 N36.1 NED(0.4.12), 연습 영역 3곳

- 워크플로: `.github/workflows/v2_ned_pin_compare.yml`, 실행 46520372402 (2026-11-30, 커밋 없음).
  - 같은 실행 내용을 46519656384에서도 한 번 돌렸고, 결과 수가 같았다.
- 원자료: `validation-data` 브랜치 `practical_probe/46494872563/{cosmos,ngc4522,plane_l30_bm2}_raw.tar.gz`. 2026-11-30에 0.4.11로 수집한 것이다.
- 방법
  - 같은 원자료를 같은 파이프라인으로 두 번 분류한다. 한 번은 저장된 NED 그대로, 한 번은 NED 파일만 0.4.12의 N36.1 답(`ned.fetch`, 2.62.28 열 대응)으로 바꾼다.
  - `objects_summary.csv`의 천체를 위치로 1:1 짝짓는다(서로 가장 가까운 짝, 0.3″ 이내).
  - 다음 열이 바뀐 천체를 모두 적는다: `primary_class`, `classification_status`, `primary_provenance`, `classification_basis`, `secondary_class`, `subclass`, `subclass_tags`, `host_redshift`, `n_components`.
  - 짝지은 행마다 양쪽 NED 행의 이름, 유형, 적색이동, 적색이동 표시도 함께 적는다.

| 파일 | 내용 |
|---|---|
| `per_object_changes.csv` | 바뀐 천체 188개(cosmos 187, ngc4522 1). 열마다 `_stored`(옛 NED)와 `_n36`(N36.1)을 둔다. |
| `ned_redshift_flag_audit.csv` | 영역·쪽별 NED 적색이동 표시 첫 글자(기법 코드) 분포. `std_z_spec`이 NED에서 온 행 가운데 P(측광) 표시인 수. |
| `spec_z_per_object_changes.csv` | 2.62.30: 같은 원자료를 (옛 NED / N36.1) × `V2_SPEC_Z`(기본, `ned`, `ned,warnings`, `secure`)로 분류해 비교한 객체 행. `comparison` 열이 비교 이름이고 `_1`/`_2`가 앞/뒤다(실행 46536129635). |
| `spec_z_redshift_source_audit.csv` | 2.62.30: 영역·NED 답·판정별 `std_z_spec` 수와 출처(NED, DESI, SDSS, LAMOST), NED 출처 중 P 표시 수. |
| `ned_redshift_flags_about_ned.txt` | NED "About NED" 데이터베이스 안내의 적색이동 표시 코드 표와 기준 적색이동 선택 규칙 원문. |

**세트 C와의 관계**: 세트 C 블라인드 채점(`score_independent_fields.py --which blind`)은 `ned_*` 파일을 빼고 분류한 표(`objects_blind`)를 쓴다(`v2_locked_set_c.yml`, `v2_independent_truth.yml`의 blind 단계). 그래서 NED 내용이 바뀌어도 세트 C 블라인드 점수에는 **나타나지 않는다**. NED 변화는 이 표처럼 NED를 넣은 연습 영역에서만 보인다.

해석은 `v2/WORK_REPORT_2026-11-30_deps.md` §2–3에 있다.
