"""
邏輯層 · Agent（代理）— 問答的「大腦迴圈」、對話記憶、RAG 檢索。

版本：
  - ask_ai(question):     一次講完版（/ask、/voice）。
  - stream_ai(question):  串流版（/voice_stream），邊生成邊逐句吐語音。

V2.2：多工具同一輪平行呼叫。
RAG：問 Claude 前先去知識庫撈相關段落，塞進這一題的問題裡（每題都檢索）。
     記憶只存「乾淨的問題」，不存塞進去的參考資料，避免越滾越長。
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor

import config
import tools
from services import llm, tts, rag


conversation: list[dict] = []
SENTENCE_ENDINGS = "。！？!?\n"


def _find_sentence_end(text: str) -> int:
    for i, ch in enumerate(text):
        if ch in SENTENCE_ENDINGS:
            return i + 1
    return -1


def _augment(question: str) -> str:
    """RAG：撈相關段落，拼成「參考資料 + 問題」丟給 Claude。沒撈到就原樣問。"""
    hits = rag.retrieve(question)
    if not hits:
        return question
    context = "\n".join(f"- {h}" for h in hits)
    return f"參考資料：\n{context}\n\n問題：{question}"


def _tool_blocks(content) -> list:
    return [b for b in content if b.type == "tool_use"]


def _run_tools_parallel(blocks: list) -> list[dict]:
    """同一輪多個工具『平行』執行（同步版）。"""
    for b in blocks:
        print(f"[tool] 呼叫 {b.name} {b.input}")
    with ThreadPoolExecutor(max_workers=4) as ex:
        outs = list(ex.map(lambda b: tools.run_tool(b.name, b.input), blocks))
    return [{"type": "tool_result", "tool_use_id": b.id, "content": o}
            for b, o in zip(blocks, outs)]


async def _run_tools_parallel_async(blocks: list) -> list[dict]:
    """同一輪多個工具『平行』執行（async 版）。"""
    for b in blocks:
        print(f"[tool] 呼叫 {b.name} {b.input}")
    outs = await asyncio.gather(
        *[asyncio.to_thread(tools.run_tool, b.name, b.input) for b in blocks])
    return [{"type": "tool_result", "tool_use_id": b.id, "content": o}
            for b, o in zip(blocks, outs)]


def ask_ai(question: str) -> str:
    """一次講完版：先 RAG 檢索 → 自動用工具（平行）、記上文 → 回整段文字。"""
    # 塞給 Claude 的是「參考資料+問題」，但記憶只記乾淨的問題
    messages = conversation + [{"role": "user", "content": _augment(question)}]

    for _ in range(5):
        msg = llm.create(messages)
        if msg.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": msg.content})
            messages.append({"role": "user", "content": _run_tools_parallel(_tool_blocks(msg.content))})
            continue
        answer = "".join(b.text for b in msg.content if b.type == "text").strip()
        conversation.append({"role": "user", "content": question})     # 乾淨的問題
        conversation.append({"role": "assistant", "content": answer})
        del conversation[:-config.MAX_HISTORY]
        return answer

    return "抱歉，我想太久了，等等再問我一次。"


async def stream_ai(question: str):
    """串流版：先 RAG 檢索 → 邊生成邊逐句吐語音。多工具平行。"""
    messages = conversation + [{"role": "user", "content": _augment(question)}]
    answer_parts: list[str] = []

    for _ in range(5):
        buf = ""
        async with llm.astream(messages) as stream:
            async for text in stream.text_stream:
                buf += text
                while True:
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
            messages.append({"role": "user", "content": await _run_tools_parallel_async(_tool_blocks(final.content))})
            continue

        tail = buf.strip()
        if tail:
            answer_parts.append(tail)
            yield await tts.synthesize_async(tail)
        conversation.append({"role": "user", "content": question})     # 乾淨的問題
        conversation.append({"role": "assistant", "content": "".join(answer_parts).strip()})
        del conversation[:-config.MAX_HISTORY]
        return
