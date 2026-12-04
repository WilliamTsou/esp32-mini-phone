"""
RAG 小 demo（純文字、本機 embedding）— 把流程圖的五步親手跑一遍。

對照流程圖：
  建立索引（做一次）：① 文件 → ② 切成小段 → ③ 每段做 embedding → 存進「向量庫」(doc_vecs)
  每次問答：          ④ 問題轉向量 → 撈最相近的段落 → ⑤ 段落＋問題 給 Claude 作答

用法（backend_v2/，先 conda activate esp32）：
    pip install sentence-transformers        # 第一次要裝（會順便裝 torch，約數百 MB）
    python tests/demo_rag.py
第一次執行會下載一個多語 embedding 模型（約 400MB），要連網、會等一下，之後就有快取。
"""

import numpy as np
from dotenv import load_dotenv
import anthropic
from sentence_transformers import SentenceTransformer


# ① 文件（範例語料；之後換成你真正的資料，例如從檔案讀進來）
DOCS = """\
ESP32 小手機的充電方式：用 USB-C 線接行動電源或電腦，充飽約需兩小時，充電時燈號會閃爍。

小手機支援的語言：目前聽寫與回答支援繁體中文與英文，預設是繁體中文。

小手機目前還不能打電話或傳簡訊，4G 模組要之後才會接上，現在只有語音問答功能。

要重置小手機：長按側邊按鈕十秒，聽到「嗶」一聲就會回復原廠設定。

小手機的語音助理可以查詢現在時間和各城市的天氣，問它「現在幾點」「台北天氣」就會回答。
"""

# ② 切成小段（這裡用「空行分段」當 chunk；真實系統會用更講究的切法）
chunks = [p.strip() for p in DOCS.strip().split("\n\n") if p.strip()]

# ③ 載入本機 embedding 模型，把每段轉成向量 = 建立「向量庫」（做一次）
#    normalize_embeddings=True：把向量長度壓成 1，之後點積就等於餘弦相似度。
print(f"載入 embedding 模型中…（共有 {len(chunks)} 段文件要建索引）")
model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
doc_vecs = model.encode(chunks, normalize_embeddings=True)   # 形狀 = (段數, 向量維度)

# Claude（答題時用）
load_dotenv()
claude = anthropic.Anthropic()


def retrieve(question: str, k: int = 2) -> list[str]:
    """④ 問題轉向量 → 跟每段算相似度 → 回傳最相近的 k 段。"""
    q_vec = model.encode([question], normalize_embeddings=True)[0]
    scores = doc_vecs @ q_vec                 # 點積（已 normalize）＝ 餘弦相似度
    top = np.argsort(scores)[::-1][:k]        # 由大到小取前 k 個
    return [chunks[i] for i in top]


def ask(question: str) -> tuple[str, list[str]]:
    """⑤ 把撈到的段落＋問題一起給 Claude，請它只根據資料作答。"""
    hits = retrieve(question)
    context = "\n".join(f"- {h}" for h in hits)
    msg = claude.messages.create(
        model="claude-haiku-5-5",
        max_tokens=300,
        system="你只能根據提供的「資料」回答。資料裡沒有的，就說「資料裡沒有提到」。用繁體中文、簡短。",
        messages=[{"role": "user", "content": f"資料：\n{context}\n\n問題：{question}"}],
    )
    answer = "".join(b.text for b in msg.content if b.type == "text").strip()
    return answer, hits


if __name__ == "__main__":
    questions = [
        "小手機怎麼充電？",          # 資料裡有 → 應該答得出來
        "支援哪些語言？",            # 資料裡有
        "可以打電話嗎？",            # 資料裡有（答：還不行）
        "防水嗎？",                  # 資料裡「沒有」→ 應該說資料沒提到
    ]
    for q in questions:
        ans, hits = ask(q)
        print(f"\n問：{q}")
        print(f"  撈到的段落：{[h[:18] + '…' for h in hits]}")
        print(f"  答：{ans}")
