# Finding Objects v2 — 분류 알고리즘 설명

이 문서는 v2 분류기가 **하늘의 한 영역을 받아 각 천체를 무엇으로 판정하는지** 처음부터 끝까지 설명합니다. 각 단계의 근거 문헌은 `Preprocess/LITERATURE.md`, `Classifier/LITERATURE_*.md`, `LITERATURE_REVIEW_2026-10.md`에 있고, 버전별 측정치는 `CHANGELOG.md`에 있습니다. 숫자는 2.22.0 기준입니다.

## 0. 한눈에 보기

```
입력: (RA, Dec, 반경)  또는  이미 받은 카탈로그 폴더
 │
 ├─ 수집   27개 아카이브를 병렬 질의 (Gaia, SDSS, PS1, Legacy Surveys, WISE, 2MASS, GALEX,
 │         전파 5종, X선 3종, 분광 4종, ZTF, ATNF, BZCAT, Suh AGB, SGA, SIMBAD, NED) + 로컬 캐시
 ├─ 1 연관  같은 천체의 검출을 위치·시기·오차로 묶음 (고유운동 전파, 우도비, 우연 일치 확률)
 ├─ 2 통합  천체 하나 = 한 행, 카탈로그별 열 + 단위 통일(AB 등급, mJy, z)
 ├─ 3 특징  색, 형태, 신호대잡음, 품질 플래그
 ├─ 4 증거  규칙 25개(그중 학습 모델 3개: kNN 2, 그래디언트 부스팅 1)가 STAR/GALAXY/QSO 증거를 냄
 ├─ 5 1차   증거를 학습된 로지스틱 융합으로 합쳐 STAR / GALAXY / QSO / UNKNOWN
 ├─ 6 준비  분류기 입력 정리
 └─ 7 세부  세부 분류(분광형·활동성 등) + 독립 축 5개(물리 상태, 변광, 밀집성, 외부은하, 현상)
            + 축별 확신도 보정, 큰 은하 조각 묶기, 이름 붙이기, UNKNOWN 이유
출력: classified_objects.csv (앱은 표·하늘 지도·상세 패널로 표시)
```

설계 원칙 세 가지:
1. **증거는 출처별로 따로 냄**: 한 카탈로그의 판정을 그대로 믿지 않고 "이 카탈로그의 이 측정은 STAR 쪽으로 이만큼"이라는 증거로 바꾼 뒤 합칩니다.
2. **모르면 UNKNOWN**: 증거가 약하거나 서로 충돌하면 억지로 고르지 않고 기권하며, 그 이유를 기록합니다(`unknown_reason`).
3. **조회와 추론을 나눠 표시(2.51.0)**: 모든 판정(1차 클래스, 세부 분류, 축 5개)에 출처가 붙습니다(`Classifier/provenance.py`, 열 `*_provenance`).
   - `CATALOG`: 문헌·분광 목록에서 옮김. 1차 클래스는 2.55.0부터, 목록 표지를 빼면 다른 판정이 나오거나 판정이 없을 때만 `CATALOG`입니다(Stage 5 `primary_without_catalog`). 측정만으로 같은 클래스가 나오면 목록이 동의하는 것이라 `INFERRED`입니다.
   - `EXTERNAL_CLASSIFIER`: 다른 탐사의 분류기(Gaia DR3 변광·ESP·DSC 후보, ZTF 주기 목록, Galaxy Zoo DESI).
   - `INFERRED`: 측정에서 우리가 추론.
   - `NONE`: 판정 없음.
   - 조회 판정의 정확도는 원 목록의 정확도입니다. 파이프라인 자체의 성능은 `INFERRED`만으로 잽니다.
4. **파장대별 역할(2.51.0 측정)**:
   - 1차 분류에 실제로 기여하는 것은 광학 색, 광학 형태, Gaia DSC, WISE 중적외선, Gaia 천체측정입니다.
   - X선·전파 규칙은 끄면 89개 영역에서 +1/−0, SDSS·DESI 시험에서도 유의한 변화가 없습니다(`WORK_REPORT_2026-11-11.md` 3.1절).
   - 그래서 1차 분류는 광학·적외선·천체측정 분류기입니다. X선·전파·자외선은 세부 종류(축)와 표지에서 씁니다.
5. **검증에서 분광은 정답으로만**: 벤치마크·현장 검증에서는 분광 분류를 정답으로만 쓰고 증거에서 뺍니다. 실제 실행에서는 그 자리의 분광 분류(SPC-SDSS)도 증거로 들어가며, 학습 가중치가 없어 사전 가중치(목록 판정 1.5)를 씁니다.

## 1. 수집 (`Get_data/`)

- **수집기 30개**가 각자 원뿔 검색을 하고 `catalog, catalog_object_id, object_name, ra, dec` + 카탈로그 원래 열을 CSV로 저장합니다(`controller.collect_all`).
- 병렬 6개, 아카이브당 300 s 예산입니다. 한 아카이브가 멈춰도 나머지는 계속합니다.
- **수집기 건너뛰기 `V2_SKIP_COLLECTORS`** (2.60.8): 쉼표로 이름을 적거나 `blind`(블라인드 실행이 어차피 지우는 14개: 분광, SIMBAD, NED, BZCAT, AGB, ATNF, 은하단 등)를 쓴다. 블라인드만 채점하는 검증 워크플로가 NED를 행렬 작업 여럿에서 동시에 묻지 않게 하는 용도다(NED 지침: 자동 질의를 동시에 하지 말 것). 건너뛴 수집기는 요약에 나오지 않아 실패나 "빠짐"으로 표시되지 않는다. 이름이 틀리면 오류다(오타로 NED가 조용히 켜지지 않게).
- 요청마다 시간 제한이 있어 멈춘 스레드가 쌓이지 않습니다. Gaia는 마감 시각이 지나면 재시도를 멈춥니다(2.19.0).
- VizieR 열 이름은 후보 목록에서 대소문자를 무시하고 고릅니다. 실제 아카이브로 확인했습니다(2.20.0).
- **로컬 캐시** (`archive_cache.py`):
  - 같은 영역이나 그 안쪽을 다시 찾으면 네트워크 없이 처리합니다.
  - 수집 코드가 바뀌면 캐시를 새로 만듭니다.
  - 부분 실패한 결과는 저장하지 않습니다. 대체 출처의 완전한 답(Gaia의 VizieR 사본)은 하루만 저장합니다(2.54.0).
  - 2 GB 상한이 있습니다.
- **연관 단계 측정과 조각 규칙 스위치** (2.60.9, `benchmark/association_truth/`): COSMOS2020 정답으로 거짓·놓침·병합·조각을 재는 도구와, `host_groups.py`의 선택 스위치 `V2_FRAG_HOST_CANDIDATE`(큰 은하 조건을 만족하는 객체도 더 밝은 호스트의 조각이 될 수 있음), `V2_FRAG_RADII`(호스트 r_e 배수), `V2_FRAG_MIN_ARCSEC`, `V2_FRAG_FAINTER_MAG`, `V2_HALO_FRACTION`(밝은 별 헤일로 반경의 legacypipe 몫, 기본 0.5). 기본값은 2.41.0과 같다. 1단계는 `likelihood_ratio`, `lr_sum_candidates` 열을 더 쓴다(어느 단계도 읽지 않음).
- **작은 고정 목록의 사용자 PC 사본** (2.60.7, `local_lists.py`, 기본 꺼짐):
  - 대상은 Suh (2021) AGB 표 4개(18,381행)와 Roma-BZCAT 5판(3,561행). 둘 다 작고 판이 고정이며, 2′ 원뿔에서는 거의 늘 0행인데 원격 조회는 요청 2–13번(8–110초)이 든다.
  - **첫 사용 때 한 번** VizieR에서 전체를 받아(요청 1번, 전체 하늘 원뿔) `$V2_CACHE_DIR/lists/<목록>/`에 둔다. 표 ID·받은 날짜·행 수·해시를 `manifest.json`에 적고, 행 수가 고정판과 다르면 저장하지 않는다(잘린 답을 사본으로 두지 않음). 진행은 로그(`[lists] ...`)와 앱 상태줄에 보인다. 받기에 실패하면 이번 검색은 지금의 원격 원뿔로 가고 10분 동안 다시 시도하지 않는다. 파일이 매니페스트 해시와 다르면 사본을 믿지 않고 다시 받는다. 365일이 지나면 다시 받는다(`python v2/Get_data/local_lists.py --refresh`로 바로).
  - 이후 원뿔은 사본에서 찾는다(요청 0번). 답은 VizieR의 답과 같은 모양이다: 같은 행(표의 J2000 위치가 반경 안), 같은 순서, 같은 열·형·가림. 다른 것은 `_r`(VizieR가 알려 주는 거리)뿐이다: VizieR는 5자리 도(°) 열보다 정밀한 내부 위치로 계산해 사본의 값과 최대 5×10⁻⁴′(0.03″) 다르다. `_r`을 읽는 코드는 없다.
  - **쓰는 조건** `V2_LOCAL_LISTS`: `auto`(기본)는 이용 조건을 원문에서 확인한 목록만 쓴다(지금은 없음), `all`은 모두, `0`은 쓰지 않는다. `V2_CACHE=0`("디스크 상태 없음", 차가운 측정)이면 사본을 읽지도 쓰지도 않는다. 그 밖의 값(`1`, `on` 등)은 오류로 멈춘다(켠 줄 알았는데 꺼져 있는 일을 막음).
  - **저장 형식과 안전**(2.60.7 검토): 표는 gzip ECSV(글자)로 두고 pickle은 쓰지 않는다. 캐시 폴더는 공유 드라이브나 남이 건넨 폴더일 수 있어, 읽기가 코드를 실행할 수 있으면 안 된다. manifest 해시는 손상 확인용일 뿐 보안 장치가 아니다(같은 폴더에 있으므로). 받은 표는 ECSV로 쓴 뒤 다시 읽어 형·값·가림이 같은지 확인하고, 다르면 저장하지 않는다. 받기 실패는 프로세스 사이에서도 600초 기억하고(`archive_cache.note_source`), 한 목록은 잠금 파일로 한 프로세스만 받는다.
  - **명령**: `python v2/Get_data/local_lists.py status|refresh|remove [목록]`. `V2_LOCAL_LISTS_REFRESH=1`은 한 실행 동안 다시 받게 한다.
