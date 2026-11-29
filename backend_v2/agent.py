"""
邏輯層 · Agent（代理）— 問答的「大腦迴圈」與對話記憶。

兩個版本：
  - ask_ai(question):     一次講完版（給 /ask、/voice）。
  - stream_ai(question):  串流版（給 /voice_stream），邊生成邊逐句吐語音。

V2.2 優化：當 AI 同一輪要呼叫「好幾個工具」時（例如一次查台北和東京），
  原本是一個一個排隊跑，現在改成「平行同時跑」，整輪的工具時間 ≈ 最慢那一個，而不是全部相加。
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor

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


def _tool_blocks(content) -> list:
    """從一則 AI 訊息裡挑出所有『要呼叫工具』的區塊。"""
    return [b for b in content if b.type == "tool_use"]


def _run_tools_parallel(blocks: list) -> list[dict]:
    """
    同一輪的多個工具『平行』執行（同步版，給 ask_ai 用）。
    用執行緒池同時跑，整輪時間 ≈ 最慢的那個工具，而不是全部相加。
    """
    for b in blocks:
        print(f"[tool] 呼叫 {b.name} {b.input}")
    with ThreadPoolExecutor(max_workers=4) as ex:
        outs = list(ex.map(lambda b: tools.run_tool(b.name, b.input), blocks))
    return [
        {"type": "tool_result", "tool_use_id": b.id, "content": out}
        for b, out in zip(blocks, outs)
    ]


async def _run_tools_parallel_async(blocks: list) -> list[dict]:
    """多個工具平行執行（async 版，給 stream_ai 用）。每個工具丟到背景執行緒，一起等。"""
    for b in blocks:
        print(f"[tool] 呼叫 {b.name} {b.input}")
    outs = await asyncio.gather(
        *[asyncio.to_thread(tools.run_tool, b.name, b.input) for b in blocks]
    )
    return [
        {"type": "tool_result", "tool_use_id": b.id, "content": out}
        for b, out in zip(blocks, outs)
    ]


def ask_ai(question: str) -> str:
    """一次講完版：自動用工具（多工具平行）、記得上文，最後回整段文字。"""
    messages = conversation + [{"role": "user", "content": question}]

    for _ in range(5):   # 最多 5 輪工具呼叫（安全上限）
        msg = llm.create(messages)

        if msg.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": msg.content})
            results = _run_tools_parallel(_tool_blocks(msg.content))
            messages.append({"role": "user", "content": results})
            continue

        answer = "".join(b.text for b in msg.content if b.type == "text").strip()
        conversation.append({"role": "user", "content": question})
        conversation.append({"role": "assistant", "content": answer})
        del conversation[:-config.MAX_HISTORY]
        return answer

    return "抱歉，我想太久了，等等再問我一次。"


async def stream_ai(question: str):
    """串流版問答：async 產生器，邊生成邊逐句吐語音 mp3。多工具同一輪平行呼叫。"""
    messages = conversation + [{"role": "user", "content": question}]
    answer_parts: list[str] = []

    for _ in range(5):             # 最多 5 輪工具呼叫（安全上限）
        buf = ""                   # 還沒湊成一句的零碎文字
        async with llm.astream(messages) as stream:
            async for text in stream.text_stream:   # Claude 一小段一小段吐字
                buf += text
                while True:                          # 湊滿一句就先吐，可能一次好幾句
                    cut = _find_sentence_end(buf)
                    if cut == -1:
                        break
                    sentence = buf[:cut].strip()
                    buf = buf[cut:]
                    if sentence:
                        answer_parts.append(sentence)
                        yield await tts.synthesize_async(sentence)
            final = await stream.get_final_message()

        if final.stop_reason == "tool_use":
            tail = buf.strip()
            if tail:
                answer_parts.append(tail)
                yield await tts.synthesize_async(tail)
            messages.append({"role": "assistant", "content": final.content})
            results = await _run_tools_parallel_async(_tool_blocks(final.content))
            messages.append({"role": "user", "content": results})
            continue

        tail = buf.strip()
        if tail:
            answer_parts.append(tail)
            yield await tts.synthesize_async(tail)
        answer = "".join(answer_parts).strip()
        conversation.append({"role": "user", "content": question})
        conversation.append({"role": "assistant", "content": answer})
        del conversation[:-config.MAX_HISTORY]
        return
