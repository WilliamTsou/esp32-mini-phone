"""
串流小實驗 — 用眼睛看懂 yield 和 stream 是什麼感覺（純文字，不碰音訊）。

用法（在 backend_v2/，先 conda activate esp32）：
    python tests/demo_stream.py

你會看到兩個重點：
  Part 1：yield 讓一個函式「做一個、吐一個」，而不是「全部做完才一次給」。
  Part 2：Claude 串流讓答案「一小段一小段冒出來」，而不是「等整段才出現」。
這就是 V2.1 /voice_stream 變快的核心原理。
"""

import time

from dotenv import load_dotenv
import anthropic


# ========== Part 1：純 Python 的 yield（跟 AI 無關，先感受「邊做邊吐」）==========
def count_slowly(n):
    """
    一般函式是「全部算完才 return 一包」；
    yield 則是「算好一個就先交出去，不等後面」—— 這種函式叫『產生器(generator)』。
    """
    for i in range(1, n + 1):
        time.sleep(0.3)      # 假裝每個數字要算 0.3 秒
        yield i              # 算好一個就先吐出去


print("=== Part 1：yield（數字會一個一個慢慢冒出來）===")
for x in count_slowly(5):    # for 每「接到」一個，就馬上處理，不必等全部
    print("  拿到", x)


# ========== Part 2：Claude 串流（token 一小段一小段吐）==========
load_dotenv()                # 讀 .env 的 ANTHROPIC_API_KEY
claude = anthropic.Anthropic()

print("\n=== Part 2：Claude 串流（字會像打字一樣一直冒）===")
print("AI：", end="", flush=True)   # end='' 不換行、flush 立刻顯示

# .stream(...) 跟 .create(...) 幾乎一樣，差別是它「邊生成邊給」
with claude.messages.stream(
    model="claude-haiku-5-5",
    max_tokens=200,
    messages=[{"role": "user", "content": "用三句話介紹台北"}],
) as stream:
    for text in stream.text_stream:   # 每吐一小段文字，就馬上印出來
        print(text, end="", flush=True)

print()   # 最後補一個換行
print("\n看懂了嗎？字是一段一段冒出來的，不是等整句才出現 —— 這就是串流。")
