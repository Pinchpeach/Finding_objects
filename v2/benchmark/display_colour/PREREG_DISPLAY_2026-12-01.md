# 사전 등록: 겉보기 색과 실제 스펙트럼 표시의 측정 (색·스펙트럼 표시 A+C, 2026-12-01)

이 문서는 **측정 도구의 출력을 한 번도 보기 전에** 커밋한다. 근거 `v2/app/LITERATURE_DISPLAY.md`. 구현 `v2/app/{object_colour,spectra,qt_spectrum,spectral_lines}.py`, `v2/app/line_list.csv`. 도구(이 디렉터리): `closure_synthetic.py`(합성 SED 폐쇄), `speed_colour.py`(속도), `measure_real_spectra.py`(실제 스펙트럼 대조), `measure_services.py`(서비스 성능·선 위치). **표시 전용: 분류 출력은 바이트 동일**(시험 `app/tests/test_display.py`).

## 0. 이미 본 것 (눈가림이 아니다)
* 구현 중에 한 합성 SED 비교: 흑체 8개·멱법칙 3개·단절 은하형 1개에서 보간 후보(구간 선형, 로그 λ 선형, PCHIP, 로그 λ 선형 + 파란 쪽 기울기 절반)의 폐쇄 ΔE*ab 중앙값 4.6 / 3.7 / 3.2 / 5.8, 최댓값 9.0 / 6.0 / 5.5 / 10.0 → **기본 보간 PCHIP**을 이 측정 전에 정했다(`LITERATURE_DISPLAY.md` §1.3).
* 휘도 Y = 0.30 / 0.40 / 0.55의 흑체 견본을 눈으로 비교해 **Y = 0.40**을 정했다.
* Harre & Heller(2021) 표 1(흑체, 2300–3500 K)과 우리 흑체 색도의 비교(Δx ≈ −0.006, Δy ≈ 0).
* 깊은 COSMOS 26개 영역의 252,823개 천체에서 색 계산 시간을 몇 번 쟀다: eye 0.29–0.32 s, enhanced 0.13 s(이 컨테이너). **공식 측정은 §3 M2에서 다시 한다.**
* 서비스 다섯 경로(SDSS 두 건, DESI, LAMOST, Gaia XP ARI 한 건씩)를 실제로 한 번씩 받아 파서를 시험했다(지연 1.1–5.5 s, 캐시 적중 1–2 ms). **공식 측정은 §3 M3에서 다시 한다.**
* 스펙트럼 위젯의 모양(QSO 형·은하·별 한 건씩)을 눈으로 보고 라벨 겹침과 무지개 띠를 고쳤다. **실제 스펙트럼 대조(M1)와 선 위치(M4)는 한 번도 재 보지 않았다.**

## 1. 표본 (고정)
공통: **세트 C 영역·표본은 쓰지 않는다**(`benchmark/locked_c`). 모든 추출은 시드 20261201의 `numpy.random.default_rng`로 결정적이다. 표본 목록(`sample.csv`)은 SHA-256과 함께 커밋한다.
* **M1 색 정확도**: 세트 B(`benchmark/truth_data/ground_truth.csv` ∩ `benchmark/catalog_features/desi_legacy_trd.csv.gz`; SDSS 분광 정답, 9,946행)에서 LS g·r S/N ≥ 5이고 LS 포화(MASKBITS 비트 2·3)가 없고 SDSS 스펙트럼의 **적색이동 경고(zwarning) = 0**인 천체: 별 300, 은하 100, QSO 100(각 계층에서 무작위). 별은 합격 판정에 쓰고, 은하·QSO는 **보고만**(섬유 3″ 대 전체/모형 측광: 구경이 다르다. LS에는 g·z 섬유 플럭스가 없어 구경을 맞출 수 없다).
* **M3 서비스**: SDSS는 위 세트 B에서 STAR/GALAXY/QSO 각 20개. DESI·LAMOST·Gaia XP는 committed `reference_objects/**/full_classified_objects.csv.gz` 중 해당 식별자가 있는 행(클래스별 최대 20; 있는 만큼, n을 보고한다). Gaia XP는 G < 15인 행만.
* **M4 선 위치**: 세트 B 은하 중 SDSS 스펙트럼 파일의 SPZLINE Hα(`H_alpha`) 적합 S/N = LINEAREA / LINEAREA_ERR ≥ 10인 것(최대 100개; **이 측정의 S/N 출처는 스펙트럼 파일의 SPZLINE이고 앱의 "측정됨" 표시가 쓰는 결과표 열과 다르다**). 표시 위치 = 진공 Hα 6564.61 Å × (1 + z), z는 그 스펙트럼의 Z.
* **M2 속도**: 깊은 COSMOS 26개 영역 분류 결과(`faint_qso_candidates.py classify`가 만든 `classified_objects.csv`, 252,823개) 한 벌을 쓴다(이 컨테이너에만 있다; 결과는 "그 프레임으로 쟀다"고 적는다). 재현 가능한 대안으로 시드 고정 합성 프레임 252,780행(LS g r i z의 AB 등급: 별 색 분포에서 뽑음)도 같은 표에 싣는다.

