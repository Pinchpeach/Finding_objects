# 사전 등록: Gaia DR4 짝 비교 (3.0.0 묶음의 (나)·(다), 2026-12-03)

**이 문서의 위치.** `v2/GAIA_DR4_READINESS_2026-11-25.md` §4 (나)(다)는 DR4 자료를 보기 전에 잠근 프로토콜이다. 이 문서는 그 프로토콜을 **실제로 어떻게 재는지**(구현, 표본, 정의, 통계), **프로토콜에서 벗어나는 점과 이유**, 그리고 **측정 전의 사전 결정 규칙과 예측**을 적는다. 잠긴 문턱(−0.10 %p, 0.98, −5 %, −0.2 %p, 1 %p, 20 %)은 하나도 바꾸지 않는다.
**순서 규칙(이 문서를 푸시한 뒤에만 한다):** DR4 원뿔 수집 → (Gaia 자료만으로 하는) RUWE·C* 사전 결정 → 그 결정을 적은 ADDENDUM 2 푸시 → 분류와 채점. **DR4 원뿔 수집과 DR4 분류는 이 문서가 푸시되기 전에는 한 번도 하지 않았다**(§1).

**ADDENDUM 1(문서 끝, 평가 세션 검토 반영, DR4 천체 행 수집 전)이 §7.2의 RUWE 선택 표본 정의를 바꾸고(깊은 COSMOS 홀수 13개 영역은 쓰지 않는다), §3·§5·§6에 통제 보고와 축 표시 규칙을 더한다.**

근거 수준 표시: **✔원문** = 2026-12-03에 저장한 ESA DR4 문서 쪽(`docs_2026-12-03.tar.gz`, 목록·해시 `docs_2026-12-03.MANIFEST.sha256`)에서 직접 확인한 문장. **보고** = 평가 세션이 전달한 사실(원문 미확인). **규칙** = 측정이 아니라 우리가 정한 규칙. **✗미확인** = 근거가 없어 추정.

## 1. 이미 본 것과 보지 않은 것 (공개)

* **본 것.** (a) DR4 문서의 쪽들(문헌 노트 `v2/LITERATURE_GAIA_DR4_2026-12-03.md`에 ✔원문 20개 인용을 구분해 적음). (b) 아카이브의 **메타데이터**만: `gaiadr4` 스키마 120개 표, 코드가 읽는 11개 표의 열 목록(`schema_check_2026-12-03.txt`; `ref_epoch` 값과 VizieR 사본 확인은 HTTP 429로 못 쟀다). (c) DR3 쪽 기준값: 깊은 COSMOS 26개 영역의 **저장된** DR3 분류 결과(`v2/benchmark/deep_cosmos_confirmation/`).
* **보지 않은 것.** 이 표본의 어느 영역에서도 **DR4 천체 행**(원뿔 질의의 결과)을 받은 적이 없다. DR4 분류는 한 번도 돌리지 않았다. NSS 궤도해 행, C* UDF 출력, `tentative_parallax_bias` 값의 분포, `astrometry_origin` 구성비, DR4의 RUWE 분포도 본 적이 없다.
* **DR3 동일성.** `V2_GAIA_RELEASE`를 안 주면 DR3 경로가 이전과 **바이트 단위로 같다**: 벤치마크 천체 86개·9개 표에서 다른 칸 0개(`dr3_identity_2026-12-03.txt`, 코드 변경 전후 두 번). 전체 시험은 그 뒤에도 통과한다.

## 2. 동결하는 구현 (이 문서 푸시 시점의 DR4 경로)

| 커밋 | 내용 | 근거 수준 |
|---|---|---|
| `06c52d3` | 수집 계층: 제품 지도(`gaiadr4.*` 11개 표, 열 이름·`SELECT` 별칭·`vari_classifier_result`의 `classifier_name='Ovr'` 조건), 기준 에포크 확인(`_check_epoch`), 이중 보정 가드(`gspspec_calibrated`) | 열·표 이름 ✔원문+라이브 메타데이터, 에포크 J2017.5 ✔원문 |
| `8a55af3` | 분류 쪽 가정 `ASSUMPTIONS["DR4"]`: 천체별 시차 영점(보정 시차 = 시차 − `tentative_parallax_bias`), C* 없음(`has_cstar=False`), RUWE 릴리스 표, GSP-Spec 가드 | 부호 ✔원문 ("note the minus sign"), 나머지 상수는 **DR3값 이월(미검증)**이고 `unvalidated`에 적혀 있다 |
| `c480c84` | 앱: DR4 행에는 DR3 Gaia XP 스펙트럼을 제안하지 않음(`source_id`가 릴리스마다 독립) | ✔원문 |
| `634a676`, `d5c522a`, `696748f` | 짝 수집기 `collect_gaia_pair.py`와 워크플로 `v2_gaia_dr4_pair.yml`(목록 둘, 잠금 해시 둘), 추가 파일(B팔 행·NSS·C* UDF), 50,000행 절단 보호, 요청 수·시간 기록 | 도구 |
| `64e771d` | 평가 세션 결정 ①: null 시차 영점 **+0.046 mas**(전역 CRF4 −46 μas의 부호 바꿈), 통과대역 v3.5 보정(G +0.0036, BP +0.0060, RP 0; 플럭스는 그대로), DSC 사전(3개 클래스, Table 16.11)을 릴리스별 표로 | −46 μas·v3.5 값·Table 16.11 ✔원문, null 행 처리는 **규칙**(문서에 규칙 없음) |

**이 결정 이후 코드가 바뀔 수 있는 곳은 셋뿐이다**: (i) §7.2의 RUWE 후보 선택, (ii) §7.3의 C* 경로 선택, (iii) 첫 DR4 행이 드러내는 **수집·해석 단계의 오류**(열 이름이 다르다, 형이 다르다, 표가 비어 있다 등)를 최소한으로 고치는 것. 셋 다 분류 결과 없이(Gaia 파일과 오류 메시지만 보고) 정한 뒤 오류 문구와 함께 ADDENDUM 2에 적고 푸시한다. 그 밖의 DR4 코드 변경은 분류 결과를 본 뒤에는 하지 않는다. 하면 별도 ADDENDUM에 "본 뒤의 변경"이라고 적고, 그 변경을 낀 수치는 채택 판단에서 **참고로만** 쓴다.

DR4 경로의 **기본 상태**(ADDENDUM 2 전까지 이 상태가 DR4 기준선이다): null 시차 영점 +0.046, RUWE 1.4(후보 a), C* 없음(경로 c: C* 의존 규칙 꺼짐), 팔 A(`gaia_source`만).

## 3. 잠긴 프로토콜에서 벗어나는 점과 이유

1. **DR3·DR4를 같은 날 ESA에서 둘 다 새로 받는다.** 잠금은 "깊은 COSMOS의 저장된 Gaia(ESA DR3)를 DR4로 바꾼다"였다. 그러나 실사용 3개 영역의 저장된 Gaia 행은 ESA가 닫혀 있던 2026-11-25~12-01의 **VizieR 사본**(`gaia_base_query_status=vizier_fallback`, 24열 없음)이라서, 그것과 DR4를 짝지으면 릴리스가 아니라 사본의 차이를 잰다. 그래서 29개 영역 모두 DR3와 DR4를 같은 날 같은 수집기로 받고, **다른 아카이브의 원자료는 저장된 것을 두 변형에 똑같이** 쓴다. 대안(저장된 DR3 사용)은 버렸다. 대신 **통제:** 깊은 COSMOS 26개에서 *저장된 DR3 대 새 DR3*의 1차 라벨 변화 수를 같이 보고해 아카이브 날 효과의 크기를 적는다(2.51→2.52에서 DSC 적용률이 아카이브 상태만으로 91.5→97.8 %가 움직인 전례). 통제는 기준이 아니라 해석용이다.
2. **A/B 부분집합은 2단계로 미룬다.** (다) 3번은 A/B 고정 규칙 영역(이름 정렬 5번째마다, A 39 + B 37 = 76개, `ab_subset.csv`, `every10`=1인 37개는 중첩 절반)이 필요한데, 이는 **새 블라인드 원자료 수집**이 필요하다(분광·문헌 수집기를 끈 수집). (다) 1·2번 중 하나라도 어기면 3번을 잴 이유가 없으므로(1–3 중 하나만 어겨도 DR3 유지) **1단계(깊은 COSMOS 26 + 실사용 3)의 (다) 1·2번을 통과했을 때만** 2단계를 요청한다. 2단계의 DR3·DR4 Gaia는 짝 수집기로 같은 날 받고 다른 아카이브는 한 번만 받아 두 변형에 쓴다. 50,000행 이상의 원뿔은 건너뛰고 목록을 남긴다. 중첩 절반으로 줄이는 것은 수집 요청 **전에** 검토 세션이 정할 때만 허용한다(결과를 본 뒤에는 안 된다).
3. **추가 파일(프로토콜에 없음, 평가 세션 결정 ②③④).** B팔 추가 행(`all_source_*`에만 있는 행), NSS 이중성 궤도해, C* UDF 탐침. 모두 파이프라인이 읽지 않는 별도 파일이며 짝 자체를 바꾸지 않는다.
4. **RUWE 보정 격자 `regions_ruwe_cal.csv`(36개 원뿔, Gaia만).** 보정 영역 13개 고위도 깊은 영역의 NSS 양성 기대 수가 약 0.5개라서 RUWE 문턱을 정할 수 없다(§7.2). 은하면 가까운 영역(b = ±7°, ±15°, l = 20°…340° 40° 간격, r = 8′)을 따로 둔다. 분류는 하지 않는다.
5. **(다) 5번의 해석.** "어느 축도 DR3 라벨의 5 %를 넘게 잃지 않는다"는 DR3 라벨이 **30개 미만**인 축에서는 판정할 수 없다(1개가 3 %를 넘는다). 그런 축은 수만 보고하고 판정에서 뺀다. 원인이 DR4 열 부재(C*·핫 서브드워프 근거 등)로 설명되면 판정에서 빼지 않고 **별도 표시**(프로토콜 문구 그대로).

