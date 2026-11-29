# ESP32 語音助理 — 後端

錄音進來 → 聽懂 → 問 Claude → 轉成語音回去。一台小手機裡的語音助理後端。

## 架構（分層）

依賴方向只往下，下層永不認識上層（所以不會有循環依賴）：

```
app.py        介面層    FastAPI 端點，只收請求、回結果
  └ pipeline.py   協調層    總指揮：STT → LLM → TTS 串起來 + 計時
      └ agent.py      邏輯層    代理迴圈（工具呼叫）+ 對話記憶
          ├ services/llm.py   實作層   問答：Claude + 忙線重試
          ├ services/stt.py   實作層   聽寫：faster-whisper
          ├ services/tts.py   實作層   發音：edge-tts
          └ tools.py          工具層   get_time / get_weather
config.py     設定層    所有常數集中（模型、聲音、記幾則…）
utils.py      共用      存檔 / 計時字串 / 寫 metrics
```

換引擎只改對應的實作層一個檔，別層不動——這就是分層的好處。

## 怎麼跑

```bash
conda activate esp32
pip install -r requirements.txt
cp .env.example .env          # 然後把 .env 裡的金鑰換成你自己的
uvicorn app:app --reload
```

打開 http://127.0.0.1:8000/docs 測試。

> 注意：用 VS Code 時請「直接開 backend 這個資料夾」當根目錄，
> 不要開外層資料夾，否則 Pylance 會把 import 自動改成錯的套件前綴。

## 端點

| 方法 | 路徑 | 做什麼 |
|------|------|--------|
| GET  | `/`       | 健康檢查 |
| POST | `/ask`    | 收文字 → 問 Claude → 回文字 |
| POST | `/speak`  | 收文字 → 轉語音 → 回聲音 |
| POST | `/voice`  | 收錄音 → 聽懂 → 問 Claude → 轉語音 → 回聲音（完整一條龍）|

## 測試 / 量測

```bash
python tests/list_models.py            # 列出可用的 Claude 模型
python tests/test_tools.py             # 測工具（時間 / 天氣），後端要先跑著
python tests/benchmark.py tests/test.wav 10 3   # M0 基準線：打 10 次、間隔 3 秒
```

## 版本

- **V1** — 基本 prototype：一條龍跑通（錄音→文字→AI→語音）。
- **V2** — 優化：分層重構、串流（降低第一次出聲延遲）、prompt caching。
