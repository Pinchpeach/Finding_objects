# M2 부분 CatGlobe 소속 표와 부분 무결성 개수 (2026-12-08)

PREREG_M2_SCORING_2026-12-07.md의 ADDENDUM 2 **B3**(A5 무결성 점검을 부분 점검으로 낮춘다; **A8 실패 규칙에서의 이탈**)이 정한 점검의 값이다. 서술용이며 판정(§6)·검정(T1–T3)·Holm에 들어가지 않는다. **정답·우리 라벨·예측은 열지 않았다**(입력은 위치, Gaia 특징의 G 등급, 목록 행뿐이다).

## 입력과 명령
* 입력: 본 수집 run 48070237844(`incomplete`)의 artifact `m2-collect`에서 받은 `vizier_cache/catglobe/0000–0023`, `lists_info.csv`, `positions_queried.csv.gz`, `collect_info.json`(검토 가지 `claude/code-review-7ox8zn`, 도구 커밋 2b942f2). 입력 SHA-256은 두 `run_info.json`의 `inputs`에 있다.
* 도구 커밋: 4b48697(= 수집기 4f7b085 + 부분 표 도구 18b8a8b + ADDENDUM 2). 값은 도구·ADDENDUM이 커밋·푸시된 **뒤에** 처음 계산했다.
* 천문 서비스 요청 0건(오프라인).

```
python v2/benchmark/lowlat_qso/m2_partial_catglobe.py --collect <artifact m2-collect> --config v2/benchmark/lowlat_qso/m2_list_columns_v1.json --expect-blocks 24 --out partial --work <scratch>
python v2/benchmark/lowlat_qso/m2_integrity_counts.py --collect <artifact m2-collect> --partial partial \
    --gaia sdss_train=v2/benchmark/sdss_sky/catalog_features/gaia_dr3_trd.csv.gz desi_external=v2/benchmark/desi_external/catalog_features/gaia_dr3_trd.csv.gz --out integrity
```

`integrity/run_info.json`의 `dirty: true`(1개 파일)는 같은 폴더의 `partial/`이 그 시점에 아직 커밋되지 않았기 때문이다. 코드는 4b48697 그대로다.

## 범위(B3)
`partial: 24/43 CatGlobe blocks, 6000/10643 positions (56 %), the first positions in benchmark_id text order: sdss_train 1205/5848, desi_external 4795/4795`. 모든 표에 이 문구가 `coverage` 열로 붙는다. **무작위 부분 표본이 아니다**: desi_external 전부와 sdss_train의 20.6 %다. 적위 ≤ −30°인 위치는 이 표본에 없다(넷째 띠가 모두 0).

## 파일
* `partial/membership_<표본>/membership_catglobe_partial*.csv.gz`(+ 개수표·info): 부분 소속 표(이름 `catglobe_partial`, `catglobe_partial_catnorthcut`; 1″만). **채점 입력이 아니다.**
* `partial/vizier_rows_partial/`: 블록 0–23 원뿔의 CatGlobe·CatNorth 행(중복 제거).
* `partial/partial_info.json`, `lists_info_partial.csv`, `positions_partial.csv.gz`.
* `integrity/m2_integrity_counts_partial.csv`(.json): A5 (1)(2) 표, `integrity/m2_integrity_north_link_partial.csv`: (3) North 링크, `integrity/m2_integrity_north_values_partial.csv`: North 열 값 분포.

## 개수 (G < 21인 천체; 읽기 = CatNorth 읽기 / CatGlobe 읽기)
열: `both` = 두 목록에 모두, `north_only`, `globe_only`, `neither`. 띠별 표는 `m2_integrity_counts_partial.csv`에 있고 아래는 띠를 합한 것이다.