## 4. 표본, 잠금, 짝짓기, 정답

**표본(1단계).** `regions_pair.csv` 29개 영역, SHA-256 `51bc52b787848c838c061826af34a8b264a3e5e7774b228d922d6bb8dd7d165e`: 깊은 COSMOS 26개(`deep_cosmos_1..26`, r = 6′; 분할은 영역 번호 홀수=보정 13, 짝수=시험 13: `faint_qso_candidates.split_of`) + 실사용 3개(COSMOS 150.1191 +2.2058 r=2′, NGC 4522 188.4155 +9.1751 r=2′, 은하면 283.3044 −3.5206 r=1′). 실사용 3개에는 정답이 없다(1·3·4·5·7번의 개수와 라벨 변화만 본다).
**RUWE 보정 격자:** `regions_ruwe_cal.csv` 36개, SHA-256 `7ca3571d840c38510995c56d2b3c59040e53acbe76947c67a51d816a41ec9f07`.
**A/B 부분집합:** `ab_subset.csv` 76개, SHA-256 `dc63afd59a02c68bbf5c2be127e3c4334cab89c9c57a1347b569cf19fd1e124b`(규칙: 각 세트의 `fields_blind.json` 이름 정렬 5번째마다; 시험 `test_gaia_pair_collection.py`가 규칙으로 재생성함을 확인).
세 파일 모두 워크플로(`v2_gaia_dr4_pair.yml`)가 해시를 확인한다. 목록은 이 커밋 이후 바꾸지 않는다.

**실패 규칙.** 어떤 영역에서 DR3 또는 DR4 원뿔이 불완전하면(사본 행, 선택 표 실패, 50,000행 절단) 수집기가 재시도 후 그 영역을 `incomplete`로 적는다. 불완전 영역은 **두 변형 모두에서 뺀다**(한 변형에만 남기지 않는다). 깊은 COSMOS 26개 중 3개 넘게 불완전하면 부분 결과를 주장하지 않고 검토 세션에 재수집을 요청한다.

**두 변형의 정의.** 같은 영역의 같은 원자료에서 `gaia_dr3_<tag>.csv`만 다르다. **DR3 변형** = 같은 날 ESA DR3 원뿔, **DR4 변형(팔 A)** = 같은 날 ESA DR4 `gaia_source` 원뿔. 팔 B = 팔 A + `gaia_source`에 없는 `all_source_*` 행(`in_gaia_source` 거짓; 플래그 열을 가짐). 팔 B는 결정에 쓰지 않고 보고한다(§7.4).

**짝짓기.** DR4에서는 `source_id`가 릴리스마다 독립이다(✔원문; `dr3_neighbourhood`가 대응표). 그래서 Gaia 행으로 짝짓지 않고 **다른 아카이브의 천체 정체**로 짝짓는다: 천체는 `ls_id`(없으면 PS1 `objid`, 그것도 없으면 1″ 안 가장 가까운 것)로, 정답이 있는 천체는 COSMOS2020 원천(영역, 정답 위치, 정답 클래스)으로. 한 변형에만 있는 천체는 개수를 표로 적고 짝 비교에서 뺀다.

**정답.** 깊은 COSMOS 26개: COSMOS2020 판독(`faint_qso_candidates.matched`·`natural_purity`의 `cosmos2020` 읽기)을 기존 기준 행(`variants/accuracy_ece.csv` base)과 **같은 함수·같은 정의**로 쓴다. 2단계: 분광·문헌 정답(`score_independent_fields.py --which blind`).

## 5. 재는 것 (잠금 (나) 1–7번의 정의)

1. **1차 라벨 변화와 정확도.** 짝지어진 천체의 `primary_class` 변화 행렬과 비율. 정답 천체의 정확도(`accuracy_tables`: 기대 클래스 TYPE1→QSO, TYPE2→GALAXY, GALAXY, STAR)와 DR4−DR3 차이. 영역 묶음 부트스트랩(영역을 통째로 다시 뽑음, 4,000회, 시드 20261203)의 95 % 구간, 정확 McNemar(같은 COSMOS2020 원천의 변형 간 고침/깨짐).
2. **고신뢰.** `high_confidence` 천체 수와 r > 22 GALAXY 고신뢰의 자연 순도(`natural_purity`, 정답 읽기 `cosmos2020`, 84 % 하한, 목표 0.98). 보정·시험을 따로, 그리고 26개 합쳐서 낸다.
3. **결정적 운동 규칙.** `05_likelihood_vectors._decisive_motion`(≥ 10σ 점원 / ≥ 15σ 비점원 시차, `reliability`·`association_reliability` ≥ 0.8)이 참인 천체 수와, 그중 **정답이 GALAXY 또는 QSO인 오발동 수**. `astrometry_origin`별로 나눈다(DR4만). 규칙의 입력은 단계 4 증거 파일에서 같은 함수로 다시 계산한다(분류 코드를 복제하지 않는다).
4. **세부 분류 변화.** 분광형 문자, 광도 계급, 물리 상태 축(백색왜성, 뜨거운 준왜성, 적색 거성, 초저온 왜성), 변광 축, AGN 표지의 라벨 변화 수(축마다). 축 이름과 출력 열의 대응은 `paired_compare.py`의 `AXES`에 적고 **첫 DR4 분류 전에 푸시한다**(이름 대응만, 문턱 없음).
5. **연관.** Gaia 짝이 있는 천체 비율, `gaia_source`에 없는 천체 수(팔 A에서 짝이 없는 DR3 짝의 수 포함), 옮긴 목록 시험의 거짓 연관률(`measure_association.py`의 2.49.0 정의). 도구가 변형 원자료를 받지 못하면 그 항목은 **"측정 못 함"과 이유**로 적고 새 정의를 결과를 본 뒤에 만들지 않는다.
6. **수집 시간과 요청 수.** 수집기가 영역마다 DR3·DR4 각각에서 **채택된 시도**의 초와 요청 수를 기록한다(재시도 대기는 뺀다). 같은 작업 안에서 DR3 먼저, DR4 나중 순서(순서 효과는 한계로 적는다). 빈 캐시(`V2_CACHE=0`, 수집기가 보장).
7. **DR4 진단.** 영역당 Gaia 천체 수(DR4/DR3), `astrometry_origin` 구성비, `unreliable_astrometry` 비율, `tentative_parallax_bias`의 null 비율과 크기 분포.

## 6. 채택 기준 (다) 1–6의 계산 정의

판정 도구는 `v2/benchmark/gaia_dr4/paired_compare.py`(작성 중; 첫 DR4 분류 전에 푸시)이고, 모든 측정은 푸시된 깨끗한 커밋에서 돌려 `run_info.json`(dirty=false)을 남긴다.

| (다) | 계산 | 통과 |
|---|---|---|
| 1 정확도 | 깊은 COSMOS 26, 정확도(DR4)−정확도(DR3), 영역 짝 부트스트랩 95 % 구간의 **하한**; 보정/시험 각각의 점추정; (2단계) 은위 묶음 각각 | 하한 ≥ **−0.10 %p**; 어느 묶음도 ≥ **−0.5 %p**; 정확 McNemar에서 DR4가 **유의하게(p<0.05, 양측) 더 많이 깨뜨리지** 않음 |
| 2 고신뢰 순도 | r > 22 GALAXY 고신뢰 순도의 84 % 하한(26개 합), 고신뢰 천체 수 비(DR4/DR3) | 하한 ≥ **0.98**; 수 비 ≥ **0.95** |
| 3 A/B (2단계) | 76개 영역 블라인드 정확도 차이(점추정, 구간은 참고로 보고)와 QSO 재현율 차이 | 정확도 차이 ≥ **−0.2 %p**; 재현율 하락 ≤ **1 %p** |
| 4 결정적 운동 | 정답 GALAXY·QSO 천체 중 `_decisive_motion` 참인 수(DR4) ≤ (DR3) | **늘지 않음** |
| 5 세부 분류 | 축마다 DR3 라벨 중 DR4에서 사라진 비율(DR3 라벨 ≥ 30개인 축만 판정, §3.5) | 5 % 이하(원인이 DR4 열 부재면 별도 표시) |
| 6 시간 | 영역별 (DR4 초)/(DR3 초)의 중앙값; 요청 수 비는 보고 | ≤ **1.20** |

