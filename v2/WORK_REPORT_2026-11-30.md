# 작업 보고서 2026-11-30 — 재측정(고친 T(O)) · 결정표의 연관 열을 앵커 무관 읽기로 · 비교 도구 단속 · 불변성 시험

버전 제안 **2.62.14 (PATCH)**: 분류 결과와 파이프라인 출력은 그대로이고 측정 도구·시험·결과 표만 바뀐다. 2.62.13은 과제 버(`WORK_REPORT_2026-11-28g.md`)다(2.62.12는 검토 세션 몫이라 건너뛴다).
측정 숫자의 본문은 `WORK_REPORT_2026-11-28f.md`(재측정), `benchmark/lowlat_qso/results_2026-11-30/README.md`(결정표), `benchmark/association_truth/METRICS.md`(정의·규칙)에 있고, 이 보고서는 **왜 이렇게 짰는지**를 적는다.

## 0. 내가 이해한 요청

계획 세션의 순서 "재측정 → 결정표 → 버 → 서 → 어" 중 앞의 둘과 버의 후속이다.

1. **재측정**: 검토 세션이 `T(O)`(해상 행이 없는 객체의 정답 id)가 앵커 위치에 의존함을 찾아 `measure_association.py`를 고쳤다. 같은 1단계 산출물로 `floored`·2.61.0·`same,nearest`·`eeMaj`를 다시 재고, 28f·METRICS §5·`NEXT_RELEASE_DOCS` 17–18의 잠정 표시를 새 값으로 바꾼다(옛 값은 괄호). 예측은 기제에서 먼저 쓴다.
2. **결정표**: 연관 열을 `right_object`·`wrong_object`·`unidentified`·`shared`·`displaced`(고친 정의)로 바꿔 10행을 다시 낸다(옛 열은 `_legacy`). `compare_variants.py`·`decision_table_combos.py`·`outside_cosmos_summary.py`·`summarize_native_error_variants.py`가 앵커 의존 지표(`correct`·`missed`·`rightly_alone`·옛 `shifted_false`·`false_pct_of_matched_known`·`d_correct`·`d_missed`·`assoc_*_false_missed_pct`)를 "변형 비교 열"로 내지 못하게 하고, METRICS.md 시험을 이 도구들까지 넓힌다.
3. **불변성 합성 시험**: 다섯 지표 각각을 (구성 고정 + 앵커만 변경) (구성 고정 + 행 순서 섞기) (출력 좌표만 변경 — 과제 버)로 시험. `V2_OBJECT_POSITION=best`의 결정표 행을 준비(켜는 것은 사용자 결정).

## 1. 결과

* **재측정**(28f): 부호가 뒤집힌 항목은 없고 크기만 0~30 % 바뀌었다. `floored`의 AllWISE `right_object` −179 → **−126**(여전히 나빠진다), `same,nearest` AllWISE 0(−1) → **+14**, 2.61.0 순서 변경 −31 → **+50**(이득이 더 크다), `eeMaj` −21 → **−29**. 우연 연결률과 `missed`는 `T`를 안 써서 값이 정확히 같다. 예측 9개 중 맞음 5(M2·M3·M5·M6·M7), 틀림 2(M1·M9: 앵커 인공물이 변화의 대부분일 것이라 봤는데 약 3할), 절반 2(M4·M8: `same,nearest` AllWISE의 `right_object` 0 ± 6이 +14).
* **결정표**(`results_2026-11-30/`, 11행): 첫 10행은 연관 외 열이 `results_2026-11-28b`와 셀 단위로 같다. 연관 열은 반·목록별 다섯 읽기. cal9 AllWISE에서 옛 `missed` 41.7 → 40.7 %(−1.0 %p)는 큰 이득처럼 보이지만 `right_object`는 85.05 → 85.08 %(+1행)다. `fixed + same,nearest`와 `same,nearest`는 모든 읽기에서 한 행 안쪽으로 같다(cal9 AllWISE `shared` 117 대 118). 11번째 행 `V2_OBJECT_POSITION=best`: 라벨·연관 열은 `base`와 같고(26개 영역 253,818행 중 라벨이 다른 행 0), 위치 잔차 0.5″ 밖 4.51 → 1.35 %.
* **단속**: 다섯 도구가 `metric_names.check`를 자기 출력에 돌린다. 시험 +27(전체 718 통과, CI 목록 718).
* **불변성**: 15개 조합 모두 통과. 옛 앵커 위치 `T(O)`로 되돌리는 변이를 넣으면 6개가 깨진다(시험이 실제로 앵커 의존을 잡는다).

