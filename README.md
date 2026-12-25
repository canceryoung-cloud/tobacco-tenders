# 台灣菸品相關標案整理（每天自動更新）

這個專案會：

1. 每天凌晨 3 點（台灣時間），由 GitHub 自動去抓政府採購標案裡標題含「菸」「煙」的公告；
2. 把結果存成 `data/tenders.json`；
3. 網頁（`index.html`）讀這個檔案顯示，頁面最上方會寫「最後更新時間」；
4. **抓取失敗時，舊資料原封不動保留**，網頁照常顯示上一次成功的資料。若超過 3 天沒更新，網頁會出現黃色警告。

全程免費，不需要自己的伺服器，也不用寫程式。

> 資料說明：API 對單一關鍵字最多回傳約 1 萬筆。程式用「菸害」「戒菸」「電子煙」等多組較細的關鍵字交叉補足，並且每次與舊資料合併累積，所以資料會隨時間越來越完整。網頁上的「分類」可把菸害防制、戒菸服務、菸蒂與環境清潔、電子煙，與臺灣菸酒公司的製造採購分開看。
照著下面一步一步做，約 30～40 分鐘。

---

## 事前準備（需要 3 樣東西）

| 要準備的 | 說明 |
|---|---|
| 一個 Email | 註冊 GitHub 與 Cloudflare 用 |
| 標案 API 的 token（多半不需要） | 若 API 不需要就不用準備。見下方「第 0 步」 |
| 這個專案的檔案 | 就是你拿到的 `tobacco-tenders.zip`，先**解壓縮**備用 |

### 第 0 步：確認標案 API 能不能直接用

標案資料由 g0v／OpenFun 整理成 API，網址是 <https://pcc-api.openfun.app/>。

用瀏覽器打開 <https://pcc-api.openfun.app/api/searchbytitle?query=菸>：

- **看到一大串 JSON 文字（內容有 records）**：不需要 token。**跳過第 4 步**，其他照做。
- **看到 401／403 或要求 token**：請到 <https://github.com/openfunltd/pcc-viewer> 的 Issues 詢問維護者如何申請個人用 token，取得後再做第 4 步。
- **看到「驗證你是人類」的畫面**：代表有機器人防護，自動抓取可能會被擋，請回報給 Claude 評估改用官方開放資料集。

---

## 第 1 步：註冊 GitHub 帳號

GitHub 是存放程式與資料的地方，也是每天自動執行抓取的地方。

1. 打開 <https://github.com/signup>。
2. 輸入 Email、設定密碼、取一個使用者名稱，依指示完成驗證。
3. 到信箱收驗證碼並輸入。完成後登入。

（已經有帳號的人直接登入即可。）

## 第 2 步：建立「儲存庫」（repository）

儲存庫就是一個放專案檔案的資料夾。

1. 登入 GitHub 後，按右上角的 **「+」** → **New repository**。
2. **Repository name** 填 `tobacco-tenders`（英文小寫、用連字號）。
3. 選 **Public**（公開）。
   - 公開的好處：GitHub 自動執行的時間不限量、也最單純。你的 token 放在 Secrets 裡，不會被公開看到。
   - 標案資料本來就是公開資料。
4. 其他選項**都不要勾**（不要勾 Add a README），然後按綠色的 **Create repository**。

## 第 3 步：上傳檔案

### 3-1 上傳主要檔案

1. 把 `tobacco-tenders.zip` 解壓縮，打開解壓縮出來的 `tobacco-tenders` 資料夾。
2. 在剛建立的儲存庫頁面，找到藍色小字 **「uploading an existing file」**，點進去。
3. 把資料夾裡面的這些項目，**用滑鼠拖曳**到網頁的虛線框中：
   - `index.html`
   - `README.md`
   - `data` 資料夾
   - `scripts` 資料夾
   - `workflow-copy` 資料夾（下一步會用到）
4. 等檔案列表出現後，捲到頁面最下面，按綠色的 **Commit changes**。

> 看到 `.github` 資料夾的人（Windows 通常看得到，Mac 預設是隱藏的）：可以一起拖曳上傳，上傳後**跳過 3-2**。看不到也沒關係，下一步用貼上的方式處理。

