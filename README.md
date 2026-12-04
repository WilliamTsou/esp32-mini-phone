# esp32-mini-phone

自製 ESP32-S3 小手機的**語音助理後端**。

對它講話 → 它聽懂 → 查資料/查工具 → 把答案唸回來。目前能力：語音問答、查時間/天氣（工具）、串流邊講邊播、認識主人（知識庫 RAG）、對話記憶。

---

## 專案結構

```
ESP32_project/
├─ README.md
├─ .gitignore
└─ backend_v2/                後端（分層架構）
   ├─ app.py                  介面層：FastAPI 端點
   ├─ pipeline.py             協調層：STT → LLM → TTS 串起來 + 計時
   ├─ agent.py                邏輯層：代理迴圈（工具）+ 記憶 + RAG 檢索
   ├─ services/
   │  ├─ llm.py               Claude：一次講完 / 串流 + 重試
   │  ├─ stt.py               faster-whisper 聽寫
   │  ├─ tts.py               edge-tts 發音（同步 / async）
   │  └─ rag.py               embedding 向量檢索
   ├─ tools.py                get_time / get_weather（含快取、平行）
   ├─ config.py               設定集中
   ├─ utils.py                共用小工具
   ├─ knowledge/              RAG 知識庫
   │  ├─ esp32_manual.txt         小手機說明（進 git）
   │  ├─ about_me.example.txt     個資範本（進 git）
   │  └─ about_me.txt             你的個資（被 gitignore 擋住，不上傳）
   ├─ tests/
   │  ├─ benchmark.py             /voice 總時間
   │  ├─ bench_stream.py          /voice_stream 第一次出聲
   │  ├─ demo_rag.py              RAG 原理 demo
   │  ├─ test_tools.py            工具測試
   │  └─ list_models.py           列出可用模型
   ├─ requirements.txt
   ├─ docs/                   報告（架構、串流、技術原理）
   └─ .env.example            金鑰範本
```

**分層原則**：依賴只往下，換任一層只改一個檔，不會有循環依賴。

---

## 環境建置（第一次設定）

```bash
conda create -n esp32 python=3.11
conda activate esp32
cd backend_v2
pip install -r requirements.txt          # 含 sentence-transformers（會裝 torch，約數百 MB）
copy .env.example .env                    # Mac/Linux 用 cp；再把 .env 填成你的金鑰
copy knowledge\about_me.example.txt knowledge\about_me.txt   # 填你的個資
```

> - 金鑰到 <https://console.anthropic.com> → API Keys → Create Key，貼進 `.env`。
> - 第一次啟動會下載 Whisper（約 150MB）和 embedding 模型（約 400MB），要連網、會等一下。
> - `.env` 和 `about_me.txt` 都被 `.gitignore` 擋住，不會上傳。

---

## 怎麼跑

```bash
conda activate esp32
cd backend_v2
uvicorn app:app --reload --reload-include "*.txt"    # 連知識庫 .txt 改動也會自動重建索引
```
開機看到 `[rag] 建立索引完成，共 N 段` 代表知識庫載好了。打開 <http://127.0.0.1:8000/docs> 測試。

---

## 端點

| 方法 | 路徑 | 做什麼 |
|------|------|--------|
| GET  | `/`             | 健康檢查 |
| POST | `/ask`          | 收文字 → 問 Claude（工具＋RAG）→ 回文字 |
| POST | `/speak`        | 收文字 → 轉語音 → 回聲音 |
| POST | `/voice`        | 錄音 → 聽懂 → 問 → 轉語音 → 回聲音（一次講完）|
| POST | `/voice_stream` | 同上，但**邊生成邊回傳**，第一句最快出聲 |

---

## 測試 / 量測

```bash
python tests/benchmark.py tests/audio/<檔>.m4a 5 3   # /voice 總時間（p50/p95）
python tests/bench_stream.py tests/audio/<檔>.m4a    # /voice_stream 第一次出聲
python tests/demo_rag.py                             # RAG 原理 demo（獨立執行）
python tests/test_tools.py                           # 工具（時間/天氣）
```

---

## 版本

- **V1** — 基本 prototype：一條龍跑通。
- **V2.0** — 分層重構。
- **V2.1** — 串流 + 過場話：第一次出聲 13.5s → 2.9s。
- **V2.2** — 工具快取（geocoding/天氣）+ 多工具平行。
- **V3** — RAG 檢索整合（知識庫 + 每題檢索 + 相似度門檻）。

詳見 `docs/` 裡的架構與技術原理報告。

---

## 疑難排解

- **`ModuleNotFoundError`**：忘了 `conda activate esp32`，人還在 `(base)`。
- **改了知識庫 .txt 沒生效**：`--reload` 預設只看 `.py`；用 `--reload-include "*.txt"`，或手動重啟。
- **RAG 撈到 `___` 空白**：`about_me.txt` 的欄位沒填就整行刪掉；別留空殼進索引。
- **import 出現套件前綴報錯**：VS Code 要「開啟資料夾」選 `backend_v2`，不要開外層。
- **`model 不存在`**：跑 `python tests/list_models.py` 查型號，改 `config.py` 的 `CLAUDE_MODEL`。
