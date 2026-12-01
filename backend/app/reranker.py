"""Pinned local multilingual cross-encoder for opt-in passage reranking."""

import hashlib
import math
from pathlib import Path
from threading import Lock

MODEL_REPOSITORY = 'Horizon-Labs/multilingual-reranker-small'
MODEL_REVISION = 'ab6e3ce89956cd33d919807137848b90a5cce77d'
MODEL_SHA256 = 'f913154682468bfe92d6a7e02ed4e994e548c112fddc74452b573b17c949046e'
TOKENIZER_SHA256 = '7925f638b5444897efe3b4608eed56c1652f0ed39c2662c8302de1bc264c6088'
MAX_RERANK_CANDIDATES = 20
MAX_BATCH_SIZE = 8


def _check_hash(path: Path, expected: str) -> None:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            digest.update(block)
    if digest.hexdigest() != expected:
        raise ValueError(f'Unexpected hash for local reranker file: {path.name}')


def rerank_prefix(items: list, query: str, reranker, passage, *, limit: int = MAX_RERANK_CANDIDATES) -> list:
    """Rerank a bounded candidate prefix while keeping stable fusion-order ties."""
    if reranker is None or not items:
        return items
    if not isinstance(query, str) or not 1 <= limit <= MAX_RERANK_CANDIDATES:
        raise ValueError('Invalid reranking request')
    count = min(limit, len(items))
    scores = reranker.score(query, [passage(item) for item in items[:count]])
    if (not isinstance(scores, (list, tuple)) or len(scores) != count or
            any(isinstance(score, bool) or not isinstance(score, (int, float)) or not math.isfinite(score)
                for score in scores)):
        raise ValueError('Invalid local reranker scores')
    ranked = sorted(range(count), key=lambda index: (-scores[index], index))
    return [items[index] for index in ranked] + items[count:]


class LocalCrossEncoder:
    """CPU ONNX reranker. It sends no inputs outside this process."""

    def __init__(self, model_dir: str | Path):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        root = Path(model_dir)
        model_path = root / 'model.onnx'
        tokenizer_path = root / 'tokenizer.json'
        _check_hash(model_path, MODEL_SHA256)
        _check_hash(tokenizer_path, TOKENIZER_SHA256)
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self.tokenizer.enable_truncation(max_length=384, strategy='longest_first')
        self.tokenizer.enable_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model_path), sess_options=options,
                                            providers=['CPUExecutionProvider'])
        self.input_names = tuple(item.name for item in self.session.get_inputs())
        if set(self.input_names) != {'input_ids', 'attention_mask'}:
            raise ValueError('Unexpected reranker model inputs')
        self._numpy = np
        self._lock = Lock()

    def score(self, query: str, passages: list[str]) -> list[float]:
        if not isinstance(query, str) or not query.strip() or len(query) > 2000:
            raise ValueError('Invalid reranker query')
        if not isinstance(passages, list) or len(passages) > MAX_RERANK_CANDIDATES or any(
                not isinstance(text, str) or not text.strip() or len(text) > 200_000 for text in passages):
            raise ValueError('Invalid reranker passages')
        scores = []
        with self._lock:
            for start in range(0, len(passages), MAX_BATCH_SIZE):
                batch = passages[start:start + MAX_BATCH_SIZE]
                encoded = self.tokenizer.encode_batch([(query, text) for text in batch])
                if not encoded:
                    continue
                values = {
                    'input_ids': self._numpy.asarray([item.ids for item in encoded], dtype=self._numpy.int64),
                    'attention_mask': self._numpy.asarray(
                        [item.attention_mask for item in encoded], dtype=self._numpy.int64),
                }
                logits = self._numpy.asarray(self.session.run(None, values)[0], dtype=self._numpy.float32).reshape(-1)
                if len(logits) != len(batch) or not self._numpy.isfinite(logits).all():
                    raise ValueError('Invalid local reranker output')
                scores.extend(float(value) for value in logits)
        return scores
