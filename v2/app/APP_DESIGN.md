# Finding Objects — standalone 앱 설계 초안 (2026-10-09)

사용자 허락을 받아 시작한 초안입니다. 목표는 PC(Windows/macOS/Linux)에서 v2 분류기를 GUI로 실행하는 것입니다.

## 1. 구조
Tkinter 초안(`backend.py`, `finding_objects_app.py`)은 2.19.1에서 삭제했습니다. Qt 앱(6절)이 기본이자 유일한 GUI입니다. 초안은 GUI 프로세스 안에서 파이프라인을 실행해 매번 단계 모듈을 다시 불러왔고, 배포 빌드에도 포함되지 않았습니다. git 이력에 남아 있습니다.
- **분류 로직은 v2 그대로 재사용**합니다(`v2/pipeline.py`). 앱은 감싸기만 하므로 분류기를 개선하면 앱에도 자동으로 반영됩니다.
- 작업 스레드는 Tk 위젯을 직접 건드리지 않고, 큐를 통해 메인 스레드로 결과를 넘깁니다(Tk는 스레드 안전하지 않음).

## 2. 기술 선택과 근거
| 항목 | 선택 | 이유 |
|---|---|---|
| GUI | Tkinter (ttk) | Python 표준 라이브러리라 추가 설치가 없습니다. Windows/macOS Python 배포판에 기본 포함되어 있습니다. 초안 단계의 의존성을 최소화하려는 선택입니다. |
| 대안 → 채택 | PySide6(Qt) | 하늘 지도, 상세 패널, 대용량 표를 위해 Qt 프론트엔드를 추가했습니다(6절). Tkinter 초안은 2.19.1에서 삭제했습니다. |
| 배포 | PyInstaller(one-folder) | 파이프라인이 단계를 파일 경로로 불러오므로 `v2/` 소스·모델·규칙표를 `<bundle>/_internal/v2`에 데이터로 묶고, 그 파일들이 쓰는 외부 패키지를 hidden import로 지정합니다(`app/packaging/finding_objects.spec`). |
| 네트워크 | 기존 수집기 그대로(아카이브당 300 s 제한) | 오프라인일 때는 "Raw catalog folder"로 미리 받은 데이터를 분류합니다. |

## 3. 현재 초안 기능
- RA/Dec/반경 입력 → 23개 아카이브 수집 → 분류. 또는 수집해 둔 폴더를 바로 분류
- 결과 표(object_id, catalogs, 판정, 확신도, 상태, p_star/p_galaxy/p_qso), 클래스 필터, 클래스별 개수
- 실행 로그, 오류 표시, CSV 내보내기, 판정 보류 임계값(min confidence) 조정

## 4. 다음 단계 (제안)
1. 단계별 진행률 표시(수집기별 완료, 1~7단계 시간) — pipeline에 콜백 훅 추가
2. 천체 상세 패널: 증거 목록(evidence_json), 확률 막대, 연관된 카탈로그 행
3. 하늘 지도(검출 위치 + 클래스 색) 및 Legacy Surveys 컷아웃 링크
4. 실행 취소 버튼, 최근 실행 목록, 설정 저장
5. PyInstaller 빌드 스크립트와 GitHub Actions에서 Windows/macOS 빌드 아티팩트 생성
6. 대상 이름 입력(SIMBAD 이름 해석, 예: "NGC 4522")

## 5. 실행
```
pip install -r v2/app/requirements.txt
python v2/app/qt_app.py
```

