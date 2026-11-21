"""
測試 AI 的工具（function calling）— 不用錄音，直接打字測。

用法（後端要先跑著）：
    python tests/test_tools.py

它會連續問幾句話，觀察後端那個終端機會印出 [tool] ... 代表哪個工具被呼叫了。
目前真正有接的工具是 get_time（查時間）和 get_weather（查天氣）。
"""

import json
import urllib.request

URL = "http://127.0.0.1:8000/ask"


def ask(question: str) -> str:
    data = json.dumps({"question": question}).encode("utf-8")
    req = urllib.request.Request(
        URL, data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read().decode("utf-8"))["answer"]


if __name__ == "__main__":
    questions = [
        "現在幾點？",              # 應觸發 get_time
        "今天禮拜幾？",            # 應觸發 get_time
        "台北現在天氣怎麼樣？",     # 應觸發 get_weather
        "那東京呢？",              # 應觸發 get_weather（考驗上下文記憶：承接上一句的「天氣」）
    ]
    for q in questions:
        print(f"\n問：{q}")
        print(f"答：{ask(q)}")