| 표본 | 읽기 | 천체 | G 없음 | G ≥ 21 | G < 21 | both | north_only | globe_only | neither |
|---|---|---|---|---|---|---|---|---|---|
| sdss_train | 표 행 / 표 행 | 1,205 | 90 | 19 | 1,096 | 1 | 0 | 0 | 1,095 |
| sdss_train | 저자 정의 / 표 행 | 1,205 | 90 | 19 | 1,096 | 1 | 0 | 0 | 1,095 |
| sdss_train | 저자 정의 / CatNorth 정의로 읽은 CatGlobe | 1,205 | 90 | 19 | 1,096 | 1 | 0 | 0 | 1,095 |
| desi_external | 표 행 / 표 행 | 4,795 | 3,049 | 162 | 1,584 | 566 | 0 | 0 | 1,018 |
| desi_external | 저자 정의 / 표 행 | 4,795 | 3,049 | 162 | 1,584 | 561 | 0 | 5 | 1,018 |
| desi_external | 저자 정의 / CatNorth 정의로 읽은 CatGlobe | 4,795 | 3,049 | 162 | 1,584 | 561 | 0 | 0 | 1,023 |

* **North 링크(3)**: 부분 CatGlobe 행 569개 모두 `North` 열이 채워져 있고(값 하나뿐), 그 CatNorth 행이 같은 원뿔의 CatNorth 행에 **있다**(569 / 0 / 0 / 0, id 없는 행 0).
* **블록 합 대 목록 행**: CatGlobe·CatNorth 모두 블록 기록의 행 합 570, 중복 제거 뒤 569(한 행이 두 블록 원뿔에 함께 든 것으로 읽는다; 어느 행인지는 확인하지 않았다). CatGlobe가 CatNorth의 저자 정의를 통과한 행은 564, 실패 5(모두 `pQSO ≤ 0.95`).
* **자체 점검**: 띠 합 = 덮은 천체 수(1,205 / 4,795)이고, `both + north_only + globe_only + neither` = `G < 21`이다(24행 모두 차이 0). 표의 `G ≥ 21` 열은 도구가 따로 세지 않고 천체 − G 없음 − `G < 21`의 나머지로 계산했다(점검이 아니다).

## 읽는 법과 한계
* 이 값은 "두 표가 같은 천체를 같은 위치에서 가리키는가"를 센 **무결성 서술**이다. 어느 목록이 맞는지, 우리 라벨이 나은지에 대한 정보가 아니다.
* sdss_train은 20.6 %만 덮었다. 이 표는 채점 표본(sdss_train)의 CatGlobe 소속 전체를 말해 주지 못한다(ADDENDUM 2 한계 20).
* **덮은 sdss_train은 CatNorth 소속이 거의 없다.** 덮은 1,205개 중 CatNorth 소속은 1개(0.08 %)이고 못 덮은 4,643개 중에는 1,079개(23.2 %)다(합 1,080 = `membership_catnorth` 개수표; 1″; 입력은 위치와 소속 표뿐이고 정답은 열지 않았다). 평가 세션이 센 값이며 이 세션이 같은 입력으로 다시 세어 같았다. 평가 세션이 전한 것: 하늘 분포로 설명되지 않는다(적경 0–360°, 적위 −20…+84°가 두 집단 모두; |b| 중앙값 41.9° 대 50.2°, |b| < 20° 비율 0.15 대 0.03). **✗추정**: `benchmark_id` 순서(SKY000005…SKY002012)와 종류가 얽혀 있어 앞쪽 id가 CatNorth 소속이 드문 종류에 몰렸을 수 있다(확인하지 않았다). 따라서 위 표의 sdss_train 행(`north_only = 0` 포함)은 거의 정보가 없고, 점검을 떠받치는 것은 desi_external 행(`both` 566/561)이다.
* 채점 뒤 정답을 열 때 덮은 1,205개의 클래스 분포를 한 줄로 센다(서술). 그때 M2 도구가 id 순서에 의존하는 곳(앞 N개 선택, 블록 묶기)도 훑는다.
* CatGlobe 행 수와 CatNorth 행 수가 이 원뿔들에서 같게(569) 나온 것은 값으로 보고하며 원인을 더 파지 않았다(행 표를 열어 비교하지 않았다).
