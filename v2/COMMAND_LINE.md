# 다른 프로그램에서 천체 불러오기: `find-objects` 명령 (2.74.0)

명령 한 번으로 조건에 맞는 천체를 찾아 JSON이나 CSV로 돌려준다. 창이 필요 없어서 서버, 스크립트, 다른 언어로 만든 프로그램에서 부를 수 있다. 조건과 정렬은 앱의 "Find objects" 창과 같은 코드를 쓴다(`app/find_objects.py`).

| 어디서 | 부르는 법 |
|---|---|
| 배포 앱(Windows) | `FindingObjects` 폴더의 `find-objects.exe` |
| 배포 앱(Linux, macOS) | 같은 폴더의 `./find-objects` |
| 소스 | `python v2/find.py` (`pip install -r v2/app/requirements.txt`) |

아래 예의 `find-objects`는 셋 중 쓰는 것으로 바꾼다.

## 바로 쓰는 예
```bash
# 하늘에서 찾기: NGC 4522 주위 5분각의 밝은 퀘이사
find-objects "QSO, r < 21, P(QSO) > 0.9" --target "NGC 4522" --radius 5

# 좌표로, 여러 곳을 차례로
find-objects "QSO" --target "188.4155 +9.1751" --target "10:00:28.6 +02:12:21" --radius 2

# 이미 있는 결과에서 찾기: 검색하지 않으므로 몇 초 안에 끝난다
find-objects "white dwarf, 15 < G < 19" --results runs/ngc4522 --sort G

# 고른 카탈로그의 모든 열을 더해 CSV 파일로
find-objects "GALAXY, W1-W2 > 0.8" --results runs/ngc4522 --dataset AllWISE --dataset "Gaia DR3" --format csv --out agn.csv

# 쓸 수 있는 조건 이름, 클래스, 카탈로그의 목록(JSON)
find-objects --list
```

Python:
```python
import json, subprocess

p = subprocess.run(
    ["find-objects", "QSO, r < 21", "--target", "NGC 4522", "--radius", "5", "--quiet"],
    capture_output=True, text=True,
)
if p.returncode in (0, 3):              # 3: 답은 있지만 빠진 것이 있다
    answer = json.loads(p.stdout)
    for o in answer["objects"]:
        print(o["designation"], o["ra"], o["dec"], o["r"])
else:
    raise RuntimeError(p.stderr)
```

PowerShell:
```powershell
$answer = & .\find-objects.exe "QSO, r < 21" --target "NGC 4522" --radius 5 --quiet | ConvertFrom-Json
$answer.objects | Select-Object designation, ra, dec, r
```

이 저장소를 쓰는 Python 프로그램은 프로세스 없이 부를 수도 있다. 답은 pandas 표로 온다.
```python
import sys; sys.path.insert(0, "v2")
import find
answer = find.find("QSO, r < 21", results=["runs/ngc4522"], sort="r")
answer.table        # DataFrame
answer.info         # JSON 답에서 objects를 뺀 것
```

## 부르는 쪽이 믿어도 되는 것
- **표준 출력에는 답만** 나온다. 진행 상황과 경고는 표준 오류로 나온다. `--quiet`는 진행 상황을 끈다.
- **종료 코드**

| 코드 | 뜻 | 표준 출력 |
|---|---|---|
| 0 | 온전한 답. 맞는 천체가 없어도 0이다(`objects`가 비어 있다) | 답 |
| 2 | 요청을 쓸 수 없다(조건, 이름, 파일). 아무것도 검색하지 않았다 | 없음 |
| 3 | 답은 있지만 온전하지 않다. 실패한 대상이 있거나, 분류의 바탕이 되는 아카이브가 답하지 않았다 | 답 |
| 1 | 그 밖의 오류 | 없음 |

- **글자**: UTF-8이다. JSON은 ASCII만 쓴다(그 밖의 글자는 `\uXXXX`). Windows의 기본 코드 페이지로 읽어도 깨지지 않는다.
- **긴 식별자**(Gaia `source_id`, SDSS `objID` 등)는 JSON에서 글이다. 숫자로 주면 여러 언어에서 끝자리가 바뀐다.
- **값이 없으면 `null`**이다. 조건에 필요한 값이 없는 천체는 답에 넣지 않고 `cannot_be_judged`에 수를 적는다.
- **`--out`**은 다 쓴 뒤에 그 이름으로 바꾼다. 반만 쓴 파일이 보이지 않는다. 있던 파일은 바뀐다.
- **멈추기**: 부른 쪽이 명령을 끝내면 검색도 곧 끝난다. 강제로 끝낸 경우(Linux의 `kill -9`, Windows의 종료)에는 임시 폴더 `find_objects_…`가 남을 수 있다.

