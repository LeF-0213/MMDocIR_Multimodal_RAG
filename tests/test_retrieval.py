"""임베딩 정규화·포인트 ID·질의 파일·문서 필터·페이지 집계·결합 방식·점수 채우기·리랭킹 설정·검색 지표·실패 단계의
경계 조건을 검증한다.

모델·네트워크·Qdrant 없이 검사한다(Qdrant 호출은 가짜 객체로 대신한다). 입력은 테스트 안에서 만든 작은 예시이고 실제 결과와 무관하다.
"""

# 표준 라이브러리: json·tempfile·Path는 임시 질의·청크 파일, math는 nDCG·제곱합 기대값 계산, unittest는 테스트 실행,
# mock.patch는 리랭커 모델 대신 가짜 점수기를 넣는다. SimpleNamespace는 가짜 Qdrant 응답(.points, .score)이다.
import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

# NumPy: 정규화 입력 배열.
import numpy as np

# 내부 모듈: 임베딩 정규화·묶음별 중간 결과(embedding.run), 인덱싱 ID 규칙, 검색 집계·결합, 평가 지표.
from embedding import run as embedding_run
from embedding.encoders import normalize_rows
from evaluation.retrieval import failure_stage, final_pipeline, mrr_at, ndcg_at, recall_at
from indexing.store import point_id, record_id
from retrieval.fusion import TIED_SCORE, distribution_normalize, fuse, minmax, pages_by_max
from retrieval.run import (DOCUMENT_FIELD, PAGE_FIELD, check_fusion_variants, check_rerank, check_trichef_distance,
                           complete_scores, document_filter, load_queries, page_texts, rerank_variants)


class EmbeddingAndIndexTest(unittest.TestCase):
    def test_normalize_rows_unit_length_and_rejects_zero(self):
        vectors, norms = normalize_rows([[3.0, 4.0], [0.0, 2.0]])
        self.assertTrue(np.allclose(np.linalg.norm(vectors, axis=1), 1.0))
        self.assertEqual(norms.tolist(), [5.0, 2.0])
        with self.assertRaises(ValueError):
            normalize_rows([[0.0, 0.0]])

    def test_stopped_embedding_resumes_missing_batches_and_matches_an_unbroken_run(self):
        # 둘째 묶음에서 강제 종료된 것처럼 멈춘 뒤 이어 한다. 묶음마다 따로 인코딩하므로 끊김 없는 실행과 같은 벡터가 나와야 한다.
        items = [[3.0, 4.0], [0.0, 2.0], [1.0, 1.0], [5.0, 0.0], [2.0, 2.0]]
        seen = []

        def encode(batch, stop_at=None):
            if stop_at is not None and len(seen) == stop_at:
                raise KeyboardInterrupt
            seen.append(len(batch))
            vectors, norms = normalize_rows(batch)
            return vectors, norms, {"calls": [len(batch)]}

        record = {"config": {"batch_size": 2}, "channel": "text", "input": {"chunking_run": "c"}}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            whole = embedding_run.start_run(root, "whole", record)
            expected, _, _ = embedding_run.encode_in_batches(whole, items, 2, encode)
            seen.clear()
            stopped = embedding_run.start_run(root, "stopped", record)
            with self.assertRaises(KeyboardInterrupt):
                embedding_run.encode_in_batches(stopped, items, 2, lambda batch: encode(batch, stop_at=1))
            with self.assertRaisesRegex(ValueError, r"\(config\)"):
                embedding_run.start_run(root, "stopped", {**record, "config": {"batch_size": 3}}, resume=stopped)
            seen.clear()
            embedding_run.start_run(root, "stopped", record, resume=stopped)
            vectors, norms, batches = embedding_run.encode_in_batches(stopped, items, 2, encode)
        self.assertEqual(seen, [2, 1])
        self.assertTrue(np.array_equal(vectors, expected))
        # 노름은 float32로 계산한 값이라 근사로 비교한다.
        self.assertTrue(np.allclose(norms, [5.0, 2.0, math.sqrt(2.0), 5.0, math.sqrt(8.0)]))
        self.assertEqual([b["calls"] for b in batches], [[2], [2], [1]])

    def test_point_id_is_deterministic_and_distinct(self):
        self.assertEqual(point_id("doc:p1:vl:chunk:0"), point_id("doc:p1:vl:chunk:0"))
        self.assertNotEqual(point_id("doc:p1:vl:chunk:0"), point_id("doc:p1:vl:chunk:1"))

    def test_record_id_prefers_chunk_then_page(self):
        self.assertEqual(record_id({"chunk_id": "c", "page_id": "p"}), "c")
        self.assertEqual(record_id({"page_id": "p"}), "p")


