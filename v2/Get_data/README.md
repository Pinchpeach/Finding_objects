# Get_data

천문 카탈로그와 survey에서 원본 관측 데이터를 가져오는 코드를 두는 폴더입니다.

## 역할

- 지정한 하늘 영역 또는 대상에 대해 카탈로그를 조회합니다.
- 각 카탈로그가 제공하는 원본 식별자, 천구좌표(RA, Dec), 측광값, 분광 정보와 기타 메타데이터를 가능한 한 원형 그대로 수집합니다.
- 어떤 survey/catalog에서 얻은 값인지 provenance를 보존합니다.
- 이 단계에서는 서로 다른 카탈로그의 광원이 같은 천체인지 최종 판단하지 않습니다. 그 판단은 `Preprocess/`에서 수행합니다.

## 출력 원칙

후속 처리에서 원본 정보를 잃지 않도록 catalog별 결과를 분리해 저장하는 것을 기본으로 합니다. 카탈로그의 object name/identifier와 RA, Dec는 반드시 보존합니다.

데이터 흐름:

`Catalog / Survey -> Get_data -> raw catalog data -> Preprocess`

`gaia_dr3_variability_sos_vizier.py` is a supplemental Gaia DR3 collector. It
preserves published SOS variable-star details (RR Lyrae subtype, Cepheid
type/mode, LPV C-star candidate) separately from the broad Gaia variability
classifier.  Missing SOS products remain missing, and it does not infer Mira
from an LPV period or amplitude.

`irsa_dust.py` is an optional collector (2.62.32, switch `V2_DUST=irsa`, off by default; not in `controller.COLLECTORS`): one request per cone to the IRSA
DUST service for the Schlegel, Finkbeiner & Davis (1998) E(B-V) at the cone centre.  It is not a detection catalogue (Stage 1 skips its file); Stage 2 and
``units.harmonize`` use the value as the last source of ``std_ebv``.  See ``benchmark/giants/results_2026-11-30_dust/README.md``.
**Low latitude: SFD98 is the whole dust column along the line of sight, so for nearby stars at low Galactic latitude (|b| < 10 deg especially) it over-corrects (task 노: in the plane field, E(B-V) 2.12, the 83 stars whose subclass rule changed all had (BP-RP)0 <= -0.27, bluer than normal stars, and for 51 % of the 68 stars with a Gaia GSP-Phot extinction the SFD value exceeded 1.5 x GSP-Phot). For low-latitude fields use the switch only with care (or for high-latitude fields). The experimental switch V2_DUST_GUARD=scale,cap,sequence (task 모, off by default) cuts this over-correction at low latitude a lot (E(BP-RP) error of stars without a distance, 84th percentile 6.80 -> 0.73 mag on the confirmation half of the APOGEE stars) but missed the criterion for stars with a distance (R2: 1.16x instead of <= 1.10x), so it is not a recommendation; see benchmark/dust_guard/results/README.md.**