## 2. 방법 (고정; 측정 뒤에 바꾸지 않는다)
`object_colour.apparent_colours(df, mode="eye")`의 기본 상수: 대역 쌍 S/N ≥ 5, 5 nm 간격 380–780 nm, 보간 `INTERPOLATION = "pchip"`, Y_FIXED = 0.40, 파란 끝 외삽, 소광·적색이동 보정 없음. M1은 `INTERPOLATION = "linear"`도 같이 보고한다(**판정은 PCHIP**).

## 3. 측정

### M0. 합성 SED 폐쇄 (`closure_synthetic.py`, 오프라인)
흑체 3000–30000 K, 멱법칙 f_λ ∝ λ^a (a = −3 … 0), 4000 Å 단절 은하형: 대역의 pivot 파장에서만 합성한 AB 광도(LS g r i z) → 방법 → 색, 대 SED의 직접 CIE 색. 보고: ΔE*ab 표, 두 보간. **보조 점검**: 5 nm 적분 간격 대 1 nm 간격의 색 차이(최댓값).

### M1. 실제 스펙트럼과의 색 차이 (`measure_real_spectra.py`, 네트워크)
각 천체의 (a) LS 측광으로 만든 겉보기 색(관측, 소광 보정 없음) 대 (b) **같은 SDSS 스펙트럼**(SAS lite 파일, ivar > 0 ∧ and_mask = 0인 픽셀의 5 nm 칸 평균, 같은 CIE 적분·같은 휘도 고정·같은 색역 깎기)의 색, ΔE*ab(CIE76, D65). 스펙트럼 칸 중 비어 있는 칸은 이웃 값으로 채우고 `n_filled`를 기록한다; 파장 덮개가 380–780 nm의 95 % 미만이면 제외하고 개수를 센다. **대조군**: 같은 별의 Gaia GSP-Phot `teff_gspphot`(있는 별만)의 흑체 색(같은 CIE 적분·같은 휘도 고정). *지시서의 "Gaia BP−RP → Teff → 흑체"에서 바꾼 점: 이 저장소의 BP−RP–Teff 관계는 거성 전용(Mucciarelli+2021 거성 계수, 색 0.33–1.81)이라 별 일반의 대조군으로 부적절하고, 세트 B 특징 파일에는 GSP-Phot Teff가 있다. GSP-Phot Teff 자체의 알려진 편향(차가운 쪽)은 대조군의 한계다.*
보고: 별·은하·QSO별 ΔE 중앙값, 16·84·90백분위수, ΔE ≤ 2.3인 비율; SDSS 스펙트럼형 문자(O B A F G K M)별 중앙값; 두 보간; 대조군; 가장 나쁜 10개(식별자·측광·원인 추정).

### M2. 속도 (`speed_colour.py`, 오프라인)
(a) `apparent_colours` 전체 계산 시간(3회 중앙값; eye, enhanced, eye + 소광 보정), 프레임 252,823행(실제)과 252,780행(합성). (b) 화면 다시 그리기: 오프스크린 `SkyMap`에 화면 안 천체 5,000개를 올려 `grab()` 시간(클래스 색 대 eye 색 대 enhanced, 10회 중앙값). 이 컨테이너(4코어)의 값이다.

