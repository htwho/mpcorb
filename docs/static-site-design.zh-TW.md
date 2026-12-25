# MPCORB 公開靜態網站設計規劃：展示內容與資料更新

日期：2026-12-25　狀態：第 1 階段已實作；資料更新已改成手動（見第 11 節）；尚未部署

已決定：公開靜態網站（GitHub Pages，放在 `htwho.github.io` 底下）、手動更新（2026-12-25 由每週改成手動）、可以接 MPCORB 以外的資料。

參考資料：

- `data/raw/MPCORB.DAT`：2026-07-29 下載，1,553,264 筆。本文 MPCORB 的數字都由這份檔案實測；MPC 線上版已更新到 2026-12-24。外部來源的數字是 2026-12-25 查詢的結果
- MPC 格式說明：<https://www.minorplanetcenter.net/iau/info/MPOrbitFormat.html>
- 姊妹站 [asteroid-family-3d](https://htwho.github.io/asteroid-family-3d/)：同樣是 Plotly.js 靜態網站，不需要前端建置。本站沿用它的做法，並且互相連結
- JPL SSD API（SBDB Query、Sentry、CAD）、AstDyS-2 `propsynth/`、Nesvorný Proper25

## 1. 決定帶來的影響

| 決定 | 影響 |
| --- | --- |
| 公開靜態網站 | Reflex 需要 Python 後端，GitHub Pages 跑不了。Python 解析程式保留下來當「建置流程」，前端改寫成純 HTML + Plotly.js。所有篩選和統計，不是在建置時先算好，就是在瀏覽器裡對小檔案做 |
| 手動更新 | 本機網站在網頁上按按鈕更新；公開網站到 GitHub 按 Run workflow 更新，兩者各自記錄。MPC 的 `DAILY.DAT` 只涵蓋最近一天，用不上；「變化」改成比對新舊兩版 |
| 接外部資料 | JPL API 不回傳 CORS 標頭（實測），瀏覽器不能直接呼叫，只能在建置時下載成靜態檔 |

建議網址：另開 repo `htwho/mpcorb`，用 GitHub Actions 部署成專案網站 `https://htwho.github.io/mpcorb/`。不放進個人網站 repo，因為個人網站是 Jekyll 從分支部署，而本站每次更新會產生約 100 MB 資料，放進去會讓 git 歷史一直膨脹。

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
- `update_MPCORB.py` 在下載成功之前就先刪掉舊檔（第 41 行）。由新的建置流程取代；這個檔案已在 2026-12-26 移除，改用 `python -m pipeline build`
- `rxconfig.py` 加上 `telemetry_enabled=False`。目前 log 裡只有 Reflex 回報 PostHog 的紀錄

## 3. 資料來源

| 來源 | 內容 | 大小與更新頻率 | 建置時取得方式 | 對應鍵 |
| --- | --- | --- | --- | --- |
| MPC `MPCORB.DAT.gz` | 155 萬筆密切根數、軌道品質、flag | 96 MB；MPC 每天更新 | 比對 ETag／Last-Modified，有變才下載 | 壓縮編號 |
| JPL SBDB Query API | 直徑、反照率、自轉週期、光譜類型（Bus、Tholen）、MOID | 有直徑的共 139,582 筆 | 整批查詢 | 編號或暫定編號 |
| JPL Sentry API | 撞擊風險清單 | 小 | 快照 | 暫定編號 |
| JPL CAD API | 未來 60 天內 0.05 au 以內的近距離通過（目前 31 筆） | 小 | 快照 | 暫定編號 |
| Nesvorný Proper25（`www2.boulder.swri.edu/~davidn/Proper25/`） | 主帶 1,249,051 筆固有根數 a、e、sin i、g、s；334 個家族的成員 | 126 MB；2026 年 1–3 月之後沒有變動 | 比對 Last-Modified，通常不用重抓 | 壓縮編號。實測 99.9% 對得上：直接對到 1,003,327 筆，再把已編號天體的暫定編號換算成壓縮格式，補上 244,653 筆 |
| AstDyS-2 `propsynth/`（選用） | 特洛伊固有根數 `tro.syn`、Milani 家族 `all_tro.members`、TNO `tno.syn` | 0.2–24 MB；每幾個月更新一次 | 比對 Last-Modified | 編號或暫定編號 |

引用與授權：MPCORB 檔頭要求轉載時附上檔頭、註明 MPC，並說明如何取得最新版本。所以網站要有「資料來源」頁收錄檔頭全文。其他來源也要列出引用文獻與取得日期。

## 4. 網站頁面

每一頁的狀態都可以用網址參數分享，沿用 asteroid-family-3d 的做法，例如 `population.html?type=trojan&u=0-2`。

| 頁面 | 內容 | 主要資料 | 階段 |
| --- | --- | --- | --- |
| `index.html` 總覽 | 資料版本（MPC 檔案日期、建置日期、歷元 K2669 = 2026-06-09）；總數、三個區段、NEO、PHA、命名天體；軌道類型長條圖（對數軸）；和上次更新相比的變化；每次更新的數量趨勢 | `summary.json`、`history/` | 1 |
| `object.html?id=433` 單一天體 | 根數，加上 q、Q、P、T_J、近日點時刻；flag 轉成文字標籤；軌道品質；俯視軌道圖（和水星到木星畫在一起）；物理性質（SBDB）；固有根數與家族（Proper25，連到 asteroid-family-3d 的 `?family=FIN`）；Sentry 與近距離通過；外部連結到 MPC、JPL、AstDyS | 物件分片、`physical.json`、固有根數 | 1（物理性質、家族在第 3 階段） |
| 搜尋（每頁頂端） | 可以輸入編號、名稱、暫定編號、壓縮編號 | `search/` | 1 |
| `structure.html` a–e–i 圖（已完成，見第 12 節） | a–e、a–i 密度圖，可以依軌道類型、區段、flag、H、U 篩選，拖曳放大後重新計數；標出行星、木星與海王星的共振、q = 1.3／1.665／30.1 au 線；可以標記任一天體；匯出 CSV。固有根數留到第 3 階段 | `elements/` | 2 |
| `population.html?type=…` 族群 | NEO、Hungaria、火星穿越、Hilda、特洛伊、遠距天體、命名天體，各自整份載入，在瀏覽器裡篩選、排序、畫圖、匯出 CSV；累積 N(<H)；T_J 分布。NEO 另外有 PHA、MOID、Sentry、未來近距離通過；特洛伊分 L4／L5 | `populations/`、`neo/` | 2 |
| `physical.html` 物理性質 | 13.9 萬顆有直徑的天體：D–H（依反照率上色）、反照率隨 a 的變化、自轉週期對直徑（自轉極限約 2.2 h）、光譜類型隨 a 的分布 | `physical.json` | 3 |
| `observation.html` 觀測品質與歷史 | U 分布、最後觀測距今、弧長；需要追蹤的清單（例如 U ≥ 7 且三年以上沒有觀測）；依首次觀測年的累積曲線（包含 precovery，不等於發現年） | `observation.json` | 3 |
| `changes.html` 更新變化 | 新編號、新命名、新 NEO／PHA、因證認合併而消失的代號、U 改善最多的天體；歷次趨勢 | `changes/`、`history/` | 3 |
| `about.html` 資料來源 | MPC 檔頭、引用文獻、各來源的版本與 sha256、方法限制（MPC 說明軌道分類是用密切根數切分，不保證 100% 正確） | `manifest.json` | 1 |

主帶有 140 萬筆，不提供整份表格，用密度圖呈現；個別天體透過搜尋進入 `object.html`。

## 5. 靜態資料產品

```
site/data/
  manifest.json            資料版本、各來源 ETag／Last-Modified、各檔 sha256 與筆數
  summary.json             總覽指標
  history/2026-12-24.json  每次更新的指標，以 MPC 檔案日期命名（見第 6 節）
  grids/ae.json, ai.json   600×300 密度格點，依軌道類型分層，只存非零格
  populations/neo.json …   各族群子表
  objects/n/0000.csv.gz …  編號天體，每 1,000 號一片（共 896 片）
  objects/u/0000.csv.gz …  未編號天體，依壓縮編號排序，每 1,000 筆一片（共 658 片）
  objects/u/index.json     每一片的第一個代號，用來二分搜尋
  search/names.json        名稱 → 編號（約 2.6 萬筆）
  search/provisional/…     已編號天體的暫定編號 → 編號，同樣排序後分片
  elements/                每個天體的 a、e、i、H、U、類型、flag、區段，給 a–e–i 圖整份載入（取代原本規劃的 grids/，見第 12 節）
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

## 6. 資料更新流程（手動）

2026-12-25 起改成手動更新，不再排程（見第 11 節）。有兩個入口，流程相同：

| 入口 | 怎麼用 | 更新紀錄存在哪裡 |
| --- | --- | --- |
| 本機網站 | `python -m pipeline serve`，在總覽頁按「Download latest data」 | `data/metadata/history/`（不進 git） |
| 公開網站 | GitHub → Actions → Publish → Run workflow | `history/`（由 workflow commit 回 repo） |

```
check     問 MPC 目前檔案的 ETag／Last-Modified；和網站現有的檔案相同就停
fetch     條件下載到 .part，驗證 gzip 之後才取代舊檔
parse     向量化固定寬度解析 MPCORB，加上衍生欄位
enrich    對應 SBDB、Proper25、AstDyS（第 3 階段）
verify    檢查驗證門檻；任何一項不通過就停止，網站維持原本的資料
build     產生新網站，整個目錄一次換上；計算和上次更新的差異
record    記錄這次的指標，以 MPC 檔案日期命名
deploy    只有公開網站：upload-pages-artifact → deploy-pages，快照上傳成 GitHub Release
```

- **本機按鈕怎麼運作**：
  - `pipeline serve` 只聽 127.0.0.1，提供 `/api/status`、`/api/check`、`/api/update`、`/api/cancel`
  - 更新在獨立的子程序執行，結束後約 2 GB 記憶體就還給系統
  - 頁面每秒讀一次狀態，顯示步驟、下載進度和經過時間
  - 下載和解析時可以取消；寫入網站檔案時不能取消，避免網站目錄只換到一半
- **安全**：
  - API 只回應用 loopback 名稱（127.0.0.1、localhost）連進來的請求，擋掉 DNS rebinding
  - POST 必須是同源的 JSON 請求，其他網站無法觸發更新
- **公開網站上不會出現按鈕**：GitHub Pages 沒有後端，按鈕只在偵測到本機伺服器時顯示
- **更新紀錄以 MPC 檔案日期命名**：
  - 手動更新可能一天跑兩次，或對同一個檔案重建
  - 用檔案日期命名，重建同一個檔案只會取代那一筆
  - 「和上次相比」一定是和前一個 MPC 檔案比
- **驗證門檻**：
  - 總筆數下降不超過 1%
  - 編號天體數不減少
  - 解析失敗率低於 0.01%
  - Ceres 的 a 在 2.76–2.77 au 之間
  - 欄位型態符合 schema
  - SBDB 筆數下降不超過 5%
- **上次的資料放哪裡**：計算逐筆差異（第 3 階段）需要上次的代號、編號、名稱、flag、U。公開網站存成 GitHub Release 附件（例如 `data-2026-12-24`），這些附件同時也是可以引用的歷史版本；本機版從 `data/raw/` 取得
- **失敗時**：
  - 本機：網頁直接顯示失敗原因、沒通過的門檻和紀錄
  - 公開網站：工作失敗時 GitHub 會寄信通知，Pages 保留上一次成功的部署
- **執行資源**：公開 repo 的 runner 有 4 核、16 GB 記憶體，處理 160 萬筆沒有問題

## 7. 程式結構

```
mpcorb/
  pipeline/        取代 mpc_asteroid_explorer/services/：fetch、parse、enrich、validate、build、diff
  web/             靜態前端：*.html、js/、css/（不需建置，Plotly.js 從 CDN 載入）
  tests/           沿用現有測試，補上壓縮編號、flag 位元、暫定編號換算、分片查詢
  .github/workflows/publish.yml、check.yml
  docs/
```

Reflex 版改成只在本機使用，或者移除。兩套前端並存，維護成本會加倍；建議第 1 階段的靜態版完成後就移除。

## 8. 實作階段

| 階段 | 內容 | 完成條件 |
| --- | --- | --- |
| 1 | 修正解析；建置流程；`index`、`object`、搜尋、`about`；`publish.yml`（原 `weekly.yml`） | 手動觸發後上線；`object.html?id=895910` 和 `?id=2013RY194` 都查得到；總覽數字和第 2.1 節的實際值一致 |
| 2 | `structure`（已完成）、`population`；JPL Sentry、CAD、NEO 的 MOID | NEO 頁能列出 PHA 和未來 60 天的近距離通過 |
| 3 | Proper25、AstDyS、SBDB 物理性質；`physical`、`observation`、`changes` | 主帶天體頁顯示所屬家族並連到 asteroid-family-3d；`changes` 至少顯示兩次更新的差異 |

## 9. 待決定與風險

- repo 名稱和網址（建議 `mpcorb`）
- 介面語言：姊妹站和個人網站都用英文
- 第一次部署時，要在 repo 設定裡把 Pages 來源改成「GitHub Actions」，這一步要手動做
- MPC 的軌道分類是用密切根數切分，不保證 100% 正確；網頁要註明
- Proper25 的固有根數星表是 2024 年版，之後才發現的天體沒有固有根數和家族
- MPC、JPL、SwRI、AstDyS 都是別人的伺服器；手動觸發、條件下載，流量很小

## 10. 第 1 階段實作紀錄（2026-12-25）

已決定：repo `htwho/mpcorb`、英文介面、移除 Reflex 版（保留在第一個 commit `7ccf727`）。

### 10.1 做了什麼

| 項目 | 位置 |
| --- | --- |
| 解析修正：壓縮編號、flag 位元、真正的名字、Arc 欄，另外補上舊式編號（`A900 MA`）、延伸格式（`_EW0000` = 2014 WA620）、巡天編號（`4847 P-L`） | `pipeline/parse.py`、`pipeline/designations.py`、`pipeline/flags.py` |
| 條件下載（ETag／Last-Modified、304 時沿用舊檔）、`.part` 原子替換、驗證門檻 | `pipeline/fetch.py`、`pipeline/validate.py` |
| 靜態資料產品、每週指標 `history/`、Parquet 快照 | `pipeline/build.py`、`pipeline/history.py`、`pipeline/cli.py` |
| 前端：`index.html` 總覽、`object.html` 單一天體、`about.html` 資料來源、每頁的搜尋框；沿用姊妹站的配色與主題設定（`atlas-theme`），深色模式另外選色 | `web/` |
| 每週排程與 push／PR 檢查（第 11 節改成手動的 `publish.yml`） | `.github/workflows/weekly.yml`、`check.yml` |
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
3. Actions → Publish → Run workflow 跑第一次

## 11. 改成手動更新（2026-12-25）

決定：不要每週自動更新，改成在網頁上放一個下載按鈕，需要時自己更新。

### 11.1 改了什麼

| 項目 | 位置 |
| --- | --- |
| 本機伺服器與更新 API；更新在子程序執行，可以取消 | `pipeline/serve.py`（`python -m pipeline serve`） |
| 建置進度回報（`--progress`）；MPC 沒有新檔就不重建（`--if-changed`）；取消時清掉下載到一半的檔案 | `pipeline/cli.py`、`pipeline/progress.py`、`pipeline/fetch.py` |
| 總覽頁的「Data update」面板：比對 MPC 檔案、下載進度、步驟、取消、失敗原因與紀錄 | `web/js/update.js`、`web/index.html`、`web/css/site.css` |
| 更新紀錄改以 MPC 檔案日期命名；本機與公開網站分開記錄 | `pipeline/cli.py`、`pipeline/config.py`、`pipeline/history.py` |
| 每週排程改成只能手動執行的 Publish workflow | `.github/workflows/publish.yml`（原 `weekly.yml`） |
| 網頁、README 裡「每週」的文字 | `web/`、`README.md` |

### 11.2 測試

- pytest 70 項、Node 16 項全部通過。新增的測試涵蓋：
  - 伺服器拒絕其他網站和其他 Host 名稱的請求
  - 一次只能跑一個更新
  - 成功、驗證失敗、程式出錯、沒有新檔、取消，以及寫入時不能取消
  - MPC 檔案比對、下載進度、`--if-changed`
- 用 headless Chrome 實際操作一輪：
  - 從沒有資料開始按按鈕 → 下載（進度條）→ 解析 → 檢查 → 寫入 → 完成 → 重新載入後顯示「Up to date」
  - 強制重新下載，中途取消
  - 用本機模擬的 MPC 伺服器（同一份 2026-12-24 檔案、限速 8 MB/s），沒有動到 `data/` 和 `site/`；整個更新 43 秒
- 取消後子程序以代碼 143 結束，下載到一半的 `.part` 檔已清掉，舊的壓縮檔完整

## 12. a–e–i 圖（2026-12-26）

需求：多一個分頁看所有天體的 a–e、a–i 分布，並且可以篩選。

### 12.1 做法：整份根數送到瀏覽器

原本第 4 節規劃用預先算好的密度格點（`grids/`，0.15 MB），只能依軌道類型開關。要依 H、U、flag 等任意組合篩選，格點做不到，所以改成把每個天體的根數整份送到瀏覽器，在瀏覽器裡篩選、計數：

- 資料檔 `data/elements/elements.bin.gz`，每個天體 18 bytes：編號（uint32）、a（float32）、e 與 i（uint16，步長 0.000015 與 0.0027°）、H（int16，0.01 等）、U、軌道類型、flag 位元、區段（各 uint8）
- 每一欄依位元組拆成「位元組平面」再 gzip，比逐列存小約 10%。用 155 萬筆的 7 月檔實測：解壓前 12.3 MB、解壓後 28 MB；gzip 等級 6 只要 0.5 秒（等級 9 要 4.6 秒，只小 0.6%）
- 列的順序和 `objects/` 分片相同：編號天體依編號，其餘依代號排序。未編號天體的代號另外放在 `elements/keys.txt.gz`（1.5 MB），只在要顯示名稱、點選或匯出時才載入
- 版面寫在 `elements/index.json`，瀏覽器依它解碼；有測試確認 Python 寫出的檔案和瀏覽器（在 Node 裡執行）讀到的值一致
- 整個建置多 4 秒（30 秒，記憶體高峰 1.7 GB）

### 12.2 頁面

| 功能 | 說明 |
| --- | --- |
| 兩張圖共用 a 軸 | 上面 a–e、下面 a–i；拖曳框選放大，兩張一起縮放；雙擊或「Reset zoom」回到原本的視角 |
| 視角 | Inner solar system（0.5–5.6 au）、Main belt（1.75–3.75 au）、Outer solar system（5–200 au，對數 a）、Whole catalogue（0.3–10,000 au，對數 a） |
| 密度與單點 | 視野內超過 4,000 顆時畫成每格的數量（對數色階，單一藍色由淺到深，深色模式另外選色，都通過色彩檢查）；放大後會依新範圍重新計數，所以越放大越細。4,000 顆以下改畫成點，滑過顯示根數，點一下開啟天體頁 |
| 篩選（同一列，在圖上方） | 軌道類型、區段（編號／多衝／單衝）、只看 NEO／NEO ≥ 1 km／PHA／命名／critical list、H 範圍、U 上限 |
| 參考標記（可關閉） | 水星到海王星的位置；木星 3:1、2:1、5:2、3:2、4:1、7:3 與海王星 3:2、2:1、5:2、5:3、4:3 共振（標籤太擠時保留較重要的）；q = 1.3、1.665、30.1 au 曲線 |
| 標記天體 | 輸入編號、名稱或代號；從天體頁的「This object in the a–e–i plots」連過來時，自動選能看到它的最細視角 |
| 表格 | 視野內各軌道類型的數量（和通過篩選、全部比較）；視野內最亮的 15 顆 |
| 匯出 | 視野內的天體存成 CSV（數值是圖用的精度，完整精度在天體頁） |
| 網址 | 篩選、視角、標記都寫在網址參數，可以分享，例如 `structure.html?only=pha&hmax=20` |

效能（155 萬筆）：在 Node 裡解碼 0.12 秒；每次篩選或重新計數 6–13 毫秒。本機載入整頁約 1.7–3.7 秒（含從 CDN 載入 Plotly）。

### 12.3 測試

- pytest 72 項、Node 23 項全部通過。新增：資料檔每欄和原始紀錄一致（a 為 float32，e、i 誤差在半個步長內）、順序和代號檔、flag 位元與總覽數字一致；瀏覽器解碼器讀 Python 寫出的檔案；篩選、視野範圍、計數格、最亮天體、CSV、網址參數、共振位置
- 用 headless Chrome 對 7 月的資料操作一輪：各視角、框選放大與雙擊復原、格子提示、只看 Trojan、PHA 且 H ≤ 20（893 顆，畫成點）、點選開啟天體頁、匯出 CSV、標記 Ceres 與 Eris、深色模式、500 px 寬、沒有 a–e–i 資料時的說明。除了「沒有資料」那份網站預期的 404 以外，沒有錯誤

### 12.4 注意

- 公開網站多約 14 MB；每次開 a–e–i 頁要下載 12 MB（有進度條）
- 現有的網站要重新建置一次才會有 `elements/`；在那之前頁面會說明要先按總覽頁的下載按鈕
- 外海王星區有一些水平、垂直的條紋，來自短弧軌道假設的離心率（U = E），不是畫圖造成的

