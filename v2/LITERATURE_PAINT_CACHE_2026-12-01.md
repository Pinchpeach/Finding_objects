# 하늘 지도 다시 그리기: 글리프 캐시 방식의 근거 (후보 PATCH, 2026-12-01)

평가 세션 결정(07:12): "클래스 모드도 1만 개에서 340–350 ms로 0.1 s를 넘는다. **글리프 스프라이트 캐시**를 후속 PATCH로 승인한다. 조건: 세 모드 모두 **RGBA SHA-256이 같아야 한다(픽셀 동일)**. 번갈아 여러 번 재서 중앙값을 내고, 확대·이동 중 다시 그리기 시간도 잰다. 점으로 바꾸는 세부 수준 단순화처럼 그림이 달라지는 방법은 하지 마라. 근거 문서에 Qt QPixmap 캐시 방식(QPixmapCache 또는 직접 캐시)과 고른 이유를 적어라."

## 1. 무엇이 느린가 (이 저장소에서 잰 것)
* 이전 측정(`benchmark/display_colour/results_container/redraw/`, 컨테이너의 소프트웨어 렌더링, 900 × 900): 5,000개 class 167–177 ms, eye 215–245 ms; 10,000개 class 342–350 ms, eye 459–479 ms. 색 칠하기를 한 번만 만드는 캐시(`_qcolours`)는 효과가 작았다(2.65.1).
* **프로파일(cProfile, 10,000개, class 모드, 프로파일러 오버헤드로 0.55 s)**: `qt_icons.draw` 본체 0.155 s(여기에 `QColor`·`QPen` 만들기가 들어 있다), `_star_path` 0.155 s(별 다각형을 삼각함수로 매번 만든다, 4,039회), PySide6의 enum 접근(`enum.__get__`) 22,139회, 그리고 **실제 그리기(C++) `drawEllipse` 0.073 + `drawPolygon` 0.038 + `setPen` 등 ≈ 0.13 s**. 곧 시간의 **약 70 %가 파이썬 쪽 준비**(객체 만들기·분기·삼각함수)이고 래스터는 약 25 %다. 그래서 "그림을 싸게 그리는" 방법이 아니라 "**같은 그림을 다시 준비하지 않는**" 방법이 겨냥점이다.

## 2. Qt 문서에서 읽은 것 (doc.qt.io/qt-6, 2026-12-01; 서브에이전트가 가져온 짧은 원문 인용)
**✔원문**
* `QPixmapCache` (qpixmapcache.html): "The initial cache limit is 10240 KB (10 MB)"; "The oldest pixmaps (least recently accessed in the cache) are deleted when more space is needed."; "The cache associates a pixmap with a user-provided string as a key, or with a QPixmapCache::Key that the cache generates."; "QPixmapCache contains no member data, only static functions to access the global pixmap cache."; **"QPixmapCache is only usable from the application's main thread. Access from other threads will be ignored and return failure."**
* `QPicture` (qpicture.html): "The QPicture class is a paint device that records and replays QPainter commands." 그리고 qpainter.html: **"The drawPicture() function is the only function that disregards all the painter's settings as QPicture has its own settings."**
* `QPainter`: "QPainter::Antialiasing indicates that the engine should antialias edges of primitives if possible."; "the QPainter::SmoothPixmapTransform indicates that the engine should use a smooth pixmap transformation algorithm."

**읽지 못한 것(✔원문 아님)**: qpainter.html은 `drawPixmap(QPointF, QPixmap)` 항목 앞에서 끊겨 읽혔다(서브에이전트 보고: 앞 부분 원문, 뒤 32,334자 미독). 그래서 **소수점 위치에 pixmap을 찍을 때 Qt가 어떻게 하는지는 문서로 확인하지 못했다**; `translate()`가 세계 변환에 합성되는 순서의 문서 문장과 `QTransform` 페이지도 읽지 못했다. 이 둘은 문서가 아니라 **실측(픽셀 비교)**으로 결정한다.

