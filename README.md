# esp32-mini-phone
 
自製 ESP32-S3 小手機的**語音助理後端**。
 
一句話：對著它講話 → 它聽懂 → 問 Claude → 把答案唸回來給你聽。
 
目前進度在後端（`backend_v2/`）：一條龍跑通，並做了分層重構。硬體（錄音、喇叭、4G）之後接。
 
---
 
## 專案結構
 
```
ESP32_project/
├─ README.md          ← 你現在看的這份（專案總覽）
├─ .gitignore
└─ backend_v2/        ← 後端程式（分層架構）
   ├─ app.py          介面層：FastAPI 端點
   ├─ pipeline.py     協調層：STT → LLM → TTS 串起來 + 計時
   ├─ agent.py        邏輯層：代理迴圈（工具）+ 對話記憶
   ├─ services/
   │  ├─ llm.py       實作層：Claude 問答 + 忙線重試
   │  ├─ stt.py       實作層：faster-whisper 聽寫
   │  └─ tts.py       實作層：edge-tts 發音
   ├─ tools.py        工具層：get_time / get_weather
   ├─ config.py       設定層：所有常數集中
   ├─ utils.py        共用小工具
   ├─ tests/          測試與量測腳本
   ├─ requirements.txt
   └─ .env.example    金鑰範本（複製成 .env 用）
```
 
**分層原則**：依賴只往下，下層永不認識上層，所以換引擎只改一個檔，也不會有循環依賴。
 
---
 
## 環境建置（第一次設定）
 
### 1. 需求
- Python 3.11（建議；3.13 某些套件的輪子可能有問題）
- Anaconda / Miniconda
- 一把 Anthropic API 金鑰（<https://console.anthropic.com> → API Keys → Create Key）
- 要連網（Claude 問答、edge-tts 發音都靠網路）
### 2. 建立並啟用 conda 環境
```bash
conda create -n esp32 python=3.11
conda activate esp32
```
> 之後**每次**打開新的終端機，第一件事都要 `conda activate esp32`，
> 看到提示字首變成 `(esp32)` 才對。套件是裝在這個環境裡，base 沒有。
 
### 3. 安裝套件
```bash
cd backend_v2
pip install -r requirements.txt
```
第一次啟動時 faster-whisper 會自動下載語音模型（約 150MB），需要連網、會等一下。
 
### 4. 放入金鑰
```bash
# 在 backend_v2/ 裡
copy .env.example .env      # Windows PowerShell 用 copy；Mac/Linux 用 cp
```
打開 `.env`，把金鑰換成你自己的：
```
ANTHROPIC_API_KEY=sk-ant-你的金鑰
```
> `.env` 已被 `.gitignore` 擋住，不會進 git。**絕對不要**把真金鑰 commit 上去。
 
---
 
## 怎麼跑
 
```bash
conda activate esp32
cd backend_v2
uvicorn app:app --reload
```
打開 <http://127.0.0.1:8000/docs> 就能測試各個端點。
 
---
 
## 端點
 
| 方法 | 路徑 | 做什麼 |
|------|------|--------|
| GET  | `/`       | 健康檢查 |
| POST | `/ask`    | 收文字 → 問 Claude → 回文字 |
| POST | `/speak`  | 收文字 → 轉語音 → 回聲音 |
| POST | `/voice`  | 收錄音 → 聽懂 → 問 Claude → 轉語音 → 回聲音（完整一條龍）|
 
---
 
## 測試 / 量測
 
```bash
# 後端要先跑著，另開一個 (esp32) 終端機
python tests/list_models.py                      # 列出可用的 Claude 模型
python tests/test_tools.py                       # 測工具（時間 / 天氣）
python tests/benchmark.py tests/test.wav 10 3    # M0 基準線：打 10 次、間隔 3 秒
```
`benchmark.py` 會把每階段耗時寫進 `metrics.csv`，算出 p50 / p95，看哪一段最該優化。
 
---
 
## 版本
 
- **V1** — 基本 prototype：一條龍跑通（錄音 → 文字 → AI → 語音）。
- **V2** — 優化：
  - **V2.0** 分層重構 ✅
  - **V2.1** 串流：降低「第一次出聲」延遲（進行中）
  - **V2.2** prompt caching：省錢、稍快
  - **V2.3** model routing：複雜問題自動升級模型
## 疑難排解
 
- **`ModuleNotFoundError`**：多半是忘了 `conda activate esp32`，人還在 `(base)`。
- **import 出現 `backend_v2.` 前綴報錯**：VS Code 開到了外層資料夾，Pylance 亂加前綴。改成「開啟資料夾」選 `backend_v2`，或把 import 改回 `from services import ...`。
- **`model 不存在`**：跑 `python tests/list_models.py` 查最新型號，改 `config.py` 的 `CLAUDE_MODEL`。
 