class QueryScopeTest(unittest.TestCase):
    def write_queries(self, rows):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "queries.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return path

    def test_load_queries_requires_known_document_and_no_label_fields(self):
        query = {"query_id": "q1", "document_name": "doc-a", "question": "?"}
        self.assertEqual(load_queries(self.write_queries([query]), {"doc-a"}), [query])
        with self.assertRaises(ValueError):
            load_queries(self.write_queries([query]), {"doc-b"})
        with self.assertRaises(ValueError):
            load_queries(self.write_queries([query | {"page_id": "p"}]), {"doc-a"})

    def test_document_filter_matches_exact_document(self):
        condition = document_filter("doc-a").must[0]
        self.assertEqual((condition.key, condition.match.value), (DOCUMENT_FIELD, "doc-a"))
        # 점수 채우기는 문서와 페이지 조건을 함께 건다.
        document, page = document_filter("doc-a", ["p1", "p2"]).must
        self.assertEqual((document.key, document.match.value, page.key, page.match.any),
                         (DOCUMENT_FIELD, "doc-a", PAGE_FIELD, ["p1", "p2"]))


def pages(*items):
    return [{"page_id": p, "score": score} for p, score in items]


RRF = {"name": "rrf", "method": "rrf", "k": 60, "weights": None}
COMBSUM = {"name": "sum", "method": "combsum", "normalization": "minmax", "weights": None}
COMBMNZ = {"name": "mnz", "method": "combmnz", "normalization": "minmax", "weights": None}
DBSF = {"name": "dbsf", "method": "dbsf", "sigmas": 3, "weights": None}
TRICHEF = {"name": "tri", "method": "trichef", "negative_scores": "keep", "weights": None}