### 3-2 建立自動排程檔

這個檔案告訴 GitHub「每天幾點要做什麼事」。因為名稱以點開頭的資料夾不好拖曳，所以改用貼上的：

1. 在儲存庫首頁，按 **Add file** → **Create new file**。
2. 上方檔名欄位輸入：`.github/workflows/update.yml`
   （輸入每一個 `/` 時，網頁會自動把前面的字變成資料夾，這是正常的。）
3. 在你電腦上用「記事本」（Windows）或「文字編輯」（Mac）打開解壓縮資料夾裡的 `workflow-copy/update.yml`，全選、複製。
4. 回到網頁，貼到下方的大編輯框。
5. 按右上角綠色的 **Commit changes…**，在跳出的視窗再按一次 **Commit changes**。

## 第 4 步：把 token 存進 GitHub Secrets（保險箱）——沒有 token 就跳過這一步

1. 在儲存庫頁面，點上方的 **Settings**（設定）。
2. 左邊選單找到 **Secrets and variables** → 點開 → **Actions**。
3. 按綠色的 **New repository secret**。
4. **Name** 填：`PCC_API_TOKEN`（一個字都不能錯，要全大寫）。
5. **Secret** 貼上你的 token。
6. 按 **Add secret**。

存好之後，連你自己都看不到內容，只有自動執行的程式能使用，這就是它安全的原因。

## 第 5 步：手動執行第一次更新

不用等到半夜，現在就跑一次來確認有沒有成功：

1. 點儲存庫上方的 **Actions**。
2. 如果出現一個要你同意的畫面，按 **I understand my workflows, go ahead and enable them**。
3. 左邊點 **每日更新標案資料**。
4. 右邊有一條藍色提示 "This workflow has a workflow_dispatch event trigger"，在它右邊按 **Run workflow** → 再按綠色的 **Run workflow**。
5. 重新整理頁面，會看到一列黃色圓圈（執行中）。**第一次要抓全部歷史資料，可能需要幾分鐘到十幾分鐘**，耐心等。
6. 變成**綠色打勾 ✓** = 成功。回到儲存庫首頁，點 `data` → `tenders.json`，裡面應該有很多資料了。

如果是**紅色叉叉 ✗**，請跳到最下面的「常見問題」。

## 第 6 步：用 Cloudflare Pages 把網頁放上網

1. 打開 <https://dash.cloudflare.com/sign-up> 註冊並登入 Cloudflare（免費方案即可）。
2. 左邊選單點 **Workers & Pages**（有時叫 Compute / Workers & Pages）。
3. 按 **Create application**（建立應用程式）→ 找 **Pages** → **Connect to Git**（連接到 Git）。
4. 按 **Connect GitHub**，登入並授權。授權時選「**Only select repositories**」，勾選 `tobacco-tenders`，儲存。
5. 回到 Cloudflare，選你的 `tobacco-tenders` 儲存庫，按 **Begin setup**。
6. 設定畫面這樣填：
   - **Project name**：隨你取（會變成網址的一部分，例如 `tobacco-tenders` → `tobacco-tenders.pages.dev`）
   - **Production branch**：`main`
   - **Framework preset**：`None`
   - **Build command**：**留空**
   - **Build output directory**：填 `/`
7. 按 **Save and Deploy**。約 1 分鐘後，畫面會顯示你的網址，例如 `https://tobacco-tenders.pages.dev`。
8. 點進去，就能看到網頁。最上面應該有「最後更新：……」。

完成！從此以後：GitHub 每天自動更新資料 → Cloudflare 偵測到有新內容 → 自動重新發佈網頁，你什麼都不用做。

> 想用自己的網域（例如 `tenders.example.com`）：在 Cloudflare 的這個專案裡，點 **Custom domains** → **Set up a custom domain** 照指示做即可。

---

## 日常使用與維護

**怎麼確認它有在運作？**
看網頁最上方的「最後更新」時間；或到 GitHub 的 **Actions** 頁面，每天會有一列執行紀錄（綠色 ✓ 表示成功）。