(1)–(3) 중 하나라도 어기면 DR3가 기본으로 남고 DR4는 `V2_GAIA_RELEASE=DR4` 선택 사항이다. (4)–(6)만 어기면 원인을 고치고 (나)를 다시 한다. **(1)–(3)이 모두 통과해도 기본값을 바꾸는 것은 결과가 바뀌는 변경이므로 사용자 승인이 필요하다**: 이 연구는 기본값을 바꾸지 않는다. 판정표만 내서 평가 세션이 사용자에게 올린다. 3.0.0이라는 버전 번호는 기본값 결과와 무관하게 정해진 것이다(평가 세션 지시: DR4 지원 묶음이 MAJOR).

## 7. 사전 결정 규칙 (평가 세션 결정 ①–⑤를 코드와 규칙으로)

### 7.1 null 시차 영점
**기본:** `tentative_parallax_bias`가 null인 행은 시차에 +0.046 mas(규칙). **변형(측정용, 결정에 안 씀):** 영점 0(`tentative_parallax_bias`를 0으로 채움). 일관된 결과(1차 라벨 변화 수)만 보고한다.

### 7.2 RUWE 문턱
DR4는 `ruwe`를 "같은 이름·같은 명목 의미"로 두되 **재정규화**하고 문턱을 말하지 않는다(✔원문). 후보 셋 (문턱은 단계 3의 신뢰도 가중 `min(1, 문턱/RUWE)`와 `subclass.ruwe_binary_for`에 **하나의 결정으로 묶어** 쓴다):
* **(a)** 1.4 (DR3 이월, 현 기본).
* **(b)** DR4의 분위 문턱: 보정 영역(깊은 COSMOS 홀수 13개 + `ruwe_cal` 36개)에서 G ≤ 18 천체 중 **DR3의 RUWE > 1.4 비율과 같은 비율**을 가르는 DR4 RUWE 값.
* **(c)** `unreliable_astrometry`/`astrometric_gof_al` 기반 플래그(RUWE 대신).

**정답 정의:** DR4 `nss_two_body_orbit`에 궤도해가 있는 천체 = 확인된 이중성(양성). 보정 영역 안에서만 재고, 시험 영역(짝수 13개)의 NSS는 쓰지 않는다.
**선택 규칙:** 후보마다 (i) 양성 재현율, (ii) 보정 영역 G ≤ 18 천체 중 표시 비율. **표시 비율이 DR3의 같은 영역 표시 비율 + 2 %p 이하인 후보 중 재현율이 가장 높은 것**을 고른다. 재현율 차이가 3 %p 안이면 (a) → (b) → (c) 순으로 단순한 쪽. **양성이 30개 미만이면 선택은 "결론 없음"이고 (a)를 유지한다**(통계가 안 된다는 것을 보고한다).
**결정적 운동 규칙의 10σ**는 바꾸지 않는다. (다) 4번의 오발동 수로 판단한다. 오발동이 늘면 예비 변형 **오차 ×1.3**(문서가 "formal errors … generally underestimated, usually 1.05 to 1.3"이라고 말하므로 ✔원문; 천체 오차에 곱해 σ를 계산)을 **미리 써 둔 예비**로 두되, 그것은 (4)번 수정으로서 (나)를 다시 하는 것이고 새 ADDENDUM과 "두 번째 본 것" 표시가 필요하다.

### 7.3 C* (BP/RP 초과 보정) 경로
DR4에는 `phot_bp_rp_excess_factor` 열이 어느 표에도 없다(✔원문 열 목록). ESA의 UDF `GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR(g_flux, bp_flux, rp_flux, bp_rp, data_release)`는 있고 ESA의 DR4 예제가 `'DR4'`를 쓴다(✔원문). **계수가 DR3와 다른지는 미확인.** 경로 순서:
* **(a)** 같은 입력에서 UDF `'DR3'`와 `'DR4'`의 출력을 비교한다(`extras_cstar_udf_*.csv`). **보정 영역에서 두 출력이 1 % 넘는 행에서 1e-6보다 다르면 UDF가 DR4 계수를 가진 것**으로 보고 UDF `'DR4'` 값을 C*로 쓴다. C*의 산포(`cstar_scatter`)는 DR3의 Eq. 18이므로 DR4에서는 미검증이다: 보정 영역 고립 밝은 별로 산포를 다시 맞추고 ADDENDUM 2에 적는다.
* **(b)** (a)가 아니면 보정 영역의 **고립된 밝은 별**에서 Riello+2021 방식으로 `C = (BP 플럭스 + RP 플럭스)/G 플럭스`를 BP−RP의 함수로 다시 맞춘다(세부 정의는 (a)의 결과를 본 뒤 ADDENDUM 2에 쓰고, 분류 결과는 쓰지 않는다).
* **(c)** (a)(b)가 안 되면 C* 의존 규칙을 끈다(DR4 기준선 상태 그대로; 점원성 판정의 보호가 약해짐은 `gaia_assumptions.py` 주석에 있음).
경로와 근거를 ADDENDUM 2에 적는다. **ADDENDUM 2 전의 DR4 기준선은 (c)다.**

### 7.4 팔 A와 팔 B
팔 A(`gaia_source`만)가 **결정 후보**다(DR3와 같은 종류의 목록). 팔 B(추가 `all_source` 행, 플래그 있음)는 **보고**하되, 팔 A가 (다) 1·2번을 통과하고도 팔 B가 정확도를 +0.10 %p 이상(구간 하한 > 0) 올릴 때만 평가 세션에 "팔 B를 후보로 올릴지"를 묻는다. 팔 B를 결과를 본 뒤 결정 후보로 바꾸지 않는다.

### 7.5 그 밖에 이미 정해진 것(평가 세션 결정, 코드에 반영)
v3.5 통과대역 보정은 DR4 경로에서 수집 시 한 번 적용된다(소스 주석에 출처). GSP-Spec의 `*_calib` 열은 그대로 쓰고 이중 보정하지 않는다. DSC는 3개 클래스(백색왜성·이중성 항 제외, 사전 정규화 수정). 앱의 Gaia XP 표시는 DR3 표본 추출본을 유지(표시 전용; DR4는 연속 표현/GaiaXPy가 다음 후보). DR3 `source_id` 열쇠로 얼린 표는 `dr3_neighbourhood`로 잇는 방법을 문서로만 적는다(재구성 없음).

## 8. 절차

1. **이 문서 푸시.** 검토 세션에 `check-gaia-release.yml`(release=DR4; `ref_epoch`·VizieR 사본)과 `v2_gaia_dr4_pair.yml`(list=pair; 평가 세션이 승인하면 list=ruwe_cal)의 실행을 요청한다(워크플로는 내가 돌리지 않는다).
2. 수집된 Gaia 파일로 **Gaia만** 보고 §7.2·§7.3을 정한다 → ADDENDUM 2(수치와 경로) 푸시.
3. `paired_compare.py` 푸시 → 1단계 분류·채점(DR3, DR4 팔 A, 팔 B, 통제 = 저장된 DR3).
4. (다) 1·2번 통과 시 2단계(A/B) 수집 요청 → 3번 판정.
5. 판정표와 작업 보고서(설계 이유 포함)를 평가 세션에 보고한다. 기본값 변경은 사용자 승인 몫이다. 세트 C((라))는 전환 뒤 한 번만, 검토 세션이 기준(2.60.4, run 45590188973; 아티팩트 약 2027-02 만료)과 비교한다.

## 9. 예측 (측정 전; 한 번만 채점하고 다시 쓰지 않는다)

수치의 범위는 90 % 구간이다. "측정 기준 없음"은 DR3 값을 아직 안 쟀다는 뜻이다(상대 예측).