class FusionTest(unittest.TestCase):
    def test_pages_by_max_keeps_best_chunk_per_page(self):
        result = pages_by_max([("p1", 0.2, "a"), ("p2", 0.5, "b"), ("p1", 0.7, "c")])
        self.assertEqual([(p["page_id"], p["best_record_id"]) for p in result], [("p1", "c"), ("p2", "b")])

    def test_rrf_rewards_agreement_and_counts_single_channel(self):
        fused = dict(fuse([pages(("a", 0.9), ("b", 0.8)), pages(("b", 0.3), ("c", 0.2))], RRF, ["x", "y"]))
        self.assertAlmostEqual(fused["b"], 1 / 62 + 1 / 61)
        self.assertAlmostEqual(fused["c"], 1 / 62)
        self.assertGreater(fused["b"], fused["a"])

    def test_minmax_and_tie(self):
        self.assertEqual(minmax([3.0, 2.0, 1.0]), [1.0, 0.5, 0.0])
        # 후보 하나·같은 점수는 순서 정보가 없어 모두 같은 값이다.
        self.assertEqual(minmax([0.4]), [TIED_SCORE])
        self.assertEqual(minmax([0.4, 0.4]), [TIED_SCORE, TIED_SCORE])
        # 한 채널이 이 질의에 후보를 하나도 내지 못해도 결합은 멈추지 않는다.
        self.assertEqual(minmax([]), [])
        self.assertEqual(dict(fuse([pages(("a", 0.9)), []], COMBSUM, ["x", "y"])), {"a": TIED_SCORE})

    def test_combsum_uses_normalized_scores_not_raw_scale(self):
        # 채널 y의 원점수가 훨씬 커도 정규화 뒤에는 같은 범위라, 채널 x의 1위 a가 채널 y의 2위 b와 비교된다.
        channels = [pages(("a", 0.9), ("b", 0.1)), pages(("c", 90.0), ("b", 50.0), ("a", 10.0))]
        fused = dict(fuse(channels, COMBSUM, ["x", "y"]))
        self.assertAlmostEqual(fused["a"], 1.0 + 0.0)
        self.assertAlmostEqual(fused["b"], 0.0 + 0.5)
        self.assertAlmostEqual(fused["c"], 1.0)

    def test_combmnz_multiplies_by_channels_that_found_page(self):
        channels = [pages(("a", 0.9), ("b", 0.5), ("d", 0.1)), pages(("b", 0.8), ("c", 0.2))]
        summed, mnz = dict(fuse(channels, COMBSUM, ["x", "y"])), dict(fuse(channels, COMBMNZ, ["x", "y"]))
        self.assertAlmostEqual(mnz["b"], summed["b"] * 2)
        self.assertAlmostEqual(mnz["a"], summed["a"])
        # 채널의 마지막 페이지는 정규화 점수가 0이라 찾은 채널 수에 들어가지 않는다.
        self.assertEqual(mnz["d"], 0.0)

    def test_dbsf_clips_outside_sigma_range_and_ties(self):
        values = distribution_normalize([10.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], sigmas=1)
        self.assertEqual(values[0], 1.0)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in values))
        self.assertEqual(distribution_normalize([0.3], sigmas=3), [TIED_SCORE])

    def test_weights_scale_one_channel(self):
        weighted = RRF | {"weights": {"y": 2.0}}
        fused = dict(fuse([pages(("a", 0.9)), pages(("b", 0.9))], weighted, ["x", "y"]))
        self.assertAlmostEqual(fused["b"], 2 * fused["a"])

    def test_trichef_uses_completed_scores_and_weights(self):
        # a는 x에만, b는 y에만 나왔다. a의 y 점수는 채워졌고, b는 x 채널에 레코드가 없다(None → 기여 0).
        channels = [pages(("a", 0.6)), pages(("b", 0.5))]
        completed = [{"b": None}, {"a": 0.8}]
        fused = dict(fuse(channels, TRICHEF | {"weights": {"y": 0.5}}, ["x", "y"], completed))
        self.assertAlmostEqual(fused["a"], math.sqrt(0.6 ** 2 + (0.5 * 0.8) ** 2))
        self.assertAlmostEqual(fused["b"], 0.5 * 0.5)

    def test_trichef_negative_scores_keep_or_clip(self):
        channels = [pages(("b", 0.3), ("a", -0.8)), pages(("a", 0.1), ("b", 0.1))]
        kept = dict(fuse(channels, TRICHEF, ["x", "y"], [{}, {}]))
        clipped = dict(fuse(channels, TRICHEF | {"negative_scores": "clip"}, ["x", "y"], [{}, {}]))
        # keep은 -0.8을 제곱해 +0.8처럼 기여하므로 a가 b보다 위다. clip은 음수를 0으로 바꿔 순서가 뒤집힌다.
        self.assertGreater(kept["a"], kept["b"])
        self.assertAlmostEqual(clipped["a"], 0.1)
        self.assertGreater(clipped["b"], clipped["a"])

    def test_trichef_refuses_uncomputed_scores(self):
        channels = [pages(("a", 0.6)), pages(("b", 0.5))]
        for completed in (None, [{}, {}], [{"b": 0.1}]):
            with self.assertRaises(ValueError):
                fuse(channels, TRICHEF, ["x", "y"], completed)