**抓取失敗會怎樣？**
- 舊資料完全不會被動到，網頁繼續顯示上一次成功的資料。
- GitHub 通常會寄一封失敗通知到你的信箱。
- 若連續超過 3 天沒更新，網頁會自動顯示黃色警告。

**想改搜尋的關鍵字？**
在 GitHub 打開 `scripts/fetch_tenders.py`，按右上角的鉛筆圖示 ✏️ 編輯，找到 `"菸,煙,菸害防制,電子煙,…"` 那一行，用逗號增減關鍵字，再按 **Commit changes**。下一次執行就會生效。

**想改執行時間？**
編輯 `.github/workflows/update.yml` 裡的 `cron: "0 19 * * *"`。GitHub 用 UTC 時間，台灣時間 = UTC + 8 小時。例如要台灣早上 6 點，就是 UTC 22 點 → `"0 22 * * *"`。

**想暫停自動更新？**
Actions → 左邊選 **每日更新標案資料** → 右上角 `⋯` → **Disable workflow**。

**token 到期或換新的？**
Settings → Secrets and variables → Actions → 點 `PCC_API_TOKEN` 右邊的鉛筆 → 貼上新的 token → Update secret。

---

## 常見問題

**Q1：Actions 顯示紅色 ✗，怎麼看原因？**
點進那一列 → 點左邊的 `update` → 點開紅色的「抓取標案資料」那一步，看最後幾行：
- `API 拒絕存取（HTTP 401/403）`：可能是 token 填錯、過期，Secret 名稱不是 `PCC_API_TOKEN`（回第 4 步檢查），也可能是 API 前面的 Cloudflare 機器人防護擋下了自動請求（標案 API 公告過會阻擋機器人爬蟲）。若 token 確定正確仍持續 403，請改用官方開放資料集當資料來源（可請 Claude 協助改寫腳本）。
- `沒有設定 PCC_API_TOKEN`：Secret 沒建立成功，或名稱打錯。回第 4 步檢查。
- `請求失敗（已重試 5 次）`：標案 API 暫時有問題。不用處理，隔天會自動再試；也可以稍後手動再執行一次（第 5 步）。

**Q2：「有變動才提交」那一步失敗，訊息有 `Permission denied` 或 `403`？**
到 Settings → Actions → General → 最下面 **Workflow permissions** → 選 **Read and write permissions** → Save，然後重新執行一次。

**Q3：網頁顯示「目前還沒有資料」？**
代表第 5 步還沒成功執行過。先完成第 5 步，等 Cloudflare 重新發佈（約 1 分鐘）再重新整理。

**Q4：網頁的資料沒有更新？**
先看 GitHub 的 `data/tenders.json` 是不是已經更新（點進去看右上角的時間）。若已更新但網頁還是舊的，按 `Ctrl + F5`（Mac：`Cmd + Shift + R`）強制重新整理；仍然不行就到 Cloudflare 專案的 **Deployments** 看最近一次部署是否成功。

**Q5：GitHub 說很久沒活動，排程被停用了？**
GitHub 規定長時間沒有任何活動的儲存庫會暫停排程。這個專案每天都會自動提交一次，通常不會遇到；若真的遇到，到 Actions 頁面按 **Enable workflow** 即可。

**Q6：搜尋結果好像漏了某些案子？**
搜尋是比對「標案名稱」文字。名稱裡沒有「菸」或「煙」的案子（例如只寫「健康促進」「查緝」）不會被收錄。可依上面「想改搜尋的關鍵字」增加關鍵字。

---

## 專案內容一覽

```
index.html                   網頁本體（讀取 data/tenders.json 顯示）
data/tenders.json            抓到的資料（由自動排程更新，請勿手動編輯）
scripts/fetch_tenders.py     抓取腳本（只用 Python 內建功能，不需安裝套件）
.github/workflows/update.yml 每日自動執行的排程設定
workflow-copy/update.yml     上面那個檔案的副本（方便複製貼上，之後可刪除）
```

資料來源：行政院公共工程委員會「政府電子採購網」，經 g0v／OpenFun 標案 API 整理。僅供參考，正式資訊請以官方公告為準。