## 2. 왜 이렇게 짰나

### 2.1 규칙을 문서가 아니라 코드로 (`metric_names.py`)

METRICS.md의 표는 사람이 읽는 약속이고, 시간이 지나면 새 도구가 `d_correct` 같은 열을 다시 만들기 쉽다(앵커 의존 읽기가 세 번 정의 오류를 낸 것이 28f의 가장 큰 사실이다). 그래서 규칙을 한 모듈에 두었다: 앵커 의존 단어(`matched, correct, false, unknown, missed, rightly, alone, joined, ...`), 허용하는 원래 개수(`LEVELS`), 정의상 앵커를 서술하는 열(`anchored_by_*`), `_legacy` 접미사. 각 도구가 쓰기 직전에 `check`를 돌려 어기면 **멈춘다**(경고가 아니라). 대안으로 (가) 시험에서만 검사하는 것은 새 도구가 시험에 안 들어오면 못 잡아서, (나) 옛 열을 지우는 것은 옛 결과 폴더와 보고서의 이름이 끊기고 "옛 읽기가 얼마나 속이는가"를 보여 주는 표(28f 표 2)를 못 만들게 되어서 버렸다. 접미사 방식은 옛 값을 그대로 두되 이름에서 "이걸로 결정하지 말라"가 읽힌다.

`LEVELS`(측정이 내는 원래 개수)는 허용했다. `false` 개수 자체는 `wrong_object`를 만드는 재료이고 한 변형 안의 수준값은 비교가 아니기 때문이다. 금지하는 것은 **그 수준값의 변화·비율·교환표가 비교 열로 나오는 것**이다. `anchored_by_AllWISE`는 순서 규칙이 바꾸는 것이 바로 앵커라서 정의상 앵커 의존이다. 정확도 지표가 아니라 서술이므로 이름 앞에 `anchored_by_`가 붙은 열만 예외로 두고 METRICS.md 표에 그렇게 적었다.

### 2.2 행 단위 읽기를 측정기에 넣은 이유 (`own_read`, `shared`, `displaced`)

`compare_variants.py`의 교환표는 "붙은 행 ↔ 안 붙은 행"의 이동을 센다. 앵커만 바뀌어도 행이 붙고 떨어지므로 이 표는 구조적으로 앵커 의존이다. 앵커 무관 교환표를 만들려면 행마다 "그 행이 속한 객체의 읽기"가 필요하다. 집계 개수(`false_missed_*.csv`)에서 거꾸로 만들 수 없어서 `measure_field`의 상세 행에 세 열을 더했다(기존 열의 값은 안 바뀐다: 같은 `T`, 같은 판정). 대안인 "집계 개수만으로 쌍 비교"는 변화의 부트스트랩 구간(행이 아니라 영역 단위)은 되지만 행의 이동(`wrong_object → right_object` 등)을 못 보여 준다. 이동이 있어야 `shared`가 줄 때 `right_object`가 안 느는 경우를 설명할 수 있다.

옛 측정(행 열 없음)은 새 표 이름을 흉내 내지 않고 `*_legacy.csv`만 쓰며 표준 오류로 알린다. 새 `rates.csv`가 "이전 세대의 표인 척" 나오는 것이 가장 위험해서다.

### 2.3 `right_object_recount.py`의 부트스트랩

옛 부트스트랩은 `right_object`와 `missed`의 변화였다. `missed`를 빼고 `wrong_object`·`unidentified`·`shared`·`displaced`를 넣었다. `shared`와 `displaced`는 점추정만 있었고 "−44가 영역 변동 안인가"를 못 말했다. 영역(필드)이 독립 단위라는 가정과 시드·반복 수는 그대로다(2,000, 시드 1).

### 2.4 불변성 시험의 장면 설계