### M3. 서비스 성능 (`measure_services.py`, 네트워크)
서비스·클래스별 표본에서 **순서대로** 한 건씩(서비스 사이는 병렬 아님, 같은 서비스 요청 사이 3 s 이상은 앱의 `Pacer`가 지킨다): 성공 여부, 지연(`fetch` 호출 시간에서 `Pacer` 대기를 뺀 값; 서비스에 따라 한 건이 2 요청이다), 실패 이유. 그다음 같은 표본을 한 번 더 받아 **캐시 적중 시간**(ms). 보고: 성공률(Wilson), 지연 중앙값·p95, 캐시 적중 중앙값·p95, 실패 이유 표.

### M4. 선 위치 정확도 (`measure_services.py line-positions`, 네트워크)
M4 표본 각각에서 기대 위치 ± 10 Å 안의 **최대 플럭스 픽셀**(좋은 픽셀만)이 기대 위치에서 ±2 픽셀(그 위치의 픽셀 폭) 안인 비율. 근거: z 오차 약 1e-5 → 0.1 Å ≪ 픽셀(SDSS Δlog10 λ = 1e-4 → Hα 근처 약 1.7 Å).

## 4. 판정 규칙
| 규칙 | 내용 |
|---|---|
| **R1** (M1, 별, PCHIP) | ΔE*ab 중앙값 ≤ 5 **그리고** 90백분위수 ≤ 10 (지시서의 제안 합격선) |
| **R2** (M1) | 별에서 방법의 ΔE 중앙값 ≤ 대조군(GSP-Phot 흑체)의 중앙값 (같은 별 쌍에서) |
| **R3** (M2a) | eye 계산 시간 < 0.5 s (252,780행 합성 프레임과 252,823행 실제 프레임 둘 다) |
| **R4** (M3) | 서비스별 성공률 ≥ 90 % (n이 10 미만이면 "판정 불가"로 쓴다), 캐시 적중 p95 < 50 ms |
| **R5** (M4) | 표 ≥ 95 % |
R1–R5 중 하나가 깨지면 그 항목을 "미달"로 보고하고, 기능의 기본값은 **그대로 둔다**(클래스 색이 기본, 스펙트럼은 탭을 열 때만): 이 기능에 기본값 변경 판단이 없다. **판정 규칙은 측정 뒤에 바꾸지 않는다.**

## 5. 예측 (측정 전)
| # | 예측 |
|---|---|
| P1 | R1 통과: 별 ΔE 중앙값 3–5, 90백분위수 7–10(LS 측광과 SDSS 분광 보정의 차이, 3000 K 쪽의 선·밴드 때문에 M형이 가장 나쁨) |
| P2 | PCHIP의 별 ΔE 중앙값 ≤ 구간 선형의 중앙값 |
| P3 | R2 통과, 방법의 중앙값이 대조군의 2/3 이하(GSP-Phot Teff는 오차가 크고 흑체는 선이 없는 모형) |
| P4 | 은하 ΔE 중앙값 ≤ 8, QSO ΔE 중앙값 ≤ 12(구경과 방출선, 보고만) |
| P5 | R3 통과(실제 0.3 s 근처, 합성 0.3 s 근처) |
| P6 | 클래스 색 대 eye 색의 화면 다시 그리기 시간 차이 < 20 % |
| P7 | R4 통과: SDSS·DESI 성공률 ≥ 95 %, LAMOST ≥ 90 %, Gaia XP(ARI) ≥ 90 %; 지연 중앙값 SDSS < 1.5 s, DESI < 2 s(두 요청), LAMOST < 8 s, Gaia XP < 3 s; 캐시 적중 p95 < 10 ms |
| P8 | R5 통과(≥ 95 %; 대부분의 실패는 비선형 선 폭이 넓은 봉우리 쪽) |

## 6. 하지 않는 것
기본값 변경(클래스 색이 기본), 분류 코드 변경, 선 검출·등가폭 측정, 3차원 먼지, 템플릿 피팅, SDSS-V 스펙트럼 지원, 소광·적색이동 보정의 기본 켜기. 측정 출력을 본 뒤의 방법 변경(필요하면 `ADDENDUM`에 이유와 함께).

