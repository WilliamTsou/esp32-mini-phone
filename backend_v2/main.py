"""
相容轉接檔 — 舊的一整包 main.py 已經拆成分層架構了。

真正的程式現在分在：
    app.py            介面層（FastAPI 端點）
    pipeline.py       協調層（一條龍 + 計時）
    agent.py          邏輯層（代理迴圈 + 記憶）
    services/stt.py   實作層 · 聽寫（Whisper）
    services/llm.py   實作層 · 問答（Claude + 重試）
    services/tts.py   實作層 · 發音（edge-tts）
    tools.py          工具層（get_time / get_weather）
    config.py         設定層（常數集中）
    utils.py          共用小工具

建議以後用：uvicorn app:app --reload
這一行只是讓舊指令 uvicorn main:app 也還能動。
"""

from app import app  # noqa: F401
