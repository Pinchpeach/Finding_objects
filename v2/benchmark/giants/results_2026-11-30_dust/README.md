# irsa_dust: 원뿔 중심의 먼지 값을 `std_ebv`의 마지막 출처로 (과제 노, 2026-11-30)

수집기 `Get_data/irsa_dust.py`, 스위치 `V2_DUST=irsa`(`Preprocess/dust.py`; **기본 꺼짐**), Stage 1이 그 파일을 건너뜀, Stage 2가 `irsa_dust__ebv_sfd`(모든 천체에 같은 값)를 붙이고, `units.harmonize`가 `std_ebv`의 마지막 출처로 쓰며 `std_ebv_source` 열에 출처를 적는다. 시험 `Preprocess/tests/test_irsa_dust.py`(8개).

## 1. IRSA가 돌려주는 값의 정의 (원문 읽기와 직접 확인)
* IRSA DUST 서비스(`/cgi-bin/DUST/nph-dust`) 한 번의 답은 **E(B−V) 결과**에 `refPixelValueSFD`(기준 화소의 SFD98 E(B−V); Schlegel, Finkbeiner & Davis 1998, ApJ 500, 525), `refPixelValueSandF`(같은 지도를 Schlafly & Finkbeiner 2011이 다시 보정한 값, SFD의 약 0.86배), `meanValueSFD`·`stdSFD`(`regSize` 상자의 평균·표준편차)를 담는다. 문서 원문은 `LITERATURE_GIANTS_2026-11-30.md` §1.7(보조 에이전트가 IRSA 문서 쪽을 읽음, 요약 아님과 요약만 본 것을 거기서 가른다); 이번 과제에서는 **실제 답의 XML을 내가 읽어** 필드 이름을 확정했다. `regSize`는 **2.0–37.5도**만 받는다(0.2를 보내면 `status="error"`; 처음 시험에서 맞부딪혔고 `REG_SIZE_DEG = 2.0`).
* **LS `ebv`와 같은 양이다**: 40개 LS 위치에서 `refPixelValueSFD` / (LS `mw_transmission_g`에서 구한 `std_ebv`)의 중앙값 1.0007, 사분위 0.9969–1.0040, 최대 편차 3.8 %(`ls_ebv_vs_irsa_sfd.csv`, 40개 위치). 서비스 한 점의 재현: NGC 4522 위치에서 SFD 0.0207, SandF 0.0178(비 0.86). **파이프라인은 SFD98만 쓴다**(LS와 GALEX가 SFD98이라서; SandF는 정보 열 `ebv_sandf`로만 둔다).

## 2. 우선순위와 출처 열
`std_ebv` = ① 천체별 LS `mw_transmission_g`에서 (SFD98) → ② 천체별 GALEX E(B−V) (SFD98) → ③ **IRSA 원뿔 중심 값**. 계획 세션의 지시는 "LS가 있으면 그것, 없으면 IRSA"였다; **GALEX를 ③ 앞에 둔 것은 기존 ② 순서를 지킨 것**이다(천체별 값이 원뿔 중심 값보다 낫다). `std_ebv_source` 열(스위치가 켜졌을 때만): `LS mw_transmission_g (SFD98)`, `GALEX E(B-V) (SFD98)`, `IRSA DUST SFD98 at the cone centre`, 값이 전혀 없으면 빈 문자열.