## 6. Qt(PySide6) 프론트엔드 (2026-10-09 추가, 기본 GUI)
```
v2/app/
  qt_app.py       MainWindow: 입력 패널 · 결과 표 · 상세/하늘지도 탭 · 로그 · 메뉴 · 설정 저장
  qt_models.py    pandas DataFrame 테이블 모델 + 정렬/필터 프록시(클래스·상태·검색어)
  qt_widgets.py   SkyMap(QPainter 접평면 산점도, 동쪽이 왼쪽) · DetailPanel(확률 막대·증거·세부 축·외부 링크)
  progress.py     파이프라인 로그 줄 → 진행률(수집기 23개 + 7단계), Qt 의존성 없음
  app_paths.py    v2 루트 경로(PyInstaller frozen 실행 대응)
  requirements.txt
  tests/test_app.py  offscreen GUI 테스트(QT_QPA_PLATFORM=offscreen)
```
- 파이프라인은 **QProcess 별도 프로세스**로 실행합니다(앱이 자기 자신을 `--pipeline` 모드로 다시 호출). GUI가 멈추지 않고, 취소는 프로세스 종료로 확실하게 처리되며, PyInstaller 단일 실행 파일에서도 그대로 동작합니다.
- 진행률은 수집기의 `[name] ok|empty|error|timeout` 줄과 `[pipeline] stage: s` 줄로 계산합니다. 실패한 아카이브는 완료 후 경고로 표시합니다.
- 대상 이름 해석(`SkyCoord.from_name`)은 QThreadPool에서 실행해 UI를 막지 않습니다.
- 4절의 제안 1–6번을 모두 구현했습니다(5번 PyInstaller 빌드는 7절).

실행:
```
pip install -r v2/app/requirements.txt
python v2/app/qt_app.py
```


## 7. 검색 영역 입력과 카탈로그 명칭 (2026-10-09)
- **Search area**:
  - **Centre** 칸에는 천체 이름이나 좌표를 넣습니다. 이름은 CDS Sesame으로 해석합니다(답하지 않으면 CfA, IDIA 미러, 2.74.1). 좌표는 십진 도(`188.4155 +9.1751`), `12:33:39.7 +09:10:30`, `12h33m39.7s +9d10m30s` 형식을 받으며, 네트워크 없이 바로 해석합니다.
  - RA/Dec는 직접 고칠 수 있습니다.
  - **Radius**는 단위(arcsec / arcmin / deg)를 고를 수 있습니다. 단위를 바꿔도 같은 각도가 유지됩니다.
  - 하늘 지도에 탐색 원(초록 점선)과 중심이 표시되고, 지도를 더블클릭하면 그 위치가 새 중심이 됩니다.
- **Data source**:
  - 아카이브 조회: 검색 영역으로 콘 검색을 합니다.
  - 수집된 폴더: "Keep only objects inside the search area"를 켜면 영역 안의 천체만 남깁니다(`pipeline.py --raw-dir ... --ra --dec --radius`).
- **이름**:
  - 내부 키 `object_id`(OBJ000001…)는 화면에 내보내지 않습니다. 대신 `v2/designations.py`가 실제 카탈로그 명칭을 붙입니다.
  - 우선순위: SIMBAD 주 식별자 → NED → SGA-2020 → Gaia DR3 → SDSS → Pan-STARRS1 → LS DR10 → 2MASS → AllWISE → …
  - 상세 패널의 "Catalog IDs"에는 연관된 모든 카탈로그 명칭이 나열됩니다.
  - 중심이 주어지면 `separation_arcmin`(중심까지 거리)이 추가되고, 결과는 거리순으로 정렬됩니다.

## 8. 큰 은하 통합 · 세부 분류 · 하늘 지도 아이콘/확대 (2026-10-09 밤)
- **큰 은하 통합** (`v2/host_groups.py`):
  - SGA-2020 D26 타원 안의 검출(HII 영역, 팔 조각, 핵 스펙트럼, SIMBAD/NED의 같은 은하 항목)을 SGA 은하의 '부분'으로 묶습니다(`parent_object_id`, `component_role` = identity/nucleus/component).
  - 다음은 독립 천체로 두고, 이유를 역할로 표시합니다: 전경 별(Gaia 시차·고유운동), 적색편이가 다른 천체(|cΔz| > 1500 km/s, 배경 퀘이사 등), 다른 SGA 은하, 초신성 같은 일시 천체.
  - 은하 본체(호스트)는 SIMBAD 이름과 적색편이, 핵 스펙트럼을 물려받습니다.
  - 표에서 부분은 기본으로 숨기고 "Show galaxy parts"로 펼칩니다.
  - NGC 4522 영역: 88개 항목이 10개 최상위 천체로 줄어듭니다. 본체 1개(부분 78개), 독립 판정 3개, 주변 SGA 은하 6개입니다.