| # | 항목 | 예측 | 근거 |
|---|---|---|---|
| P1 | 영역당 Gaia 천체 수 DR4/DR3(깊은 COSMOS 26, 중앙값) | 1.10 [1.00, 1.20] | DR4 `gaia_source` 약 20억(✔원문) 대 DR3 약 18.1억(DR3 문서) = +11 %; 고위도 영역의 분포는 **✗미확인** |
| P2 | `tentative_parallax_bias` null 비율(깊은 COSMOS 천체, 5·6-매개변수 해) | ≤ 25 % | 전체 null 2.337억/20억 = 11.7 % ✔원문 총수; 어두운 천체 쪽 분포는 ✗미확인 |
| P3 | `tentative_parallax_bias` 중앙값 | [−0.09, −0.01] mas | CRF4 −46 μas ✔원문; 천체별 분포는 ✗미확인 |
| P4 | Gaia 짝이 있는 천체 비율의 변화(DR4−DR3, 26개 합) | +0.8 %p [−0.5, +2.0] | P1에서 나옴 |
| P5 | 1차 라벨이 바뀌는 천체(짝지어진 전체) | 0.08 % [0.02, 0.30] | 대부분 천체는 Gaia 증거가 없다; 사본 대비 0.02 % 전례(`WORK_REPORT_2026-11-24.md`) |
| P6 | 통제: 저장된 DR3 대 새 DR3의 1차 라벨 변화 | ≤ 0.05 % (DSC 적용 칸은 몇 %p 움직일 수 있음) | 2.51→2.52 전례 |
| P7 | (다) 1: 정확도 차이 점추정(DR4−DR3) | −0.01 %p [−0.05, +0.03]; 95 % 구간 하한 −0.06 %p | 이전 변형의 차이가 ±0.01–0.03 %p였고 Gaia 영향 천체가 적다 |
| P8 | (다) 1 통과 | 확률 0.80 | |
| P9 | (다) 2: 고신뢰 순도 84 % 하한(26개 합) | 0.9818 ± 0.0006; 고신뢰 수 비 [0.995, 1.005] | r > 22는 Gaia(G < 21)에 거의 안 잡힘. 기준 0.9818/0.9819(보정/시험)에 **여유가 0.0018뿐**(약 43개) |
| P10 | (다) 2 통과 | 확률 0.93 | |
| P11 | (다) 4: 결정적 운동 오발동 | **기준선 상태(C* 없음, 경로 c)에서는 DR4 > DR3 확률 0.50**; C*를 복구한(경로 a·b) 상태에서는 0.25 | DR3에서는 C*가 점원성 보호(2.22.0, NGC 4522 핵의 가짜 고유운동)이고, 없으면 `_point_like`가 "측정 안 됨 = 점원"으로 열려 10σ 고유운동이 결정적이 된다. DR4 오차가 작아 σ가 커지는 영향도 있음(DR4 오차 규모 ✗미확인) |
| P12 | (다) 5 | 판정 가능한 축 중 5 % 넘게 잃는 축이 있을 확률 0.25; 뜨거운 준왜성 근거는 경로 c에서 전부 사라짐(C* 부재로 설명됨) | |
| P13 | (다) 6: 시간 비 중앙값 | 1.15 [0.90, 1.50]; 요청 수 비 [0.8, 1.3] | 익명 큐 변동이 크다 ✗미확인 |
| P14 | (다) 6 통과 | 확률 0.55 | |
| P15 | RUWE 보정 격자의 NSS 양성 수 | 55 [20, 120]; 30 미만일 확률 0.25 | 격자 2 deg²의 G ≤ 18 약 1만 개 × 0.3–1 % ✗미확인 |
| P16 | RUWE (b) 문턱 | 1.4 [1.2, 1.8] | DR4가 "재정규화"한다는 문장만 있음 ✔원문 |
| P17 | C* 경로 | (a) 0.55, (b) 0.30, (c) 0.15 | UDF에 `data_release` 인자가 있다는 사실 ✔원문 외에는 ✗미확인 |
| P18 | 전체: (다) 1–3이 모두 통과해 기본값 전환을 올릴 수 있을 확률 | 0.45 | P8·P10과 3번(2단계) 미측정 |
| P19 | 실사용 NGC 4522 핵(2.22.0의 가짜 고유운동 사례) | 경로 c에서 DR3의 GALAXY가 DR4에서 STAR로 바뀔 확률 0.30 | P11과 같은 이유; 실사용 영역에 정답은 없고 사례 하나일 뿐이다 |

**예측하지 않는 것**: `astrometry_origin` 구성비(범주 정의를 아직 못 읽음), `unreliable_astrometry` 비율, 변광·AGN 축의 변화 크기(개수가 적다). 보고만 한다.

## 10. 한계 (미리 적음)

* 깊은 COSMOS 26개는 **하늘의 한 곳**(COSMOS)이고 정답은 COSMOS2020 광학·근적외선 판독이다: 밝은 별 쪽 정답과 분광 정답은 2단계 A/B에만 있고, 그것도 DR3 기준 분광 영역이다.
* 실사용 3개는 정답이 없어 정확도를 못 잰다. 은하면(저위도) 정확도는 이 연구에서 **재지 못한다**(독립 100개 영역은 DR4로 다시 수집하지 않음).
* 시간 비교는 익명 ESA 큐의 혼잡에 민감하고, 같은 작업 안에서 DR3가 먼저다(순서 효과 가능).
* DR4의 상수 5개(`unvalidated`)는 DR3 이월이다. 이 연구가 검증하는 것은 그 값으로 **결과가 나빠지지 않는가**이고 상수 자체의 정당화가 아니다.
* 통제(저장된 DR3 대 새 DR3)는 아카이브 날 효과의 크기를 주지만 DR4 쪽의 날 효과는 줄 수 없다.

## 11. 하지 않는 것

기본값(`V2_GAIA_RELEASE` 기본 DR3) 변경, 잠긴 문턱 변경, 시험 영역(짝수 13개)의 정답·NSS로 RUWE·C*를 정하는 것, 결과를 본 뒤 팔 B를 후보로 바꾸는 것, 이 문서의 예측 수정, 세트 C 선측정, 퍼(출력 좌표 규칙) 확인 측정(닫힘 유지).

---

# ADDENDUM 1 (2026-12-03): 평가 세션 검토의 조건과 승인 — **DR4 천체 행 수집 전**

평가 세션이 4118e82·456b4ff를 검토했다(2026-12-03). 이해(수집 요청과 ①–⑤를 코드·규칙으로 옮긴 위에서 사전 등록을 먼저 푸시)는 맞고, 아래를 승인·요구했다. 이 ADDENDUM은 **잠긴 문턱도, 예측 P1–P19도, 표본 29개도 바꾸지 않는다**(문서 본문은 그대로 두고 이 절만 더한다). 반영한 코드는 `paired_compare.py`(통제 단서, `any_lost`)와 시험이다.

## A1.1 이탈의 명시와 승인 상태
§3의 다섯 항목은 **프로토콜 이탈**이다(잠긴 프로토콜 (나)와 다른 것). 승인 상태:

| 이탈 | 내용 | 승인 |
|---|---|---|
| (i) | DR3·DR4를 같은 날 ESA에서 새로 받음(저장된 Gaia를 DR4로 바꾸는 대신) | 평가 세션 승인, 단 아래 A1.5의 통제 보고를 모든 묶음에서 한다 |
| (ii) | A/B 76개 영역은 (다) 1·2번 통과 때만 수집 | 승인, 단 **기본 전환을 사용자에게 올리기 전에 3번은 반드시 잰다**(A1.7) |
| (iii) | DR3 라벨이 30개 미만인 축은 판정에서 뺌 | 승인, 단 개수와 잃은 수는 표에 그대로 적고 하나라도 잃으면 따로 표시한다(A1.6) |
| (iv) | RUWE 보정 격자 `regions_ruwe_cal.csv` 36개 원뿔 | 평가 세션 승인(조건 A1.3·A1.4) |
| (v) | 추가 파일(B팔 행·NSS·C* UDF) | 앞선 평가 세션 결정 ②③④ |

## A1.2 팔 B와 번호
팔 B 규칙(팔 A가 (다) 1·2번을 통과하고 팔 B가 정확도를 +0.10 %p 이상, 구간 하한 > 0으로 올릴 때만 후보)에 평가 세션이 동의했다. 3.0.0은 DR4가 기본값이 되든 선택 사항으로 남든 같고, CHANGELOG 3.0.0 행 첫 줄에 **"DR4 지원 추가, 기본 릴리스는 (다) 판정 결과에 따라 DR3/DR4"**를 적는다.

## A1.3 RUWE(와 C* 재맞춤)는 `ruwe_cal`에서만 정한다 — §7.2 정의를 바꾼다
평가 세션: "RUWE 문턱은 이 표본에서만 고르고, (나)의 평가 영역에서는 고르지 마라." 그래서 §7.2의 보정 영역 정의 "깊은 COSMOS 홀수 13개 + `ruwe_cal` 36개"를 **`ruwe_cal` 36개 원뿔만**으로 바꾼다: 후보 (a)(b)(c)의 재현율, DR3 RUWE > 1.4 표시 비율(후보 (b)의 분위 기준), 표시 비율 비교는 모두 `ruwe_cal`의 G ≤ 18 천체에서 한다. 선택 규칙(표시 비율이 DR3의 + 2 %p 이하인 후보 중 재현율 최대, 3 %p 이내면 (a) → (b) → (c), 양성 30개 미만이면 결론 없음·(a) 유지)은 그대로다.
**같은 제한을 C* 경로 (b)의 재맞춤에도 적용한다**(평가 세션이 말한 것은 RUWE이고 이것은 내 확장이다; 이유: (나)의 평가 영역의 자료로 DR4 경로의 상수를 정하면 그 영역의 결과가 보정에 오염된다). 경로 (a)(UDF `'DR3'` 대 `'DR4'` 출력 비교)는 한 함수의 두 인자를 같은 입력에서 비교하는 것이라 정답과 무관한 튜닝이 아니므로 `pair` 목록 어느 영역의 UDF 탐침 파일에서 읽어도 된다.
**ADDENDUM 2에는 정한 문턱과 경로, 그 근거 표(`ruwe_cal`의 양성 수, 후보별 재현율·표시 비율)를 적는다.**