## 3. 요청 규칙 (다른 수집기와 같은 길)
* 원뿔당 **1회**(`requests.get`: `throttle.py`가 3–5초 기다린 뒤; 서비스 자체는 0.8초). 실패하면 두 번 시도하고 `RuntimeError`(컨트롤러가 `error`로 적고 `archive_cache.recent_failure`가 10분 기억한다). **실패하면 값이 없다**(`std_ebv`는 LS·GALEX가 없는 천체에서 비어 있고, 거성 색 경로의 |b| ≥ 10° 가드가 그대로 남는 대비책이다).
* 캐시: `archive_cache`가 그대로 적용된다(같은 원뿔 두 번째는 **0.0초, `cache hit`**, 세 영역 모두 확인). 더 큰 캐시된 원뿔이 새 원뿔을 포함하면 그 원뿔의 중심 값을 쓴다(최대 캐시된 반경만큼 떨어진 값; 지도 해상도 6.1′보다 훨씬 작은 차이: 10′ 이하 원뿔 기준). `CACHE_FILTER_MARGIN_ARCMIN = 1e4`가 그 행을 지켜 준다. **10′보다 큰 원뿔의 값은 평균이 아니라 중심 값**이다.
* `controller.COLLECTORS`에는 **넣지 않았다**(기본 목록·개수·문서 그대로); `controller.OPTIONAL`과 `optional_collectors()`가 `V2_DUST`를 보고 `collectors_to_run()`에 붙인다. `V2_SKIP_COLLECTORS=irsa_dust`로 끌 수 있고 **`blind`는 이것을 끄지 않는다**: 먼지 값은 분류 정답이 아니므로 블라인드 수집에 넣어도 눈가림을 깨지 않는다(블라인드 목록에 넣는 것을 권한다; 다만 `V2_DUST=irsa`를 명시한 실행에서만 돈다).

## 4. 측정
**기본 출력(스위치 꺼짐)**: 세 실사용 영역(NGC 4522 2′, COSMOS 2′, 은하면 1′)에서 코드 변경 전과 후의 `integrated_objects`, `features`, `evidence`, `likelihood_vectors`, `classified_objects` 다섯 표가 **바이트 단위로 같다**(15 파일; 603 / 3,570 / 597개 천체). 시험 전체 891개 통과.
**`std_ebv`를 읽는 곳**: 분류 코드는 `Classifier/subclass.py::_ebv`(별의 색 보정 `ebv or 0.0`, `_sfd_ebv_in_front`; 시차가 있을 때만 앞쪽 몫) **하나**다. 나머지는 분석 도구(`benchmark/…`)와 `units.harmonize`.
**스위치를 켰을 때**(`effect_of_the_switch_three_fields.csv`): 
| 영역 | 천체 | 기본에서 `std_ebv`가 빈 것 | IRSA가 채움 | 주분류 변화 | 하위 분류 변화 |
|---|---|---|---|---|---|
| NGC 4522 2′ | 603 | 184 | 184 | 0 | 0 |
| COSMOS 2′ | 3,570 | 2,654 | 2,654 | 0 | 0 |
| **은하면 1′ (E(B−V) = 2.12)** | 597 | 597(LS·GALEX 없음) | 597 | 0 | **130(코드 68)** |
은하면 영역에서 바뀐 130개는 **모두 STAR**(별 428개의 30 %)의 스펙트럼형이다. 규칙이 바뀐 것은 85개(`GAIA_BPRP0` → `PS1_IZ` 83, → 분류 없음 2; 보정된 (BP−RP)0가 난쟁이 서열의 파란 끝보다 더 파래서 규칙이 서열 밖으로 판정하고 다음 규칙으로 넘어간다: 규칙이 바뀐 83개의 (BP−RP)0는 전부 −0.27 이하(중앙값 −0.61, 최솟값 −2.55)로, 어떤 정상 별보다 파랗다 = 과보정이 분명한 경우), 같은 규칙 안에서 형만 바뀐 것이 45개다. 기본은 이 별들의 Gaia (BP−RP)을 **보정하지 않고**(`not dereddened`) 읽어 붉어진 별을 M형으로 부르고, 스위치를 켜면 색이 보정된다(예: (BP−RP) 2.67 → −0.16, M3.5 → B9; 12개). **이 방향이 맞는지는 이 영역에 정답이 없어 모른다.** 다만 과보정의 징후는 측정했다(`gsp_phot_vs_sfd_plane_field.csv`): 이 영역에서 `_dust_fraction`(시차가 있을 때 시선 먼지의 앞쪽 몫)은 별 428개 중 **415개(97 %)에서 1.0**(시차가 없거나 별이 먼지 층 끝보다 멀다)이라 SFD98 전체 기둥 E(B−V) = 2.12(E(BP−RP) = 2.83)이 거의 모든 별에 적용된다. Gaia GSP-Phot 소광(E(BP−RP))이 있는 68개 별에서 **SFD 기반 값이 GSP-Phot의 1.5배를 넘는 별이 51 %, 2배를 넘는 별이 44 %**, GSP-Phot / SFD의 중앙값 0.63(사분위 0.28–0.86)이다. GSP-Phot도 소광이 큰 곳에서 완전하지 않으므로(그리고 이 68개는 GSP-Phot을 얻은 더 밝은 별의 부분집합) 이것은 정답이 아니라 **과보정의 단서**다: SFD98은 |b| < 5°에서 신뢰하기 어렵다는 것이 원 논문의 경고이고, 거성 색 경로의 |b| ≥ 10° 가드(2.62.x)가 그 이유로 있다. **저위도에서 이 스위치를 기본으로 켜기 전에는 시차 없는 별·|b| 문턱 같은 보호가 필요할 수 있다: 내가 정하지 않았다**(요청은 값을 `std_ebv`에 넣는 것). 고위도 보정 원뿔(터·고 240개)에서 `std_ebv`가 빈 천체의 몫은 팔 A 18.9 %, 팔 B 12.1 %(`std_ebv_empty_in_the_calibration_cones.csv`; 대부분 LS 행이 없는 천체).
**거성 증거 `V2_GIANT_EVIDENCE=teff_colour_guarded`와 함께**(과제가 요구한 측정은 거성 증거를 끈 것이고 이것은 덧붙인 확인이다; `giant_switch_interplay_three_fields.csv`): 가드는 "보정 못 한 색"(`not dereddened`)이면 |b| ≥ 10°에서만 색을 쓴다. 먼지 값이 `std_ebv`를 채우면 그 천체는 더 이상 `not dereddened`가 아니라서 **가드가 걸리지 않고 SFD 전체 기둥으로 보정한 색**이 쓰인다. NGC 4522·COSMOS에서는 거성 증거를 켠 상태에서도 먼지 스위치가 바꾸는 라벨이 0개, 은하면 영역에서 하위 분류 130개(위와 같음)에 더해 **붉은 거성 판정이 하나 늘었다**(OBJ000006, b ≈ −2°: `UNKNOWN` → `RED_GIANT`, 하위 분류 M4 III → G2.5 III; 거성 19 → 20개). 이 영역에서 거성 증거만 켠 것(먼지 꺼짐)은 기본과 같다(변화 0). 정답이 없는 영역이라 이 하나가 맞는지 모른다. 가드의 이유(보정 못 한 붉은 색이 차가운 별로 읽힘)와 이 경우(전체 기둥 보정이 지나치면 반대쪽으로 틀림)는 서로 반대 방향의 오류라서, 저위도에서 `teff_colour_guarded` 채택을 정하려면 이 둘을 같이 봐야 한다.