- **세부 분류(2단계)** (`Classifier/subclass.py`, 근거·검증은 `Classifier/LITERATURE_SUBCLASS.md`):
  - 별: 분광형과 광도 계급(V/IV/III), 백색왜성, 탄소별, 격변변광성(CV).
  - 은하: 활동성(별 형성 / 스타버스트 / AGN / 비활동)과 광도 분포(초기형 / 원반).
  - 퀘이사: 전파 세기(Ivezić R_i), 고적색편이 여부, X선 검출, Seyfert·블레이자 유형.
  - 상세 패널에 판정 근거와, 그 규칙의 벤치마크 정밀도가 함께 표시됩니다.
- **아이콘** (`app/qt_icons.py`):
  - 별: 분광형 색의 별 모양. 거성은 크게 그리고 후광을 두르며, 백색왜성은 고리 모양입니다.
  - 은하: 활동성별 타원. 별 형성 은하는 나선팔, AGN은 밝은 핵, 큰 은하는 이중 외곽선으로 그립니다.
  - 퀘이사: 마름모. 전파가 센 경우 제트를, X선이 검출되면 표식을 붙입니다.
  - 미분류: 회색 원.
  - 표의 이름 칸과 범례에도 같은 아이콘을 씁니다.
- **하늘 지도 확대**:
  - 휠은 커서 위치를 기준으로 확대하고, 드래그는 이동, 우클릭·Home·Fit은 초기화입니다.
  - +/− 버튼, 축척 막대, 확대 배율 표시가 있습니다. 화면 안 천체가 40개 이하이면 이름을 표시합니다.
  - 큰 은하는 실제 D26 타원(크기·방위각·축비)을 함께 그립니다.

## 7. 배포 빌드 (2.10.1)
```
pip install -r v2/app/requirements.txt -r v2/app/packaging/requirements-build.txt
pyinstaller v2/app/packaging/finding_objects.spec --noconfirm
python v2/app/packaging/smoke_test.py dist/FindingObjects/FindingObjects   # Windows: ...FindingObjects.exe
```
- 결과: `dist/FindingObjects/` 폴더(실행 파일 + `_internal/`). 폴더째 복사하면 Python 설치 없이 실행됩니다.
- GitHub Actions `Build desktop app`이 Windows·macOS·Linux에서 빌드하고, 오프라인 스모크 테스트(번들 실행 파일의 `--pipeline` 결과 = 소스 실행 결과, 표준 출력에 진행 줄)를 통과한 것만 아티팩트로 올립니다.
- 실행 조건(2.65.1, 사용자 결정 2026-11-30): `Build desktop app`은 **수동 실행(workflow_dispatch) 또는 `v*` 태그 push에서만** 돕니다. main 병합이나 가지 push로는 돌지 않습니다. 배포 전에는 병합한 main(또는 확인할 가지)에서 `release=false`로 한 번 수동 실행해 세 OS 빌드와 오프라인 스모크를 확인하고, 이어서 `release=true`로 게시합니다. 같은 ref의 실행은 동시 실행 그룹이 진행 중인 것을 취소하므로 한 번에 하나만 돌립니다. 앱의 소스 시험은 PR마다 `unit-tests.yml`에서 계속 돕니다.
- 창 모드(콘솔 없음) 빌드는 표준 출력이 없는 상태로 시작합니다. 작업자 모드는 상속된 표준 핸들을 다시 열어 GUI가 진행률을 읽을 수 있게 합니다(`qt_app._worker_stdio`).
- 학습·검증 전용 패키지(scikit-learn, joblib)와 `benchmark/`, `rawdata/`는 묶지 않습니다.
- 빌드 환경에 pytest가 있으면 PyInstaller의 astropy 훅이 실패합니다(astropy의 시각화 하위 모듈이 pytest로 matplotlib을 건너뜀). 실행에 필요한 패키지만 있는 깨끗한 환경에서 빌드합니다.


## 로그 (2.21.0)
메인 화면에는 로그 패널이 없습니다. 실행 출력은 사용자별 로그 파일 하나(`app_log.py`)에 시간과 함께 계속 쌓입니다. View > Log(Ctrl+L) 또는 Log 버튼으로 별도 창에서 실시간으로 봅니다. 파일이 없으면 새로 만들고, 5 MB를 넘으면 최근 2 MB만 남깁니다.