class FakeQdrant:
    """채널·페이지별 점수표로 query_points_groups를 흉내 낸다. 받은 호출을 기록한다."""

    def __init__(self, table):
        self.table, self.calls = table, []

    def query_points_groups(self, collection, query, group_by, group_size, limit, query_filter, search_params,
                            with_payload):
        values = {c.key: c.match for c in query_filter.must}
        pages_ = values[PAGE_FIELD].any
        self.calls.append((collection, sorted(pages_), search_params.exact, group_by, group_size, limit))
        groups = [SimpleNamespace(id=p, hits=[SimpleNamespace(score=self.table[(collection, p)])])
                  for p in pages_ if (collection, p) in self.table]
        return SimpleNamespace(groups=groups)


class ScoreCompletionTest(unittest.TestCase):
    def test_completes_missing_pages_in_one_grouped_exact_call(self):
        queries = [{"query_id": "q", "document_name": "d", "question": "?"}]
        per_channel = {"x": [pages(("a", 0.6), ("c", -0.2))], "y": [pages(("b", 0.5))]}
        vectors = {"x": [np.zeros(2)], "y": [np.zeros(2)]}
        client = FakeQdrant({("x", "b"): 0.4, ("y", "a"): 0.7})
        completed, record = complete_scores(client, ["x", "y"], queries, vectors, per_channel)
        # y 채널에 c의 레코드가 없으면 결과 그룹에 없고 None으로 남는다.
        self.assertEqual(completed, {"x": [{"b": 0.4}], "y": [{"a": 0.7, "c": None}]})
        # (질의, 채널)마다 한 번, 채널 목록에 없던 페이지만 묻는다. 전수 비교, 페이지마다 가장 높은 레코드 하나다.
        self.assertEqual(client.calls, [("x", ["b"], True, PAGE_FIELD, 1, 1), ("y", ["a", "c"], True, PAGE_FIELD, 1, 2)])
        self.assertEqual((record["qdrant_calls"], record["absent_channel_scores"], record["negative_channel_scores"]),
                         (2, 1, 1))

    def test_trichef_requires_cosine_collections(self):
        config = {"fusion": {"variants": [TRICHEF]}}
        check_trichef_distance(config, [{"collection": "x", "distance": "COSINE"}])
        with self.assertRaises(ValueError):
            check_trichef_distance(config, [{"collection": "x", "distance": "EUCLID"}])
        # trichef가 없으면 거리 함수를 묻지 않는다.
        check_trichef_distance({"fusion": {"variants": [RRF]}}, [{"collection": "x", "distance": "EUCLID"}])


MODEL = {"repo_id": "r", "revision": "v", "device": "cpu", "dtype": "float32", "cpu_threads": 1, "instruction": "i"}


def rerank_config(variants, page_text=None, page_image_run="run"):
    return {"enabled": True, "page_image_run": page_image_run, "page_text": page_text, "models": {"m": MODEL},
            "variants": variants}


def variant(name, input_="image", fusion="rrf", k_rerank=2):
    return {"name": name, "model": "m", "input": input_, "fusion": fusion, "k_rerank": k_rerank}