**시간**(`collector_timing_three_fields.csv`, `collect_time_plane_field_no_cache.csv`): 수집기 자체 3.9–4.9초(서비스 0.8초 + 대기 3–5초), **요청 +1회/원뿔**, 캐시 적중 0.0초. 은하면 1′ 원뿔을 캐시 없이 기본·켬·기본·켬으로 네 번 수집한 `collect` 단계: 기본 106.0, 106.4초, 켬 111.4, 106.2초(평균 106.2 대 108.8; 네트워크 변동 안): **다른 수집기와 병렬이라 총 시간이 사실상 늘지 않는다**.

## 5. 설계 이유와 버린 대안
* **원뿔당 한 번 요청(채택)** 대 **저장소 안 HEALPix 지도(버림)**: 지도는 NSIDE 512에서 12.6 MB이고 구조 함수 rms 12–15 %로 해상도를 잃는다(과제 허 `README_heo.md`); 서비스는 SFD98 원본 해상도(6.1′)를 그대로 준다. 요청 +1회(캐시 적중이면 0회)가 비용이다.
* **`COLLECTORS`에 넣지 않고 선택 수집기로(채택)**: 기본 목록을 바꾸면 수집 요약·문서·시험의 개수와 모든 기본 출력이 달라진다(요청이 없는 기본 실행의 바이트 동일성이 이 구조의 이유).
* **열은 스위치가 켜졌을 때만 추가(채택)**: 기본 표의 열 목록을 안 바꾼다. 대안인 항상 `std_ebv_source`를 쓰기는 기본 출력이 달라져 버렸다.
* **GALEX를 IRSA 앞에**: 위 §2.
* **`std_ebv`는 SFD98만**: SandF를 쓰면 LS·GALEX 값과 섞여 출처마다 보정이 달라진다.