## 7. 한계 (미리)
SDSS 스펙트럼의 분광 측광 보정과 LS 측광의 체계 차이가 ΔE에 섞인다(분리하지 못함). 별의 SDSS 스펙트럼형 분포가 세트 B의 선택(분광 표적)을 따른다. 흑체 폐쇄는 필터 폭과 실제 SED의 선을 뺀 방법의 하한 오차다. 서비스 성능은 한 시점·한 컨테이너의 값이다(서비스 상태와 시간대에 따라 달라진다). Gaia XP는 ESA 아카이브가 점검 중이라 ARI 미러로만 쟀다. 속도는 이 컨테이너(4코어)의 값이다.

## ADDENDUM 1 (2026-12-01; 커밋·푸시는 **M0–M4 어느 것도 한 번도 실행하기 전**) — 실행 장소·도구·표본 크기·조건
계획 세션이 "로컬 측정을 허락한다, 조건 (a)–(f)"를 정해 줬고(05:12), 이 ADDENDUM이 그 (a)다. §2의 방법 상수, §4의 판정 규칙 R1–R5, §5의 예측 P1–P8은 **그대로**다(바뀐 것은 아래 4뿐).

### 1. 실행 장소와 사실 진술
* **어디서**: 이 작업 세션의 **클라우드 컨테이너**(Linux 6.18, 4코어, Python 3.13, numpy 2.5.3, pandas 3.0.5, scipy 1.18.1, requests 2.34.2, astropy 8.0.3, PySide6; 바깥 HTTPS는 세션의 에이전트 프록시를 거친다). **사용자 PC가 아니다.** 그래서 모든 지연·처리 시간은 "클라우드 컨테이너에서 측정(사용자 PC 아님)"이라고 표시한다.
* **사실**: 이 컨테이너는 이번 측정이 쓰는 천문 서비스에 연결돼 있다(구현 중 실호출로 확인: SDSS SAS `data.sdss.org`, SPARCL `astrosparcl.datalab.noirlab.edu`, LAMOST `dr5.lamost.org`, Gaia XP ARI `gaia.ari.uni-heidelberg.de`). `CLAUDE.md`의 "직접 접속할 수 없을 수 있음"은 이 컨테이너·이 네 호스트에는 해당하지 않았다. (ESA Gaia 아카이브는 점검 중이라 응답하지 않았고 이번에 쓰지 않는다.) 다른 날·다른 컨테이너에서는 달라질 수 있다.
* **GitHub 러너에서 한 번 더**: 같은 도구를 `.github/workflows/v2_display_measure.yml`(수동 실행 전용; 작업 세션은 **실행하지 않는다**)로 검토 세션이 병합 전에 한 번 돌린다. 두 실행에서 **일치해야 하는 것**: M3 성공률, M4 선 위치 비율, M1 ΔE 판정(R1·R2), M0 폐쇄. **지연(M3)과 속도(M2)는 참고용**(기계·네트워크에 달렸다).

### 2. 도구·명령·표본 크기·요청 수
저장소 루트에서, 푸시된 깨끗한 커밋(아래 3-b)에서. 결과는 `v2/benchmark/display_colour/results_container/`. 스펙트럼 캐시는 **저장소 밖**(`/tmp/.../display_cache*`).

| 측정 | 명령 | 표본(고정) | 요청 수 | 예상 시간(≥ 3 s 간격) |
|---|---|---|---|---|
| M0 | `closure_synthetic.py --out …/m0` | 흑체 3000–30000 K, 멱법칙 4개, 단절 은하형 1개(합성) | 0 | 초 |
| M2 | `speed_colour.py --out …/m2 --real-glob '<26개 영역 classified_objects.csv>'` | 실제 프레임 252,823행 + 합성 프레임 252,780행, 3회 | 0 | 분 |
| M1 | `measure_real_spectra.py --out …/m1 --cache <밖> --n-star 300 --n-gal 100 --n-qso 100` | 세트 B에서 별 300·은하 100·QSO 100(합 **500**, 시드 20261201) | 500(SDSS SAS) | 약 40 분 |
| M3 | `measure_services.py services --out …/m3 --cache <밖> --per-class 20` | SDSS 60(클래스별 20), DESI·LAMOST·Gaia XP는 committed `reference_objects`에 있는 만큼(서비스·클래스별 최대 20; **n은 결과에 보고**) | 약 60 + 2×DESI + LAMOST + Gaia XP (≤ 300) | 약 25 분 |
| M4 | `measure_services.py line-positions --out …/m4 --cache <밖> --max-candidates 400 --target 100` | 세트 B 은하(zwarning = 0)를 시드 순서로, 측정 100개에 닿을 때까지(후보 ≤ 400) | ≤ 400(SDSS SAS) | 약 30 분 이내 |