class ConfigTest(unittest.TestCase):
    def test_fusion_variants_require_method_fields_and_known_collections(self):
        self.assertEqual(check_fusion_variants([RRF, COMBSUM, COMBMNZ, DBSF, TRICHEF], ["x"]),
                         ["rrf", "sum", "mnz", "dbsf", "tri"])
        for broken in ([RRF, RRF], [RRF | {"normalization": "minmax"}], [COMBSUM | {"normalization": "zscore"}],
                       [TRICHEF | {"negative_scores": "abs"}], [{k: v for k, v in TRICHEF.items() if k != "negative_scores"}],
                       [RRF | {"weights": {"z": 1.0}}], [RRF | {"weights": {"x": 0}}], [DBSF | {"sigmas": 0}],
                       [RRF | {"weights": {"x": float("inf")}}], [DBSF | {"sigmas": float("nan")}]):
            with self.assertRaises(ValueError):
                check_fusion_variants(broken, ["x"])

    def test_rerank_checks_references_and_inputs(self):
        check_rerank(rerank_config([variant("img")]), ["rrf"])
        check_rerank({"enabled": False, "page_image_run": None, "page_text": None, "models": {}, "variants": []}, ["rrf"])
        text = {"chunking_run": "c", "max_chars": 10}
        check_rerank(rerank_config([variant("t", "text")], page_text=text, page_image_run=None), ["rrf"])
        for broken in (rerank_config([variant("t", "text")]),                       # 글 입력인데 page_text 없음
                       rerank_config([variant("i")], page_image_run=None),            # 이미지 입력인데 이미지 실행 없음
                       rerank_config([variant("i", fusion="none")]),                  # 없는 결합 설정
                       rerank_config([variant("i", input_="audio")]),
                       rerank_config([variant("i"), variant("i")]),
                       {"enabled": False, "page_image_run": None, "page_text": "c", "models": {}, "variants": []}):
            with self.assertRaises(ValueError):
                check_rerank(broken, ["rrf"])