## A1.4 `ruwe_cal`은 어느 표본과도 겹치지 않는다 — 시험으로 고정
수집 전에 SHA-256으로 잠그고(`7ca3571d…`, 워크플로 `LOCK_RUWE_CAL_SHA256`) 시험 `test_the_ruwe_calibration_cones_overlap_no_other_sample`이 다음 8개 목록과 겹치지 않음을 고정한다: 세트 C 60, 저위도 보정 169, 저위도 확인 140, 퍼 확인 130, COSMOS 간극 15, (나)의 29개 영역(깊은 COSMOS 26 + 실사용 3), 독립 영역 A 197, B 185. 겹침의 정의: 두 원뿔의 중심 거리가 **반지름 합 이하**이거나 **6′ 이하**(앞선 표본의 규칙을 하한으로). 반지름은 세트 C와 A/B를 12′(기본값, 일부 영역은 6′이므로 보수적), 저위도·간극 원뿔을 3′, 나머지는 파일의 값으로 쓴다. 36개 원뿔끼리도 겹치지 않는다. **현재 격자는 위반 0건**이라 목록을 바꿀 필요가 없었고 해시는 그대로다.

## A1.5 통제(저장된 DR3 대 같은 날 DR3)를 모든 묶음에서 보고한다
통제 차이 = 같은 지표를 `dr3stored`와 `base`(같은 날 DR3) 사이에서 잰 것, 짝 차이 = `base`와 `dr4a` 사이. **통제의 절댓값이 짝 차이 절댓값의 절반을 넘는 묶음**은 그 묶음의 결론에 단서(CAVEAT)를 단다(통제가 전혀 안 움직이면 단서 없음). 묶음: 정확도는 보정/시험/전체, 1차 라벨 변화는 `deep26`/`real3`, 2단계는 A/B와 위도 묶음. 코드: `control_caveats()`, 산출물 `control_accuracy_caveats_*.csv`, `control_label_caveats.csv`; 판정표의 해당 줄에 "CAVEAT" 문구가 붙고 **상태(pass/fail)는 바꾸지 않는다**(단서는 해석의 유보다).

## A1.6 축 표
모든 축·라벨의 DR3 라벨 수(`n_a`)와 잃은 수(`lost`, `to_null`, `gained`)를 판정 여부와 상관없이 표(`item4_axes_*.csv`)에 그대로 적는다. DR3 라벨이 30개 미만이라 판정에서 빠진 축·라벨이라도 **하나라도 잃으면** `any_lost`로 표시하고, 판정표 5번 줄에 "NOT JUDGED but lost at least one: 축:라벨 잃은 수/DR3 수"로 이름을 적는다.

## A1.7 (다) 3번과 기본 전환
(다) 1·2번이 통과하면 A/B 76개 영역(2단계)을 수집하고 **3번을 잰 뒤에만** 기본 전환을 평가 세션을 거쳐 사용자에게 올린다. 3번을 못 쟀거나 수집이 막히면 판정표는 "pending"이고 전환은 올리지 않는다(DR3가 기본으로 남는다).

## A1.8 원칙
판정 전에 문턱이나 표본에 손대지 않는다. 이 ADDENDUM 이후 바뀔 수 있는 DR4 코드는 §2의 셋(RUWE 선택, C* 경로, 첫 DR4 행이 드러내는 수집 오류)뿐이다.

## A1.9 RUWE·C* 결정 도구 `decide_dr4_gaia.py` — 정의를 데이터 보기 전에 고정한다 (2026-12-04, 수집 결과를 받기 전 푸시)
§7.2·§7.3의 규칙을 **코드와 합성 자료 시험**으로 옮겼다(`decide_dr4_gaia.py`, `test_decide_dr4_gaia.py` 10개). 이 커밋은 `v2_gaia_dr4_pair` 두 실행(2026-12-04 08:41Z 시작)의 결과를 받기 **전**에 푸시한다. 사전 등록 문장이 정하지 않았던 부분을 여기서 정한다(데이터를 본 뒤에 정하지 않으려는 것):
* **후보 (c)의 정의:** `unreliable_astrometry`가 참이거나 `astrometric_gof_al` > 3. 두 재료는 DR4 데이터 모델의 원문이다(✔원문: 플래그 = "risk (higher than usual) that the solution is wrong", 단 "raised for many perfectly reasonable and useful solutions … must be used with discretion"; gof = "values exceeding, say, +3 … significantly bad fit"). 플래그가 null(2-매개변수 해 등)이면 표시하지 않는다. `astrometric_gof_al` < 8은 DR4 문서의 *성능 검증 논문 예시* 필터일 뿐 이중성 문턱이 아니라서 쓰지 않았다(✔원문, 해석은 미확인). (c)가 이기면 단계 3 가중치에 어떻게 넣을지(플래그는 문턱이 없다)는 **ADDENDUM 2에서 분류 전에** 적는다.
* **분모·양성:** 두 릴리스 모두 G ≤ 18이고 RUWE가 있는 천체(2-매개변수 해는 RUWE가 없어 분모에서 빠진다). 양성 = 그 DR4 천체 중 `nss_two_body_orbit`에 `source_id`가 있는 것. DR4 `source_id`는 DR3와 독립이므로 DR3 쪽에서는 표시 비율만 잰다. 세 파일(DR3, DR4, NSS)이 다 있는 영역만 쓰고, 빠진 영역은 이름과 이유를 결과 JSON에 적는다.
* **후보 (b):** DR4 RUWE의 `1 − (DR3 표시 비율)` 분위수. 동점이 있으면 표시 비율이 DR3보다 작아질 수 있다(후보의 불리함이 아니라 분위수의 성질).
* **적격 판정:** 표시 비율 ≤ DR3 비율 + 0.02(절대값). 선택은 §7.2 그대로(적격 중 재현율 최대, 3 %p 이내면 (a) → (b) → (c), 양성 30 미만 또는 적격 없음 = 결론 없음·(a) 유지). 점추정으로 정하고 구간(Wilson 68 %)은 보고만 한다.
* **C* 경로 (a) 판정:** UDF `'DR4'` 인자와 `'DR3'` 인자의 값이 **1e-6보다 크게 다른 행이 전체(둘 다 유한한 행)의 1 %를 넘으면** DR4 계수를 가진 것. 유한한 행이 100개 미만이면 "판정 불가"로 (b)/(c). §7.3의 "1 % 넘는 행에서 1e-6보다 다르면"을 이렇게 읽었다.
* **알려진 한계(수집 전에 적는다):** `ruwe_cal`의 추가 수집물에는 C* UDF 값이 없다(`extras = nss_two_body_orbit`만; UDF는 `pair` 목록에만). 그래서 C* 경로 (b)의 "보정 영역 고립 밝은 별" 재맞춤과 경로 (a)의 산포 재맞춤은 **플럭스만으로 `ruwe_cal`에서** 해야 하고(C = (I_BP + I_RP)/I_G는 플럭스에서 나온다), 경로 (a)에서 UDF 값으로 C*를 만드는 일은 `pair` 영역의 UDF 탐침 행에서만 가능하다. 어느 쪽이든 정답·라벨을 쓰지 않는 Gaia 열만의 계산이고, 세부 정의는 §7.3대로 (a)의 결과를 본 뒤 ADDENDUM 2에 적는다.