*도구와 표본 목록은 이 ADDENDUM과 같은 커밋 계열(커밋 `12d5049` 이후)에서 고정된다. 표본 목록은 `sample.csv`와 `sample.sha256`으로 남긴다.*

### 3. 조건 (a)–(f) 이행 방법
* **(a) 사전 등록 먼저**: 이 ADDENDUM과 워크플로 파일을 커밋하고 **푸시한 뒤에** M1·M3·M4를 처음 실행한다(M0·M2도 같은 순서: 이 도구들의 **공식 실행**은 이 ADDENDUM 뒤가 처음이고, 그 앞에 한 일은 §0과 6에 적은 구현 중 시험뿐이다). `--dev`는 개수만 출력하고 측정값을 보여 주지 않는다.
* **(b) 깨끗한 커밋에서**: 푸시된 커밋에서 실행하고, 각 결과 디렉터리의 `run_info.json`에서 `dirty=false`와 커밋 해시를 확인한다. `dirty=true`인 실행은 보고에 쓰지 않는다(도구 오류로 고쳐야 하면 고치고 커밋·푸시한 뒤 다시 돌린다).
* **(c) 같은 서비스에 요청 사이 ≥ 3 s**: 앱의 `Pacer`(`MIN_INTERVAL_S = 3`, 서비스별 동시 요청 1)가 지킨다. **별도의 증인**으로 `http_log.py`의 세션 래퍼가 실제로 나간 모든 HTTP 요청의 호스트·시작·끝·상태를 기록하고 `http_gaps.csv`에 **호스트별 최소 간격**과 3 s 미만 간격의 수를 쓴다(합격 = 3 s 미만 0). 서비스 응답이 429(제한)이면 재시도하지 않고 실패 이유로 보고한다.
* **(d) 지연 표기**: 모든 지연·시간 표에 "클라우드 컨테이너에서 측정(사용자 PC 아님)"을 적는다.
* **(e) 원 스펙트럼은 커밋하지 않는다**: 캐시는 저장소 밖이고, 커밋하는 것은 식별자·성공/실패와 이유·선 위치 표·ΔE 표·요약·`http_*.csv`뿐이다(워크플로에는 FITS·npz·캐시 폴더가 결과 폴더에 있으면 실패하는 보호 단계가 있다).
* **(f) 워크플로 보존**: `v2_display_measure.yml`(수동 전용)을 둔다. 검토 세션이 병합 전에 한 번 돌려 위 1의 "일치해야 하는 것"을 대조한다.

### 4. 이 ADDENDUM에서 바뀌거나 보태진 것 (측정 전)
1. **식별자**: 64비트 식별자(Gaia `source_id`, DESI TargetID, SDSS `specobjid`)는 결과표를 읽을 때 `Preprocess/table_io.read_table`로 **글자로** 읽고 요청에는 정확한 정수(Gaia: `WHERE source_id = <id>`)를 쓴다. 앞서 "저장된 Gaia id가 이미 float로 반올림돼 있다"고 한 내 판단은 **틀렸다**(DR3 source_id는 본래 128의 배수다). 실제 오류는 앱이 결과를 float64로 읽고 내보내던 것이고 커밋 `536a87b`에서 고쳤다. M3의 Gaia XP 표본도 `table_io`로 읽는다.
2. **간격 증인**(3-c): `http_log.py`와 `http_requests.csv`·`http_gaps.csv`를 도구에 추가했다.
3. **M1 대조군**은 §3 M1에 이미 적은 대로 **Gaia GSP-Phot `teff_gspphot`의 흑체**다(지시서의 "BP−RP → Teff"가 아님; 이유는 §3 M1).
4. **보고 항목 추가**: `http_gaps.csv`, M0 폐쇄의 ΔE 중앙값이 **JND 2.3을 넘는다**는 사실(§0의 PCHIP 중앙값 3.2는 방법의 하한 오차이고, R1의 5는 JND 주장이 아니라 지시서가 제안한 합격선이다), Harre & Heller 표 1과의 색도 차 Δx ≈ −0.006의 이유(그 표는 CIE 2006 관측자 함수, 우리는 CIE 1931 2°: 관측자 함수 차이로 읽는다; 이 차이가 이 값의 크기인지는 측정으로 재지 않았다).

