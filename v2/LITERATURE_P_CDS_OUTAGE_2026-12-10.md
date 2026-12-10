# 조사 요청 P — CDS/VizieR 장애 공지 원문, 미러 상태, 대체 출처 (E7b 수집 진단용)

- 확인 시각: 2026-12-10 21:32Z (컨테이너 시계 기준). 각 항목에 확인 방법 표기.
- 요청: session_01UbDfvS7vj8Hhsyu6ABnmp3 (조사 P, 수집 일정과 연결, 급함)
- 표기: ✔원문 (직접 받은 공식 페이지 텍스트) / 2차 (검색 요약, 포럼, GitHub 이슈 — 원문 미열람) / 미확인 / ✗문서 없음

## 0. 요약

- **공식 공지 확인 ✔**: CDS 지원 페이지 "Momentarily unavailable services" 공지 (Last updated December 7, 2026)는 "CDS is experiencing a cybersecurity incident within its network of servers located in Strasbourg … taking some systems offline … access to SIMBAD, VizieR, Aladin image surveys, X-Match and other services hosted on our main site cds.unistra.fr is currently degraded."
- **VizieR 전용 CDS 페이지 ✔**: "Last updated November 09, 2026" — 같은 사고 문구. 즉 공지 시작은 2026-11-09로 보임 (VizieR 페이지 갱신일 기준; 사고 시작일 자체는 미확인).
- **복구 예정 시점 ✗**: 공지에 복구 날짜 없음. "restore full access … as soon as possible"만 있음.
- **"2026-11 초부터 보안 사고" 주장 판정**: 보안 사고 자체와 11월 갱신은 ✔. "11월 초"의 정확한 시작일은 VizieR 공지 갱신일 (11-09) 기준이라 ✔, 다만 "사고 발생일" 자체는 미확인. 다른 2차 출처의 10-28/29 날짜는 미확인.
- **PHP 보안 패치 원인 설명**: 2차 (GitHub 이슈), 공식 공지에 없음 → 미확인.
- **미러 동작 ✔ (CDS 자체 안내)**: VizieR 미러 — IDIA (vizier.idia.ac.za), CfA Harvard (vizier.cfa.harvard.edu), NAOJ (vizier.nao.ac.jp), China-VO (vizier.china-vo.org). SIMBAD 미러 — CfA (simbad.cfa.harvard.edu, **데이터 적재 기준 2026-10-14까지**), IDIA (simbad.idia.ac.za). 대형 카탈로그 (예: Gaia DR3 I/355)는 모든 미러에 있지 않음.
- **미러 갱신 여부 미확인**: 미러 공지는 "질의 가능"만 말하고 데이터 갱신 여부는 말하지 않음.

## 1. CDS 공식 공지 (✔원문)