## 답의 모양 (JSON)
```json
{
 "schema": 1,
 "version": "2.74.0",
 "conditions": "QSO, r < 21",
 "understood_as": "Class is QSO; r magnitude (AB) < 21",
 "sorted_by": "Distance from the search centre (arcmin), low to high",
 "datasets": [],
 "complete": true,
 "searches": [{"target": "NGC 4522", "ra": 188.4, "dec": 9.2, "radius_arcmin": 5.0, "entries": 1234, "status": "complete", "message": ""}],
 "n_found": 1,
 "n_returned": 1,
 "cannot_be_judged": {"n": 0, "no_value_of": {}},
 "left_out": {},
 "in_more_than_one_search": 0,
 "objects": [{"search_target": "NGC 4522", "designation": "…", "ra": 188.4, "dec": 9.2, "primary_class": "QSO", "p_qso": 0.98, "r": 20.1, "r_from": "Legacy Surveys"}]
}
```
(숫자는 모양을 보이려는 것이다.)

- `understood_as`: 조건을 어떻게 읽었는지. 처음 쓸 때 확인하면 좋다.
- `searches[].status`: `complete`, `archives_missing`(덜 중요한 아카이브가 빠짐), `degraded`(아카이브가 대체 출처로 답함), `key_archives_missing`, `failed`, `unknown`(수집 기록이 없는 결과). 무엇이 빠졌는지는 `message`에 있다. `complete`가 `false`가 되고 코드 3이 나오는 것은 `key_archives_missing`과 `failed`다.
- `searches[]`에 `--work`로 남긴 검색은 `results`(전체 결과 파일)와 `reused`(다시 썼는지)가 더 있고, `--results`로 준 것은 `target`이 `null`이다.
- `objects`의 열: 앱이 CSV로 저장하는 열과 같다(이름, 위치, 등급, 클래스와 확률, 세부 분류, 카탈로그). 조건과 정렬에 쓴 값, `--dataset`으로 고른 카탈로그의 열이 더해진다. `mag`는 r 등급이고, 없으면 Gaia G다(`mag_band`).
- `left_out`: 조건에는 맞지만 기본으로 빼는 것(큰 은하의 조각, 문헌에만 있는 항목)의 수. `--galaxy-parts`, `--literature-only`로 넣는다.
- `schema`는 있던 항목의 뜻이 바뀌거나 없어질 때 올린다. 항목이 더해질 때는 올리지 않는다.

## 조건 쓰는 법
쉼표로 나누고, 모두 만족해야 한다.

| 쓰는 것 | 예 |
|---|---|
| 클래스 | `QSO`, `STAR or QSO` |
| 비교, 범위 | `r < 21`, `18 < r < 21`, `redshift 0.5 .. 1.5` |
| 확률 | `P(QSO) > 0.9`, `high confidence` |
| 색 | `g-r < 0.5`, `W1-W2 > 0.8` |
| 세부 분류의 글 | `white dwarf`, `X-ray AGN` |
| 결과표의 열 | `gaia_dr3__ruwe < 1.4` |

- 광학과 자외선 등급은 AB, J·H·K와 W1–W4는 Vega, `G`는 Gaia다. `g`와 `G`는 다르다.
- `z`는 적색편이와 z 밴드 중 무엇인지 알 수 없어 거부한다. `redshift`나 `zmag`로 쓴다.
- 조건에 `<`와 `>`가 들어가므로 셸에서는 따옴표로 묶는다.

## 검색
- 대상마다 약 30개 아카이브를 묻고 분류한다. 반경은 30분각까지다. 여러 대상은 하나씩 차례로 검색한다. 이름은 검색 전에 모두 찾아보고, 하나라도 모르면 아무것도 검색하지 않는다.
- 대상이 많으면 한 줄에 하나씩 적은 파일을 준다: `--targets-file list.txt`(`-`는 표준 입력).
- 검색 파일은 답을 낸 뒤 지운다. **같은 곳을 여러 번 물을 때**는 `--work 폴더`로 남기고 `--reuse 24`를 준다. 24시간 안에 같은 버전으로 끝낸 온전한 검색이 있으면 다시 검색하지 않는다. 남긴 폴더는 깊은 영역에서 수백 MB가 될 수 있다.
- 아카이브의 답은 따로 저장된다(`V2_CACHE_DIR`, 최대 2 GB). 그래서 남기지 않아도 두 번째 검색은 빨라진다.
- 같은 `--work`의 같은 대상을 두 프로그램이 동시에 부르면 뒤의 것이 기다린다.

## 하지 않는 것
- 하늘 전체를 조건만으로 찾지 않는다. 대상이나 결과 파일이 있어야 한다.
- 계속 떠 있는 서버가 아니다. 한 번 부르면 답하고 끝난다.