## 북마크 페이지 (2.23.0)
- 창 위쪽 탭으로 **Classifier**(기존 화면)와 **Bookmarks**(별도 페이지)를 오갑니다. Ctrl+B로 북마크 페이지를 엽니다.
- 북마크 추가·해제: 표에서 천체를 고르고 Ctrl+D, 상세 패널의 ☆ Bookmark 버튼, 표 오른쪽 클릭 메뉴. 이미 있으면 해제합니다.
- 북마크는 천체의 **스냅숏**(이름, 위치, 1차·세부 분류, 각 축의 판정, 결과 파일 경로)과 메모를 저장합니다. 결과 폴더를 지워도 페이지에 남습니다.
- 같은 천체 판단: 이름이 같으면 같은 천체. 이름이 없으면 1″ 안의 위치. 다시 추가하면 분류를 새 결과로 갱신하고 메모·날짜는 유지합니다.
- 페이지에서 할 수 있는 것: 검색(이름·분류·메모), 메모 편집(입력이 멈추면 0.4초 뒤 저장), **Open in results**(원래 결과 파일을 열고 그 천체를 선택; 숨겨진 은하 조각이면 표시를 켬), **Search here**(그 위치를 새 검색의 중심으로), 좌표 복사, 삭제, CSV 내보내기.
- 저장 위치(사용자당 파일 하나): Windows `%LOCALAPPDATA%\FindingObjects\bookmarks.json`, macOS `~/Library/Application Support/FindingObjects/`, Linux `~/.local/share/finding_objects/`. `FINDING_OBJECTS_BOOKMARKS`로 바꿀 수 있습니다.
- 설계 이유: 임시 파일에 쓴 뒤 교체해 저장 중 종료돼도 파일이 깨지지 않습니다. 읽을 수 없는 파일은 `*.corrupt`로 남기고 빈 목록으로 시작합니다(앱이 멈추지 않게). JSON은 사람이 읽고 옮기기 쉬우며, 북마크 수(수백 개)에서는 매 변경마다 전체를 다시 써도 1 ms 수준입니다. 저장소(`bookmarks.py`)는 Qt를 쓰지 않아 GUI 없이 시험합니다.

## "Also" 열의 이름 (X선 AGN 추가, 2.72.0; 표시 전용, 결과 파일은 그대로)
| `secondary_class_reason` | 보이는 이름 | 색 |
|---|---|---|
| `QSO_RESOLVED_HOST` | GALAXY | 은하 |
| `GALAXY_WISE_AGN` | QSO | 퀘이사 |
| `LOWLAT_QSO_HELD` | QSO | 퀘이사 |
| `FAINT_QSO_CANDIDATE` | QSO? | 회색(후보) |
| `GALAXY_XRAY_AGN`(`V2_AGN_HOST=xray`일 때만) | X-ray AGN | 분홍(AGN 은하 아이콘의 색) |

- X선 AGN은 파일에 `QSO`로 저장되지만, 확인한 70개 중 57개가 퀘이사 광도에 못 미쳐 "QSO"로 보이면 오해를 부른다. 이름에 근거(X-ray)를 넣어, 분광으로 확인한 AGN과도 구분한다.
- 툴팁에 규칙, 측정치(63/70), 한계를 적는다. 시험이 이 수치를 기록된 측정 파일 및 `agn_host.py`의 문턱과 맞춰 본다.
- 열은 **보이는 이름으로 정렬**한다(전에는 "QSO"와 "QSO?"가 섞였다). 너비는 모든 이름이 들어가게 잡는다(Qt는 앞의 1,000행만 재므로 뒤쪽의 "GALAXY"가 잘렸다).

## 천체 찾기 창 (2.73.0)
메인 창의 **Find objects…** 버튼이나 File > Find objects…(Ctrl+F)로 연다. 찾기 → 정렬 → CSV 저장을 한 번에 한다.

| 칸 | 넣는 것 |
|---|---|
| 1. Where to look | 메인 창에 보이는 결과, 또는 하늘 검색 대상(한 줄에 하나: 이름이나 좌표)과 반경 |
| 2. What to find | 조건 한 줄. 예: `QSO, r < 21, P(QSO) > 0.9` |
| 3. Datasets | CSV에 열을 넣을 카탈로그. 이름·위치·분류·확률·등급·물어본 값은 항상 저장된다 |
| 4. Sort and save | 정렬 기준과 방향, 저장 폴더(파일 이름은 조건과 시각으로 만든다) |

