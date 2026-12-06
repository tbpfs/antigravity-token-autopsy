<p align="center">
  <img src="assets/logo.svg" width="84" alt="Antigravity Token Autopsy Logo" />
</p>

<h1 align="center">Antigravity Token 抓漏達人（Token Autopsy）</h1>

<p align="center">
  <a href="README.md">English</a> · <b>繁體中文</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/依賴-0%20(純%20Python%20標準庫)-22c55e?style=flat-square" alt="零依賴" />
  <img src="https://img.shields.io/badge/網路連線-0%20次%20(100%25%20本機離線)-0ea5e9?style=flat-square" alt="純本機離線" />
  <img src="https://img.shields.io/badge/Antigravity-MCP%20App%20側欄%20%2B%20Skill-a855f7?style=flat-square" alt="MCP App + Skill" />
  <img src="https://img.shields.io/badge/授權-MIT-blue?style=flat-square" alt="MIT 授權" />
</p>

> **你的 Antigravity 週額度不是莫名消失的。**  
> **幾秒揪出偷吃你 60%+ Token 的 4 個隱藏元兇——純 Python 零依賴、100% 離線、一鍵止血交接。**

<p align="center">
  <img src="assets/preview-demo.svg" width="100%" alt="Antigravity Token 抓漏達人脫敏示範預覽：四大兇手、思考強度佔比、7 天趨勢圖與一鍵濃縮開新對話" />
</p>

<p align="center">
  🎬 <b>實機影片演示：</b> <a href="https://youtu.be/Jyfxb6MwXzA">16:9 完整教學長片（2 分 12 秒）</a> · <a href="https://youtube.com/shorts/OIXdrpJNdRE">9:16 艾莉精華 Shorts（49 秒）</a>
</p>

---

## 為什麼不做第 72 個「Token 監控儀表板」？

市面上的 Token 統計工具只會告訴你「今天燒了 1.5 億 Token」，看完依然不知道**額度到底怎麼蒸發的**、更不知道**下一步怎麼修**。

**Antigravity Token 抓漏達人** 是一套以 **Python 3.10+ 純標準庫** 打造的 Google Antigravity **MCP App 側欄（`aux_pane` + `global`）＋ 內建診斷 Skill（`token-audit`）**（免 `node_modules`、免常駐背景服務、零外部網路呼叫），嚴格按選定天數（預設 `7` 天）精算四大兇手與思考強度消耗：

| 隱藏元兇 | 實測抓漏邏輯 | 內建止血處方 |
| :--- | :--- | :--- |
| **1. 馬拉松雪球稅** | 抓出 `≥ 150 步` 或峰值上下文 `≥ 200K` 的超長對話，精算它們**在本時間視窗內**吃掉幾 % 新 Token | 卡片紅燈警示 ＋ **✂️ 一鍵濃縮開新對話（`target: "new"`）** |
| **2. 切模型斷快取稅** | 偵測在 `≥ 100K` 高上下文中途切換模型導致 KV Cache 歸零的次數與白燒 Token 數 | 量化冤枉錢 Token，提醒長對話內鎖定模型 |
| **3. 子代理與截圖黑洞** | 抓出藏在背景狂吞截圖、或快取命中率跌破 `60%` 的異常子代理 | 直接標出漏口子代理 ID、截圖數與快取命中率 |
| **4. 背景配置與思考膨脹** | 盤點 `GEMINI.md`、已裝外掛與 Skills 的每輪固定底薪、`thinking` 倍率與 **思考強度階級（`Extra High` / `High` / `Medium` / `Low`）消耗佔比** | 精準揪出過肥外掛與高思考深度浪費 |

---

## 核心特色

- **🔬 四大元兇抓漏卡 ＋ 0–100 健康分**：一打開側欄就知道該先修哪一項（無近期紀錄時顯示 `--`）。
- **⚡ 思考強度階級（Effort Tier）消耗拆解**：直接量化 `Extra High` / `High` 與 `Medium` / `Low` 各自的燒額度佔比。
- **📈 按日複合趨勢圖（純原生 SVG）**：長條顯示每日新增 Token（`In + Out`），折線可切換 `步數` 或 `Cache 命中率 (%)`，支援深淺色主題、觸控與鍵盤焦點檢視。
- **✂️ 一鍵濃縮開新對話**：紅燈高耗能對話旁直接按一鍵，自動萃取經密鑰脫敏的精簡交接摘要並啟動全新乾淨對話（不支援開新窗的視圖提供誠實剪貼簿與手動 `Ctrl+C` 降級）。
- **📤 一鍵複製「去識別化戰績卡」**：不含任何對話標題、ID 或路徑，放心貼到 Reddit / X / Threads 討論。
- **🧪 一鍵切換 `Demo` 脫敏示範模式**：右上角點一下即可切換 100% 虛構資料，拍教學影片與截圖零隱私外洩。
- **🌐 內建中英雙語切換（`EN / 繁中`）** ＋ **隨附 `token-audit` Skill**（對話直接問「分析我為什麼耗這麼多 token」即可自動輸出完整處方簽）。

