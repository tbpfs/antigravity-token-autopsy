<p align="center">
  <img src="assets/logo.svg" width="84" alt="Antigravity Token Autopsy Logo" />
</p>

<h1 align="center">Antigravity Token 驗屍官（Token Autopsy）</h1>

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
> **10 秒揪出偷吃你 60%+ Token 的 4 個隱藏元兇——純 Python 零依賴、100% 離線、一鍵止血交接。**

<p align="center">
  <img src="assets/preview-demo.svg" width="100%" alt="Antigravity Token 驗屍官脫敏示範預覽：四大兇手、7 天趨勢圖與一鍵濃縮開新對話" />
</p>

---

## 為什麼不做第 72 個「Token 監控儀表板」？

市面上的 Token 統計工具只會告訴你「今天燒了 1.5 億 Token」，看完依然不知道**額度到底怎麼蒸發的**、更不知道**下一步怎麼修**。

**Antigravity Token 驗屍官** 是一套專為 Google Antigravity 打造的 **MCP App 側欄（`aux_pane` + `global`）＋ 內建診斷 Skill（`token-audit`）**，專抓四大吃額度元兇：

| 隱藏元兇 | 實測抓漏邏輯 | 內建止血處方 |
| :--- | :--- | :--- |
| **1. 馬拉松雪球稅** | 抓出 `≥ 150 步` 或峰值上下文 `≥ 200K` 的超長對話，算出它們吃掉整週幾 % 新 Token | 卡片紅燈警示 ＋ **✂️ 一鍵濃縮開新對話（`target: "new"`）** |
| **2. 切模型斷快取稅** | 偵測在 `≥ 100K` 高上下文中途切換模型導致 KV Cache 歸零的次數與白燒 Token 數 | 量化冤枉錢 Token，提醒長對話內鎖定模型 |
| **3. 子代理與截圖黑洞** | 抓出藏在背景狂吞截圖、快取命中率跌破 `60%` 的異常子代理 | 直接標出漏口子代理 ID 與總圖片數 |
| **4. 背景配置與思考膨脹** | 盤點 `GEMINI.md`、已裝外掛與 Skills 的每輪固定底薪，以及 `thinking` vs `output` 倍率 | 精準揪出過肥外掛與高思考深度浪費 |

---

## 核心特色

- **🔬 四大兇手驗屍卡 ＋ 0–100 健康分**：一打開側欄就知道該先修哪一項。
- **📈 近 7 天按日長條＋折線複合圖（純原生 SVG）**：長條顯示每日新增 Token（`In + Out`），折線可切換 `步數` 或 `Cache 命中率 (%)`，滑鼠移上即看當日明細。
- **✂️ 一鍵濃縮開新對話**：紅燈超長對話旁直接按一鍵，自動萃取精簡交接摘要並啟動全新乾淨對話（全頁視圖自動退回一鍵複製）。
- **🧪 一鍵切換 `Demo` 脫敏示範模式**：右上角點一下即可切換 100% 虛構資料，拍教學影片、截圖分享完全不外洩個人對話與專案名稱。
- **🌐 內建中英雙語切換（`EN / 繁中`）** ＋ **隨附 `token-audit` Skill**（對話直接問「分析我為什麼耗這麼多 token」即可自動輸出完整處方簽）。

---

## 資安與隱私保證（`🟢 唯讀本機`）

- **零外部連線**：全專案零 `urllib` / `requests` / `http.client` / `socket`（由自動化單元測試強制驗證）。
- **零第三方依賴**：純 Python 3.10+ 標準庫，免裝 `node_modules`、免升 Node 22。
- **只讀本機統計欄位**：僅讀取 `~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl` 的 token 欄位與目錄計數，絕不讀取任何金鑰、憑證或 `.env`。

---

## 30 秒安裝

Windows PowerShell：

```powershell
git clone https://github.com/tbpfs/antigravity-token-autopsy.git "$env:USERPROFILE\.gemini\config\plugins\antigravity-token-autopsy"
```

macOS / Linux：

```bash
git clone https://github.com/tbpfs/antigravity-token-autopsy.git ~/.gemini/config/plugins/antigravity-token-autopsy
```

安裝完成後在 Antigravity：
1. 點右側輔助側欄上方的 **`+`** ➔ 選擇 **Token Autopsy**（或從左側主選單開啟全頁視圖）。
2. 或直接在對話框輸入：**「分析我為什麼耗這麼多 token」** 觸發內建 `token-audit` Skill。

---

## 執行自動化測試

```bash
python -m unittest discover -s tests -v
```

---

## 作者與延伸閱讀

由 **紫楓（Purple Maple）** 開發維護，分享 AI 工程實戰、地端自動化與 Antigravity 外掛開發：
- 官方作品集：[ai-purplemaple.com](https://ai-purplemaple.com)
- AI 工程實戰專書與文章：[learn.ai-purplemaple.com](https://learn.ai-purplemaple.com)
- X：[@tbpfs1](https://x.com/tbpfs1)