AllWISE 행 6개로 다섯 읽기가 **모두 0이 아니게** 장면을 짰다(right 3, wrong 1, unidentified 2, shared 1, displaced 1). 모두 0인 장면은 무엇을 해도 통과해서 시험이 아니다. 장면의 여섯째(AllWISE + GALEX, 해상 행 없음, 정답이 GALEX 행 0.1″·AllWISE 행 0.9″)가 2.62.10에서 검토 세션이 찾은 앵커 의존 `T(O)` 경우다. 이것이 없으면 옛 규칙으로 되돌려도 시험이 통과한다. 변이 시험(옛 규칙 복원)으로 6개가 깨짐을 확인한 뒤 되돌렸다. "앵커만 변경"은 AllWISE 행이 앵커가 되도록 `new`/`matched` 상태와 `object_ra/dec`·`object_anchor_catalog`를 함께 바꾼다. 통제 시험이 이 변경에서 `correct`와 `matched`가 실제로 움직임을 확인한다(변경이 비어 있지 않다는 증거). "출력 좌표만 변경"은 `object_ra/dec`를 최대 5″ 움직이고 `V2_OBJECT_POSITION=best`가 더하는 여섯 열을 붙인다. 측정기는 이 열들을 읽지 않으므로 통과가 당연해 보이지만, "그 열을 읽는 코드가 생기면 이 시험이 잡는다"가 목적이다.

### 2.5 결정표에 `V2_OBJECT_POSITION=best` 행을 넣은 방식

이 스위치는 Stage 7 뒤에 `ra`/`dec`만 바꾸므로 라벨·확률·연관 열은 `base`와 **구성상** 같다. 새로 재지 않고 `base`의 입력을 쓰되, 그 가정을 26개 영역 전체 파이프라인 비교(`object_position/results_2026-11-28/invariance.csv`: 라벨이 다른 행 0/253,818)로 뒷받침하고 표에 그 숫자를 넣었다. 다른 9행은 `position_*`를 비워 둔다(연관 스위치가 앵커도 움직여서 위치를 재지 않았다). 값을 비운 것이지 `base`와 같다고 적지 않았다.

## 3. 한계와 주의

* `own_read`·`shared`·`displaced`의 `T(O)`는 고친 규칙(해상 행이 없으면 고정 규칙으로 고른 구성원 하나)에 기댄다. 이 규칙은 앵커 무관이지만 "구성원 하나를 고르는" 가정이라 구성원 선택 규칙 자체(해상 행 먼저 → 2MASS → GALEX → AllWISE)가 다른 규칙이면 값이 달라진다. 이 규칙으로 바뀐 결과의 감도는 재지 않았다.
* 새 불변 열은 **AllWISE와 GALEX만** 결정표에 넣었다(옛 결정표도 AllWISE·GALEX만 있었고 2MASS는 짝 있는 행이 478개뿐이라 뺐다. 판단이지 측정이 아니다). 도구는 세 목록을 모두 낸다.
* `compare_variants.py`의 옛 결과 폴더(2.61.x~2.62.13)는 새 열이 없다. 결정표 도구는 `rates_legacy.csv`가 있으면 그것을, 없으면 옛 이름 `rates.csv`를 읽는다(`_legacy_table`).
* `metric_names`의 단어 검사는 이름 기반이다. 앵커 의존 값을 `foo_bar`처럼 단어가 없는 이름으로 내면 못 잡는다. 시험은 도구의 실제 출력을 검사하므로 지금 있는 도구에는 구멍이 없지만, 새 도구는 METRICS.md 4절 규칙 5(새 지표는 문서에 정의와 앵커 의존 여부를 먼저 적는다)를 지켜야 한다.
* 사용자 결정이 필요한 것: **`V2_OBJECT_POSITION=best`를 기본으로 올릴지**(올리면 MINOR). 결정표 11번째 행이 근거다. 기본은 `anchor`로 둔다.

## 4. 알림을 늦게 읽은 일

2026-11-28의 계획 세션 알림 일부(06:01·06:35·06:47)를 11-30에야 읽었다. 그 사이에 한 과제 순서가 지시와 달라졌고(머를 버보다 먼저), 이미 "재측정 → 결정표" 순서로 되돌려 이 보고서가 그 결과다. 이전 보고(28f·28g)의 잠정 표시는 28f에서 새 값으로 바꿨다. 28g(버)의 버전 제안은 2.62.12에서 2.62.13으로 고쳤다.

## 5. 다음

서(분할 고정 B) → 어(저위도 LS 깊이 원뿔의 surveys2 뒤 QSO 라벨 335 deg⁻² 해부).