- **조건**(`app/find_objects.py`): 쉼표·줄바꿈·`and`로 나누고 모두 만족해야 한다.
  - 분류 단어(`QSO or GALAXY`), 비교(`r < 21`), 범위(`18 < r < 21`, `redshift 0.5 .. 1.5`), 색(`W1-W2 > 0.8`), 세부 분류의 글(`white dwarf`), 결과표의 모든 열(`gaia_dr3__ruwe < 1.4`).
  - 입력 아래에 해석한 뜻과 찾은 수가 바로 나온다. 모르는 이름은 비슷한 이름을 알려 준다.
  - `z`는 적색편이와 z 밴드 둘 다일 수 있어 거부하고 `redshift`나 `zmag`로 쓰게 한다. `G`는 Gaia, `g`는 g 밴드다.
- **값이 없는 천체**: 찾은 것에는 넣지 않지만 "cannot be judged"로 수를 보여 준다. 어두운 천체는 대부분 분광 적색편이가 없어서, 말없이 빠지면 "없다"로 읽힌다.
- **등급 체계**: 광학·자외선은 AB, J·H·K와 W1–W4는 카탈로그의 Vega다. 논문의 조건이 Vega로 쓰였기 때문이다(W1−W2 ≥ 0.8, Stern et al. 2012; AB로는 0.16). 창에 체계를 함께 적는다. 오차가 빈 AllWISE·2MASS 등급은 상한값이라 "값 없음"이다.
- **여러 대상**: 메인 창의 검색을 차례로 쓴다(같은 설정). 이름은 검색 전에 모두 확인한다. 실패한 대상과 답하지 않은 아카이브는 결과에 적는다. 겹친 영역의 천체는 한 번만 넣는다. 대상마다의 전체 결과는 저장 폴더의 `searches/`에 남는다.
- **취소**하면 남은 대상도 멈추고 파일을 쓰지 않는다. 있는 파일은 덮어쓰지 않는다.
- 목록의 천체를 더블클릭하면 메인 창에서 그 결과를 열고 천체를 고른다.
- 하늘 전체를 조건만으로 찾는 기능은 없다. 외부 목록에 큰 질의가 필요해 따로 설계한다.

## 다른 프로그램이 부르는 명령 (2.74.0)
`v2/find.py`, 배포 앱에서는 `FindingObjects` 옆의 `find-objects`(Windows는 `find-objects.exe`). 쓰는 법은 `v2/COMMAND_LINE.md`, 설계 이유는 `v2/WORK_REPORT_2026-12-31.md`.
- 조건 해석, 찾기, 정렬, 저장하는 열은 천체 찾기 창과 같은 코드(`find_objects.py`)다. 창 없이 쓰는 부분을 `positions.py`(좌표와 이름)와 `results_file.py`(결과 읽기)로 옮겼고, 창도 이것을 쓴다.
- 창이 없는 별도 실행 파일이다. Windows에서 창 프로그램은 명령 창에 글을 쓰지 못하고 셸이 끝나기를 기다리지 않기 때문이다. 라이브러리(`_internal`)는 앱과 함께 쓴다.