---

## 資安與隱私保證（`🟢 唯讀本機`）

- **零外部連線**：後端 Python 與前端 HTML 全程零 `urllib` / `requests` / `http.client` / `socket` / `fetch` / `WebSocket`（由自動化靜態掃描測試強制把關）。
- **零第三方依賴**：純 Python 3.10+ 標準庫 ＋ 單檔自包含 HTML/SVG，運行於 Antigravity 預設 `default-src 'none'` 沙盒 iframe（零外部白名單網域）。
- **誠實透明的本機讀取與自動脫敏**：本機唯讀解析 `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` 之 token 統計欄位，並僅於本機擷取截斷後的對話標題與尾端摘要供介面顯示與可選的 Smart Handoff 使用（內建 API Key／Bearer Token／本機路徑自動 `[REDACTED]` 遮罩），搭配 `~/.gemini/config/` 目錄數量計數；絕不讀取 `.env` 或憑證，絕不將任何資料傳出本機。

---

## 30 秒安裝

**系統需求**：本機已安裝 **Python 3.10+**（macOS/Linux 通常為 `python3`，Windows 為 `python`）。

### macOS / Linux（一行指令，若無 `python` 別名會自動改為 `python3`）

```bash
git clone https://github.com/tbpfs/antigravity-token-autopsy.git ~/.gemini/config/plugins/antigravity-token-autopsy && (command -v python >/dev/null 2>&1 || sed -i.bak 's/"python"/"python3"/' ~/.gemini/config/plugins/antigravity-token-autopsy/mcp_config.json)
```

### Windows PowerShell

```powershell
git clone https://github.com/tbpfs/antigravity-token-autopsy.git "$env:USERPROFILE\.gemini\config\plugins\antigravity-token-autopsy"
```

安裝完成後在 Antigravity（若未出現可於 **MCP Servers** 設定重載或重開 Antigravity）：
1. 點右側輔助側欄上方的 **`+`** ➔ 選擇 **Token Autopsy**（或從左側主選單開啟全頁視圖）。
2. 或直接在對話框輸入：**「分析我為什麼耗這麼多 token」** 觸發內建 `token-audit` Skill。

### 使用 `--demo` 安全預覽與錄影
隨時點擊右上角 **`Demo`** 按鈕，或直接以示範模式啟動伺服器測試：

```bash
python3 server/server.py --demo   # macOS / Linux（Windows 請用 python）
```

---

## 執行自動化測試

```bash
python3 -B -m unittest discover -s tests -v   # macOS / Linux（Windows 請用 python）
```

測試涵蓋跨週時間視窗隔離、Python 3.10 RFC3339Nano 時間戳相容性、四大兇手偵測、思考強度拆解、密鑰脫敏與 symlink／路徑遍歷防護、`--demo` 狀態保護、MCP stdio JSON-RPC 異常韌性，以及橫跨 `.py` 與 `app.html` 的靜態零聯網安全掃描。

---

## 延伸閱讀、支持與團隊導入

由 **紫楓（Purple Maple）** 開發維護，分享 AI 工程實戰、地端自動化與自我進化工作流：
- **換算百萬 Token 等值 API 月費（USD）**：[TokenBench Lab (radar.ai-purplemaple.com)](https://radar.ai-purplemaple.com/) — 每日同步 LiteLLM 官方單價，支援 Cache Read 折抵試算
- **省 60% Token 實戰指南與工程專書**：[learn.ai-purplemaple.com](https://learn.ai-purplemaple.com)
- **官方作品集與工具**：[ai-purplemaple.com](https://ai-purplemaple.com)
- **X 最新動態**：[@tbpfs1](https://x.com/tbpfs1)
- **這套工具幫你保住這週配額了嗎？** 歡迎給個 GitHub Star、分享你的去識別化戰績卡；若需要企業／團隊 AI 工作流架構診斷與省額度導入，歡迎來信：`commission@ai-purplemaple.com`。
