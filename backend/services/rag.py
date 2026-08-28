"""RAG boundaries: replace demo retrieval/generation with Azure OpenAI in production."""
import os
import re
from dataclasses import dataclass

@dataclass
class Chunk:
    text: str
    source: str
    index: int

def chunk_text(text: str, source: str, words_per_chunk: int = 180) -> list[Chunk]:
    words = re.findall(r"\S+", text)
    return [Chunk(" ".join(words[i:i + words_per_chunk]), source, n) for n, i in enumerate(range(0, len(words), words_per_chunk))]

class KnowledgeRetriever:
    def __init__(self):
        self.azure_enabled = bool(os.getenv("AZURE_OPENAI_ENDPOINT") and os.getenv("AZURE_OPENAI_API_KEY"))

    def embed(self, text: str) -> list[float]:
        """Production adapter point for Azure text-embedding-3-small."""
        return [float((ord(char) % 31) / 31) for char in text[:64]]

    def retrieve(self, question: str, chunks: list[Chunk], limit: int = 4) -> list[Chunk]:
        terms = set(re.findall(r"\w+", question.lower()))
        ranked = sorted(chunks, key=lambda chunk: len(terms & set(re.findall(r"\w+", chunk.text.lower()))), reverse=True)
        return ranked[:limit]

    def answer(self, question: str, context: list[Chunk]) -> str:
        """Use Azure OpenAI chat completions here when credentials are configured."""
        if not context:
            return "I could not find supporting context in the indexed knowledge base."
        return f"I found {len(context)} relevant knowledge chunks for your question. The production Azure OpenAI adapter can now synthesize a cited answer from this context."