## 겉보기 색과 실제 스펙트럼 (2.65.0; 표시 전용, 분류 출력은 바이트 동일)
- **하늘 지도 `Colour by`**: 기본은 클래스 색. `Apparent colour (eye)`는 천체의 측광에서 CIE 1931 → sRGB로 만든 색(밝기는 무시, 색만), `Apparent colour (enhanced)`는 Legacy Surveys 뷰어의 g r z 합성. 색을 못 만들면 추측하지 않고 속 빈 점선 글리프. 소광 보정은 기본 꺼짐.
- **정확도(도움말과 README에도 적음)**: 필터 측광 4점으로 만든 **근사 색**이다. 별의 전형적인 오차는 ΔE*ab ≈ 3(겨우 보이는 정도), M형 별(≈ 8)과 은하(≈ 10)는 더 크다. 이 수치는 **클라우드 컨테이너에서** SDSS 스펙트럼의 색과 비교해 쟀다(별 257개 중앙값 2.79, M형 8.45, 은하 9.59; `benchmark/display_colour/results_container/README.md`). GitHub 러너의 재현 실행(검토 세션)에서 같은 값이 나왔다(M0·M1·M4가 컨테이너와 같다; `benchmark/display_colour/results_actions/README.md`).
- **측광의 출처와 한계**: Legacy Surveys → Pan-STARRS1 → SDSS(쌍 S/N ≥ 5, 포화 없음). **Gaia는 색에 쓰지 않는다**(`GAIA_FALLBACK = False`, 아래 결정 2). 이하 Gaia가 켜져 있을 때의 조건과 근거다: Gaia는 결과표에 Gaia 플럭스와 플럭스 오차 열이 있을 때만 쓰인다(S/N을 거기서 구한다): ESA 아카이브(TAP) 경로의 결과에는 있고(Gaia 열 77개; Gaia 대응이 있는 커밋된 참조 표 87개 모두), VizieR 사본으로 수집한 결과에는 없다(`gaia_base_query_status = vizier_fallback`, Gaia 열 68개: 수집기의 VizieR 매핑이 플럭스 6열과 `bp_g`·`g_rp`·`rv_nb_transits`를 옮기지 않아 열이 **비어 있는 게 아니라 없다**; 참조 표 중 이런 것은 `GALAXY_ELLIPTICAL_J090259.20+061944.65` 하나, 나머지 11개는 영역에 Gaia 천체가 없다. 실사용 세 영역의 저장된 Gaia 원자료도 그런 경우). 그런 결과에서는 Gaia 대체가 한 번도 작동하지 않으므로, LS에서 포화된 밝은 별은 **색이 없는 속 빈 글리프**가 될 수 있다. **ESA 아카이브가 내려가 있는 동안에는 모든 영역이 이 경우다**(세트 C 60개 영역이 모두 VizieR 사본 경로였다): 지금 실제로 돌리면 대체는 보통 작동하지 않는다. 시험이 이 차이를 고정한다. "Gaia 색 대체"(결과표에 있는 등급·`phot_bp_rp_excess_factor`·`bp_rp`로 Riello et al. 2021의 C* 기준, 스위치 `object_colour.GAIA_CSTAR_GATE`)는 사전 등록대로 측정했고(LS 포화 별 142개, SDSS 스펙트럼 색과 비교) **채택하지 않았다**: ΔE 중앙값은 4.94이나 p90이 10.16으로 선(10)에 못 닿았다. 스위치는 기본 꺼짐이다(`benchmark/display_colour/results_container/gaia_colour/README.md`). **결정(2026-12-01, 사전 등록 `PREREG_GAIA_ARMS`, 독립 표본 `sdss_sky`의 LS 포화 별 117개, 스펙트럼 100개): LS에서 포화된 별에는 Gaia 색을 쓰지 않는다**(속 빈 글리프). Gaia 색은 지금 방식(플럭스 S/N)에서 ΔE 중앙값 8.2·p90 12.7, 거기에 |C*| < 3σ를 더해도(팔 B) 7.7·12.2로 기준(중앙값 ≤ 5, p90 ≤ 10)에 크게 못 미쳤다(`benchmark/display_colour/results_container/gaia_arms/README.md`). **첫 연구(p90 10.5)가 더 낙관적이었던 까닭**: 그 표본(세트 B)은 뜨거운 별(O/B/A)이 25 %였고(ΔE 3.4), 이번 표본은 K/M/L이 35 %다(ΔE 10.6). 이 결정 1은 **포화 별에만** 해당했다(`GAIA_FOR_SATURATED = False`). **결정 2(2026-12-01, 사전 등록 `PREREG_GAIA_NONSAT`, 평가 세션 규칙: 중앙값 ≤ 5 그리고 p90 ≤ 10이면 유지, 아니면 어디서나 끔): Gaia 색은 어디서도 쓰지 않는다**(`GAIA_FALLBACK = False`). 다른 시스템이 못 덮는 포화 아닌 별(`sdss_sky` 25개 + 세트 B 34개 중 스펙트럼 56개)에서 ΔE 중앙값 **15.1**·p90 **42.9**였다(`benchmark/display_colour/results_container/gaia_nonsat/README.md`): 초저온 왜성(M6–M9·L)은 Gaia 색이 (255, 139, ~50)으로 포화해 ΔE 30–70, 밝은 F/G/K 별은 11–32. **한계 두 가지**: 표본은 대리(proxy)다 — SDSS 측광 표가 벤치마크에 없어 앱이 SDSS로 칠했을 별이 섞여 있고, G < 14가 24 %·K/M/L이 68 %인데 앱이 실제로 Gaia로 칠하는 참조 표의 280개는 G 중앙값 18.8·BP−RP 중앙값 1.71이다. 또 실패가 초저온 왜성만의 문제가 아니라(BP−RP 1–2에서도 중앙값 16.2) BP−RP 구간으로 일부만 살리는 규칙은 이 표본에서 끌어낼 수 없다. **그 280개 자체의 ΔE는 재지 않았다.** `GAIA_FALLBACK = True` 한 줄로 되돌린다(Gaia 코드는 그대로 둔다). 이 결정으로 지금까지 Gaia 색이 칠하던 천체는 속 빈 글리프가 된다.
- **지금(2026-12-01) 상태**: ESA Gaia 아카이브가 점검 중이라 새 검색의 Gaia는 VizieR 사본 경로로 수집된다. 그래서 **지금 새로 검색한 결과에서는 Gaia 색 대체가 사실상 작동하지 않는다**(ESA 경로로 수집된 예전 결과에서만 작동; 병합 검토 때 더함).
- **하늘 지도 다시 그리기(글리프 캐시, 기본 켜짐)**: 글리프를 종류별로 **한 번만 기록**(`qt_icons.compile_glyph`: `draw`를 기록용 painter에 원점에서 돌려 명령 목록을 만든다)하고 객체마다 `translate(위치)` 뒤에 재생한다(`SkyMap.GLYPH_CACHE`, 끄면 예전처럼 하나씩 그린다). 도형 정의는 `draw` 한 곳이고, 객체마다 다른 채움 색은 자리표시자로 채운다. **그림은 픽셀 동일**(81쌍의 RGBA SHA-256이 모두 같다; 시험이 직접 그리기와 비교). 컨테이너(소프트웨어 렌더링)에서 이전 표와 같은 프레임으로 1만 개 class 351 → 147 ms, eye 434 → 220 ms, 5천 개 class 161 → 72 ms: **1만 개는 아직 0.1 s를 넘는다**(남은 시간은 C++ 래스터). QPixmap 스프라이트는 정수 위치에 찍어 소수점 위치의 안티앨리어싱이 달라지므로(배경 아닌 픽셀의 70 % 차이) 쓰지 않았다. 근거 `LITERATURE_PAINT_CACHE_2026-12-01.md`, 결과 `benchmark/display_colour/results_container/paint_cache/README.md`.
- **`Spectrum` 탭**: 천체를 고르면(검색 중에는 받지 않는다) SDSS·DESI DR1·LAMOST·Gaia XP의 실제 스펙트럼을 한 번 클릭에 한 요청으로 받는다(같은 서비스 요청 사이 ≥ 3 s, 시간 제한 30 s, 배경 스레드, 캐시). 진공 파장 선을 표시하되 **실선과 S/N은 서베이 카탈로그의 적합 S/N ≥ 3일 때만**, 그 외와 흡수선은 점선 "expected position"이다. Gaia XP는 experimental이고 실패하면 그 순간 아카이브의 `has_xp_sampled`로 이유를 말한다. 원 표본의 Gaia XP 성공률은 17/20으로 미달이었다(XP가 발행되지 않은 천체가 섞인 표본). `has_xp_sampled = 1`인 새 표본 20개의 재시험(사전 등록 ADDENDUM 2, 러너)은 20/20으로 통과했다.
- **Gaia XP의 선**: XP에는 적색이동이 없다. 별이면 정지 파장의 예상 위치(점선)만 그린다(시선속도 100 km/s가 600 nm의 선을 0.2 nm 옮기는데 XP 표본 간격은 2 nm다): 메모는 "low resolution (2 nm sampling): expected positions only, not detections". 별이 아니면 선을 그리지 않고 "no redshift: no lines are marked".