### 5. 한 번만, 그리고 빗나간 것은 공개
M1·M3·M4는 **한 번** 실행한다. 도구 오류로 다시 돌려야 하면 첫 실행 결과도 같은 보고서에 두고 이유를 적는다. 예측 P1–P8의 채점에서 빗나간 것은 빗나갔다고 쓴다. 서비스가 일시적으로 실패하면 그것이 성공률에 들어간다(재시도하지 않는다: 앱도 한 번 클릭에 한 요청이다).

### 6. 이미 본 것 (추가)
`--dev` 실행(M1 5개·M3 4개·M4 3개 후보, 개수만 출력). 본 것: 래퍼가 동작하고 호스트별 최소 간격이 3.0 s였다. 측정값(ΔE, 지연, 선 위치)은 보지 않았다.

## ADDENDUM 2 (2026-12-01; 평가 세션의 결정 3에 따라; **새 표본의 어떤 스펙트럼도 요청하기 전에** 커밋·푸시) — Gaia XP 재시험
**배경**: M3에서 Gaia XP는 17/20 = 85 %로 R4(≥ 90 %)에 **미달**했다. 사후 진단: 실패 3건 중 2건은 Gaia가 XP 스펙트럼을 발행하지 않은 천체(`has_xp_sampled = 0`, G = 14.95와 12.69), 1건은 프록시 오류였다(두 번째 요청에서는 받아졌다). 원 표본은 `reference_objects`에 식별자가 있는 별이라 XP가 없는 천체가 섞였다.

### 1. 무엇이 그대로인가
**R4의 Gaia XP 미달 판정과 85 % 기록은 바꾸지 않는다.** 사후 진단은 판정을 바꾸는 데 쓰지 않는다(위 §4의 "측정 뒤에 규칙을 바꾸지 않는다"). 아래 재시험은 별개의 새 사전 등록 측정이다. XP는 표시 전용이라 앱에서 끄지 않고 "(experimental)" 표시를 붙인다(코드 변경은 이 ADDENDUM 뒤 커밋).

### 2. 새 표본 (측정 전에 고정, 선택에 쓴 것은 아카이브의 플래그뿐)
* **고르는 방법** (`select_xp_sample.py`, 질의문은 파일 안 `QUERY`): ARI TAP 질의 한 번 — `SELECT TOP 200 source_id, phot_g_mean_mag, has_xp_sampled, random_index FROM gaiadr3.gaia_source WHERE random_index < 5000000 AND phot_g_mean_mag >= 8 AND phot_g_mean_mag < 15 ORDER BY random_index`. 이 아카이브의 ADQL 해석기는 `has_xp_sampled = 1`(boolean과 정수 비교 오류)과 `= TRUE`(문법 오류)를 받지 않아서 플래그는 열로 받아 **로컬에서** 1인 것만 남긴다. 그다음 M3 표본의 Gaia XP 20개(`results_container/m3/services_fetch.csv`)를 빼고, 남은 것의 **앞 20개**(`random_index` 오름차순)가 표본이다. 20개가 안 남으면 규칙을 넓히지 않고 멈춘다.
* **결과**(질의 200행, 플래그 1이 179행, M3 표본과 겹침 0): `xp2/sample_xp2.csv`, SHA-256 `1cbae4c06a1dffd30ce58ce338c041a8755ccfd905b7289eab1352986ac456f1`. 질의 응답 원본은 `xp2/selection_query_result.csv`, 실행 기록은 `xp2/run_info.json`(커밋 `07dbcc0`, dirty false).
* **독립성**: 이 20개 천체의 스펙트럼 요청은 이 ADDENDUM 전에 한 번도 없었다(질의는 식별자·G·플래그·`random_index`만 돌려준다).