## A1.10 RUWE가 null인 양성과 후보 (d) (평가 세션 요청, 2026-12-04, 수집 결과를 받기 전 푸시)
평가 세션 지적: DR4의 RUWE는 일부 해에서 null이므로 `nss_two_body_orbit` 양성의 상당수가 분모(RUWE 있음)에서 빠져 후보의 재현율이 왜곡되거나 양성이 30 미만으로 떨어질 수 있다. 문서 원문으로 확인했다(✔원문, `gaia_source.ruwe`): "The ruwe is set to null for sources that only have a two-parameter solution (N=2), as well as sources for which the astrometry is stemming from gaia_source_environment, crowded_field_source, nss_two_body_orbit, nss_vim_fl, nss_multiple_orbits, and for non-Jerk solutions stemming from table nss_acceleration_astro." 즉 `nss_two_body_orbit` 해가 gaia_source의 천체측정으로 채택된 양성은 **정의상 RUWE가 null**이다. 그래서(`decide_dr4_gaia.py`, 시험 14개):
1. **판정 전에 센다.** 양성(G ≤ 18, DR4 파일 안) 중 RUWE가 null인 수와 비율(`n_positives_null_ruwe`, `null_ruwe_fraction`)을 CLI 첫 줄과 결과 JSON에 낸다.
2. **재현율은 RUWE가 있는 양성에서 계산**하고(RUWE 문턱이 볼 수 있는 양성), **30개 시험도 그 수로** 한다. 전체 양성 위의 재현율(`recall_all`)과 모든 G ≤ 18 행 위의 표시 비율(`share_all`)은 옆에 **정보로만** 적는다(선택에 쓰지 않는다).
3. **후보 (d) 추가:** 천체측정이 비단일성(non-single-star) 해에서 온 천체 = `astrometry_origin`이 `nss_`로 시작하는 것. 열 정의 원문(✔원문, `gaia_source.astrometry_origin`): "a string giving the name of the Gaia DR4 table where the full set of parameters associated with this astrometric solution are stored … 4. Non-single star astrometric solutions: nss_acceleration_astro (binary solutions with acceleration and jerk terms), nss_two_body_orbit (binary solutions from orbital models …), nss_vim_fl (… VIM models), nss_multiple_orbits (… multiple orbits models)"; 단일성 해는 `all_source_astrometry`(AGIS), `gaia_source_environment`(SEAPipe), `crowded_field_source`. 근거가 있으므로 (d)를 넣는다. 열이 없으면 (d)는 "사용 불가"로 표에 남고 적격이 아니다(값을 만들지 않는다).
4. **(d)도 같은 적격 조건**(표시 비율 ≤ DR3 + 2 %p, 같은 분모)으로 비교하고 동률 순서는 **(a) → (b) → (c) → (d)**(A1.9의 순서를 이것으로 바꾼다).
5. **열이 수집되는가:** 예. `astrometry_origin`, `unreliable_astrometry`, `astrometric_gof_al`은 DR4 `gaia_source` 제품의 33개 열에 있고(`gaia_release.py`), 수집기의 기본 질의가 제품의 열을 전부 `SELECT`한다(`gaia_dr3.fetch`). ruwe_cal 실행을 바꿀 필요가 없다.
**알려진 한계(수집 전에 적는다): (d)는 순환적이다.** 정답(NSS 궤도해가 있다)과 표시(천체측정이 NSS 해에서 왔다)가 같은 아카이브 모듈의 산물이라, 전체 양성 위에서 (d)의 재현율은 정의상 높고, 반대로 그런 천체는 RUWE가 null이라 *RUWE 있는 양성 위에서는* (d)의 재현율이 (거의) 0이다(예외는 RUWE가 있는 `nss_acceleration_astro`의 Jerk 해). (d)는 이미 풀린 쌍성을 알아볼 뿐 RUWE 가중이 겨냥하는 **풀리지 않은** 쌍성을 찾는 후보가 아니다. 선택 기준은 평가 세션 지시대로 RUWE 있는 양성이므로 (d)가 이길 일은 실질적으로 없다고 *예측*한다(예측: (d) 선택 확률 0.05). 그래도 양성의 몇 %가 RUWE가 null인지(= RUWE 기반 후보가 못 보는 쌍성의 몫)와 (d)의 `recall_all`은 보고서에 그대로 적는다. null-RUWE NSS 천체를 분류기가 어떻게 다룰지(예: 쌍성 표시)는 이 연구의 범위 밖이고 후속 항목으로만 적는다.

## A1.11 추가 코드 변경: NSS 해 쌍성 표시(카탈로그 조회, 문턱 없음) (평가 세션 지시, 2026-12-04, (나) 분류 전에 푸시)
**A1.10의 마지막 문장("null-RUWE NSS 천체를 분류기가 어떻게 다룰지(예: 쌍성 표시)는 이 연구의 범위 밖")을 이 항목이 대체한다.** 평가 세션 지시: 문턱 없는 카탈로그 조회로 DR4 경로에 넣되, (나) 분류를 돌리기 전에 커밋하고 ADDENDUM에 명시하며, (나) 축 비교(기준 5)에서 이 표시가 만든 라벨 변화를 따로 세어 "잃음"이 아니라 **"새로 생김"**으로 보고한다.
* **무엇을:** `Classifier/subclass.star_tags`에 태그 `NSS_BINARY`("binary (Gaia DR4 non-single-star solution)", 규칙 `GAIA_DR4_NSS`)를 추가했다. 조건은 단 하나: 행의 `gaia_release`가 DR4이고 `astrometry_origin`이 `nss_`로 시작한다(대소문자·앞뒤 공백 무시). 문턱이 없다. 출처 등급은 `EXTERNAL_CLASSIFIER`(`provenance.EXTERNAL_PREFIXES`에 `GAIA_DR4_` 추가): 판단은 Gaia 자신의 비단일성 해가 내렸고 우리는 그 사실을 조회할 뿐이다. 커밋 `4de1be2`.
* **근거(✔원문 = DR4 문서 2026-12-03판 `gaia_source.astrometry_origin`·`ruwe`, A1.10에 인용):** 값이 `nss_acceleration_astro`(가속·저크 항을 가진 쌍성 해), `nss_two_body_orbit`(궤도 모형 쌍성 해), `nss_vim_fl`(VIM 모형), `nss_multiple_orbits`(다중 궤도)이면 그 천체의 천체측정 해는 해당 NSS 표의 비단일성 해에서 왔고, 같은 원문이 이런 해 대부분에서 RUWE가 null이라고 적는다. 그래서 이 표시는 RUWE 표시(`ASTROMETRIC_BINARY`)와 **서로 보완**한다: RUWE 표시는 RUWE가 있는 천체만 보고, 이 표시는 RUWE가 없는 비단일성 해를 본다. Jerk 해처럼 둘 다 있는 천체는 두 태그가 같이 붙는다(시험으로 고정).
  **미확인(이 세션에서 원문을 확인하지 않은 것):** NSS 해의 가짜 해 비율·순도(DR3 NSS 문헌의 의미 있는 가짜 해 논의가 DR4에도 같은지). 그래서 태그는 "쌍성 확정"이 아니라 "Gaia가 비단일성 해로 발표한 천체"라고만 말한다(라벨 문구도 그렇게 썼다). 순도를 따지는 일은 이 변경의 범위 밖이고 후속 항목이다.
* **무엇이 바뀌고 무엇이 안 바뀌나(코드 경로):** `star_tags`는 2단계(하위 분류)에서 `primary_class == STAR`인 행에만 불린다. 바뀌는 열은 `subclass_tags`와, **다른 하위 분류 근거가 없는 별**에서만 `classify()`의 기존 규칙(태그가 있고 `subclass`가 없으면 첫 태그를 속성으로)이 채우는 `subclass`·`subclass_code`(None → `STAR:?`)·`subclass_rule`(`GAIA_DR4_NSS`)·`subclass_provenance`(NONE → `EXTERNAL_CLASSIFIER`)·`subclass_status`(NO_SUBCLASS_EVIDENCE → CLASSIFIED)다. 이미 하위 분류가 있는 별은 그 값을 지키고 태그만 늘어난다. `primary_class`·확률·증거 단계(`evidence.csv`)는 이 코드가 읽지도 쓰지도 않으므로 정확도(기준 1)·고신뢰 순도(기준 2)·결정적 운동 오탐(기준 4)에는 영향이 없다.
* **DR3 경로는 바이트 동일(시험으로 확인):** (i) 단위: 릴리스 열이 없거나 DR3인 행, 그리고 DR3 행에 우연히 열이 붙은 경우에도 태그가 안 붙는다(`test_a_dr4_source_whose_astrometry_…`). (ii) 전체 파이프라인: 실제 저장된 깊은 COSMOS 영역 `deep_cosmos_9`(9,698개 천체, 저장된 원자료 그대로)를 변경 **전** 트리(`a08ba82`, 임시 worktree)와 변경 **후** 트리에서 각각 끝까지 돌려 8개 산출물을 SHA-256으로 비교했다 — 전부 같다: `classified_objects` 750c597c0f2b, `classifier_input` 66b1a4a8431c, `evidence` fb662719a275, `features` 68c0fde698a2, `integrated_objects` 6617344fc38a, `likelihood_vectors` 191bde4b2e37, `objects_summary` 482826ca1178, `source_association` 1d17976a5542(앞 12자). 이 단일 영역 비교는 "DR3 행에서는 코드가 안 켜진다"는 구조적 보증(릴리스 게이트)을 확인하는 것이고, (나)의 `dr3stored`·`base` 변형이 29개 영역 전체에서 NSS 표시 0행임을 `item4b`가 다시 확인한다.
* **(나)에서 따로 세는 법(`paired_compare.py`):** `nss_mark_changes(DR3 변형, DR4 변형)` → `item4b_nss_mark_<변형>_vs_base.csv`. `kind=tag` 줄은 두 변형의 NSS 표시 행 수, RUWE 태그 행 수와 얻은·잃은 수(RUWE 태그 변화는 이 표시의 몫이 아니라 선택된 RUWE 후보의 몫이다). `kind=column` 줄은 **표시가 새로 붙은 행**에서 열별(`subclass`·`subclass_code`·`subclass_status`·`subclass_provenance`·`subclass_rule`·`primary_class`·네 축 열)로 `new`(DR3에 라벨 없음 → DR4에 있음 = "새로 생김"), `changed`(둘 다 있고 다름), `lost`(DR3에 있음 → DR4에 없음), `same`을 센다. 코드상 표시가 기존 라벨을 바꾸지 않으므로 `changed`·`lost`는 **0이어야 하고**, 0이 아니면 그것이 오류다. 판정표 5번 줄 끝에 "NSS mark (new in DR4, counted as '새로 생김' not as a loss): N rows gain it; labels that appear: …; labels it replaced or removed: 0" 한 줄이 붙는다. 5번의 정의(DR3 라벨이 있던 행에서 DR4 라벨이 달라진 것만 "잃음")는 바꾸지 않았다. 따라서 표시가 만든 변화는 정의상 잃음에 들어가지 않고, 들어갈 수 있다면 위의 `changed`·`lost`가 잡는다.
* **예측(데이터를 보기 전, 2026-12-04):** (1) 표시가 붙는 행은 29개 영역 합쳐 적다(영역당 중앙값 0–2개, 합계 ≤ 100개, 확률 0.8) — NSS 해는 전체 Gaia 천체의 극히 일부이고 STAR로 분류된 행에만 붙기 때문. 정확한 몫은 DR4 NSS 문서를 이 세션에서 확인하지 않아 **미확인**. (2) `primary_class` 변화 0, `changed`·`lost` 0(확률 0.99 — 코드 경로 때문). (3) `new`는 `subclass_code`·`subclass_rule`·`subclass_provenance`·`subclass_status`가 서로 같은 수(= 다른 하위 분류 근거가 없는 별의 수) 또는 그보다 작다. (4) DR3 변형(`base`·`dr3stored`)의 NSS 표시 행은 정확히 0.
* **같은 시기에 고친 도구 오류(측정 전, 결과에 영향 없음):** `paired_compare._axis_values`가 비어 있는 `subclass_code`(CSV를 읽으면 NaN)에서 `TypeError`로 죽었다(합성 시험이 모든 행에 코드를 넣어 놓아 못 잡았다). 실제 `classified_objects.csv`에는 하위 분류가 없는 행이 많아 첫 측정에서 터졌을 것이다. 문자열이 아니면 철자 없음으로 처리하도록 고치고 회귀 시험을 추가했다.