출처: CDS 지원 페이지 (https://cds.u-strasbg.fr/ 및 https://cds.unistra.fr/ 에서 받은 문서의 공지 텍스트. 같은 텍스트, 확인 2026-12-10 21:32Z).

- ✔ "Last updated December 7, 2026"
- ✔ "CDS is experiencing a cybersecurity incident within its network of servers located in Strasbourg. Our teams are taking steps to assess and mitigate the issue. This includes taking some systems offline to help protect them."
- ✔ "access to SIMBAD, VizieR, Aladin image surveys, X-Match and other services hosted on our main site cds.unistra.fr is currently degraded."
- ✔ "Momentarily unavailable services. Some services are unfortunately currently unavailable. These include: The CDS portal X-Match service … Uploading your tables to VizieR. Updates and Annotations to SIMBAD. HATS data products … The VizieR publishing registry."
- ✔ 복구 현황: "As of November 27 2026, access to key Aladin services have been restored." HiPS 전체 (alasky.cds.unistra.fr), MocServer, HiPS2FITS 복구. "The personal storage space has not been restored at this time." CDS Portal 축소판 (SIMBAD·VizieR·Aladin 이름/위치 검색) 제공.
- ✔ 연락처: cds-question@unistra.fr

VizieR 전용 CDS 페이지 (https://vizier.cds.unistra.fr/ , 확인 2026-12-10 21:32Z):
- ✔ "Last updated November 09, 2026" — 같은 사고 문구 ("access to SIMBAD, VizieR, Aladin image surveys, X-Match … degraded").
- ✔ astroquery 설정 안내 (vizier_server = vizier.cfa.harvard.edu 등).

## 2. 미러 상태 (✔원문 = CDS 및 미러 자기 안내 / 해석 = 이 컨테이너 접속 결과)

| 서비스 | 미러 | 공식 안내 (✔) | 이 컨테이너 접속 (21:32Z) |
|---|---|---|---|
| VizieR | IDIA (South Africa) vizier.idia.ac.za | CDS 목록에 있음 | 접속 실패 (000) — 해석: 이 컨테이너 네트워크 문제일 수 있음 |
| VizieR | CfA Harvard vizier.cfa.harvard.edu | CDS 목록 + 자체 페이지 "CDS outage … use the CDS mirrors" 문구 | 200 (홈 페이지 로드) |
| VizieR | NAOJ vizier.nao.ac.jp | CDS 목록에 있음 | 접속 실패 (000) |
| VizieR | China-VO vizier.china-vo.org | CDS 목록에 있음 | 접속 실패 (000) |
| VizieR | CDS vizier.cds.unistra.fr | 주 서버, 공지 상태 | 홈 200, `/viz-bin/VizieR` 404 |
| SIMBAD | CfA simbad.cfa.harvard.edu | "데이터 2026-10-14까지 적재" ✔ | 미확인 (접속 점검 안 함) |
| SIMBAD | IDIA simbad.idia.ac.za | CDS 목록에 있음 | 미확인 |
| Sesame | IDIA, CfA | CDS 목록에 있음 | 미확인 |

- ✔ CfA VizieR 페이지 원문: "CDS outage In the meanwhile, we invite users to use the CDS mirrors … IDIA, South Africa … CfA, Harvard …". 미러 안내 시점은 표기 없음.
- 2차: 개발자 GitHub 이슈에 "CfA VizieR, IDIA 응답 중" 보고 있음 — 미확인 (원문 미열람). 같은 이슈에서 CfA SIMBAD 미러 페이지의 VizieR 링크가 실패한다는 보고 — 2차.
- **미확인**: 미러가 본원 장애 중에 데이터를 갱신하는지 (CDS도 미러도 명시하지 않음).

## 3. astroquery (✔원문: 문서 페이지 / 2차: 검색 요약)

- ✔ VizieR 문서 (https://astroquery.readthedocs.io/en/latest/vizier/vizier.html, 확인 21:32Z): "VizieR is served from several mirrors, listed in astroquery.vizier.conf.servers_list. Choose one with Vizier(vizier_server=...), or let astroquery pick the fastest one by sending a short (1 s timeout) HEAD request to each mirror." — 기본 목록 첫 항목 `vizier.cds.unistra.fr`, 그다음 `vizier.cfa.harvard.edu`, `vizier.nao.ac.jp`.
- ✔ 예시: `Vizier(find_mirror=True)` — 장애 시 살아 있는 미러를 자동 선택하는 옵션 (문서 원문에 존재). 실제 CDS 장애 중 동작 여부는 미확인.
- ✔ astroquery 변경 로그 (https://astroquery.readthedocs.io/en/latest/changelog.html): 0.4.12 (2026-11-30) 릴리스 존재. vizier 항목: "New find_mirror … used at startup with Vizier(find_mirror=True) … mirror can be chosen at startup with Vizier(vizier_server=...), and the available mirrors are listed in conf.servers_list" (#3701).
- ✔ 같은 로그: ipac.irsa 모듈 백엔드가 Gator 대신 TAP으로 바뀜 (버전 표기 없이 항목만 확인).
- 2차: stable 문서에는 목록 첫 항목이 vizier.u-strasbg.fr로 남아 있다 (검색 요약, 미열람). 2024년 이슈 #3018 (설정 변경 안 되는 문제) — 검색 결과 제목만 확인.
- **미확인**: 2026 CDS 장애 관련 astroquery 공지/이슈. 검색으로 찾지 못함. GitHub 페이지 직접 열람은 403 (컨테이너 접근 제한).

설정 변경 예 (CDS 원문 안내, ✔): `astroquery.cfg`의 `[vizier]`에 `vizier_server = vizier.cfa.harvard.edu` 또는 스크립트에서 `Vizier(vizier_server="vizier.cfa.harvard.edu")`. SIMBAD는 `simbad.cfa.harvard.edu`로 설정 안내 (✔).

## 4. 대체 원 배포처 (항목별)

컨테이너 접속 열은 HTTP 상태 (확인 21:32Z). 2차는 검색 요약.

| 카탈로그 | 원 배포처 (URL) | 접속/근거 | astroquery 모듈·인증 | 상태 |
|---|---|---|---|---|
| AllWISE, 2MASS | IRSA: https://irsa.ipac.caltech.edu/Missions/wise.html , TAP https://irsa.ipac.caltech.edu/TAP | 200 / 200 | `astroquery.ipac.irsa` 문서 ✔ (TAP 기반 `query_tap`, Gator 대체). 문서에 로그인 절 없음 → 익명 접근으로 보임 (해석). | ✔ 접속 |
| NVSS | NRAO NVSS catalog browser cv.nrao.edu/nvss; 카탈로그 파일 ftp.cv.nrao.edu/nvss/CATALOG/NVSSCatalog.text.gz | 2차 (검색 요약: data.gov, HEASARC 목록에 같은 경로) | astroquery에서 NVSS 전용 항목 문서 확인 안 됨 (미확인). HEASARC 카탈로그 페이지 `heasarc.gsfc.nasa.gov/W3Browse/catalog/nvss.html` (검색 결과에 존재, 2차; 접속 미확인; 해석: 미러 후보) | 2차 — FTP 열람 미확인 |
| TGSS ADR1 | Leiden Observatory tgssadr.strw.leidenuniv.nl | 200 ✔. 논문 Intema+2017 A&A 598 A78 (2차) | astroquery 모듈 미확인. NASA LAMBDA 미러 (2차) | 접속 ✔, 카탈로그 다운로드 미확인 |
| VLASS | NRAO science.nrao.edu/vlass (2차 검색: 공식), Quick Look 이미지 NRAO 캐시, CADC 미러 (2차); 카탈로그는 CIRADA (2차) | vlass.nrao.edu 200 (구 도메인), science.nrao.edu는 미확인 | astroquery.nrao 문서에 VLASS 항목 확인 안 됨 (미확인) | 2차 |
| XMM-Newton 4XMM | ESA XSA https://cosmos.esa.int/web/xmm-newton/xsa (2차: 4XMM-DR14 FITS/CSV, TAP·astroquery 링크 명시). 미러: VizieR IX/69 (DR13), XMMSSC@AIP xmmssc.aip.de | nxsa.esac.esa.int 연결 시 HTTP 426 (업그레이드 요구) — 원인 미확인 | `astroquery.esa.xmm_newton` 문서 ✔ (200). 문서에 로그인 절 없음 (익명 해석). | 원 배포처 접속 미확인 |
| Chandra CSC | CXC: https://cxc.cfa.harvard.edu/csc2/download/index.html (2차), TAP 2.1 endpoint cda.cfa.harvard.edu/csc21tap/ (2차), 2.2 endpoint cda.cfa.harvard.edu/csc22tap (2차, VO 페이지 2026-10-05 갱신) | cxc.harvard.edu 200 ✔ | astroquery CXC 문서는 404 → 모듈 존재 미확인. PyVO 예시 (2차) | release 2.1 vs 2.2 혼재, 미확인 |
| ZTF 주기 변광성 (Chen+2020) | Zenodo DOI 10.5281/zenodo.3886372 (2차), IRSA ZTF 미션 페이지 https://irsa.ipac.caltech.edu/Missions/ztf.html ✔ 200 | IRSA 벌크 다운로드 (Parquet, AWS S3) 2차 | IRSA lightcurve API 문서 존재 (검색 결과 ✔, 페이지 직접 접속은 미확인). proprietary 데이터는 계정 필요 (2차 요약) | Zenodo 접근 미확인 |
| Galaxy Zoo DESI | Zenodo 10.5281/zenodo.7786416 (v1.0.1, 2023-09-19, 2차), 논문 arXiv:2309.11425 (2차: CDS/VizieR cdsarc.u-strasbg.fr, NOIRLab Data Lab datalab.noirlab.edu/galaxy_zoo_desi/ 언급) | galaxyzoo.org 200, data.galaxyzoo.org 200 ✔ | astroquery 모듈 없음 (해석) | Zenodo가 원 배포처. cdsarc.u-strasbg.fr는 CDS 장애 영향권으로 보임 (해석). 2026 신규 릴리스 미확인 |

- ✗ 인증 요구 여부: 위 IRSA·XMM·HEASARC 문서에 로그인 요구가 명시된 절은 없음 (grep 결과). 단 ZTF 원자료 비공개 데이터는 계정이 필요하다는 2차 요약.
- 참고 (✔): astroquery 문서 상단 목록에 "Authenticated Access (Login)"이 있으나 ESA/ESO 모듈 쪽 항목이며 IRSA·VizieR에는 해당 절이 없음.

## 5. 확인 못 한 것

1. CDS 복구 예정 시점, 사고 시작일 정확한 값 (공식 공지 날짜는 11-09 (VizieR 페이지)와 12-07 (지원 페이지) 두 개만 확인).
2. 미러 데이터 갱신 여부 (CDS·미러 모두 명시 안 함).
3. "PHP 보안 패치" 원인 (2차 GitHub 이슈 — 미확인).
4. 10-28/29 사고 시작설 (2차 — 미확인).
5. 2026 astroquery 이슈·공지 (검색에서 발견 못 함).
6. NVSS FTP 파일, TGSS 카탈로그 다운로드, VLASS 카탈로그, XMM 원 배포처 실제 접속 — 이번 컨테이너에서 실제 다운로드 점검 안 함.
7. ZTF Zenodo 레코드와 Galaxy Zoo DESI 논문 원문 열람 안 함 (검색 요약만).
8. 컨테이너 접속 실패 (IDIA·NAOJ·China-VO)는 이 컨테이너 네트워크 문제일 가능성이 있어 미러 자체 장애로 단정 불가.

## 6. 출처

- CDS 지원 페이지 (공지 본문) — https://cds.u-strasbg.fr/ , https://cds.unistra.fr/ (2026-12-10 21:32Z, Last updated Dec 7, 2026)
- CDS VizieR 페이지 — https://vizier.cds.unistra.fr/ (2026-12-10 21:32Z, Last updated Nov 09, 2026)
- CfA VizieR 페이지 — https://vizier.cfa.harvard.edu/ (2026-12-10 21:32Z)
- astroquery VizieR 문서 — https://astroquery.readthedocs.io/en/latest/vizier/vizier.html (21:32Z)
- astroquery 변경 로그 — https://astroquery.readthedocs.io/en/latest/changelog.html (21:32Z)
- astroquery IRSA 문서 — https://astroquery.readthedocs.io/en/latest/ipac/irsa/irsa.html (21:32Z)
- astroquery XMM-Newton 문서 — https://astroquery.readthedocs.io/en/latest/esa/xmm_newton/xmm_newton.html (21:32Z)
- IRSA WISE 미션 — https://irsa.ipac.caltech.edu/Missions/wise.html (21:32Z)
- ESA XMM-Newton Science Archive — https://cosmos.esa.int/web/xmm-newton/xsa (2차 검색 요약)
- Chandra CSC 다운로드 — https://cxc.cfa.harvard.edu/csc2/download/index.html (2차 검색 요약)
- Galaxy Zoo DESI Zenodo — https://zenodo.org/record/7786416 (2차 검색 요약)
- ZTF 주기 변광성 Zenodo — https://doi.org/10.5281/zenodo.3886372 (2차 검색 요약)
- 2차 (GitHub, 포럼): casper06/stellar-anomaly-explorer #39 (2026-11-09 언급), AAVSO 포럼 (SIMBAD/VizieR offline) — 원문 미열람, 2차
