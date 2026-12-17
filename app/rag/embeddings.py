"""离线可用的本地文本向量。

默认使用字符 n-gram 哈希嵌入：不下载模型、不调用外部服务，适合 demo 与内网环境。
它只能做“字面相近”的匹配；如果要做语义检索，可把 EMBEDDING_PROVIDER 切换为 openai，
或替换成其他 LangChain Embeddings 实现（如 BGE、通义千问 embedding）。
"""
from __future__ import annotations

import hashlib
import re

import numpy as np
from langchain_core.embeddings import Embeddings


class LocalHashingEmbeddings(Embeddings):
    """基于字符 2-gram / 3-gram 的确定性哈希向量。"""

    def __init__(self, dim: int = 384):
        if dim <= 0:
            raise ValueError("embedding_dim 必须大于 0")
        self.dim = dim

    def _embed(self, text: str) -> list[float]:
        vector = np.zeros(self.dim, dtype=np.float32)
        source = str(text or "").lower()

        # 中英文与数字统一处理，去掉标点与空白
        compact = "".join(ch for ch in source if ch.isalnum())
        features: list[tuple[str, float]] = []
        for n, weight in ((2, 1.0), (3, 0.6)):
            if len(compact) >= n:
                features.extend((compact[i : i + n], weight) for i in range(len(compact) - n + 1))
        # 英文/拼音单词整体作为一个特征，避免被切碎
        for token in re.findall(r"[a-z0-9]{2,}", source):
            features.append((f"w:{token}", 0.8))
        if not features:
            # 单字查询至少保证有特征，避免零向量
            for ch in compact:
                features.append((ch, 1.0))

        for feature, weight in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign * weight

        norm = float(np.linalg.norm(vector))
        if norm > 0:
            vector /= norm
        return vector.astype(float).tolist()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def build_embeddings(settings):
    provider = (settings.embedding_provider or "local").lower()
    if provider == "openai":
        api_key = (settings.embedding_api_key or settings.openai_api_key or "").strip()
        if not api_key:
            raise ValueError("EMBEDDING_PROVIDER=openai 时必须配置 EMBEDDING_API_KEY 或 OPENAI_API_KEY")
        from langchain_openai import OpenAIEmbeddings

        kwargs = {
            "model": settings.embedding_model,
            "api_key": api_key,
        }
        base_url = (settings.embedding_base_url or "").strip()
        if base_url:
            kwargs["base_url"] = base_url
        return OpenAIEmbeddings(**kwargs)
    return LocalHashingEmbeddings(dim=settings.embedding_dim)