## A1.12 수집 오류 수정: NSS 궤도해 질의 (첫 실행이 드러낸 오류, A1.8이 허용하는 범위, 2026-12-04, `ruwe_cal` 수집 전에 푸시)
**관찰:** `v2_gaia_dr4_pair` 첫 실행(47299708065)에서 끝난 9개 영역(deep_cosmos_1–9) 모두 `nss_two_body_orbit` 추가 질의가 3번 다 실패했다(`TimeoutError: Gaia TAP exceeded 50 s`, 영역당 330 s). 같은 영역의 다른 두 추가 질의(`b_rows` 57–94 s, `cstar_udf` 6–8 s)와 DR3/DR4 본 질의는 모두 성공했다. 이 컨테이너에서 ESA TAP이 열려 있어 한 원뿔(deep_cosmos_1, pair 목록)로 직접 재현했다.
**원인(시간 초과가 아니다):** ESA가 NSS 표의 `original_solution_types` 열을 VOTable에 `arraysize="50x*"`로 적는데 astropy가 읽지 못한다(`E01: Invalid size specifier '50x' for a char field (in field 'original_solution_types')`). `SELECT n.*`가 이 열을 포함해 매 요청이 파싱에서 실패했고, 수집기의 재시도가 50 s 예산을 다 쓰고 끝나서 시간 초과로 보였다. `TAP_SCHEMA.columns`로 확인: 이 표는 114열이고 `arraysize`에 `x`가 든 열은 이것 하나다.
**수정(코드만, 문턱·표본·판정은 그대로):** (1) `TAP_SCHEMA.columns`에서 열 목록을 읽어 `arraysize`에 `x`가 든 열만 빼고(`nss_columns`, 프로세스당 한 번), (2) 원뿔의 `source_id`를 `all_source_astrometry`에서 먼저 받아 (3) `nss_two_body_orbit`를 `source_id IN (…)`(300개씩)로 조회한다. 이전의 JOIN 형태는 실패의 원인이 아니었지만 열쇠 조회가 표 전체를 훑을 수 없는 형태라 바꿨다. 뺀 열은 추가 질의 기록(`excluded_columns`)에 남는다. 같은 원뿔(pair, 6′)로 실제 확인: 25.5 s, 원뿔 천체 291개 중 NSS 해 3개, 113열. **이 값은 RUWE 결정 자료가 아니다**(pair 목록; 후보별 재현율은 계산하지 않았다).
**영향:** RUWE 선택 자료는 `ruwe_cal`의 NSS 양성인데 이 수정 없이는 36개 원뿔 모두 양성 0개가 되어 "결론 없음·(a) 유지"가 됐을 것이다. 그래서 `ruwe_cal` 실행은 취소하고 이 커밋으로 다시 돌린다. pair 목록의 NSS는 정보용이라(기준 1–6에 안 쓰임) 이미 도는 pair 실행은 그대로 두고, 필요하면 `--extras nss_two_body_orbit`로 나중에 따로 채운다. 시험 4개(열쇠 조회·뺀 열·청크·한 번만 묻기·빈 원뿔·source_id 없는 기록).

---

# ADDENDUM 2 (2026-12-04): C* 경로 (a)와 그 배선 — **`ruwe_cal`의 DR4 행을 읽기 전, 분류 전에 푸시** (RUWE 선택은 ADDENDUM 2b에서)

평가 세션 순서("수집 → RUWE·C* 경로 결정과 ADDENDUM 2 → paired_compare.py → 채점 → 판정표")의 앞 절반이다. C* 경로는 pair 목록의 UDF 탐침으로 정해졌고(A1.3이 허용: 한 함수의 두 인자 비교라 정답과 무관), RUWE 선택과 σ_C* 재맞춤은 `ruwe_cal` 자료가 와야 해서 **ADDENDUM 2b**로 나눈다. 2b는 이 항목의 규칙대로 계산한 숫자만 적고, 규칙은 여기서 고정한다.

## A2.1 C* 경로 결정: **경로 (a)** (§7.3, A1.9의 규칙 그대로)
* **자료:** `v2_gaia_dr4_pair` 실행 47299708065, pair 29개 영역의 `extras_cstar_udf_*.csv`(영역 29/29 성공). 같은 입력(`phot_g/bp/rp_mean_flux`, `bp_rp`)에 UDF `GAIA_PHOT_BP_RP_EXCESS_FACTOR_CORR`를 `'DR4'`와 `'DR3'` 인자로 평가한 값. 도구 `decide_dr4_gaia.py cstar`(커밋 `767cc57`, 규칙 고정은 A1.9), 출력 `cstar_path_a.json`(run_info의 커밋 `257cdca`, dirty=false).
* **결과(규칙: 둘 다 유한한 행 중 1e-6보다 다른 비율 > 1 %):** 둘 다 유한한 행 **3,673개**, 다른 행의 비율 **1.0000**, 차이의 중앙값 0.1128, 최댓값 0.1939. → **경로 (a)** (UDF가 DR4 계수를 가진다). 규칙의 문턱(1 %)을 100배 넘겨 넘었으므로 문턱 해석이 결과를 좌우하지 않는다.
* **같은 값으로 본 성질(탐색, 결정에 안 쓰임; 숫자는 위 3,673행에서 다시 계산할 수 있다):** `DR4 인자 − DR3 인자`는 99.97 %의 행에서 음수이고 중앙값 −0.113이며 색에 따라 커진다(BP−RP 중앙값 구간별: < 0.5에서 −0.079, 0.5–1.5에서 −0.090, 1.5–2.5에서 −0.125, ≥ 2.5에서 −0.162; 상관 −0.91). 차이를 색의 3차 다항식으로 맞추면 잔차의 표준편차 0.0017이지만 최대 0.044가 남는다. **닫힌 식으로 DR3 값을 옮겨 쓰면 정확하지 않으므로 UDF 값을 그대로 쓴다**(대안 "DR3 다항식에 색의 함수를 더하기"는 이 잔차 때문에 버렸다).
* **버린 경로:** (b) 플럭스에서 `C = (I_BP + I_RP)/I_G`를 BP−RP의 함수로 다시 맞추는 방법은 (a)가 성립해서 필요 없다. (c) C* 규칙 끄기는 DR4에서 점원성 판정(`_point_like`)의 보호가 약해지는 쪽이라(`gaia_assumptions.py` 주석: 확장원의 가짜 고유운동에 대한 보호가 다른 근거만큼만 남는다) 기준선으로만 쓴다.

