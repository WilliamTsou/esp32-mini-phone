"""
邏輯層 · Agent（代理）— 問答的「大腦迴圈」與對話記憶。

兩個版本：
  - ask_ai(question):     一次講完版（給 /ask、/voice）。AI 用工具、記憶，最後回「整段文字」。
  - stream_ai(question):  串流版（給 /voice_stream）。邊生成邊「逐句吐出語音 mp3」。

串流版是本專案 V2.1 的核心，重點在：
  Claude 吐字（llm.astream）→ 湊滿一句（遇到 。！？換行）→ 立刻 edge-tts 合成 → yield 出去。
  使用者不必等整段講完，第一句好就先聽到。
"""

import config
import tools
from services import llm, tts


# 對話記憶：記得前面講過的話。單一使用者，用一個全域清單就夠。
conversation: list[dict] = []

# 句子的結尾符號：湊到這些字，就代表一句講完了，可以先拿去合成。
SENTENCE_ENDINGS = "。！？!?\n"


def _find_sentence_end(text: str) -> int:
    """回傳第一個句尾符號的『後一格』位置；沒有就回 -1。"""
    for i, ch in enumerate(text):
        if ch in SENTENCE_ENDINGS:
            return i + 1
    return -1


def ask_ai(question: str) -> str:
    """一次講完版：自動用工具、記得上文，最後回整段文字。"""
    messages = conversation + [{"role": "user", "content": question}]

    for _ in range(5):   # 最多 5 輪工具呼叫（安全上限）
        msg = llm.create(messages)

        if msg.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": msg.content})
            results = []
            for block in msg.content:
                if block.type == "tool_use":
                    print(f"[tool] 呼叫 {block.name} {block.input}")
                    out = tools.run_tool(block.name, block.input)
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": out,
                    })
            messages.append({"role": "user", "content": results})
            continue

        answer = "".join(b.text for b in msg.content if b.type == "text").strip()
        conversation.append({"role": "user", "content": question})
        conversation.append({"role": "assistant", "content": answer})
        del conversation[:-config.MAX_HISTORY]
        return answer

    return "抱歉，我想太久了，等等再問我一次。"


async def stream_ai(question: str):
    """
    串流版問答：一個 async 產生器，邊生成邊『逐句吐出語音 mp3』。
    跟 ask_ai 一樣會用工具、記憶，差別只在「不等整段，湊一句就先合成、先吐」。
    """
    messages = conversation + [{"role": "user", "content": question}]
    answer_parts: list[str] = []   # 收集所有講出來的句子，最後拼起來存進記憶

    for _ in range(5):             # 最多 5 輪工具呼叫（安全上限）
        buf = ""                   # 還沒湊成一句的零碎文字，暫存在這
        async with llm.astream(messages) as stream:
            async for text in stream.text_stream:   # Claude 一小段一小段吐字
                buf += text
                # 只要湊滿一句就先吐，可能一次湊到好幾句，所以用 while 清乾淨
                while True:
                    cut = _find_sentence_end(buf)
                    if cut == -1:
                        break
                    sentence = buf[:cut].strip()
                    buf = buf[cut:]
                    if sentence:
                        answer_parts.append(sentence)
                        yield await tts.synthesize_async(sentence)
            final = await stream.get_final_message()   # 收尾，看這一輪是不是要用工具

        if final.stop_reason == "tool_use":
            # 這一輪是去呼叫工具。把殘留的半句先吐掉，再跑工具、繼續下一輪。
            tail = buf.strip()
            if tail:
                answer_parts.append(tail)
                yield await tts.synthesize_async(tail)
            messages.append({"role": "assistant", "content": final.content})
            results = []
            for block in final.content:
                if block.type == "tool_use":
                    print(f"[tool] 呼叫 {block.name} {block.input}")
                    out = tools.run_tool(block.name, block.input)
                    results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": out,
                    })
            messages.append({"role": "user", "content": results})
            continue

        # end_turn：最後殘留的半句也吐掉，然後存記憶、結束。
        tail = buf.strip()
        if tail:
            answer_parts.append(tail)
            yield await tts.synthesize_async(tail)
        answer = "".join(answer_parts).strip()
        conversation.append({"role": "user", "content": question})
        conversation.append({"role": "assistant", "content": answer})
        del conversation[:-config.MAX_HISTORY]
        return