## 3. 후보와 고르는 기준
| 후보 | 내용 | 평가 |
|---|---|---|
| **A** QPixmap 스프라이트(직접 사전 캐시 또는 `QPixmapCache`) | 글리프를 한 번 `QPixmap`에 그려 두고 객체마다 `drawPixmap` | 안티앨리어싱된 도형은 **소수점 위치마다 다른 픽셀**이 된다. 정수 위치에 찍는 스프라이트는 원리적으로 직접 그리기와 다를 것이라 "픽셀 동일" 조건과 충돌할 가능성이 크다(**실측으로 확인한다**). `QPixmapCache`는 전역·문자열 키·메인 스레드 전용·10 MB 한도로 앱의 다른 아이콘과 자리를 다툰다. 직접 사전 캐시는 한도·제거 정책을 직접 가진다. |
| **B** 그리기 명령 기록·재생(채택 후보) | `draw`를 **기록용 painter**에 원점에서 한 번 돌려 명령 목록(펜, 붓, 다각형, 타원, 선, 경로, 변환)을 만든다. 같은 모양의 객체는 `translate(위치)` 뒤에 그 목록을 재생한다. 채움 색은 자리표시자로 두고 재생할 때 채운다 | **같은 painter, 같은 안티앨리어싱, 같은 래스터 경로**로 그리므로 원리적으로 직접 그리기와 같은 픽셀이다(덧셈은 교환적이라 `c + r cos a`와 `r cos a + c`가 같은 배정밀도 값이다). 도형 정의는 **`draw` 한 곳**에만 있어 기록본이 어긋날 수 없다. 시험이 기록본과 직접 그리기의 RGBA 해시를 비교한다. |
| **C** `QPicture` | Qt가 명령을 기록·재생 | `drawPicture`가 "painter의 설정을 모두 무시한다"(위 원문)고 해서 색·안티앨리어싱 상태가 우리 painter와 달라질 수 있고, 객체마다 다른 채움 색을 **자리표시자로** 넣을 수 없어(색이 명령에 박힌다) eye 모드에 못 쓴다. |
| **D** 상수 끌어올리기만 | enum·`QPen`·별 다각형을 모듈 상수로 | 안전하지만 이득이 작다(프로파일의 `draw` 본체 비중은 그대로). B가 막히면 대안. |

**고르는 기준(수치는 사전 등록에서 못 박는다)**: ① 모든 모드·상태에서 RGBA SHA-256 동일(필수), ② 1만 개 중앙값 개선, ③ 작은 프레임이 느려지지 않을 것, ④ 캐시 크기가 유계(종류 수에 비례), ⑤ 코드 한 곳에서 도형 정의.

## 4. 원형 시험에서 이미 본 것 (사전 등록 전에 본 것으로 공개)
스크래치의 원형(저장소에 없음): 13개 종류를 소수점 위치 무작위로 3,000개 그린 900 × 900 `QImage`(`ARGB32_Premultiplied`, 안티앨리어싱)를 직접 `draw`와 B(기록·재생)로 만들어 비교했다. **class: 픽셀 동일**(차이 0바이트) 228 → 82 ms; **속 빈 글리프: 동일** 238 → 143 ms; **eye(객체마다 다른 채움, 색별로 캐시 키를 만든 순진한 판)**: 동일하지만 **231 → 292 ms로 더 느림**(키마다 새로 기록하므로). 그래서 최종 설계는 **채움 색 자리표시자**다(색 변형은 `fill`, `fill` 알파 70, `fill`을 130으로 어둡게, `fill` 알파 170뿐이다: `draw`의 채움 파생은 이 넷이다). 위젯 수준(`SkyMap.grab()`)의 해시·시간은 아직 보지 않았다.

## 5. 측정 결과 (2026-12-01, 사전 등록 규칙으로 채점)
후보 **B(기록·재생)**가 사전 등록의 R1–R6을 모두 통과해 **채택**되었다: 81쌍의 RGBA SHA-256이 전부 같고(R1), 1만 개에서 켬/끔의 비가 class 0.534, eye 0.541, enhanced 0.577(R2), 200개에서도 0.58–0.60으로 느려지지 않았다(R3), 첫 그리기와 확대·이동도 통과(R4, R5), 캐시는 142개 항목(R6). **후보 A(QPixmap 스프라이트)**는 정수 위치 블릿이 배경 아닌 픽셀의 69.8 %를 바꿔 "픽셀 동일" 조건을 통과하지 못했다(§3의 예상대로; Qt 문서가 소수점 위치의 pixmap 처리를 말하지 않아 실측으로 확인했다). 이전 redraw 표와 같은 프레임에서 1만 개 class 351 → 147 ms, 5천 개 class 161 → 72 ms: **1만 개는 아직 0.1 s를 넘는다**. 표·예측 채점·한계: `benchmark/display_colour/results_container/paint_cache/README.md`; 이유와 대안: `WORK_REPORT_2026-12-01_paint_cache.md`.