## A2.2 배선: 한 값이 어디서 어디로 가는가 (코드; 문턱·표본·판정은 바뀌지 않음)
DR4에는 원자료 `phot_bp_rp_excess_factor` 열이 없어서 DR3 경로(원자료 → `corrected_excess_factor` → σ로 나눔)를 쓸 수 없다. 그래서 **C* 자체를 수집한다:**
1. **수집기:** `Get_data/gaia_release.py`에 DR4 선택 제품 `cstar`(기본 `gaia_source`, 표현식 = 같은 UDF에 `'DR4'` 인자)를 더해 `phot_bp_rp_excess_factor_corr` 열로 이름을 바꿔 둔다. 선택 제품이라 실패해도 이 열만 잃는다(`gaia_cstar_query_status`). 추가 비용은 한 질의(탐침에서 영역당 6–8 s).
2. **`gaia_assumptions.py`:** DR4 항목에 `cstar_column`(수집한 C* 열 이름)과 `cstar_scatter_coeffs`(σ_C*(G)의 `a + b·G^c`; DR3는 Riello 식 18 `0.0059898, 8.817481e-12, 7.618399`, DR4는 **ADDENDUM 2b가 `ruwe_cal`에서 맞춘 값으로 채울 때까지 None**). `has_cstar`는 계수가 채워지기 전까지 False라서 ADDENDUM 2b 전의 DR4는 지금처럼 C* 규칙이 꺼진 상태다.
3. **Stage 4 `cstar_sigma`:** 릴리스에 `cstar_column`이 있으면 `|C*| / σ_C*(G)`를 그 열로 계산(열이 없거나 `has_cstar` False면 `None` = 점원성 검사 통과로 간주하는 기존 규칙). 없으면 DR3의 원자료 경로 그대로.
4. **물리 축 `hot_subdwarf_evidence`:** DR4 행은 이 열의 C*를 쓰고 DR3 행은 `corrected_excess_factor`를 쓴다(`|C*| < 0.6` 조건은 그대로).
5. **`branches/star.py`의 `max_cstar_sigma` 문(비기본)과 앱 `object_colour.py`의 C* 문은 DR4에서 계속 기권한다**(각각 기본이 꺼져 있고, 이번 3.0.0이 켜지 않는다).
**DR3 경로가 바뀌지 않음:** 위 1–4는 모두 릴리스 열이 DR4일 때만 들어가고 DR3 행은 이전 코드 경로를 그대로 지난다. 시험: `test_gaia_release_table.py`(C* 열이 있으면 읽고 계수가 없으면 꺼짐), `test_gaia_dr4.py`(제품의 표현식·열 이름·선택 제품), `test_physical_axis.py`, `test_gaia_release_table.py::test_stage4_never_runs_dr4_rows_through_the_dr3_c_star_coefficients`; 실제 자료 확인: 깊은 COSMOS `deep_cosmos_9`(저장된 원자료, 9,698개 천체)를 변경 **전** 트리(`257cdca`, 임시 worktree)와 **후** 트리(`3982016`의 코드)에서 같은 명령(`pipeline.py --raw-dir … --radius 6.0`, `PYTHONHASHSEED=0 V2_CACHE=0`)으로 끝까지 돌려 8개 산출물의 SHA-256을 비교했다 — **전부 같다**(앞 12자: `classified_objects` 750c597c0f2b, `classifier_input` 66b1a4a8431c, `evidence` fb662719a275, `features` 68c0fde698a2, `integrated_objects` 6617344fc38a, `likelihood_vectors` 191bde4b2e37, `objects_summary` 482826ca1178, `source_association` 1d17976a5542; A1.11이 적은 값과도 같다). 전체 시험 1146개 통과.

## A2.3 σ_C*의 DR4 값: **`ruwe_cal`에서만, 이 규칙으로** (§7.3 (a)의 "산포를 다시 맞춘다"의 세부, A1.9가 미룬 것)
**A1.9의 "알려진 한계"(ruwe_cal 수집물에 C* UDF 값이 없어 플럭스만으로 재맞춰야 한다)는 이 항목이 대체한다:** 경로 (a)가 성립해 UDF 값 자체가 C*이므로, `ruwe_cal`의 추가 수집에도 같은 UDF 탐침(`cstar_udf`)을 넣었다(워크플로 `v2_gaia_dr4_pair.yml`의 `ruwe_cal` extras = `nss_two_body_orbit,cstar_udf`). 이 변경은 수집 범위만 넓히고 판정에 쓰이는 어떤 문턱도 바꾸지 않는다(A1.8이 허용하는 수집 범위).
**규칙(코드: `decide_dr4_gaia.py cstar-scatter`, 합성 자료 시험 6개로 고정; `ruwe_cal`의 DR4 행을 읽기 전에 푸시):**
* **형식:** `σ(G) = a + b·G^7.618399` (DR3 식 18과 같은 모양; 지수는 고정). 이유: 반 등급 구간 19개로 세 모수를 따로 뽑으면 모양이 느슨해지고, DR4가 바꿀 수 있는 것은 밝은 쪽 바닥(`a`)과 어두운 쪽 상승(`b`)이라고 보았다. 대안 "지수까지 자유"는 구간이 적어 버렸다.
* **표본:** `regions_ruwe_cal.csv`의 36개 원뿔만(A1.3; 분류되는 pair 29개는 쓰지 않음). 각 원뿔의 DR4 `gaia_source` 행(팔 A) 중 UDF 값(`'DR4'` 인자)과 `phot_g_mean_mag`가 유한한 것. **고립** = 같은 원뿔 안에 5″ 이내의 다른 천체가 없음. **깨끗함** = RUWE가 있으면 ≤ 1.4, `astrometry_origin`이 `nss_`로 시작하지 않음. 색 제한은 두지 않는다(σ_C*는 모든 색에 적용되고 UDF가 모든 색을 다룬다).
* **구간:** G 11–20.5를 0.5등급으로 나눈다. 별이 15개 이상인 구간만 센다. 구간의 σ는 `1.4826 × MAD`(구간 중앙값 기준; C*가 찾으려는 혼합·확장원을 견디는 강건한 산포), 가중치는 표준오차 `σ/√(2(N−1))`의 역수.
* **맞춤:** 비음수 가중 최소제곱으로 (a, b). **채택 조건:** 센 구간 ≥ 8, 그중 G 14 미만 하나·G ≥ 18 하나 이상, 그리고 `σ_구간/σ_맞춤 − 1`의 가중 rms ≤ 0.25. 하나라도 어기면 계수를 쓰지 않고 **DR4의 C*는 꺼진 채(경로 (c))**이며, 이유를 보고한다. 구간별 C* 중앙값(영점)은 보고하되 판정에는 쓰지 않는다.
* **왜 이 모양인가(설계 이유):** 임계(`CSTAR_MAX_SIGMA=5`)는 DR3 σ 척도에서 정해졌으므로 DR4 C*를 DR3 σ로 나누면 같은 5가 다른 뜻이 된다. DR4 σ를 다시 재는 것이 척도를 맞추는 가장 작은 변화(임계를 건드리지 않음)다. 맞춤이 안 되면 틀린 σ로 판정하느니 규칙을 끄는 쪽이 안전하다(끄는 것의 비용은 A2.1의 (c) 설명).

## A2.4 (다) 6번(수집 시간)의 판정 값
UDF `cstar` 제품이 DR4 수집에 질의 하나를 더하므로, pair 실행의 "DR4 본 질의 시간"(`last_attempt_seconds`)만으로는 DR4의 실제 비용을 과소평가한다. **판정에 쓰는 값은 `(DR4 본 질의 초 + 같은 영역의 `cstar_udf` 탐침 초) / DR3 본 질의 초`의 영역별 비율의 중앙값**이고, DR4 본 질의만의 값도 같은 줄에 나란히 적는다(`paired_compare.time_ratio`, 시험 추가). 탐침이 실패한 영역은 이 중앙값에서 빠지고 계산에 든 영역 수(`regions_with_udf`)를 같은 줄에 적는다. 이 값 ≤ 1.20이 기준 6이다.

## A2.5 `paired_compare.py` 변경: 변형 파일에 C*를 넣는 방법
`dr4a`·`dr4b` 변형의 Gaia 파일은 pair 실행 때 수집기에 `cstar` 제품이 없었으므로 `phot_bp_rp_excess_factor_corr` 열이 비어 있다. 같은 영역·같은 날의 `extras_cstar_udf_*.csv`의 `cstar_udf_dr4arg`를 `source_id`로 합쳐 넣는다(`merge_cstar_udf`): 수집기가 이미 이 열을 채웠으면 건드리지 않고, 탐침에 없는 천체(팔 B의 추가 행)는 결측으로 둔다(결측 C*는 파이프라인이 "측정 안 됨"으로 읽는다). 이 합침은 새 수집기가 낼 파일과 같은 열을 만드는 것이라 (나)의 변형 정의를 바꾸지 않는다. `base`·`dr3stored`에는 이 열이 없다(DR3 경로는 이전과 같은 파일).