class PageTextTest(unittest.TestCase):
    def test_page_texts_join_in_chunk_order_and_record_truncation(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        run = Path(folder.name)
        rows = [{"page_id": "p1", "text": "first"}, {"page_id": "p2", "text": "x" * 20}, {"page_id": "p1", "text": "second"}]
        (run / "chunks.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        texts, record = page_texts(run, max_chars=15)
        self.assertEqual(texts["p1"], "first\n\nsecond")
        self.assertEqual(texts["p2"], "x" * 15)
        self.assertEqual(record["truncated_pages"], [{"page_id": "p2", "characters": 20}])


class FakeReranker:
    """질문과 문서 글자 길이로 점수를 내는 가짜 리랭커. 호출한 쌍 수를 센다."""
    calls = 0

    def __init__(self, settings):
        pass

    def score(self, question, documents):
        FakeReranker.calls += len(documents)
        return [float(len(str(d))) for d in documents]

    def record(self):
        return {"pairs": FakeReranker.calls}


class RerankVariantTest(unittest.TestCase):
    def test_saved_pair_scores_are_reused_and_the_model_loads_only_for_missing_pairs(self):
        # 첫 실행은 쌍 점수를 파일에 남긴다. 같은 파일로 다시 부르면(이어 하기) 리랭커를 올리지 않고 같은 순위를 낸다.
        queries = [{"query_id": "q1", "question": "?"}]
        fused = {"rrf": [[("a", 0.3), ("bbb", 0.2), ("cc", 0.1)]]}
        config = {"rerank": rerank_config([variant("k2", k_rerank=2)])}
        with tempfile.TemporaryDirectory() as folder, mock.patch("retrieval.run.QwenVLReranker", FakeReranker):
            path = Path(folder) / "rerank_scores.jsonl"
            FakeReranker.calls = 0
            first, _ = rerank_variants(config, queries, fused, lambda kind, page: page, path)
            self.assertEqual(len(path.read_text().splitlines()), 2)
            FakeReranker.calls = 0
            again, record = rerank_variants(config, queries, fused, lambda kind, page: page, path)
            self.assertEqual(FakeReranker.calls, 0)
            self.assertEqual(again, first)
            self.assertEqual(record["models"]["m"]["pairs"], 2)
            self.assertFalse(record["models"]["m"]["loaded_this_run"])
            # 창을 넓히면 새 쌍(cc)만 계산한다.
            wider = {"rerank": rerank_config([variant("k2", k_rerank=3)])}
            rerank_variants(wider, queries, fused, lambda kind, page: page, path)
            self.assertEqual(FakeReranker.calls, 1)

    def test_variants_share_scores_and_keep_tail_in_fused_order(self):
        FakeReranker.calls = 0
        queries = [{"query_id": "q1", "question": "?"}]
        fused = {"rrf": [[("a", 0.3), ("bbb", 0.2), ("cc", 0.1)]]}
        config = {"rerank": rerank_config([variant("k2", k_rerank=2), variant("k3", k_rerank=3)])}
        with mock.patch("retrieval.run.QwenVLReranker", FakeReranker):
            results, record = rerank_variants(config, queries, fused, lambda kind, page: page)
        self.assertEqual([p["page_id"] for p in results["k2"][0]], ["bbb", "a", "cc"])
        self.assertIsNone(results["k2"][0][2]["rerank_score"])
        self.assertEqual([p["page_id"] for p in results["k3"][0]], ["bbb", "cc", "a"])
        # k2의 두 쌍은 k3에서 다시 계산하지 않는다.
        self.assertEqual((FakeReranker.calls, record["pairs_scored"]), (3, 3))

    def test_unscorable_pages_follow_scored_pages_in_fused_order(self):
        FakeReranker.calls = 0
        queries = [{"query_id": "q1", "question": "?"}]
        fused = {"rrf": [[("a", 0.3), ("bbb", 0.2), ("cc", 0.1)]]}
        config = {"rerank": rerank_config([variant("t", input_="text", k_rerank=3)], page_text={})}
        documents = lambda kind, page: None if page == "a" else page
        with mock.patch("retrieval.run.QwenVLReranker", FakeReranker):
            results, record = rerank_variants(config, queries, fused, documents)
        self.assertEqual([(p["page_id"], p["rerank_score"]) for p in results["t"][0]],
                         [("bbb", 3.0), ("cc", 2.0), ("a", None)])
        self.assertEqual((record["pairs_scored"], record["pairs_unscorable"]), (2, 1))


class MetricTest(unittest.TestCase):
    def test_metrics_single_relevant(self):
        ranking = ["x", "r", "y"]
        self.assertEqual(recall_at(ranking, {"r"}, 1), 0.0)
        self.assertEqual(recall_at(ranking, {"r"}, 2), 1.0)
        self.assertEqual(mrr_at(ranking, {"r"}, 3), 0.5)
        self.assertAlmostEqual(ndcg_at(ranking, {"r"}, 3), 1 / math.log2(3))

    def test_ndcg_ideal_is_capped_by_k(self):
        # 관련 3개 중 k=2 안에 2개가 모두 들어오면 1이다(이상 순위도 k개까지만 센다).
        self.assertAlmostEqual(ndcg_at(["a", "b", "c"], {"a", "b", "c"}, 2), 1.0)

    def test_failure_stage(self):
        row = {"channels": {"x": [{"page_id": p} for p in ["a", "b", "c", "d"]]},
               "fused": {"rrf": [{"page_id": p} for p in ["a", "b", "c", "d"]]},
               "reranked": {"img": [{"page_id": p} for p in ["b", "a", "c", "d"]]}}
        config = {"fusion": {"variants": [RRF]}, "rerank": {"variants": [variant("img")]}}
        pipeline = final_pipeline(config, "rerank:img")
        self.assertEqual(failure_stage(row, {"z"}, pipeline, 1)[0], "not_in_candidates")
        self.assertEqual(failure_stage(row, {"b"}, pipeline, 1)[0], "hit")
        self.assertEqual(failure_stage(row, {"a"}, pipeline, 1)[0], "ranked_below_final")
        self.assertEqual(failure_stage(row, {"d"}, pipeline, 1)[0], "outside_rerank")
        # 결합만 최종으로 보면 리랭킹 창이 없어 outside_rerank가 나오지 않는다.
        self.assertEqual(failure_stage(row, {"d"}, final_pipeline(config, "fused:rrf"), 1)[0], "ranked_below_final")
        with self.assertRaises(ValueError):
            final_pipeline(config, "rerank:none")


if __name__ == "__main__":
    unittest.main()