- **아카이브 장애 대비** (2.54.0, `throttle.py`, `footprint.py`):
  - **VizieR 미러:** 실패하면 공식 미러로 넘어갑니다. astroquery의 mini 형식은 빈 원뿔에 표 없이 답하는데, 이는 그 목록이 없는 미러의 답과 구별되지 않습니다. 그래서 같은 미러에 mini 형식 없이 한 행만 다시 묻습니다. 빈 표가 오면 빈 원뿔로 받아들입니다. 행이 오거나 표가 없으면 다음 미러로 갑니다.
    - 이 처리 전에는 Strasbourg가 404일 때 빈 원뿔 질의마다 미러 6곳을 다 돌아 약 48초가 걸렸습니다.
    - 연결되지 않거나 404·5xx를 낸 서버는 10분간 맨 뒤로 보냅니다. 2.60.0부터 시간 초과도 포함하고, 이 기억을 프로세스 사이에서 공유합니다(서버를 건너뛰지 않고 순서만 바꿈).
    - **오류를 담은 빈 답 (2.60.2):** CfA는 데이터베이스에 못 닿을 때 HTTP 200으로 `<INFO name="ERROR" value="The database is not currently reachable. -- no connection">`만 있는 표 없는 VOTable을 줍니다(2026-11-24 표본 24번 중 8번). 이전 규칙은 이것을 "빈 원뿔"이나 "이 미러엔 카탈로그 없음"으로 읽어 NAO·IUCAA·China-VO(연결 거부·10초 시간 초과)와 요청마다 8–17초인 IDIA로 번졌습니다. 이제 오류 문구를 읽습니다: 데이터베이스 오류는 같은 미러에 한 번 더 묻고(CfA는 0.1–0.5초에 답함) 계속이면 다음 미러와 10분 기억으로, `Table or Catalog not found`는 그 미러를 이 목록에서 24시간 뒤로(`V2_CATALOG_MEMORY_S`), 오류 없는 표 없는 답은 기존의 확인 질의(같은 원뿔, 미니 형식 없이)로 가립니다. 확인도 "표 없음"이면 카탈로그를 조건 없이 한 행 묻는 존재 확인으로 "이 미러가 가지고 있고 원뿔이 빈 것"과 "없는 것"을 가르고, 가지고 있다는 답은 10분 기억합니다. 서버를 건너뛰지 않고 순서만 바꿉니다.
    - **표 여럿을 한 요청으로 (2.60.2):** `agb_suh2021`(4표)과 `gaia_dr3_variability_sos_vizier`(3표)는 `-source=a,b,c`로 한 번에 묻습니다(표마다 묻던 8–13번, 6–12번 → 1번 + 확인). 요청이 실패하면 표마다 묻던 이전 방식으로 돌아갑니다.
  - **SIMBAD (2.60.0):** 요청 앞의 3–5초 때문에 실행 시간은 요청 수가 정합니다. 이전에는 빈 원뿔 8번(Strasbourg `capabilities` 404 2번, 필드 이름 검증용 메타 질의 4번, 원뿔 1번, `otypedef` 1번), 천체 300개마다 참고문헌 질의 1번이 더 붙어 COSMOS 2′(3,226개)는 19번이었습니다. 이제 원뿔과 `otypedef`(LEFT JOIN)를 TAP 동기 질의 한 번으로, 참고문헌을 원뿔 조건 하위 질의 한 번으로 받습니다(빈 원뿔은 1번). 질의 열과 조건은 astroquery가 만들던 것과 같고, SIMBAD가 400으로 거부하면 이전 경로로 돌아갑니다. 최대 행 수(2,000,000)를 넘으면 오류로 처리합니다(잘린 목록을 정상으로 보이지 않음). 참고문헌 3편의 동률은 `bibcode` 순으로 정합니다. 실패한 서버(Strasbourg는 2026-11-15부터 404: CDS 보안 사고)는 `V2_FAILURE_MEMORY_S`(600초)동안 맨 뒤로 보내고 검색 사이에서 공유합니다(`archive_cache.note_source`).
  - **Pan-STARRS1:** VizieR의 DR2 사본(II/389, 검출 3회 이상)으로 넘어갑니다. 값은 MAST와 같습니다.
  - **ATNF 펄서 (2.55.0):** HEASARC에 30초만 기다리고, 그 뒤에는 VizieR 사본(B/psr)을 씁니다. 하류는 이름과 위치만 씁니다.
  - **최근 실패 기억 (2.55.0):** 핵심이 아닌 수집기가 실패하면 10분간 기억합니다(`V2_FAILURE_MEMORY_S`). 그 사이 새 검색은 그 수집기를 기다리지 않고 실패로 기록하며, 경고는 그대로 뜹니다. 2.56.0부터 기억 범위는 같은 원뿔(위치·반경)입니다. 다른 영역까지 건너뛰는 것은 실패가 시간 초과였거나, 실패에 30초 이상 걸렸거나(`SLOW_FAILURE_S`), 10분 안에 서로 다른 두 영역에서 실패했을 때뿐입니다(빨리 끝난 해석 오류 한 번이 다른 영역의 조회를 끄지 않게). 그 수집기가 한 번 성공하면 기억을 지웁니다. 핵심 수집기(Gaia, LS, PS1, AllWISE, 2MASS)는 늘 다시 묻습니다. 최근 실패한 Legacy Surveys만 시도 1회(90초)로 줄입니다. 내부 대체 경로가 있는 Gaia·PS1은 줄이지 않습니다.
  - **Legacy Surveys 두 번째 경로 (2.57.0, `desi_legacy.py`):** Data Lab TAP이 30초 안에 답하지 않거나 한 번 실패하면, 같은 Tractor 행을 주는 Legacy Surveys 뷰어의 `cat.fits`에도 묻고 먼저 온 답을 씁니다(요청 헤징; Dean & Barroso 2013, CACM 56, 74). 정상인 날에는 뷰어에 요청이 가지 않습니다. DR10 South 영역에서는 값이 같습니다(TAP 행과 `ls_id` 집합이 같고 45개 열이 상대오차 1e-6 안; NGC 4522, COSMOS, 분할선 바로 남쪽, Dec 33.5°의 SGC). DR9 North 영역(북쪽 은하 반구, Dec ≥ 32.375°)에서는 뷰어 값이 TAP과 달라(i 밴드 열, `fracflux_*` 최대 3 %, 광속 최대 3e-4) 쓰지 않습니다(`benchmark/compare_ls_viewer.py`). 반경 20′ 이하·극 근처가 아닌 DR10 South 영역만 대상이며, 결과는 `legacy_query_status = viewer_fallback`으로 하루만 캐시합니다. **2.60.10:** 반경 10′ 초과도 상자를 나눠 묻습니다(`viewer_tiles`): 한 요청은 한 변 25′ 이하, 12.5′까지는 한 요청(세트 C의 12′), 13–20′는 2×2 요청 네 개(20′는 약 310 MB·100초). 뷰어는 큰 상자의 가장자리 약 1픽셀 안쪽 행을 빼놓으므로(24′ 상자에서 TAP에만 있는 행 3개, 상자 너비의 1/2300) 모든 조각을 `max(3″, 변의 0.5 %)`만큼 넓혀 묻고 `ls_id`로 중복을 지웁니다. 12′ 이상에서는 TAP이 더 오래 걸리므로 헤지 대기도 면적에 비례해 늘립니다(12′ 65초). 12′ 8개·RA 0 걸침 1개·16′·20′에서 Data Lab과 `ls_id` 집합과 45개 열이 같습니다(`benchmark/ls_viewer_check/metrics_tiles_2026-11-25.json`). 검증 워크플로(세트 C, A/B)는 수집 시작을 0–89초 엇갈리고 `desi_legacy`가 실패했으면 2분 뒤 한 번 다시 묻습니다(`.github/scripts/retry_failed_archive.py`). **2.63.0 (작업 #74): DR9 North에서는 대체 경로로 쓴다.** 원뿔이 DR10 South에 다 들어가지 않으면(`viewer_fallback_usable`) viewer를 hedge와 같은 때에 시작한다. 다만 TAP 시도가 실패한 뒤에만 그 행을 쓰고, TAP이 예산 안에 답하면 TAP 행을 쓴다. 실패 뒤 다음 시도는 viewer를 기다리지 않고 2초 뒤 시작하며, 그 시도가 정상 응답 시간(`hedge_delay_s`) 안에 답하면 TAP 행을 쓴다. 대체 행으로 끝난 검색은 축소된 대체 원천으로 보고하므로(`catalog_coverage.ALTERNATIVE`) `--retry-failed`가 Data Lab에 다시 묻는다. 대체 행은 `legacy_query_status = viewer_fallback_dr9north`로 표시하고 하루만 캐시하며, DR9 North 행의 i 밴드 열은 NaN으로 둔다(BASS/MzLS에는 i 밴드가 없다). 측정(`benchmark/ls_viewer_check/north_fallback_2026-12-01/`): 북쪽 5곳·남쪽 4곳에서 TAP 행과 viewer 행으로 분류한 결과가 모든 열에서 같았다(위치 차이 ≤ 3e-10″, ra/dec float64). 남는 차이는 분류 특징이 아닌 열뿐이다(fracflux 0 대 값, 광속 ≤ 3e-4, i 밴드, 위치 오차의 float32 반올림).
  - **Gaia ESA 점검 (2.57.0, `gaia_dr3.py`):** 점검 중인 ESA 서버는 모든 주소에 HTTP 200으로 점검 안내 HTML을 줍니다. 동기 요청이 실패하면 가용성 문서(VOSI)를 한 번 확인하고, HTML이면 비동기 재시도 4번(약 33초)을 건너뛰어 곧바로 VizieR 사본으로 갑니다. 사본의 세 질의(`I/355` 기본, `paramp`, `I/358`)는 동시에 보냅니다. `V2_GAIA_SOURCE=vizier`는 ESA를 묻지 않습니다. 사본이 못 주는 열 18개(광속·색 9, 변광 요약 9)는 경고와 `run_archives_missing`에 적힙니다. FLAME(질량·나이·진화 단계·플래그)과 ESP-UCD(Teff·플래그)는 검토에서 `I/355/paramp`에 있음을 확인해 사본에서도 받습니다(ESA 값과 비교: 진화 단계·플래그 같음, 질량·나이 차이 ≤ 5e-4, VizieR 반올림; `benchmark/compare_gaia_copy_columns.py`).
  - **실패한 수집기만 다시 받기 (2.57.0):** `--retry-failed [key|all]`. 마지막 검색의 정확한 원뿔(`search.json`)과 수집 요약을 읽어, 실패했거나 대체 자료로 받은 수집기만 다시 묻고 요약 행을 바꾼 뒤 분류합니다. 성공한 수집기는 묻지 않습니다.
  - **DESI DR1 영역 (2.59.0, `footprint.py`):** 공식 타일 목록(`tiles-iron.csv`) 4,648개 중심을 `Get_data/desi_dr1_tiles.csv.gz`에 두고, 원뿔이 모든 타일의 반경 1.7° + 마진 1° 밖이면 `desi_spectroscopy`와 `desi_fastspec`를 묻지 않는다(저장소의 DESI 천체 162,821개가 가장 가까운 중심에서 최대 1.622°). FastSpecFit는 Data Lab TAP이라 정체에 취약하다: 탐침 33번 중 Data Lab이 답한 27번은 4.9–19초(중앙값 10.8초)였고, 멈춘 두 실행에서 나온 6번은 모두 246초(80초 시도 3번이 전부 실패)였다. 그래서 시도 2회 × 50초(예산 110초)로 줄였다. 잃는 것은 방출선 세부 분류뿐이다(COSMOS 3,621개 중 하위 분류 코드 6개, NGC 4522 657개 중 2개가 달라지고 1차 라벨·2차 라벨은 변화 0).
  - **관측 범위 밖:** 문헌에 경계가 명시된 탐사는 범위에서 1° 넘게 벗어난 영역을 조회하지 않습니다(NVSS·VLASS δ ≥ −40°, TGSS δ ≥ −53°, eRASS1-DE 179.94° < l < 359.94°).
    - 2.60.2: **LoTSS DR2**(프로젝트 공식 MOC `dr2-moc.moc`에서 덮인 셀 중심의 Dec 최소 +16.26°, 그래서 δ < +16°), **FIRST**(2014-12-17판 공식 커버리지 지도 두 장에서 얻은 RA·Dec 상자 두 개: 북 RA 98.9–266.5° Dec −8.15~+64.75°, 남 RA 305.2→59.7° Dec −11.45~+15.40°), **MYStIX**(20개 영역의 중심과 멤버 최대 거리 + 0.3°의 원)가 추가됐습니다. 모두 값을 직접 해석해 확인했고(HEALPix 변환은 알려진 값으로 검증), 같은 1° 여유를 둡니다. CDS의 MOC는 사고 중 응답하지 않고 원천 위치로 만든 것이라 서베이 영역보다 작아 쓰지 않았습니다.

## 2. 위치 연관 (`Preprocess/01_source_association.py`, `association_model.py`)

같은 천체를 서로 다른 카탈로그에서 찾아 하나로 묶는 단계입니다.

- **오차 모형**: 카탈로그마다 위치 오차·분해능(PSF)·기준 시기를 둡니다(`PROFILES`).
  - 행마다 오차 열이 있으면 그것을 씁니다.
  - 예: Gaia `ra_error`, PS1 `raMeanErr`(arcsec), Legacy Surveys `ra_ivar`, Chandra `r0`(95 % 반경 → 1σ 환산), eRASS1 `posErr`, 4XMM `ePos`.
- **고유운동 전파**: Gaia처럼 고유운동이 있는 천체는 상대 카탈로그의 관측 시기(예: PS1 `epochMean`)로 위치를 옮긴 뒤 비교합니다.
- **판정**: 두 위치가 같을 확률은 아래로 판단합니다.
  - 정규화 거리 `x = 거리/결합 σ`로 우도 `exp(−x²/2)/(2πσ²)`를 구합니다.
  - 사후확률은 `L/(L+ρ)`이고, ρ는 그 카탈로그의 원천 밀도입니다(Sutherland & Saunders 1992; Budavári & Szalay 2008).
  - 우연 일치 확률 `1 − exp(−πr²ρ)` ≤ 0.25, 그리고 반경 ≤ 상한일 때 받아들입니다.
- **앵커**: 가장 정밀한 위치(고유운동이 있는 Gaia가 우선)를 그룹의 기준 위치로 씁니다.
- **출력 위치 `V2_OBJECT_POSITION`(과제 버, 기본 `anchor` = 바뀌는 것 없음; `best`를 켜면 MINOR 변경)**: 앵커는 연관 순서가 정한 행이라 연관에 쓰는 유효 오차(`max(poserr, 0.02″, PSF/6)`)로는 가장 정밀한 행이 아닐 수 있습니다(AllWISE가 앵커인 깨끗한 COSMOS 객체의 71 %가 정답 위치에서 0.5″ 넘게 떨어짐). `best`는 최종 표(`classified_objects.csv`, `objects_summary.csv`)의 `ra`·`dec`만 **구성원 중 순위 오차가 가장 작은 행 하나의 좌표**로 바꿉니다(SIMBAD의 "가장 정확한 측정"과 같은 규칙, `LITERATURE_OBJECT_POSITION_2026-11-28.md`). 순위 오차는 유효 오차에 Pan-STARRS1 바닥 0.6″(`raMeanErr`는 오차가 아니라 단일 에포크의 흩어짐)를 더한 것이고(**2026-11-30 정정: 이 바닥은 Gaia로 검증되지 않는다.** Gaia를 후보에서 뺀 시험에서 저위도 보정 169의 Gaia 천체 62,321개 중 바닥 0.6″는 0.3″ 밖 비율이 앵커 1.10 % 대 6.76 %로 나쁘고 PS1 i < 21은 바닥 없이 쓰는 쪽이 낫다. 어두운 쪽 근거는 같은 자료로 정한 COSMOS2020뿐: `benchmark/object_position/results_2026-11-30_gaia_check/README.md`, 기본값은 그대로. 2.62.13이 적은 "깨끗한 COSMOS 객체 0.5″ 밖 4.51 → 1.35 %"는 바닥을 고른 같은 자료에서만의 값이고 Gaia 검증의 밝은 쪽은 약 6배 나쁘다. 그래서 `best`는 기본값 후보·묶음 MINOR 후보가 아니다), 같으면 바닥 밑의 측정 오차, 목록 우선순위(Gaia 먼저) 순입니다. 1~7단계·호스트 묶음·이름·`separation_arcmin`·원뿔 자르기는 앵커 좌표로 끝난 뒤 `pipeline.py`의 마지막에서 한 번 바꾸므로 라벨·확률·객체 집합은 기본값과 같습니다(깊은 COSMOS 26개 영역 전체 파이프라인에서 열 단위로 확인). 새 열: `ra_anchor`, `dec_anchor`, `position_source`, `position_sigma_arcsec`, `position_epoch`, `position_shift_arcsec`. 한 행의 좌표는 그 행의 시점의 값이고 공통 시점으로 옮기지 않습니다(고유운동이 큰 별은 시점이 다른 목록 좌표를 받을 수 있음). 하류에서 객체 좌표를 쓰는 곳의 목록은 `benchmark/object_position/DOWNSTREAM_USE.md`. 켰을 때 `separation_arcmin`과 원뿔 자르기는 **앵커 좌표 기준**이라, 표시 좌표와 최대 `position_shift_arcsec`(깊은 영역 99백분위 1.36″)만큼 어긋납니다. 그래서 원뿔 경계의 객체는 표시 좌표로는 반경 바로 밖에 보일 수 있습니다. 켠 실행과 끈 실행을 `pick`·`exists`·조각 수로 비교하지 않습니다(위치의 효과, `benchmark/association_truth/METRICS.md` 6절).
- **위치 오차의 단위(2.62.2, `V2_POSERR_UNITS`; 2.64.0부터 기본 `fixed`, VizieR 열 메타데이터가 NVSS s·VLASS deg를 확인함: `benchmark/position_errors/UNITS.md` 1b절)**: 검출마다 1σ 위치 오차(arcsec)를 구하고, 이 값이 처리 순서(작은 것부터)와 결합 σ를 정합니다. 카탈로그가 자기 오차 열을 다른 단위로 적는 경우를 바로잡았습니다: **VLASS `e_RAJ2000`은 도(deg)**(같은 표의 `e_RAMdeg`와 384행 모두 같고 중앙값 0.079″), **NVSS `e_RAJ2000`은 시간 초**(RA 오차 × 15 cos δ ÷ Dec 오차의 중앙값이 0.94, 초각으로 읽으면 0.07). 전에는 둘 다 초각으로 읽어 VLASS 오차가 ~3×10⁻⁵″가 되어 (쌍 바닥값 0.02″) VLASS 행이 고유운동이 있는 Gaia 다음으로 먼저 처리되어, 광학 행이 그 전파 위치에 붙는 앵커가 되곤 했습니다. 고친 뒤 영향 영역 179개(객체 366 964개)에서 전파 위치를 앵커로 가진 객체가 116 → 55개, 객체 수 −37, 1차 라벨 27개 변화(22개는 단편이 분류된 객체에 흡수; 2.62.6에 고친 비교 도구로 다시 쟀다, 처음 값은 28·23), `compact_class` 0 변화입니다. 열별 단위 전수표와 근거 수준은 `benchmark/position_errors/UNITS.md`, 예전 읽기는 `V2_POSERR_UNITS=legacy`. **2.64.0부터 `fixed`가 기본입니다**(사용자 승인 묶음).
- **문헌(NED·SIMBAD) 행과 카탈로그가 적은 위치 오차(2.62.4, 모두 기본 꺼짐)**: 실사용 COSMOS 2′에서는 그룹 3,572개 중 2,544개(71 %)가 NED·SIMBAD 행만으로 된 객체이고, 대부분은 정말 광학 탐사에 없는 객체입니다(가장 가까운 탐사 객체까지 1–2″ 구간의 개수가 무작위 대조군과 같음). 붙지 않는 이유: 매칭 반경 밖, 우연 일치 문턱이 문헌 카탈로그 자신의 높은 밀도로 1.13″에서 끊김, 같은 카탈로그의 typed 행이 이미 있으면 다른 객체(초신성과 모은하용 규칙). 문헌 행의 위치 오차는 모두 기본값 0.6″입니다(SIMBAD `coo_err_maj`는 열 이름이 달라 읽히지 않고 COSMOS 행의 0.6 %만 채워져 있음, NED cone search에는 오차 열이 없음). `V2_ANNOT_ASSOC=typed_close`(같은 카탈로그의 typed 행끼리 0.6″ 안이면 같은 객체; 거리는 탐사 앵커가 아니라 그 카탈로그의 typed 행들 사이에서, 객체 안 모든 typed 행과 0.6″ 안이어야 한다(Codex 검토로 고침); 고친 규칙으로 검토 세션 사본에서 문헌 전용 2,472 → 2,142, 알려진 연결 84 / 0, 라벨 변화 2개(같은 원천의 두 조각 사이 이동); 이 문단의 기준 사본에서는 2,544 → 2,189, 확장 다리 55 / 0 / 71(판정 가능한 새 연결 126행 중 44 %; 0.6″ 밖 17행은 전부 판정 불가), 라벨 변화 0), `density`(우연 일치 밀도를 광학 객체 것만; 새 연결 정답을 아는 73쌍 중 맞음 0이라 권하지 않음), `err`(SIMBAD `coo_err_maj` mas)와 `V2_LOWLAT_QSO=lit_keep`(`surveys2/3`이 NED·SIMBAD 유형으로 얻은 QSO 라벨을 막지 않음; 실사용 COSMOS에서 16개 중 15개)가 있습니다. `V2_POSERR_NATIVE=allwise|allwise_raw|galex`는 AllWISE `eeMaj`, GALEX `Nerr`를 위치 오차로 읽습니다(PSF/6 하한 때문에 σ는 그대로이고 처리 순서가 바뀌며, 그 효과는 전부 순서 키에서 온다(`allwise_order` = `allwise`, `allwise_sigma` = 기준). 2.62.4가 적은 '올바른 연결 +5.2 %'(main 기본 `legacy`에서 다시 잰 값, 처음 값 +5.1 %)의 대부분은 앵커이던 행이 붙은 행으로 바뀐 재라벨이고, 어느 객체에 있는가로 세면 +42(+0.44 %), 놓침 −51, 앵커와 무관하게 센 우연 연결 +0.63 %p이다. `V2_ASSOC_ORDER_KEY=floored`(순서 키를 연결에 쓰는 하한 적용 σ로, 모든 카탈로그)는 2.62.7에 "+129, −147, −2.07 %p로 더 낫다"고 적었으나 그것은 앵커에 따라 움직이는 읽기였다. 고친 앵커 무관 읽기(2.62.14)로는 AllWISE `right_object` −126(−1.09 %p, 95 % −1.50 – −0.63), `displaced` +126으로 나빠서 **후보에서 내렸다**. 위치의 이득은 연관을 건드리지 않는 `V2_OBJECT_POSITION=best`로 얻는다. `galex`는 이득 없음). `V2_ANNOT_ASSOC=qual|ned_unc`는 SIMBAD 좌표 품질 등급으로 받친 `coo_err_maj`와 NED 불확실성 타원(깊은 COSMOS 26개 영역의 문헌 수집 `v2_deep_cosmos_literature.yml` 뒤에 쓰는 변형; 아직 자료가 없다). 정답표 14개는 `benchmark/truth_tables_manifest.json`의 SHA-256으로 보호되고(시험이 막음), 두 재생성 워크플로는 기본으로 커밋본을 확인만 하며 `regenerate=true`일 때 옆 폴더에만 쓴다. 근거와 측정은 `WORK_REPORT_2026-11-28b.md`·`WORK_REPORT_2026-11-28d.md`, 문헌은 `LITERATURE_ANNOTATION_ASSOCIATION_2026-11-28.md`.
  - 후보가 둘 이상이고 2등 점수가 1등의 0.67배 이상이면 "모호"로 보고 그 검출을 새 천체(`ambiguous_new`)로 둡니다. 0.67은 문헌 값이 아니라 2.38.0에서 정한 공학적 문턱입니다(문헌의 최선 이웃 선택은 간격 검정이 없고, NWAY는 2등을 표시만 합니다). 검출의 0.2–0.8 %가 여기에 해당합니다(AllWISE 1.7–3.5 %, GALEX 5–12 %).
  - **모호를 줄이는 스위치(2.61.8, `V2_ASSOC_AMBIG`; 2.64.0부터 기본 `same,nearest`, 예전 동작은 `none`)**: `same`(후보 두 그룹의 앵커가 0.3″ 안이면 한 천체로 보고 붙임), `nearest`(가장 가까운 후보가 0.3″ 안이고 2등이 3배 이상 멀면 붙임), `profiles`(위치 오차 기본값 0.6″를 쓰던 SDSS 밝은 점광원·VLASS·LoTSS에 문헌 오차), `spectra`(LAMOST·SDSS 분광을 DESI처럼 표적으로), `best`(문헌 기준: 항상 최선 후보). 확인 세트에서 `same,nearest`가 정답 연결을 AllWISE +46·GALEX +32개 늘리고 틀린 연결은 0, 분광 QSO 보류 5/32 → 0/32였습니다. 켜면 주 라벨이 0.06 % 바뀌어 기본값은 그대로 두었습니다(`WORK_REPORT_2026-11-27f.md`). **2.64.0부터 `same,nearest`가 기본입니다**(사용자 승인 묶음; 앵커 무관 지표는 `benchmark/association_truth/METRICS.md`). 출력 `source_association.csv`에 `ambiguity_resolution` 열이 생깁니다.
  - 같은 ID를 공유하면(예: DESI TARGETID ↔ Legacy Surveys ID) 위치와 무관하게 묶습니다.
- **처리 순서(2.61.0)**: 그룹은 검출을 하나씩 처리해 만들기 때문에 순서가 결과를 정합니다. 순서 키는 (주석 목록 여부, 표적 분광 여부, 앵커 정밀도, 위치 오차, 목록 이름)이고, 이 키가 같은 검출은 **밝은 것부터, 그다음 적경·적위, 목록 안 식별자** 순입니다. 입력 파일의 행 순서는 결과에 쓰이지 않습니다(2.60.x까지는 마지막 키가 행이어서, 같은 행을 다른 순서로 받으면 객체의 1.1 %가 달라졌습니다). 되돌리려면 `V2_ASSOC_TIE_ORDER=file`이고, `=position`은 밝기 키만 뺀 순서(밝기가 더하는 것을 재는 용도)입니다.
- **속도**: 작은 격자 칸 + 넓은 빔(NVSS 45″ 등) 앵커 상시 확인으로, 전수 비교와 같은 결과를 냅니다. 조밀 영역 5,439 검출 기준 10.2 → 3.0 s입니다.

## 3. 통합과 특징 (`02_integrate_objects.py`, `units.py`, `03_extract_features.py`)

- **통합**: 그룹 하나를 한 행으로 만들고, 모든 원래 열을 `카탈로그__열` 이름으로 보존합니다. 한 카탈로그에만 있는 열은 접두어 없는 이름으로도 한 번 더 둡니다(예: `W1mag`). **둘 이상의 카탈로그가 같은 이름으로 내는 열(`type`, `Type`, `pmra`, `pmdec`, `objid`, `RAJ2000`, `_r`, `z` 등 80개: `benchmark/shared_columns/shared_columns.csv`)은 접두어 없는 열을 쓰지 않습니다(2.61.4)**: 예전에는 "그룹 안에서 처음 유효한 값"이라 `type`이 Legacy Surveys의 것인지 SDSS의 것인지, `pmra`가 Gaia의 것인지 SIMBAD의 것인지 행 순서에 달려 있었고 읽는 쪽이 알 수 없었습니다. 읽는 코드는 모두 `카탈로그__열`을 읽습니다. `V2_KEEP_SHARED_BARE=1`이면 예전 열을 다시 씁니다.
- **단위 통일**: 등급은 AB, 플럭스는 mJy, 분광 적색편이는 하나의 열로 맞춥니다.
- **어떤 적색이동을 분광으로 보나(2.62.30, `Preprocess/spec_z.py`, `V2_SPEC_Z`; 2.64.0부터 기본 `ned,warnings`)**: NED 적색이동은 기법 문자 S이고 품질 `?`가 없을 때만(About NED: P = 측광 추정), SDSS는 `zwarning == 0`, DESI는 `ZWARN == 0`(DESI EDR·DR1 권고)일 때만 분광 적색이동입니다. `std_z_spec`, 세부 분류의 "Spectroscopic z", 숙주 판정의 1500 km/s 시험이 같은 규칙을 씁니다. 예전 동작은 `V2_SPEC_Z=legacy`. `simbad`(숙주 판정에서 SIMBAD z 제외)는 SIMBAD 품질을 확인하지 못해 기본값에 넣지 않았습니다.
- **특징**:
  - 색(PS1, Legacy Surveys g−r, r−z, z−W1, W1−W2 등).
  - 형태: PS1 PSF−Kron, Legacy Surveys Tractor 모형.
  - 신호대잡음.
  - 품질: Gaia RUWE, 측광 플래그, WISE cc_flags.
  - 소광 보정: SFD E(B−V), 밴드별 계수.

## 4. 증거 (`04_build_evidence.py`, `classification_rules.csv`)

규칙표 한 행이 규칙 하나입니다. 각 규칙에는 목표 클래스, 읽는 카탈로그·열, 기준, 문헌, 신뢰도가 적혀 있습니다. 규칙은 0–1 점수의 증거를 냅니다.

| 종류 | 규칙 | 내용 |
|---|---|---|
| 천체측정 | AST-GAL-001/002 | Gaia 시차·고유운동이 유의함 → 별(우리은하 안). 양의 시차만 씀 |
| | AST-EXT-001/002 | 시차·고유운동이 0과 같음 → 외부은하 쪽(Klioner+2022). 시차(001)는 오차 ≤ 0.3 mas일 때만 |
| 분광(벤치마크 밖) | SPC-SDSS-001/2/3 | SDSS 분광 분류 |
| Gaia 분류기 | DSC-001 | Gaia DSC 확률에서 DSC의 사전확률을 나눠 제거한 값(Delchambre+2023 부록 C) |
| 형태 | PS1-MORPH, LS-MORPH, SDSS-PHOTO | 퍼진 천체 → 은하, 점광원 → 별 또는 QSO |
| 적외선 | WISE-AGN-001(Stern+2012), WISE-AGN-R90-001(Assef+2018) | W1−W2가 붉으면 AGN·QSO. 각 문헌의 적용 범위(S/N, 은하면 제외) 안에서만 |
| 색 | PS1-QSO-Z6-001 | z ≈ 6 QSO i-탈락 기준(Bañados+2016) |
| 목록 | SGA-001, NED/SIMBAD-TYPE-001 | 큰 은하 목록, 문헌 유형 |
| 학습 | LS-CKNN-001, PS1-CKNN-001 | 색 공간 kNN(k = 31, 등급 축 포함; Ball+2007) |
| | **LS-GBM-001** | DESI DR1 분광 목록 149,769행(적합 132,207 + 보류 14,447)으로 학습한 그래디언트 부스팅(Legacy Surveys 색·형태·S/N 12개 특징). 보류 시험 정확도 96.0 %(r 칸별로는 21–22 칸이 95.6 %; `benchmark/desi_gbm_truth/train_report.json`). numpy만으로 추론. 2.55.0부터 학습 범위 안(g·r·z 관측, r·z 검출)에서만 근거를 냄: 학습 표본 중 r을 관측했는데 검출되지 않은 천체는 4개뿐이고, r 결측 분기는 r 측정이 없던 밝은 별 206개에서 배워 z로만 보이는 어두운 천체를 STAR로 보냈음 |

**저위도(|b| < 20°)의 QSO 라벨 제한 스위치(2.61.3; 2.64.0부터 기본 `surveys2,lit_keep`, 예전 동작은 `V2_LOWLAT_QSO=off`)**: `V2_LOWLAT_QSO`(쉼표 목록: `surveys2`·`surveys3`·`pm`·`wise_second`·`wise_footprint`)와 `V2_LOWLAT_QSO_ABSB`(기본 20, 작용 범위). 켜면 저위도에서만 QSO 라벨에 서로 다른 탐사 둘(또는 셋)의 측정이 필요하고(주석 목록 NED·SIMBAD 등은 세지 않음), 모자라면 UNKNOWN(LOW_CONFIDENCE, 어두운 QSO를 보류하는 것과 같은 길)이 됩니다. `wise_second`는 AllWISE 색 규칙 둘이 저위도에서 AllWISE 하나만으로는 서지 못하게 합니다. `spectro_keep`(2.61.5)이면 스펙트럼 등급이 QSO인 객체(SPC-SDSS/DESI/LAMOST-003)는 `surveys2`·`surveys3`·`pm`으로 막지 않습니다(스펙트럼은 등급의 직접 측정; 저위도 분광 QSO 32개 중 5개가 LAMOST 행 하나뿐이라 막혔음, `benchmark/lowlat_qso/LOWLAT_QSO.md` 8절). 근거와 측정(보정 150 + 확인 143 퀘이사, 거짓 QSO 밀도): `LITERATURE_LOWLAT_QSO_2026-11-27.md`, `benchmark/lowlat_qso/LOWLAT_QSO.md` 6절. `surveys2` 뒤에도 남는 저위도 LS 원뿔의 QSO 라벨(보정 46개, 366 deg⁻²)의 67 %는 Legacy Surveys DR10 행에 z 밴드와 WISE 강제측광만 있는 천체(g·r·i 플럭스 0)이고, 같은 천체에서 이 밴드만 지우면 라벨이 10개에서 57개로 늘어납니다(2.62.16, 측정만, 변형 없음: `benchmark/lowlat_qso/results_2026-11-30_ls_residual/README.md`). |b| ≥ 20°에서는 모든 스위치가 객체 자신의 |b|를 보므로 라벨이 같습니다(구조적 보장, 5개 영역 |b| 42–72°·32,866개 객체에서도 확인). 탐사는 카탈로그가 아니라 탐사 단위로 셉니다(Gaia와 그 SOS 표, ZTF 두 표, DESI 스펙트럼과 FastSpecFit, SGA와 LS는 각각 하나). 막힌 객체에는 보조 해석 QSO(`LOWLAT_QSO_HELD`)와 이유 열 `lowlat_qso_hold`가 남고 UNKNOWN 이유로 보입니다. **2.64.0부터 `surveys2,lit_keep`이 기본입니다**(결정표 10행의 조합, `benchmark/lowlat_qso/LOWLAT_QSO.md` 9절; `same,nearest`와 함께면 분광 QSO 보류가 0/32라 `spectro_keep`은 넣지 않았습니다). 그래서 `lowlat_qso_hold` 열은 기본 출력에 늘 있습니다.
- **광학 밴드가 빠진 Legacy Surveys 행의 스위치 `V2_LS_BANDS`(2.62.22, 모두 기본 꺼짐; `Preprocess/ls_bands.py`)**: DR10에서 g·r·i 일부 또는 전부에 영상이 없으면(`flux = flux_ivar = nobs = 0`) 파생 등급·색은 NaN이지 0이 아니고(플럭스 0을 측정값으로 쓰는 곳은 없음, `benchmark/lowlat_qso/results_2026-11-30_ls_bands/flux_zero_audit.csv`), 광학 밴드가 필요한 보호 장치가 중립으로 돌아갑니다: 색 kNN은 적외선 색 둘(z−W1, W1−W2)만으로 판정하고(`MIN_COLORS = 2`), 등급 사전은 r이 없으면 1.0이고, 2.55.0의 z-only 문은 r이 **관측되고** 검출되지 않은 행만 잡고, 저위도 `surveys2`는 LS(z만) + AllWISE를 탐사 둘로 셉니다. r이 없는 브릭은 DR10 남쪽 면적의 11.4 %(z만은 1.0 %)이고 위도와 상관없이 있으며(|b| > 45°에서도 면적의 5.1 %), 저위도 확인 140의 LS 원뿔 중심 40 %가 z-only 브릭이다. 같은 천체에서 g, r, i를 지우면 `surveys2` 뒤 라벨이 10 → 57개, 기본은 15 → 165개로 늘어난다(5개 원뿔). 토큰: `knn_optical`(색 kNN이 광학 색 하나 이상 요구), `knn_imaged`(광학 영상이 전혀 없는 행만 막음), `knn_robserved`(r 영상이 없는 행을 막음), `prior_z`(r이 관측되지 않았으면 z 등급을 대신; `prior_z_qso`, `prior_z_sg`는 QSO 사전과 별·은하 사전으로 나눈 것), `zonly_independent`(z만 LS 행을 독립 광학 검출로 세지 않음: `n_surveys`와 z-only 문). 측정 결과: 사전에 정한 규칙을 통과한 가장 작은 쌍은 `knn_imaged,prior_z_qso`이다(보정 14개 `surveys2` 뒤 라벨 46 → 17, 확인 20개 51 → 15, 표본 퀘이사 35개 중 1개 손실, 밴드가 다 있는 COSMOS 1–9번 영역과 거친 벤치마크는 바뀐 천체 0). 기본값은 바꾸지 않았다(계획 세션의 결정 대상). 측정(보정 14개 원뿔, 짝 마스크, 24개 고위도 원뿔, 거친 벤치마크, 확인 원뿔)과 결론은 `WORK_REPORT_2026-11-30e.md`, 문헌은 `benchmark/lowlat_qso/LITERATURE_LS_BANDS_2026-11-30.md`.
- **r 없는 행의 QSO 라벨 토큰 `rchain_clean`, `prior_zr`, `hold_rless`, `hold_rless_ls`(`V2_LS_BANDS`, 2.62.28, 모두 기본 꺼짐; 기본 출력은 바이트 단위로 같다)**: r이 없는 DR10 브릭(남쪽 면적의 11.4 %)의 행은 **QSO를 지우는 사전(QSO 등급 사전)과 은하를 되살리는 사전(어두운 별·은하 계수 사전)이 둘 다 r에 달려 있어 꺼지고**(팔 A 기본 QSO 라벨의 97.1 %가 둘 다 꺼짐), 남는 증거(색 kNN, LS 색·형태 특징)가 QSO를 말한다: 4′ 원뿔 240개에서 기본 QSO 라벨 밀도가 문헌의 15배(4,704 deg⁻²)이고, LS 형태 REX·z 22.0–22.7 천체는 r이 있으면 98 %가 GALAXY인데 r이 없으면 2 %만 GALAXY이다. `rchain_clean`은 `qso_options.r_mag` 사슬을 주석대로 읽는다(Pan-STARRS1 결측 부호 −999가 등급이 아니고, SDSS 열은 `std_mag__sdss_r`). `prior_zr`은 두 사전에서 r 대신 검출된 첫 밴드 z, i, g에 대조 브릭의 r − 밴드 색 중앙값(확장 천체 +0.84/+0.51/−0.71, PSF +1.21/+0.82/−1.20)을 더한 값을 쓴다(`ls_bands.STAND_IN_OFFSETS`; 문헌에는 z·W1 등급 사전이 없어 경험값이다). `hold_rless`(`hold_rless_ls`)는 단순 처방이다: r 측정이 없으면(LS r 미관측, PS1·SDSS·Gaia 등급도 없음) QSO 라벨을 UNKNOWN(LOW_CONFIDENCE, 이유는 `lowlat_qso_hold` 열)으로 보류하고 분광·NED/SIMBAD 물리형은 예외이다(`_ls`는 LS 행에만). **사전 등록한 세 번째 표본(새 브릭 60 + 60)에서 `prior_zr,rchain_clean`은 R0–R5 모두 통과**(팔 A 218 deg⁻²; 기본 4,408, 후보 683; r이 관측된 천체 116,433개 중 바뀐 라벨 0; 같은 하늘 REX의 GALAXY 비율이 r 있는 쪽과 5 %p 이내); 대조 팔(r 없는 LS 행)의 QSO 라벨 340개 중 56개(16.5 %)를 잃는다. 후보 `knn_imaged,prior_z_qso`는 R2·R3·R5 실패, `hold`·`hold_ls`는 R5 실패(QSO만 UNKNOWN으로 옮기고 GALAXY를 되돌리지 못한다; `hold`는 LS 행이 없는 천체의 QSO 라벨 27개도 지운다). 기본값은 바꾸지 않았다(채택은 계획 세션과 사용자). 해부·보정·판정은 `WORK_REPORT_2026-11-30j.md`, `benchmark/lowlat_qso/results_2026-11-30_rless_cause/README.md`, `benchmark/lowlat_qso/rless_third/results/README.md`.
- **r S/N < 3 천체의 QSO 등급 사전, 토큰 `rsn_flux`·`rsn_limit`·`rsn_post`(과제 로, 기본 꺼짐; `Preprocess/qso_options.py`, `V2_LS_BANDS`)**: 기본에서는 LS r이 관측됐으나 S/N < 3이고 다른 조사에도 r이 없는 천체(`ls_r_mag`가 S/N ≥ 3에서만 정의됨)가 QSO 등급 사전을 못 받는다(인자 1). 정상 하늘 대조 팔(3개 표본)에서 기본 QSO 라벨의 39–56 %가 이 천체다. 토큰 하나를 켜면 이 천체만 사전을 받는다(`rsn_flux`: S/N 제한 없는 등급, flux ≤ 0은 계속 없음; `rsn_limit`: 3σ 상한 등급; `rsn_post`: flux의 가능도 사후(평탄 사전, S > 0)에서 `PI_QSO`를 평균). 깊은 COSMOS 26개 영역(보정 9 / 확인 17)에서 건드린 천체 밖의 차이는 0이고, 사슬 r ≥ 24 · S/N ≥ 3 정답 있는 20,300개에서 사전을 끈 쪽이 내는 QSO 라벨 156개 중 정답 1형은 1개(사전을 켠 쪽 0개; 확인 17개에서 87개 모두 1형이 아님, 정확도 고침 106 / 깨뜨림 0)다. 한계: 결함의 천체는 깊은 COSMOS에서 r ≳ 26이라 정답이 102개(1형 1개)뿐이고, 정상 하늘 대조 팔에서는 22–24 mag의 얕은 시야 천체의 후보 표시가 거의 사라진다(`rless_third` 29 → 2). 선택 규칙대로 `rsn_post`가 후보이고 기본값 결정은 열려 있다. 보고서 `WORK_REPORT_2026-12-01.md`, 결과 `benchmark/rsn_prior/results/README.md`, 사전 등록 `benchmark/rsn_prior/PREREG_RSN_PRIOR_2026-12-01.md`, 근거 `LITERATURE_RSN_PRIOR_2026-12-01.md`.
- **QSO 등급 사전의 r > 22 칸 나누기, 스위치 `V2_PI_QSO`(표 `cos`, `lit`; 과제 보, 기본 꺼짐: 비어 있으면 기존 단일 칸 r > 22 = 0.0011; `Preprocess/qso_options.py`)**: 단일 칸 0.0011은 24–25 구간의 1형 몫이라 22–24에서 문헌·COSMOS 몫보다 3–7배 낮다는 점검(2.59.0)을 칸을 나눈 표로 다시 쟀다. `cos`는 보정 영역 9개의 Chandra 1형 ÷ 검출 독립 천체(22–23 0.00683, 23–24 0.00287, 24–25 0.00117, 25 이상 0.00031; X선 하한), `lit`는 Palanque-Delabrouille+2016 표 7(PLE와 PLE+LEDE 평균)의 QSO 면 밀도 ÷ 같은 26개 영역의 검출 천체 밀도(22–23 0.00818, 23–24 0.00562; 24 이상은 문헌 값이 없어 기본 0.0011 유지)이고 r ≤ 22는 기본과 같다. 깊은 COSMOS 26개(보정 9 / 확인 17, 예측 먼저)의 확인 17개에서 22–24의 정답 1형 QSO 라벨 재현율은 0.237 → 0.382(`lit`) / 0.329(`cos`)로 오르지만 QSO 라벨 순도는 0.900 → 0.617 / 0.676, **`p_qso`의 Brier는 나빠지고**(`lit` +0.00018, 영역 부트스트랩 16백분위수도 0 위; `cos` +0.00004) 로그 손실도 늘어 사전 등록 규칙 A2에 따라 **둘 다 기본값 후보가 아니다**. 구간별로는 22–23에서 Brier가 좋아지고 23–24에서 나빠지나 보정 반쪽에서는 재현되지 않는 사후 관찰이다. 정상 하늘 대조 팔에서 `rsn_post`와 합친 `lit_post`·`cos_post`의 22–24 후보 표시는 29 → 7 / 4(`rsn_post`만 2)로 로의 비용을 절반 이하만 되살린다. r ≤ 22 행은 구조상 바뀌지 않고(시험; 26개 영역 18,407행 중 0), 2.64.0 기본값 위에서 다시 재도 같다. 1형 몫이 COSMOS 중심에서 멀수록 준다는 점(24–25 Spearman −0.64)은 Chandra 노출 깊이일 가능성이 크다(미확인). 보고서 `WORK_REPORT_2026-12-01c.md`, 결과 `benchmark/qso_prior_bins/results/README.md`, 사전 등록 `benchmark/qso_prior_bins/PREREG_QSO_PRIOR_BINS_2026-12-01.md`, 근거 `LITERATURE_QSO_PRIOR_BINS_2026-12-01.md`.
- **별의 먼지 보정의 저위도 보호, 스위치 `V2_DUST_GUARD`(과제 모, 기본 꺼짐; `Classifier/subclass.py`)**: 별의 색 보정(`_bprp0`, `_ag`)은 GSP-Phot 소광이 없으면 SFD98 E(B−V)에 시선 먼지의 앞쪽 몫을 곱한다. 앞쪽 몫은 시차 S/N ≥ 5일 때만 구해지고 아니면 1.0(전체 기둥)이라 은하면 영역의 별 97 %가 전체 기둥을 받는다. SFD98은 |b| < 10°의 정확도를 "yet to be established"라고 적고(§8), SF11은 은하면의 별이 기둥 전체의 뒤에 있지 않아 SFD가 과대라고 적는다. APOGEE 별의 **분광 적색화**(Teff·log g·[Fe/H]가 예측하는 본연의 색을 뺀 값)로 재면 SFD 기둥은 원거리 별의 적색화의 약 1/0.76배이고 E_SFD ≳ 1.5에서 포화하며, 거리를 모르는 저위도 별(|b| < 10°, 시차 S/N < 5)의 E(BP−RP) 오차는 84백분위수 6.8 mag(확인 반쪽), 별 21 %의 보정색이 별 서열 밖이다. 토큰 `scale`(× 0.78), `cap`(≤ 2.0), `sequence`(서열 밖 보정은 버림), `nodist_lowb`(거리 없는 별은 보정 안 함: 측정에서 더 나빠 비교용). 선택 정책 `scale,cap`: 84백분위수 6.80 → 0.73 mag, 적색거성 색 Teff 오차 |ΔTeff| 84백분위수 567 → 511 K, 300 K 초과 43 → 29 %, 거성 호명 721 → 724(왜성 대조 4 대 4). **사전 등록 규칙 R2(거리 있는 저위도 별 84백분위수 ≤ 현재의 1.10배)는 1.16배로 미달**(MAE는 −18 %)이라 "후보" 조건을 못 채웠다; 기본값 결정은 열려 있다. 보고서 `WORK_REPORT_2026-12-01b.md`, 결과 `benchmark/dust_guard/results/README.md`, 사전 등록 `benchmark/dust_guard/PREREG_DUST_GUARD_2026-12-01.md`, 근거 `LITERATURE_DUST_GUARD_2026-12-01.md`.
- **먼지 값 수집기 `irsa_dust`와 스위치 `V2_DUST=irsa`(2.62.32, 기본 꺼짐; `Get_data/irsa_dust.py`, `Preprocess/dust.py`)**: IRSA DUST 서비스에 **원뿔당 1회** 요청해 원뿔 중심의 SFD98 E(B−V)(`refPixelValueSFD`; LS `ebv`·GALEX E(B−V)와 같은 양, 40개 LS 위치에서 비 중앙값 1.0007)를 받는다(`throttle` 3–5초, `archive_cache`, 실패 기억은 다른 수집기와 같다; 실패하면 값 없음). `controller.COLLECTORS`에는 넣지 않고 `V2_DUST`가 있을 때만 `collectors_to_run()`에 붙는다(`blind`는 이것을 끄지 않는다). Stage 1은 `irsa_dust_*.csv`를 건너뛰고 Stage 2가 값을 `irsa_dust__ebv_sfd`로 붙이며 `units.harmonize`가 `std_ebv`의 **마지막** 출처로 쓰고(LS `mw_transmission_g` → GALEX → IRSA 원뿔 중심) `std_ebv_source` 열에 출처를 적는다(스위치가 켜졌을 때만). `std_ebv`를 읽는 분류 코드는 `Classifier/subclass._ebv` 하나다. 세 실사용 영역(NGC 4522, COSMOS, 은하면)에서 기본 출력은 바이트 단위로 같고, 켜면 NGC 4522·COSMOS의 라벨 변화는 0, **은하면 1′(E(B−V) 2.12)에서는 별 428개 중 130개의 하위 분류가 바뀐다**(별의 97 %에 시선 전체 기둥이 적용되고, GSP-Phot 소광이 있는 별 68개 중 51 %에서 SFD 값이 GSP-Phot의 1.5배 넘음: 과보정 단서). 요청 +1회/원뿔, 수집기 약 4–5초(병렬이라 총 시간 +0–3초). 보고서 `WORK_REPORT_2026-11-30k.md`, 결과 `benchmark/giants/results_2026-11-30_dust/README.md`. **저위도 주의(2.62.32 검토)**: SFD98은 시선 방향 먼지 기둥 전체라서 가까운 별을 과보정한다. 특히 |b| < 10°에서 그렇다. 은하면 영역(E(B−V) 2.12)에서는 하위 분류 규칙이 바뀐 83개 별의 (BP−RP)₀가 모두 −0.27 이하로 정상 별보다 파랬고, GSP-Phot 소광이 있는 별 68개 중 51 %에서 SFD 값이 GSP-Phot의 1.5배를 넘었다. 저위도에서는 조심해서 써야 한다(고위도 영역용). 실험 스위치 `V2_DUST_GUARD=scale,cap,sequence`(과제 모, 기본 꺼짐)는 확인 반쪽에서 저위도 과보정을 크게 줄였으나(거리 없는 별의 E(BP−RP) 오차 84백분위수 6.80 → 0.73 mag) 거리 있는 별 기준(R2: 1.16배 > 1.10배)은 못 채웠으므로 권장이 아니다(`benchmark/dust_guard/results/README.md`).

증거마다 두 신뢰도를 곱합니다.
- **카탈로그 품질**: 예를 들어 RUWE가 크면 Gaia 천체측정 신뢰도를 낮춥니다.
- **연관 신뢰도**: 그 카탈로그 검출이 이 천체에 속할 확률입니다.

## 5. 1차 분류 (`05_likelihood_vectors.py`, `fusion_weights.json`)

- **융합**: 증거 키(`규칙:클래스`)마다 logit(점수)를 특징으로 하는 **다항 로지스틱 회귀**로 P(STAR), P(GALAXY), P(QSO)를 냅니다.
  - 학습: SDSS·DESI 분광 벤치마크의 train split만, 클래스 균형으로 학습합니다(`benchmark/fit_fusion_weights.py`).
  - **부호 제약**: 자기 클래스를 올리지 않는 키는 빼고 다시 학습합니다. 뺀 키는 문헌 가중치를 씁니다. 공선성 때문에 "Gaia 별 증거가 은하 쪽"으로 가는 것을 막습니다.
  - **결측 보강**: 일부 카탈로그만 있는 경우(Gaia만 있는 밝은 별 등)를 학습에 보강 샘플로 넣습니다.
  - **혼합 융합(2.25.0)**: 같은 키로 경사 부스팅 나무(`fusion_weights_gbm.npz`, 온도 보정)도 학습해, 증거 사이 상호작용(형태에 따라 색의 의미가 달라지는 것 등)을 잡습니다. 없는 증거는 0이 아니라 결측으로 다룹니다. 나무의 확률과 위 선형 모델의 확률을 기하평균(가중 0.5)합니다. 나무만 쓰면 드문 증거 조합(Gaia만 있는 어두운 별)에서 방향이 불안정했기 때문입니다. 학습 근거가 없는 키(SIMBAD, NED, 분광 등)는 어느 쪽이든 문헌 가중치로 더합니다.
  - **탐사 영역 표시자 제거(2.51.0)**: `xray_detected`, `radio_detected`, `wise_w2_w3_present`, `ps1_var_present`를 학습에서 뺐습니다. 이 값들은 천체 종류가 아니라 탐사가 그 하늘을 덮었는지를 말합니다(검토 6.15). 벤치마크 손해가 없었습니다(SDSS 97.99 → 97.99 %, DESI 90.12 → 90.33 %, 같은 조건 재학습 대비).
  - **단일 GBM 선택(2.51.0, `V2_COARSE_MODEL=gbm`, 기본은 끔)**: 측정량(Gaia 시차·고유운동 유의도, DSC, PS1·LS 색, 형태, WISE 색, PS1 산포)만 쓰는 경사 부스팅 하나로 융합 확률을 대신합니다(`Preprocess/coarse_gbm.py`). 분광·문헌 근거가 있는 천체는 융합을 그대로 씁니다. 하류(사전확률, 덮어쓰기, 기권)는 같습니다.
    - 벤치마크에서는 14개 경우(전체 자료 + 탐사 6가지 제거 × 2 세트) 모두 같거나 낫습니다(SDSS 98.84 %, p = 0.0003).
    - 실제 영역에서는 QSO 순도가 떨어져 기본값으로 하지 않았습니다(`WORK_REPORT_2026-11-11.md` 3.4절).
  - **선형 전용 키(2.26.0)**: X선(XRAY-001)·전파(RADIO-001) 키는 나무에 넣지 않고 선형 모델에만 둡니다. 이 탐사들은 하늘 일부만 덮어서(eRASS1 반쪽 하늘, LoTSS 북쪽), 대응체가 없다는 것이 천체 종류가 아니라 위치를 말하기 때문입니다. 나무의 결측 분기는 그 차이를 배워 버립니다.
- **결정적 운동**: 시차나 고유운동이 10σ 이상이고 품질이 좋으면 바로 STAR입니다(외부은하 천체는 움직이지 않음).
- **사전확률 층(2.52.0, `Preprocess/class_prior.py`)**: 융합 확률 P는 클래스 균형(각 1/3)으로 학습된 값입니다. 실제 하늘의 클래스 비율로 바꾸는 사전확률을 **결정 전에, 확률에 한 번** 곱합니다(Saerens et al. 2002 사전확률 이동: 새 사전확률 / 학습 사전확률을 곱하고 다시 정규화).
  - 위치: 국소 Gaia 밀도 ρ로 GALAXY·QSO에 min(1, 5,000/ρ)를 곱합니다(밀도를 잴 수 없으면 은위·마젤란 인자). 은하 수는 하늘에서 고르고 별 수는 국소 별 밀도를 따르기 때문입니다.
  - QSO 등급 사전확률(제곱근 완화, 2.40.0)과 반증(DESI WISE 기준, X선 별 쪽)은 QSO에만 곱합니다.
    - **알려진 불일치(2.59.0 점검):** QSO 등급 사전확률의 r > 22 칸(`PI_QSO` = 0.0011)은 실제 하늘 비율이 아닙니다. 분자는 22–23 한 등급의 문헌 밀도(110 deg⁻²)인데 분모는 r = 22부터 끝까지의 모든 천체라, 24–25 구간의 몫과 같고 깊은 COSMOS에서 잰 22–23(0.51–0.81 %)·23–24(0.23–0.33 %)보다 3–7배 낮습니다. 고친 변형 둘(COSMOS 측정 몫, 문헌 밀도)은 COSMOS2020 라벨을 고침 없이 3·5개 깨뜨리고 시험 ECE·NLL을 나쁘게 해 바꾸지 않았습니다. COSMOS2020 정답에는 QSO가 없어 QSO 쪽으로 확률을 옮기는 변경이 이길 수 없는 맹점이 있지만, Chandra 1형을 넣은 확장 정답에서도 ECE가 0.41 → 0.64·0.67 %로 나빠졌습니다(`WORK_REPORT_2026-11-23c.md` 6절). 어두운 QSO는 라벨이 아니라 후보 표시로 다룹니다.
  - **어두운 별:은하 비율**(LS r ≥ 20): COSMOS2020 정답(ACS 형태 + SED, Weaver et al. 2022)에서 우리가 검출한 천체의 별·은하 수를 0.5등급마다 셌습니다(`faint_class_prior_cosmos.csv`, 홀수 COSMOS 영역 5개, 15,949개). r = 24에서 별은 4 %입니다. 이 비율은 STAR와 GALAXY 사이에서만 확률을 옮기고 QSO 몫은 그대로 둡니다(계층형: QSO 대 비QSO는 QSO 사전확률이, 비QSO 안의 별 대 은하는 이 수 세기가 정함).
  - **r 미검출 (2.55.0):** 다른 밴드에서 검출됐지만 LS r 플럭스가 0 이하인 천체는 r 등급이 없어 이 비율이 적용되지 않았습니다. 이제 r 3σ 상한 등급(22.5 − 2.5 log₁₀(3/√ivar_r))에서 비율을 찾습니다. 측정 플럭스가 0 이하일 때 참 플럭스가 3σ를 넘을 확률은 0.2 % 미만입니다.
  - 2.51까지는 어두운 별:은하 사전확률을 결정 **뒤에** 라벨에만 적용해 확률과 라벨이 어긋났고(COSMOS 정답 28,194개 중 1,635개), 그 표(2.46.0)는 별을 겨냥한 영역에서 우리 라벨을 센 것이라 어두운 끝에서 별 쪽으로 치우쳤습니다(r = 25에서 별 58 %, COSMOS2020 정답은 9 %).
  - 덮어쓰기 규칙(2MASS, BGS, MYStIX, 희박 사전확률, 운동)이 정한 라벨은 그 규칙의 신뢰도를 받고, 나머지 클래스가 남은 확률을 비례로 나눕니다. 그래서 `p_*`는 늘 라벨과 맞고 `primary_confidence` = 라벨의 `p_*`입니다. `likelihood_*`는 증거와 사전확률만 쓴 값을 그대로 둡니다.
  - 측정(A/B `prior_layer_2_52`, 87개 영역 새로 수집, 시험 영역 13,857개; 수 세기에 쓰지 않은 짝수 COSMOS 영역과 세트 B 절반): 라벨 정확도 94.99 → **96.65 %**(고침 325, 망침 95, McNemar p = 1.6e-30), ECE 1.33 → **0.37 %**, NLL 0.242 → 0.098. 밝은 영역은 라벨이 같습니다. 대가는 COSMOS r > 23의 STAR 재현율입니다(81 → 65 %, 정밀도 47 → 64 %; 그 등급에서 별은 5 %).
  - 온도 보정을 더하는 것은 시험해 버렸습니다(ECE +0.04점, 구간 −0.18 – +0.21). 근거는 `LITERATURE_PRIOR_CALIBRATION.md`.
  - `V2_PRIOR_LAYER=legacy V2_FAINT_PRIOR=labels`로 2.51 방식을 재현합니다.
- **기권**:
  - 최대 확률이 임계값(보정 분할에서 각 세트 정확도 ≥ 92.5 %가 되는 가장 낮은 값, 하한 0.50, 현재 0.50) 미만이면 UNKNOWN입니다(Chow 1970 reject option).
  - 강한 증거끼리 충돌해도 UNKNOWN입니다.
- **문헌 표지 (2.54.0)**: 근거가 NED·SIMBAD의 문헌 종류뿐이면 그 종류를 라벨로 둡니다. 다만 상태는 `LITERATURE_LABEL`로 하고 확률(`primary_confidence`, `p_*`)은 비웁니다.
  - 이전에는 목록 표지의 사전 가중치가 그대로 확률이 되어 측정 없는 천체에 P ≈ 0.80이 붙었습니다. COSMOS 2′에서 2,361개였습니다.
  - NED·SIMBAD의 종류는 여러 문헌의 판정을 모은 것이라 보정된 분류기 출력이 아닙니다.
  - 근거 우도(`likelihood_*`)는 남깁니다.
- **측정치**(test split, 분광 정답):

  | 벤치마크 | 정확도(기권 = 오답) | 95 % 구간 | QSO 재현율 |
  |---|---:|---:|---:|
  | SDSS (n = 1,991) | 97.99 % | 97.28–98.52 % | 94.3 % |
  | DESI(어두운 천체, n = 962) | 90.33 % | 88.30–92.04 % | 75.9 % |
  | **SDSS 하늘 전체**(`benchmark/sdss_sky`, n = 9,999, 처음 보는 천체) | **93.79 %** | 93.24–94.30 %(하늘 칸 부트스트랩) | **84.1 %** |

  - **하늘 전체 SDSS 벤치마크**(2.51.3)는 등면적 768칸 중 261–355칸, 플레이트 1,957–2,533개, \|b\| < 20° 537개를 포함한다.
    - 위 두 벤치마크는 SDSS 플레이트 84개(은하 3,333개는 7개)에 몰려 있었다(클래스별 플레이트 수 별 51·은하 7·QSO 84를 더한 142는 겹치는 플레이트를 두 번 센 값; `benchmark/doc_claims/`). 이 벤치마크 기준으로 그 수치는 약 4점 높게 나왔다.
    - 어두운 끝(r > 21)은 88.0 %(QSO 재현율 71.6 %)다.
    - 앞으로 SDSS 쪽 대표 수치는 이 벤치마크로 적는다(`STATUS_2026-11-12.md` 2.3).

  2.51.0 값(Wilson 구간). 2.50.0은 97.94 / 90.02 %(`SCIENTIFIC_REVIEW_2026-11-11.md` 3.2절). DESI는 시험 분할만 센다. DESI 4,795개 중 2,911개는 융합 학습 분할이다. 이전 판의 97.99 / 92.62 %는 2.25.0 값이다. 2.40.0에서 실제 하늘 QSO 순도를 위해 벤치마크 정확도를 의도적으로 낮췄다. 두 벤치마크는 클래스 1:1:1 균형 표본이고 SDSS 은하는 플레이트 7개에서 왔다. 그래서 하늘 전체를 대표하지 않는다.

- 2.22.0부터 SDSS 벤치마크에도 Gaia DSC가 들어갑니다(이전에는 열 이름 차이로 빠져 있었음, 97.69 → 97.59 %). DSC를 넣고 융합을 다시 학습하면 SDSS 97.34 %·DESI 90.12 %로 더 나빠서 기존 가중치를 유지했습니다.
- **실제 영역**(DESI 분광 대조): 판정한 것의 정확도 96.8–100 %, 판정률 92.6–97.6 %.

### 어두운 QSO 후보 (2.58.0, `qso_options.faint_candidates`)

- **문제:** r > 22에서는 은하가 QSO보다 수백 배 많아(깊은 COSMOS 보정 영역에서 Chandra 1형이 전체의 0.95 %(22–23), 0.41 %(23–24)) 사후확률이 0.5를 넘기 어렵다. X선으로 고른 1형 AGN의 QSO 라벨 재현율은 r 22–23에서 0.19, 23–24에서 0.07이다(2.56.0 측정을 재현).
- **하는 일:** 1차 라벨은 그대로 두고, 라벨이 QSO가 아니며 22 ≤ LS r < 24이고 `p_qso` ≥ 0.1이면 `secondary_class = QSO`, `secondary_class_reason = FAINT_QSO_CANDIDATE`. 이미 `secondary_class`가 있는 행은 건드리지 않는다(2.46.0 `agn_host.py`의 이중 해석과 같은 구조). 정확도와 고신뢰 판정은 변하지 않는다.
- **문턱 0.1:** 보정 영역(홀수 deep_cosmos 5개)에서 후보(QSO 라벨 ∪ 표시)의 순도와 1형 재현율의 F1이 최대인 값. F1 곡선은 0.05–0.3에서 평평하다(0.42–0.44). `V2_FAINT_QSO_CANDIDATE`로 바꾸거나 `off`로 끈다.
- **작동점별 순도·재현율은 `WORK_REPORT_2026-11-23b.md` 표.** 2.58.0의 시험 영역(짝수 4개) T = 0.1: 후보 34개 중 1형 7개(순도 21 %), 재현율 33 %(라벨만 4.8 %). 이 시험 4개는 우연히 낮은 쪽이어서(2.60.2 확인), **문턱을 정하는 데 쓰지 않은 21개 영역(원래 시험 4 + 새 17)의 합**을 표시 수치로 쓴다: 순도 29/119 = 24 %(Wilson 18–33 %), 재현율 48 %(39–58 %; 라벨만 20 %). 순도는 **후보가 HST/ACS 영상이 덮은 곳에 있을 때만 센다**(COSMOS2020의 별·은하 등급이 ACS 영역에만 있어서, 영상 밖의 후보는 거짓으로 판정할 수 없다. 이 정의를 쓰지 않으면 새 영역의 순도가 0.357로 부풀려진다). 정의·근거·재현 명령은 `WORK_REPORT_2026-11-24.md` 3.2절과 `benchmark/DEEP_COSMOS_EXPANSION.md` 6.1절. 정답이 X선으로 고른 1형이라 순도는 하한이다.
- **표시(2.58.0 검토):** 후보는 분류가 아니라 실마리라, 앱의 "Also" 열에 회색 "QSO?"로 보이고 툴팁에 측정 순도(약 4개 중 1개, 21개 영역; 2.60.2에서 5개 중 1개에서 갱신)와 재현율이 적힙니다. 2.46.0 이중 해석(AGN 숙주)은 그대로 "QSO"/"GALAXY"입니다. 독립 영역 채점의 "이중 라벨 중 하나" 줄은 후보를 세지 않습니다(`score_independent_fields.py`).
- **고신뢰와의 관계 (2.59.0):** 후보로 표시된 천체에는 측광 고신뢰 GALAXY를 주지 않는다(분광 고신뢰는 유지). 깊은 COSMOS 9개 영역의 r > 22 정답 GALAXY(COSMOS2020 읽기 20,851개)에서 측광 고신뢰가 20,671 → 20,631개로 40개 줄고(은하 39, 별 1), 순도 0.9818은 그대로, 완전도는 0.9733 → 0.9715(−0.18 %p)이다. 확장 정답(Chandra 1형 포함)에서는 50개가 풀리며 그 20 %(10개)가 Chandra 1형이다.
- **채택하지 않은 것:** 어두운 사전확률에 QSO 몫을 넣는 방안(`V2_FAINT_QSO_SHARE=half`). 시험 영역에서 1형 라벨 재현율을 올리지만(3개 고침) 일반 은하를 같은 수만큼 깨뜨려 순효과가 0이고 ECE가 나빠져 기본으로 쓰지 않는다.

## 6. 세부 분류 (`Classifier/subclass.py`)

1차 클래스별로 다른 판정을 하고, 판정마다 근거 문장과 규칙별로 측정한 정밀도를 붙입니다.

**STAR**
- **분광형**(O–M), 다음 우선순위로 정합니다.
  1. SIMBAD MK형 / LAMOST·SDSS 분광 템플릿.
  2. Gaia 소광 보정 BP−RP + 온도를 Pecaut & Mamajek 왜성 계열에 대응.
     - 광도 계급 III이면 그 Teff를 거성 눈금(van Belle+2021 간섭계 표 8)으로 다시 분광형으로 바꿉니다(2.53.0). 거성은 같은 Teff에서 약 5 하위형 이른 형입니다.
     - GSP-Phot 소광이 없으면 SFD E(B−V) 중 별 앞쪽 몫만 씁니다. 먼지층은 sech² 모양, 태양 근처 척도 높이 188 pc입니다(Drimmel & Spergel 2001; 2.53.0, 이전에는 지수형 134 pc).
  3. PS1 i−z.
- **광도 계급**(V 왜성, IV 준거성, III 거성, VI 준왜성):
  - Gaia 시차로 구한 주계열 위 높이 ΔM.
    - 거성은 ΔM ≤ −3 또는 M_G < 4(Ruiz-Dern+2018).
    - 백색왜성 영역은 GF21 식 1.
  - 시차가 없으면 분광 log g(Ciardi+2011 경계, log g < 3.5).
  - GSP-Spec log g·[M/H]는 생산자 보정식(Recio-Blanco+2023)을 적용합니다.
- **속성 표지**:
  - 고유운동 속도로 두꺼운 원반·헤일로(Babusiaux+2018).
    - 얇은 원반(V_T < 40 km/s)은 2.53.0부터 표시하지 않습니다. 100 pc 안 별의 약 95 %가 얇은 원반이라 정보가 거의 없습니다.
  - RUWE 쌍성. AGB 별에는 쓰지 않습니다.
  - 근처 별, 고유운동 큰 별, 적색 거성단(red clump).
  - 적외선 초과, X선, 금속 결핍(분광 [Fe/H] < −1), 방출선.
- **AGB 화학형**: 탄소별(C) / 산소별(O, 규산염 먼지) / S형.
  - 근거 순서: SIMBAD·분광 → Suh 2021 → 측광 로지스틱 모형.
  - 측광 모형 입력: Wesenheit ΔW, Ks−W3, Gaia `is_cstar`(G_BP < 19일 때만).
  - 정확도 95.8 %.
  - 은하 중심 방향 저위도에서는 탄소 판정을 보류합니다.
  - 적색 거성단보다 어두우면(M_Ks > −1) AGB가 아닙니다.

**GALAXY**
- **활동성**, 다음 우선순위로 정합니다.
  1. SDSS 넓은 선.
  2. 방출선 WHAN(은퇴·수동) → BPT(Kewley/Kauffmann; Seyfert/LINER).
     - 2.53.0부터 Hα EW 오차를 씁니다. EW + 2σ < 3 Å일 때만 은퇴이고, 3 Å에서 2σ 안이면 판정하지 않습니다.
  3. SDSS 분류.
  4. SIMBAD 유형.
  5. WISE W1−W2 AGN.
  6. W2−W3 < 1.5 회전타원체(Jarrett+2017·2019 경계) / > 3.5 별 생성.
     - Jarrett의 별 생성 원반 경계는 3.0입니다. 3.0–3.5 사이는 SDSS train에서 62 %만 별 생성이라 우리가 3.5로 엄격하게 둡니다.
  7. GALEX NUV−r(> 5 적색 계열, 4–5 녹색 계곡).
  8. 어두운 은하: DESI ELG 색 상자(Raichoor+2023). 2.53.0부터 세 번째 색 조건 g−r < −1.2(r−z) + 1.6을 넣었습니다(DESI 은하 정밀도 0.951 → 0.958).
- **빛 분포**: Tractor DEV/EXP/Sérsic n ≥ 2.5, SDSS u−r ≥ 2.22.
- **속성 표지**:
  - 1형·2형 AGN, 왜소·밝은 은하(M_B).
  - 옆면·정면, 분광 z와 거리, 전파 AGN(L1.4 > 10²³ W/Hz).
  - X선, 섬유 구경이 핵만 덮는 경우.

**QSO**
- 전파 강도 R_i > 1(Ivezić+2002).
- 고적색편이(z ≥ 2.1).
- 광도 M_i(z = 0) < −22(Schneider+2010 DR7Q 기준; M_i(z = 0) = M_i(z = 2) + 0.596), X선.

**그 밖**
- 문헌 정보(SIMBAD 참고문헌 상위 3편, "from paper").
- **UNKNOWN 이유**: 예를 들어 "PS1 한 밴드만 있음", "GALAXY와 STAR 확률이 겹침".

## 7. 독립 축 (`Classifier/axes/`)

SIMBAD 유형은 SIMBAD `otypedef` 계층(`Classifier/reference/simbad_otypedef.csv`, `simbad_otypes.py`)을 따라 가장 구체적인 코드부터 위로 찾아 판정합니다(2.22.0). 예: `cC*`(고전 세페이드) → `Ce*`, `Mi*`(미라) → `AB*`(AGB), `BLL` → `Bla` → `QSO`. 후보 코드(`?`)는 판정에 쓰지 않습니다. 1차 분류의 SIMBAD 증거(SIMBAD-TYPE-001)도 같은 계층을 씁니다(QSO > AGN > 은하, `*` 아래는 별).

1차 클래스와 별개로, 천체의 다른 성질을 다섯 축에서 따로 판정합니다. 각 축은 근거가 없으면 UNKNOWN입니다.

| 축 | 클래스 | 주요 근거 |
|---|---|---|
| 물리 상태 | WD, HOT_SUBDWARF, ULTRACOOL_DWARF, RGB, AGB, RED_GIANT | Gaia HR 위치(GF21) + DSC. **백색왜성 위치**: 시차·색 오차를 반영해 GF21 식 1 선 아래일 확률이 0.75 이상일 때만 판정(2.53.0, 0.25 이하는 아님, 그 사이는 보류). **뜨거운 준왜성**: Culpan+2022 Gaia 색–절대등급 선택(−0.7 ≤ BP−RP ≤ 0.7, 시차 S/N > 5, \|C*\| < 0.6, 주계열 제거 다항식). **초저온 왜성**: Gaia ESP-UCD Teff < 2700 K, 품질 0·1(Sarro+2023). Suh 2021 AGB(광도 확인). SIMBAD(HS*, BD*, AB*). 광도 계급 III + Teff < 5500 K → RED_GIANT. FLAME 거성(1 ≤ M < 2 M☉, 나이 > 1.5 Gyr) |
| 변광 | RR_LYRAE, CEPHEID, MIRA, LPV, ECLIPSING, ROTATIONAL, ERUPTIVE, PULSATING, YSO, OTHER_VARIABLE | SIMBAD 유형(계층: cC*·WV* → 세페이드, TT*·Or* → YSO) → Gaia SOS(RR, 세페이드). ZTF 주기 변광성(g/r 진폭비 표시). Gaia LPV 반진폭 ≥ 0.6 mag이고 80 ≤ P < 1000 d → 미라. Gaia 변광 분류기 |
| 밀집성 | NS, PULSAR, PULSAR_CANDIDATE, XRB, COMPACT_COMPANION_CANDIDATE | ATNF, SIMBAD. 전파: TGSS–NVSS 스펙트럼 지수 ≤ −1.5이고 점광원(+유의한 편광) → 펄서 후보. 하늘 전체 사후확률(은하면·편광 우도비)이 확신도. Gaia 밀집 동반성 후보 |
| 외부은하 | GALAXY, AGN, QSO, BLAZAR | **블레이자**: Roma-BZCAT 5판 일치(수집기 `bzcat.py`, 유형 BL Lac/FSRQ/모은하 우세/불확실), SIMBAD Bla·BLL. Gaia 변광 AGN, 1차 분류 |
| 현상 | SN, PN, NOVA, MICROLENSING | HASH(T/L → PN, P → 가능, 모방체 제외). Acker PN 목록. ASAS-SN·Asiago 초신성 목록 일치(사건 시각과 관측 시각이 둘 다 있을 때만 1년 이후면 모은하로 보는데, 지금 수집기는 관측 시각을 주지 않아 목록 일치는 SN으로 남음). SIMBAD. Gaia |

**신뢰도** (`calibration/`, 2.51.0부터 열 이름 `{축}_reliability`, `_reliability_status`):
- 각 축 판정의 신뢰도는 그 규칙이 독립 정답(교차 검증)에서 보인 **실측 일치율**입니다.
- `_reliability_status`가 측정 표본을 말합니다.
  - `PRECISION_SKY_SAMPLE`: 하늘 무작위 표본에서 잰 정밀도.
  - `AGREEMENT_TARGET_SET`: 그 클래스만 모은 정답 세트 안의 일치율. 오염원이 없으므로 정밀도가 아니며, 실제 하늘에서는 더 낮을 수 있습니다(검토 6.3).
- 20행 이상일 때만 쓰고, Wilson 95 % 하한을 함께 둡니다.
- 점수가 있는 판정은 Platt 보정을 씁니다.
- **계수의 출처(2.61.9)**: `calibration/models.json`은 독립 정답 검증의 예측 파일에서 결정적으로 나오는 값이다(8개 봇 커밋에서 재적합이 커밋된 파일을 그대로 재현함). 이 계수는 `*_reliability` 출력 열에만 쓰이고 주 라벨·`high_confidence`에는 쓰이지 않는다. 교차 검증 워크플로는 더 이상 `models.json`을 자동 커밋하지 않는다. 재적합은 명시 실행(`refit_calibration`)이고, 결과는 `fitted_on`(정답 목록·예측 파일의 SHA-256, 실행 상태)과 함께 사람이 판 번호를 올려 커밋한다. 아카이브 오류가 있던 실행은 DEGRADED로 표시되고 수치를 덮어쓰지 않는다. 정답 목록은 `Classifier/truth/fixed`의 고정 파일이다(`Classifier/truth/README.md`).

교차 검증(무작위 독립 정답, 클래스당 250개):

| 축 | 클래스 | 정확 일치 |
|---|---|---:|
| 변광 | 미라 | 94.8 % |
| | 세페이드 | 93.2 % |
| | RR Lyrae | 82.4 % |
| | LPV | 63.6 % |
| 현상 | PN | 89.2 % |
| 물리 상태 | RGB(계열 일치) | 51.7 % |
| | AGB(계열 일치) | 42.4 % |

이름 기반 블라인드 검증은 9/9입니다.

## 8. 마무리 (`host_groups.py`, `designations.py`)

- **큰 은하 묶기**:
  - SGA 은하의 D26 타원 안에 있는 다른 검출(HII 영역, 핵, 조각)은 그 은하의 부분이 됩니다(identity / nucleus / component).
  - 예외는 독립 천체로 남깁니다: 유의한 운동(전경 별), 다른 적색편이(배경), 초신성.
- **이름**: SIMBAD → NED → 주요 카탈로그 순서로 사람이 읽는 이름을 붙입니다. 같은 이름이면 구분 표시를 답니다.

- **LS z 전용 검출 (2.55.0, `detection_quality.flag_ls_z_only`):** LS에만 있고 r을 측정했는데 검출되지 않았으며(flux_r ≤ 0, flux_ivar_r > 0) g·i에서도 S/N 3 미만인 z ≥ 20 최상위 천체는 `UNKNOWN`/`UNCONFIRMED`로 둡니다.
  - COSMOS 중심 6′에서 이런 천체 244개 중 9.0 %만 0.5″ 안에 COSMOS2020 천체가 있습니다. 우연 일치는 3.5 %이고, 같은 z의 r 검출 천체는 83.8 %입니다.
  - 그래서 대부분 잡음이나 다른 천체의 조각으로 봅니다. 2.54까지는 이들을 STAR로 냈습니다.

## 9. 앱 (`app/`)

- PySide6 GUI 구성:
  - 왼쪽: 검색 영역·데이터 출처·옵션.
  - 가운데: 결과 표(클래스·상태·검색 필터).
  - 오른쪽: 상세 패널(확률 막대, 증거, 세부 축, 외부 링크)·하늘 지도.
- 파이프라인은 별도 작업 프로세스로 돌아 GUI가 멈추지 않고, 취소할 수 있습니다.
- 실행 로그는 사용자별 **로그 파일 하나**에 쌓이고 View > Log 창에서 봅니다.
- 배포: PyInstaller 폴더 빌드(Windows/macOS/Linux)를 GitHub Release에 올립니다.
- **표시: 겉보기 색과 실제 스펙트럼(2.65.0; 표시 전용이고 분류 출력은 바이트 동일, 시험으로 고정)**:
  - 하늘 지도의 `Colour by`: 기본은 클래스 색. `Apparent colour (eye)`는 측광(Legacy Surveys → PS1 → SDSS, 쌍 S/N ≥ 5, 포화 없음; **Gaia는 결과표에 Gaia 플럭스·플럭스 오차 열이 있을 때만 쓰인다: ESA 경로의 결과에는 있고 VizieR 사본으로 수집한 결과에는 없어서 그때는 Gaia 대체가 작동하지 않고, LS에서 포화된 밝은 별은 색이 없는 속 빈 글리프가 된다**)에서 log f_λ를 PCHIP 보간해 CIE 1931 2° → sRGB로(휘도 고정 0.40, 색역 밖은 부분 탈채도). 색을 못 만들면 추측하지 않고 속 빈 점선 글리프. `enhanced`는 Legacy Surveys 뷰어의 g r z 척도. 소광 보정은 기본 꺼짐.
  - 이 색은 측광 4점에서 재구성한 **근사**다(합성 SED 폐쇄 ΔE*ab 중앙값이 JND 2.3을 넘는다; `app/LITERATURE_DISPLAY.md`, `WORK_REPORT_2026-12-01_display.md`).
  - `Spectrum` 탭: 천체를 고르면(검색 중에는 안 받는다) SDSS(SAS lite)·DESI DR1(SPARCL)·LAMOST DR5·Gaia XP(ARI TAP)의 실제 스펙트럼을 **한 번 클릭에 한 요청**, 같은 서비스에는 요청 사이 3 s 이상, 시간 제한 30 s, 배경 스레드로 받고 캐시한다(`V2_CACHE_DIR/spectra`, `V2_CACHE=0`이면 끔). 진공 파장 선 53개를 표시하되(Gaia XP에는 적색이동이 없어 별은 정지 파장의 "예상 위치" 점선만, 별이 아니면 선 없음; XP는 experimental) **실선과 S/N은 서베이 카탈로그의 적합 S/N ≥ 3일 때만**, 그 외와 흡수선은 점선 "expected position"이다(앱은 선을 검출·측정하지 않는다).

## 10. 한계 (알고 있는 것)

- **어두운 끝**:
  - 측정이 한 카탈로그·한 밴드뿐이면 UNKNOWN이 많습니다(COSMOS 3′에서 11 %).
  - 그 대부분은 SIMBAD/NED에만 있는 문헌 항목입니다.
- **RGB와 AGB 구분**: 성진학이나 정확한 광도 없이는 둘을 가를 수 없어 RED_GIANT로 묶습니다.
- **광도 계급 III인데 Teff가 없는 별(2.62.23, 스위치 `V2_GIANT_EVIDENCE=teff_colour_guarded`, 기본 꺼짐; `Classifier/axes/physical.py`)**: `RED_GIANT`은 광도 계급 III이고 Teff < 5500 K일 때만 나오는데 GSP-Phot이 없으면(정답 목록 453개의 약 절반) Teff가 없어 UNKNOWN(`STAR_LIKE_NO_VALIDATED_PHYSICAL_STATE`)이 됩니다: 생산 근거에 가까운 구성에서 남는 UNKNOWN 95개 중 82개(86 %)가 이 경우입니다. 변형은 Mucciarelli+2021(식 1·표 1; 거성 (BP−RP)₀ 0.33–1.81, σ 83 K)로 가림 보정된 색에서 Teff를 구합니다. 가림 보정이 없으면 가려진 뜨거운 별이 거성으로 읽히므로(보정 표본의 왜성 대조군 오염 0.51 % → 1.54 %) 색이 가림 보정되었거나 |b| ≥ 10°일 때만 씁니다(`teff_colour_guarded`; 오염 0.64 %, SFD E(B−V)를 붙이면 0.77 %). 보정 표본 RG 74.6 % → 81.6 %(가림 보정 없음) / 74.5 % → 86.7 %(E(B−V) 있음), 정답 목록(생산에 가까운 근거, 한 번) `RED_GIANT` 79.0 % → 92.1 %, `RED_GIANT`을 잃는 천체 0, `RGB`/`AGB` 라벨 0. 기본값은 바꾸지 않았습니다. 설명과 한계는 `WORK_REPORT_2026-11-30f.md`, 수치는 `benchmark/giants/results_2026-11-30/README.md`.
- **펄서 교차 검증 0.4 %**: 정답 세트가 쓰는 수집기 조합에 TGSS·NVSS 짝이 거의 없어서입니다. 별도 펄서 벤치마크의 재현율은 21.6 %입니다.
- **X선·전파 증거**: XRAY-001·RADIO-001은 1차 분류에 기여하지 않습니다(2.51.0 끄기 시험 0/0, +1/−0). 하늘 일부만 덮기 때문입니다.
- **1차 확률의 보정 범위**(2.52.0부터 `coarse_probability_calibrated` = True, 앱 표시 "P(class)"):
  - 보정을 잰 곳은 고은위 영역(COSMOS, 세트 B)입니다.
  - 어두운 별:은하 수 세기는 COSMOS(국소 Gaia 밀도 중앙값 약 3,200 /deg²)에서 왔습니다. 위치 사전확률은 밀도 5,000 /deg²부터 작동하므로, 그보다 별이 많은 영역(저은위, 성단)에서는 어두운 천체의 은하 몫이 최대 약 1.6배(5,000/3,200) 크게 잡힙니다.
  - 저은위·고밀도 영역의 r > 20 천체는 정답으로 검증되지 않았습니다.
  - **어두운 QSO 확률(2.58.0 측정):** 22 ≤ LS r < 24에서 `p_qso`는 과소 확신입니다. 깊은 COSMOS에서 X선으로 고른 1형 비율이 `p_qso` 평균보다 높습니다(0.05–0.1 구간 0.15 대 0.07, 0.1–0.2 구간 0.20 대 0.14, 0.3–0.5 구간 0.57 대 0.38). 정답이 하한이라 실제 차이는 더 큽니다. 2.52.0의 보정(ECE 0.37 %)은 이 구간의 QSO 확률에는 해당하지 않습니다. 어두운 QSO 후보 문턱 0.1은 실제 1형 비율로 약 15–20 %입니다.
  - 덮어쓰기 규칙이 정한 라벨의 확률은 규칙마다 정한 신뢰도입니다. 위 ECE는 그런 천체까지 포함해 잰 값입니다.
- **검증 세트**: 대표 수치는 개발에 쓴 자료(세트 A·B, COSMOS, 문헌 확정 천체, SDSS·DESI)에서 나옵니다. 잠근 시험 세트 C(`benchmark/LOCKED_TEST_SET_C.md`)는 판마다 한 번만 채점합니다.
