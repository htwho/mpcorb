# MPCORB 公開靜態網站設計規劃：展示內容與每週更新

日期：2026-12-25　狀態：第 1 階段已實作，尚未部署（見第 10 節）

已決定：公開靜態網站（GitHub Pages，放在 `htwho.github.io` 底下）、每週更新、可以接 MPCORB 以外的資料。

參考資料：

- `data/raw/MPCORB.DAT`：2026-07-29 下載，1,553,264 筆。本文 MPCORB 的數字都由這份檔案實測；MPC 線上版已更新到 2026-12-24。外部來源的數字是 2026-12-25 查詢的結果
- MPC 格式說明：<https://www.minorplanetcenter.net/iau/info/MPOrbitFormat.html>
- 姊妹站 [asteroid-family-3d](https://htwho.github.io/asteroid-family-3d/)：同樣是 Plotly.js 靜態網站，不需要前端建置。本站沿用它的做法，並且互相連結
- JPL SSD API（SBDB Query、Sentry、CAD）、AstDyS-2 `propsynth/`、Nesvorný Proper25

## 1. 決定帶來的影響

| 決定 | 影響 |
| --- | --- |
| 公開靜態網站 | Reflex 需要 Python 後端，GitHub Pages 跑不了。Python 解析程式保留下來當「建置流程」，前端改寫成純 HTML + Plotly.js。所有篩選和統計，不是在建置時先算好，就是在瀏覽器裡對小檔案做 |
| 每週更新 | 用 GitHub Actions 排程，不需要本機電腦開著。MPC 的 `DAILY.DAT` 只涵蓋最近一天，每週更新用不上；「本週變化」改成比對新舊兩版 |
| 接外部資料 | JPL API 不回傳 CORS 標頭（實測），瀏覽器不能直接呼叫，只能在每週建置時下載成靜態檔 |

建議網址：另開 repo `htwho/mpcorb`，用 GitHub Actions 部署成專案網站 `https://htwho.github.io/mpcorb/`。不放進個人網站 repo，因為個人網站是 Jekyll 從分支部署，而本站每週會產生約 100 MB 資料，放進去會讓 git 歷史每週膨脹。

## 2. 開工前要修的地方

### 2.1 解析錯誤（現在 Dashboard 的數字是錯的）

| 問題 | 現在 | 實際 | 修法 |
| --- | --- | --- | --- |
| 編號天體用 `isdigit()` 判斷（`services/parser.py:53`） | 99,999 | 895,910 | 解開壓縮編號：`A0000` = 100000，`~19mA` = 895910；或直接依檔案區段判斷 |
| 軌道類型只比對 `0008`、`0009` 字串（`config.py:17`） | 漏掉 1,391 顆特洛伊、1,134 顆 Hilda；其他 8 種類型都沒有 | — | 類型 = `int(flag, 16) & 0x3F`；NEO = `& 0x800`，1 km 以上 NEO = `& 0x1000`，PHA = `& 0x8000` |
| `has_name` 永遠為真（`parser.py:74`） | 1,553,264 | 約 26,000 | 第 167–194 欄是「可讀編號」，要判斷括號後面是名字還是暫定編號 |
| Arc 欄（第 128–136 欄）沒有解析 | — | 1,340,477 筆有首次與最後觀測年；212,787 筆是單衝日弧長（天） | 新增 `first_obs_year`、`last_obs_year`、`arc_days` |

### 2.2 其他

- 這個資料夾目前不是獨立的 git repo，它在 `/Users/htwho/github` 這個沒有任何 commit 的 repo 底下。開新 repo 前，`.gitignore` 要補上 `data/raw/*`：現在只排除 `*.gz`，315 MB 的 `MPCORB.DAT` 會被 commit 進去
- `update_MPCORB.py` 在下載成功之前就先刪掉舊檔（第 41 行）。由新的建置流程取代
- `rxconfig.py` 加上 `telemetry_enabled=False`。目前 log 裡只有 Reflex 回報 PostHog 的紀錄

## 3. 資料來源

| 來源 | 內容 | 大小與更新頻率 | 每週取得方式 | 對應鍵 |
| --- | --- | --- | --- | --- |
| MPC `MPCORB.DAT.gz` | 155 萬筆密切根數、軌道品質、flag | 96 MB；MPC 每天更新 | 比對 ETag／Last-Modified，有變才下載 | 壓縮編號 |
| JPL SBDB Query API | 直徑、反照率、自轉週期、光譜類型（Bus、Tholen）、MOID | 有直徑的共 139,582 筆 | 每週整批查詢 | 編號或暫定編號 |
| JPL Sentry API | 撞擊風險清單 | 小 | 每週快照 | 暫定編號 |
| JPL CAD API | 未來 60 天內 0.05 au 以內的近距離通過（目前 31 筆） | 小 | 每週快照 | 暫定編號 |
| Nesvorný Proper25（`www2.boulder.swri.edu/~davidn/Proper25/`） | 主帶 1,249,051 筆固有根數 a、e、sin i、g、s；334 個家族的成員 | 126 MB；2026 年 1–3 月之後沒有變動 | 比對 Last-Modified，通常不用重抓 | 壓縮編號。實測 99.9% 對得上：直接對到 1,003,327 筆，再把已編號天體的暫定編號換算成壓縮格式，補上 244,653 筆 |
| AstDyS-2 `propsynth/`（選用） | 特洛伊固有根數 `tro.syn`、Milani 家族 `all_tro.members`、TNO `tno.syn` | 0.2–24 MB；每幾個月更新一次 | 比對 Last-Modified | 編號或暫定編號 |

引用與授權：MPCORB 檔頭要求轉載時附上檔頭、註明 MPC，並說明如何取得最新版本。所以網站要有「資料來源」頁收錄檔頭全文。其他來源也要列出引用文獻與取得日期。

## 4. 網站頁面

每一頁的狀態都可以用網址參數分享，沿用 asteroid-family-3d 的做法，例如 `population.html?type=trojan&u=0-2`。

| 頁面 | 內容 | 主要資料 | 階段 |
| --- | --- | --- | --- |
| `index.html` 總覽 | 資料版本（MPC 檔案日期、建置日期、歷元 K2669 = 2026-06-09）；總數、三個區段、NEO、PHA、命名天體；軌道類型長條圖（對數軸）；本週變化摘要；每週數量趨勢 | `summary.json`、`history/` | 1 |
| `object.html?id=433` 單一天體 | 根數，加上 q、Q、P、T_J、近日點時刻；flag 轉成文字標籤；軌道品質；俯視軌道圖（和水星到木星畫在一起）；物理性質（SBDB）；固有根數與家族（Proper25，連到 asteroid-family-3d 的 `?family=FIN`）；Sentry 與近距離通過；外部連結到 MPC、JPL、AstDyS | 物件分片、`physical.json`、固有根數 | 1（物理性質、家族在第 3 階段） |
| 搜尋（每頁頂端） | 可以輸入編號、名稱、暫定編號、壓縮編號 | `search/` | 1 |
| `structure.html` 軌道結構 | a–e、a–sin i 密度圖，可以依軌道類型開關；標出共振 4:1（2.06）、3:1（2.50）、5:2（2.82）、7:3（2.96）、2:1（3.28）、3:2（3.97）、1:1（5.20 au）；q = 1.665 au 的火星穿越線；可切換密切根數與固有根數；H 分布 | `grids/` | 2 |
| `population.html?type=…` 族群 | NEO、Hungaria、火星穿越、Hilda、特洛伊、遠距天體、命名天體，各自整份載入，在瀏覽器裡篩選、排序、畫圖、匯出 CSV；累積 N(<H)；T_J 分布。NEO 另外有 PHA、MOID、Sentry、未來近距離通過；特洛伊分 L4／L5 | `populations/`、`neo/` | 2 |
| `physical.html` 物理性質 | 13.9 萬顆有直徑的天體：D–H（依反照率上色）、反照率隨 a 的變化、自轉週期對直徑（自轉極限約 2.2 h）、光譜類型隨 a 的分布 | `physical.json` | 3 |
| `observation.html` 觀測品質與歷史 | U 分布、最後觀測距今、弧長；需要追蹤的清單（例如 U ≥ 7 且三年以上沒有觀測）；依首次觀測年的累積曲線（包含 precovery，不等於發現年） | `observation.json` | 3 |
| `changes.html` 每週變化 | 新編號、新命名、新 NEO／PHA、因證認合併而消失的代號、U 改善最多的天體；歷週趨勢 | `changes/`、`history/` | 3 |
| `about.html` 資料來源 | MPC 檔頭、引用文獻、各來源的版本與 sha256、方法限制（MPC 說明軌道分類是用密切根數切分，不保證 100% 正確） | `manifest.json` | 1 |

主帶有 140 萬筆，不提供整份表格，用密度圖呈現；個別天體透過搜尋進入 `object.html`。

## 5. 靜態資料產品

```
site/data/
  manifest.json            資料版本、各來源 ETag／Last-Modified、各檔 sha256 與筆數
  summary.json             總覽指標
  history/2026-12-27.json  每週指標（也 commit 進 git，見第 6 節）
  grids/ae.json, ai.json   600×300 密度格點，依軌道類型分層，只存非零格
  populations/neo.json …   各族群子表
  objects/n/0000.csv.gz …  編號天體，每 1,000 號一片（共 896 片）
  objects/u/0000.csv.gz …  未編號天體，依壓縮編號排序，每 1,000 筆一片（共 658 片）
  objects/u/index.json     每一片的第一個代號，用來二分搜尋
  search/names.json        名稱 → 編號（約 2.6 萬筆）
  search/provisional/…     已編號天體的暫定編號 → 編號，同樣排序後分片
  physical.json            SBDB 物理性質
  neo/sentry.json, neo/cad.json
  changes/latest.json
```

實測大小：

| 產品 | 大小 |
| --- | --- |
| 全部物件分片（保留原始精度） | 266 MB；gzip 後 95 MB |
| a–e 密度格點（11 種類型） | gzip 後 0.15 MB |
| NEO 子表（42,079 筆） | 6.9 MB；gzip 後 2.4 MB |

- 物件分片存成 `.csv.gz`，在瀏覽器裡用 `DecompressionStream('gzip')` 解壓。GitHub Pages 不會替 `.gz` 檔加上 `Content-Encoding`，要自己解壓，但這樣整個網站約 110–130 MB，遠低於 1 GB 上限。其他 JSON 存成一般檔案，由 Pages 自動 gzip 傳送（實測 HTML 有 gzip）
- 單一天體頁只下載一片，gzip 後約 60 KB；首頁目標在 1 MB 以內
- 如果以後要在瀏覽器查詢全表，可以把分片換成 Parquet，用 DuckDB-WASM 以 HTTP range 讀取（Pages 有回傳 `accept-ranges: bytes`）。第一版不做

## 6. 每週更新流程

```
schedule  GitHub Actions，每週日 15:23 UTC（台灣 23:23），也可以手動觸發
fetch     各來源依 ETag／Last-Modified 條件下載；沒變的沿用上週版本
parse     向量化固定寬度解析 MPCORB，加上衍生欄位
enrich    對應 SBDB、Proper25、AstDyS
verify    檢查驗證門檻；任何一項不通過就讓工作失敗，網站維持上週版本
build     產生 site/data/，計算和上週的差異
deploy    upload-pages-artifact → deploy-pages
archive   本週快照上傳成 GitHub Release；history/ 的週指標 commit 回 repo
```

- **排程時間**：這次查到 MPC 檔案的修改時間是 12:48 UTC。排程避開整點，因為整點的排程容易延遲
- **驗證門檻**：
  - 總筆數下降不超過 1%
  - 編號天體數不減少
  - 解析失敗率低於 0.01%
  - Ceres 的 a 在 2.76–2.77 au 之間
  - 欄位型態符合 schema
  - SBDB 筆數下降不超過 5%
- **上週的資料放哪裡**：計算差異需要上週的代號、編號、名稱、flag、U。Actions cache 七天沒有存取就會被清除，剛好卡在每週一次的邊界，所以改存成 GitHub Release 附件（例如 `data-2026-12-27`）。這些附件同時也是可以引用的歷史版本
- **避免排程被停用**：公開 repo 若 60 天沒有活動，GitHub 會自動停用排程。每週把一份小的 `history/*.json` commit 回 repo，可以避免停用，也順便留下數量趨勢
- **失敗通知**：工作失敗時 GitHub 會寄信通知；Pages 會保留上一次成功的部署
- **本機預覽**：`python -m pipeline build --from-local data/raw/MPCORB.DAT --out site`，再執行 `python3 -m http.server -d site 8000`，和 asteroid-family-3d 一樣
- **執行資源**：公開 repo 的 runner 有 4 核、16 GB 記憶體，處理 155 萬筆沒有問題。目前逐行解析要好幾分鐘，改成按欄位整塊切片可以快很多

## 7. 程式結構

```
mpcorb/
  pipeline/        取代 mpc_asteroid_explorer/services/：fetch、parse、enrich、validate、build、diff
  web/             靜態前端：*.html、js/、css/（不需建置，Plotly.js 從 CDN 載入）
  tests/           沿用現有測試，補上壓縮編號、flag 位元、暫定編號換算、分片查詢
  .github/workflows/weekly.yml、check.yml
  docs/
```

Reflex 版改成只在本機使用，或者移除。兩套前端並存，維護成本會加倍；建議第 1 階段的靜態版完成後就移除。

## 8. 實作階段

| 階段 | 內容 | 完成條件 |
| --- | --- | --- |
| 1 | 修正解析；建置流程；`index`、`object`、搜尋、`about`；`weekly.yml` | 每週自動上線；`object.html?id=895910` 和 `?id=2013RY194` 都查得到；總覽數字和第 2.1 節的實際值一致 |
| 2 | `structure`、`population`；JPL Sentry、CAD、NEO 的 MOID | NEO 頁能列出 PHA 和未來 60 天的近距離通過 |
| 3 | Proper25、AstDyS、SBDB 物理性質；`physical`、`observation`、`changes` | 主帶天體頁顯示所屬家族並連到 asteroid-family-3d；`changes` 至少顯示兩週的差異 |

## 9. 待決定與風險

- repo 名稱和網址（建議 `mpcorb`）
- 介面語言：姊妹站和個人網站都用英文
- 第一次部署時，要在 repo 設定裡把 Pages 來源改成「GitHub Actions」，這一步要手動做
- MPC 的軌道分類是用密切根數切分，不保證 100% 正確；網頁要註明
- Proper25 的固有根數星表是 2024 年版，之後才發現的天體沒有固有根數和家族
- MPC、JPL、SwRI、AstDyS 都是別人的伺服器；每週一次、條件下載，流量很小

## 10. 第 1 階段實作紀錄（2026-12-25）

已決定：repo `htwho/mpcorb`、英文介面、移除 Reflex 版（保留在第一個 commit `7ccf727`）。

### 10.1 做了什麼

| 項目 | 位置 |
| --- | --- |
| 解析修正：壓縮編號、flag 位元、真正的名字、Arc 欄，另外補上舊式編號（`A900 MA`）、延伸格式（`_EW0000` = 2014 WA620）、巡天編號（`4847 P-L`） | `pipeline/parse.py`、`pipeline/designations.py`、`pipeline/flags.py` |
| 條件下載（ETag／Last-Modified、304 時沿用舊檔）、`.part` 原子替換、驗證門檻 | `pipeline/fetch.py`、`pipeline/validate.py` |
| 靜態資料產品、每週指標 `history/`、Parquet 快照 | `pipeline/build.py`、`pipeline/history.py`、`pipeline/cli.py` |
| 前端：`index.html` 總覽、`object.html` 單一天體、`about.html` 資料來源、每頁的搜尋框；沿用姊妹站的配色與主題設定（`atlas-theme`），深色模式另外選色 | `web/` |
| 每週排程與 push／PR 檢查 | `.github/workflows/weekly.yml`、`check.yml` |
| 測試：pytest 48 項、Node 11 項，夾具是 14 筆真實紀錄 | `tests/` |

### 10.2 用 2026-12-24 的 MPC 檔實測

| 項目 | 數值 |
| --- | --- |
| 總筆數 | 1,603,986（編號 895,910、未編號多衝日 706,295、單衝日 1,781） |
| 命名天體 | 26,519 |
| NEO／PHA | 43,562／2,543 |
| 下載＋建置 | 下載 63 秒；解析 8 秒；寫出網站 18 秒；記憶體峰值約 1.8 GB |
| 網站大小 | 103 MB，其中物件分片 97 MB（1,779 個檔案） |
| 304 路徑 | 第二次建置收到 Not Modified，不重新下載 |
| 查詢 | 編號、名稱（不分大小寫）、壓縮編號、壓縮暫定編號、已編號天體的暫定編號、巡天編號、延伸格式都查得到；查不到時顯示說明 |

和第 2、3 節的差別：那兩節用的是 7 月的檔案。MPC 在 7 月到 12 月之間沒有新編號（編號天體仍是 895,910，已直接數過原始檔確認），未編號天體增加約 6 萬。

### 10.3 上線前要手動做的事

1. 在 GitHub 建立 `htwho/mpcorb`，推上 `main`
2. Settings → Pages → Source 改成「GitHub Actions」
3. Actions → Weekly build → Run workflow 手動跑第一次