### 3. 측정 M3b (`measure_services.py xp-sample`, 네트워크; 실행은 **검토 세션**이 병합 전 재현 실행 `v2_display_measure.yml`에서 한다; 작업 세션은 이 20개를 요청하지 않는다)
```
python v2/benchmark/display_colour/measure_services.py xp-sample --sample v2/benchmark/display_colour/xp2/sample_xp2.csv --out <결과> --cache <저장소 밖>
```
표본 순서대로 한 건씩 **클릭 경로**(`spectra.fetch`, 요청 한 번, 같은 호스트 사이 ≥ 3 s, 재시도 없음)로 받고, 성공 = 343점 스펙트럼이 돌아옴. 실패는 이유와 함께 센다(분류: 접속·시간 초과·HTTP / 아카이브가 플래그와 달리 표에 행이 없음 / 파싱). 같은 표본을 한 번 더 받아 캐시 시간도 잰다. 실제 HTTP 요청 시각의 증인(`http_gaps.csv`)도 M1·M3·M4와 같다.

### 4. 규칙과 결과별 조치
| 규칙 | 내용 |
|---|---|
| **R4b** (M3b) | **19/20 이상**(≥ 95 %)이면 합격 |
| 합격하면 | 문서에 "원 표본은 선택 오류로 미달, `has_xp_sampled` 표본에서 통과"로 적는다(R4의 85 % 기록은 그대로 둔다) |
| 미달하면 | 2.65.0에서 Gaia XP 출처를 앱에서 **숨긴다**(`spectra.HIDDEN_SERVICES`에 `gaia_xp`를 넣는 한 줄; 시험이 이 경로를 덮는다) |

### 5. 앱 변경 (이 ADDENDUM 뒤 커밋; M3b가 이 코드를 잰다)
클릭할 때 **`has_xp_sampled`를 함께 조회**한다: 한 요청에서 `gaia_source`와 `xp_sampled_mean_spectrum`을 LEFT OUTER JOIN한다(ARI에서 되는 것을 확인했다). 실패 메시지는 가정이 아니라 그 조회 결과로 말한다: 플래그 0 → "Gaia DR3 did not publish an XP spectrum for this source (has_xp_sampled = false)", 플래그 1인데 표에 행이 없음 → 그렇게 말한다(아카이브 불일치), 행 자체가 없음 → "Gaia DR3 source not found in this archive". 서비스 이름 표시에 "(experimental)"을 붙인다.

### 6. 예측 (측정 전)
| # | 예측 |
|---|---|
| Q1 | R4b 통과(20/20 또는 19/20). 실패가 있다면 접속·프록시 오류이지 데이터 부재가 아니다 |
| Q2 | 지연 중앙값 < 1.5 s(M3의 0.39 s보다 클 수 있다: LEFT JOIN이 `gaia_source`를 먼저 읽는다) |
| Q3 | 이 질의 형태에서 실패 메시지의 분류(플래그 0)가 한 번도 나오지 않는다(표본이 플래그 1이라서) |

### 7. 이미 본 것 (공개)
* 선택 질의의 응답: 앞 200개 중 플래그 1이 179개(89.5 %). 이 비율이 M3의 3건 실패(2건 데이터 부재, 1건 프록시)와 같은 방향이다.
* M3 실패 4건의 `gaia_source` 플래그 조회와, 프록시 오류 천체가 두 번째 요청에서 받아진 것.
* 질의 형태 시험 3건(`ORDER BY`, `= 1` 오류, LEFT JOIN 한 건)은 위 4개 진단 천체와 임의의 `random_index < 100000` 행에서만 했다.
* **개발 시험(`--dev`)은 이 20개를 쓰지 않고** 진단 천체 4개만 쓴다.
