from pathlib import Path

from vault_lint.llm.embed_cache import EmbedCache, cosine
from vault_lint.llm.provider import FakeProvider


def test_cosine():
    assert abs(cosine([1.0, 0.0], [1.0, 0.0]) - 1.0) < 1e-9
    assert abs(cosine([1.0, 0.0], [0.0, 1.0])) < 1e-9
    assert cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


def test_cache_hits_and_misses_preserve_order(tmp_path: Path):
    provider = FakeProvider(dim=4)
    with EmbedCache(tmp_path / "c.sqlite", provider) as cache:
        first = cache.embed(["a", "b"])
        assert cache.misses == 2
        second = cache.embed(["b", "c", "a"])
        assert cache.misses == 3
        assert second[0] == first[1] and second[2] == first[0]
        assert len(second[1]) == 4


def test_cache_persists_across_instances(tmp_path: Path):
    p = tmp_path / "c.sqlite"
    with EmbedCache(p, FakeProvider(dim=4)) as c1:
        v = c1.embed(["x"])[0]
    with EmbedCache(p, FakeProvider(dim=4)) as c2:
        assert c2.embed(["x"])[0] == v
        assert c2.misses == 0


def test_model_tag_separates_entries(tmp_path: Path):
    p = tmp_path / "c.sqlite"
    with EmbedCache(p, FakeProvider(dim=4), model_tag="m1") as c1:
        c1.embed(["x"])
    with EmbedCache(p, FakeProvider(dim=4), model_tag="m2") as c2:
        c2.embed(["x"])
        assert c2.misses == 1


def test_empty_input(tmp_path: Path):
    with EmbedCache(tmp_path / "c.sqlite", FakeProvider()) as c:
        assert c.embed([]) == []
        assert c.misses == 0


class _BatchTrackingProvider(FakeProvider):
    def __init__(self, dim: int = 4) -> None:
        super().__init__(dim=dim)
        self.batch_sizes: list[int] = []

    def embed(self, texts):
        self.batch_sizes.append(len(texts))
        return super().embed(texts)


def test_embed_chunks_provider_calls_and_sql_lookups_at_100(tmp_path: Path):
    provider = _BatchTrackingProvider()
    texts = [f"text-{i}" for i in range(250)]
    with EmbedCache(tmp_path / "c.sqlite", provider) as c:
        vectors = c.embed(texts)
        assert len(vectors) == 250
        assert provider.batch_sizes == [100, 100, 50]
        assert c.misses == 250
        # 2回目は全件キャッシュヒットのため provider は呼ばれない
        again = c.embed(texts)
        assert again == vectors
        assert provider.batch_sizes == [100, 100, 50]
