"""질의 파일을 읽어 채널별 Qdrant 검색 → 페이지 집계 → 결합(여러 방식) → 리랭킹(여러 방식)을 실행하고 순위를 저장하는 진입점이다.

전체 위치: … → 인덱싱(Qdrant, outputs/indexing_*) → 검색·리랭킹〔현재〕(outputs/retrieval_*) → 평가(evaluation)
입력: configs/retrieval.json
  queries.jsonl  한 줄에 {"query_id", "document_name", "question"}. 정답 페이지 같은 평가 라벨은 이 파일에 두지 않는다.
                 document_name은 질문이 걸린 문서다. MMDocIR처럼 문서 하나에 대한 질문이면 평가 라벨이 아니라 과제 입력이다.
  indexing 실행  컬렉션 이름과 그 컬렉션을 만든 임베딩 실행. 질의는 그 임베딩 실행과 같은 모델·지시문으로 인코딩한다.
처리:
  1. 채널(컬렉션)마다 질의를 인코딩하고, 질문의 문서에 속한 레코드만 남기는 payload 필터를 걸어
     상위 k_retrieve개를 검색한다(정확 검색 여부는 설정). 다른 문서의 페이지는 후보에 들어오지 않는다.
     모델을 하나씩 올리고 내린다. 16GB 환경에서 2B 모델 둘을 동시에 올리지 않기 위해서다.
  2. 청크 결과는 페이지별 최고 점수로 모은다. 페이지 결과는 그대로 쓴다.
  3. 채널별 페이지 목록을 결합 설정(fusion.variants)마다 따로 합친다. 방식은 RRF·CombSUM·CombMNZ·DBSF·Tri-CHEF 제곱합이다(fusion.py).
     Tri-CHEF 제곱합(trichef)을 쓰면 먼저 후보 합집합(모든 채널의 상위 k_retrieve 페이지)에서 채널 목록에 없던 페이지의
     채널 점수를 페이지 필터 정확 검색으로 계산한다. 다른 방식은 채널 목록만 쓰므로 이 계산을 하지 않는다.
  4. 리랭킹 설정(rerank.variants)마다, 지정한 결합 결과의 상위 k_rerank 페이지를 지정한 모델·입력(이미지·글·둘 다)으로
     다시 점수 매긴다. 나머지는 결합 순서대로 뒤에 붙인다. 같은 모델·입력·질의·페이지의 점수는 한 번만 계산해 나눠 쓴다.
  결합·리랭킹 설정을 여러 개 두면 같은 검색 결과로 방식끼리 비교할 수 있다. 평가(evaluation/retrieval.py)가 설정마다 점수를 낸다.
출력: 새 폴더 outputs/retrieval_<UTC 시각>/
  run.json         설정·입력 해시·코드·환경
  rankings.jsonl   질의마다 채널별·결합·리랭킹 순위와 점수
  summary.json     시간·호출 비용·모델 기록
  progress/        끝나는 즉시 남기는 중간 결과. channels.jsonl(채널마다 한 줄: 질의별 페이지 순위·기록)과 <컬렉션>.npy
                   (질의 벡터, 점수 채우기에 다시 씀), rerank_scores.jsonl(점수 매긴 (모델, 입력, 질의, 페이지) 쌍마다 한 줄)
  resumes.jsonl    --resume으로 이어 한 시각·끝난 채널·쌍 수·코드 해시(이어 했을 때만, common/resume.py)
--resume <출력 폴더>는 도중에 멈춘 실행에서 끝난 채널 검색과 점수 매긴 쌍을 다시 계산하지 않는다(텍스트 채널 재호출 과금도 없다).
점수 채우기·결합은 Qdrant 조회와 계산만이라 다시 한다. 리랭커는 점수가 없는 쌍이 남았을 때만 올린다.
실행 부작용: 텍스트 채널은 질의 수만큼 원격 호출과 과금, 이미지 채널·리랭커는 로컬 모델 로딩과 큰 메모리.
--check는 설정·입력 파일만 확인하고 모델을 부르지 않는다.
"""

# 표준 라이브러리: argparse는 CLI, Counter는 문서별 질의 수, gc는 모델 해제 뒤 메모리 회수, json은 JSONL·출력,
# math.isfinite는 설정 숫자의 무한대·NaN 거부, datetime은 UTC 실행 이름, Path는 경로, perf_counter는 경과 시간이다.
import argparse
import math
from collections import Counter
from datetime import datetime, timezone
import gc
import json
from pathlib import Path
from time import perf_counter

# NumPy: 질의 벡터를 progress/<컬렉션>.npy로 남기고 이어 할 때 다시 읽는다(float32 그대로라 값이 바뀌지 않는다).
import numpy as np
# qdrant-client 모델: 검색 파라미터(정확 검색 여부·HNSW 탐색량)와 payload 필터(문서 범위 제한).
from qdrant_client import models
# Pillow: 리랭커에 넘길 페이지 이미지를 연다.
from PIL import Image

# 내부 공통 모듈: 엄격한 JSON·배타적 저장·해시, 멈춘 실행 이어 하기(common.resume).
from common.files import file_hash, read_json, write_json
from common.resume import announce_output, append_row, check_resume, read_rows, record_resume
# 내부 임베딩 모듈: 질의 인코더(문서를 인코딩한 것과 같은 어댑터), 환경 기록, 페이지 이미지 경로 확인.
from embedding.encoders import OpenRouterTextEncoder, QwenVLEncoder
from embedding.run import environment, page_image_inputs
# 내부 인덱싱 모듈: Qdrant 연결 규칙.
from indexing.store import connect
# 내부 파싱 모듈: 선정 목록 검증. 질문의 문서명 확인과 리랭킹 이미지 경로 확인에 함께 쓴다.
from parsing.pdf_source import load_selection

# 내부 검색 모듈: 페이지 집계·결합 방식, 리랭커.
from .fusion import FUSION_METHODS, NEGATIVE_SCORE_POLICIES, SCORE_NORMALIZATIONS, candidate_pages, fuse, pages_by_max
from .rerank import QwenVLReranker

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "retrieval.json"
CONFIG_SCHEMA = "project.retrieval.v2"
CONFIG_FIELDS = frozenset({"schema_version", "indexing_run", "queries", "selection", "output_root", "qdrant",
                           "collections", "k_retrieve", "search", "fusion", "rerank"})
SEARCH_FIELDS = frozenset({"exact", "hnsw_ef"})
FUSION_FIELDS = frozenset({"variants"})
# 결합 방식마다 받는 필드. weights는 null이거나 {컬렉션 이름: 양수}다.
FUSION_VARIANT_FIELDS = {"rrf": frozenset({"name", "method", "k", "weights"}),
                         "combsum": frozenset({"name", "method", "normalization", "weights"}),
                         "combmnz": frozenset({"name", "method", "normalization", "weights"}),
                         "dbsf": frozenset({"name", "method", "sigmas", "weights"}),
                         "trichef": frozenset({"name", "method", "negative_scores", "weights"})}
RERANK_FIELDS = frozenset({"enabled", "page_image_run", "page_text", "models", "variants"})
RERANK_MODEL_FIELDS = frozenset({"repo_id", "revision", "device", "dtype", "cpu_threads", "instruction"})
RERANK_VARIANT_FIELDS = frozenset({"name", "model", "input", "fusion", "k_rerank"})
PAGE_TEXT_FIELDS = frozenset({"chunking_run", "max_chars"})
# 리랭커에 넘길 페이지 문서의 형태(rerank.py). 글이 들어가는 입력은 page_text가, 이미지가 들어가는 입력은 page_image_run이 필요하다.
RERANK_INPUTS = ("image", "text", "image_text")
TEXT_INPUTS, IMAGE_INPUTS = frozenset({"text", "image_text"}), frozenset({"image", "image_text"})
CHUNKS_FILE = "chunks.jsonl"
QUERY_FIELDS = frozenset({"query_id", "document_name", "question"})
# 문서 필터가 보는 payload 필드. 임베딩 레코드(페이지·청크 모두)가 파싱 단계의 문서명을 이 이름으로 싣는다.
DOCUMENT_FIELD = "document_name"
# 페이지 집계와 점수 채우기가 보는 payload 필드. 페이지·청크 레코드 모두 파싱 단계의 페이지 ID를 싣는다.
PAGE_FIELD = "page_id"
# trichef가 받는 거리 함수. 식 (1)은 채널 코사인을 제곱해 더하므로, 점수가 거리(작을수록 가까움)인 컬렉션에 쓰면 순서가 뒤집힌다.
TRICHEF_DISTANCES = frozenset({"COSINE"})
# 점수 채우기의 검색 방식. 채널 검색 설정(search)과 따로 정해져 있어 실행 기록에 함께 남긴다.
COMPLETION_SEARCH = {"api": "query_points_groups", "exact": True, "group_by": PAGE_FIELD, "group_size": 1}
RUN_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S%fZ"
RUN_FILE, RANKINGS_FILE, SUMMARY_FILE = "run.json", "rankings.jsonl", "summary.json"
PROGRESS_DIR, CHANNELS_PROGRESS_FILE, RERANK_SCORES_FILE = "progress", "channels.jsonl", "rerank_scores.jsonl"


def load_config(path):
    path = Path(path).resolve()
    config = read_json(path)
    if not isinstance(config, dict) or set(config) != CONFIG_FIELDS or config["schema_version"] != CONFIG_SCHEMA:
        raise ValueError(f"검색 설정의 스키마·필드를 확인하세요: {sorted(CONFIG_FIELDS)}")
    if (set(config["search"]) != SEARCH_FIELDS or set(config["fusion"]) != FUSION_FIELDS
            or set(config["rerank"]) != RERANK_FIELDS):
        raise ValueError("search·fusion·rerank 필드를 확인하세요.")
    positive_int("k_retrieve", config["k_retrieve"])
    fusion_names = check_fusion_variants(config["fusion"]["variants"], config["collections"])
    check_rerank(config["rerank"], fusion_names)
    base = path.parent
    paths = {key: (base / config[key]).resolve() for key in ("indexing_run", "queries", "selection", "output_root")}
    page_text = config["rerank"]["page_text"]
    for key, value in (("page_image_run", config["rerank"]["page_image_run"]),
                       ("page_text_run", page_text["chunking_run"] if page_text else None)):
        paths[key] = (base / value).resolve() if value is not None else None
    paths["base"] = base
    return config, {"path": str(path), "sha256": file_hash(path), "paths": paths}


def positive_int(key, value):
    if type(value) is not int or value < 1:
        raise ValueError(f"{key}는 1 이상의 정수여야 합니다.")


def positive_number(key, value):
    # JSON의 1e309는 inf로 읽힌다. inf·NaN은 결합 점수를 망가뜨리고 저장할 때에야 실패하므로 여기서 막는다.
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{key}는 0보다 큰 유한한 수여야 합니다.")


def unique_names(kind, variants):
    if not isinstance(variants, list) or not variants:
        raise ValueError(f"{kind} variants는 비어 있지 않은 목록이어야 합니다.")
    names = [v.get("name") if isinstance(v, dict) else None for v in variants]
    if any(not isinstance(n, str) or not n for n in names) or len(set(names)) != len(names):
        raise ValueError(f"{kind} variants의 name은 비어 있지 않고 서로 달라야 합니다: {names}")
    return names


def check_fusion_variants(variants, collections):
    """결합 설정 목록을 검사하고 이름 목록을 돌려준다. 가중치는 검색할 컬렉션 이름에만 줄 수 있다."""
    names = unique_names("fusion", variants)
    for variant in variants:
        method = variant.get("method")
        if method not in FUSION_METHODS:
            raise ValueError(f"결합 방식은 {FUSION_METHODS} 중 하나입니다: {method}")
        if set(variant) != FUSION_VARIANT_FIELDS[method]:
            raise ValueError(f"{variant['name']}: {method} 필드는 {sorted(FUSION_VARIANT_FIELDS[method])}입니다.")
        if method == "rrf":
            positive_int(f"{variant['name']}.k", variant["k"])
        elif method == "dbsf":
            positive_number(f"{variant['name']}.sigmas", variant["sigmas"])
        elif method == "trichef":
            if variant["negative_scores"] not in NEGATIVE_SCORE_POLICIES:
                raise ValueError(f"{variant['name']}: negative_scores는 {NEGATIVE_SCORE_POLICIES} 중 하나입니다.")
        elif variant["normalization"] not in SCORE_NORMALIZATIONS:
            raise ValueError(f"{variant['name']}: 정규화는 {SCORE_NORMALIZATIONS} 중 하나입니다.")
        weights = variant["weights"]
        if weights is not None:
            if not isinstance(weights, dict) or not set(weights) <= set(collections):
                raise ValueError(f"{variant['name']}: weights는 검색할 컬렉션 이름별 값이어야 합니다.")
            for name, value in weights.items():
                positive_number(f"{variant['name']}.weights.{name}", value)
    return names


def check_rerank(rerank, fusion_names):
    """리랭킹 설정을 검사한다. 끄면 variants는 빈 목록이어야 한다. 켜면 입력에 필요한 자료(이미지·글)가 있어야 한다."""
    if type(rerank["enabled"]) is not bool:
        raise ValueError("rerank.enabled는 true·false입니다.")
    if rerank["page_image_run"] is not None and not isinstance(rerank["page_image_run"], str):
        raise ValueError("rerank.page_image_run은 경로 문자열이거나 null입니다.")
    page_text = rerank["page_text"]
    if page_text is not None:
        if not isinstance(page_text, dict) or set(page_text) != PAGE_TEXT_FIELDS or not isinstance(page_text["chunking_run"], str):
            raise ValueError(f"rerank.page_text는 null이거나 {sorted(PAGE_TEXT_FIELDS)}입니다.")
        positive_int("rerank.page_text.max_chars", page_text["max_chars"])
    if not rerank["enabled"]:
        if rerank["variants"]:
            raise ValueError("rerank를 끄면 variants는 빈 목록이어야 합니다.")
        return
    models_ = rerank["models"]
    if not isinstance(models_, dict) or not models_ or any(set(m) != RERANK_MODEL_FIELDS for m in models_.values()):
        raise ValueError(f"rerank.models는 이름별 {sorted(RERANK_MODEL_FIELDS)}입니다.")
    unique_names("rerank", rerank["variants"])
    for variant in rerank["variants"]:
        if set(variant) != RERANK_VARIANT_FIELDS:
            raise ValueError(f"rerank variant 필드는 {sorted(RERANK_VARIANT_FIELDS)}입니다: {variant.get('name')}")
        if variant["model"] not in models_ or variant["fusion"] not in fusion_names:
            raise ValueError(f"{variant['name']}: 없는 model 또는 fusion을 가리킵니다.")
        if variant["input"] not in RERANK_INPUTS:
            raise ValueError(f"{variant['name']}: input은 {RERANK_INPUTS} 중 하나입니다.")
        positive_int(f"{variant['name']}.k_rerank", variant["k_rerank"])
        if variant["input"] in IMAGE_INPUTS and rerank["page_image_run"] is None:
            raise ValueError(f"{variant['name']}: 이미지 입력에는 rerank.page_image_run이 필요합니다.")
        if variant["input"] in TEXT_INPUTS and page_text is None:
            raise ValueError(f"{variant['name']}: 글 입력에는 rerank.page_text가 필요합니다.")


def load_queries(path, documents):
    """질의만 읽는다. 평가 라벨 필드가 섞여 있거나 선정 목록에 없는 문서를 가리키면 거부한다.

    documents: 선정 목록의 문서명 집합. 목록 밖 문서는 인덱스에 없어서, 필터를 걸면 후보가 0개가 되고
    실패 원인이 검색 품질처럼 보이게 된다. 그래서 검색 전에 막는다.
    """
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    for row in rows:
        if set(row) != QUERY_FIELDS:
            raise ValueError(f"질의 파일에는 {sorted(QUERY_FIELDS)}만 둡니다: {sorted(row)}")
        if row["document_name"] not in documents:
            raise ValueError(f"선정 목록에 없는 문서입니다: {row['query_id']} → {row['document_name']}")
    if len({r["query_id"] for r in rows}) != len(rows):
        raise ValueError("query_id가 중복됩니다.")
    return rows


def channel_inputs(indexing_run, names):
    """인덱싱 요약에서 컬렉션별 임베딩 실행과 채널을 찾고, 그 임베딩 설정의 모델 항목을 가져온다."""
    summary = read_json(indexing_run / SUMMARY_FILE)
    by_name = {c["collection"]: c for c in summary["collections"]}
    channels = []
    for name in names:
        if name not in by_name:
            raise ValueError(f"인덱싱 실행에 없는 컬렉션입니다: {name}")
        item = by_name[name]
        embedding_run = Path(item["embedding_run"])
        if file_hash(embedding_run / SUMMARY_FILE) != item["embedding_summary_sha256"]:
            raise ValueError(f"인덱싱 이후 임베딩 요약이 바뀌었습니다: {embedding_run}")
        embedding_config = read_json(embedding_run / RUN_FILE)["config"]
        channels.append({"collection": name, "channel": item["channel"], "embedding_run": str(embedding_run),
                         "distance": item["distance"],
                         "model": embedding_config[item["channel"]]["model"],
                         # 텍스트 채널이 임베딩한 청크 파일의 해시. 리랭킹 글 입력이 같은 청크인지 확인하는 데 쓴다.
                         "chunks_sha256": read_json(embedding_run / RUN_FILE).get("input", {}).get("chunks_sha256")})
    return channels, {"indexing_summary_sha256": file_hash(indexing_run / SUMMARY_FILE), "store": summary["store"]}


def check_trichef_distance(config, channels):
    """trichef 설정이 있으면 모든 채널이 코사인 컬렉션인지 확인한다. 인덱싱 요약에 적힌 거리 함수를 본다."""
    if any(v["method"] == "trichef" for v in config["fusion"]["variants"]):
        wrong = {c["collection"]: c["distance"] for c in channels if c["distance"] not in TRICHEF_DISTANCES}
        if wrong:
            raise ValueError(f"trichef는 거리 함수 {sorted(TRICHEF_DISTANCES)} 컬렉션에만 씁니다: {wrong}")


def document_filter(document_name, page_ids=None):
    """한 문서의 레코드만 남기는 Qdrant 필터. must 안의 조건을 모두 만족하는 포인트만 검색 대상이 된다.

    MatchValue는 payload 값이 정확히 같은지 본다(부분 일치 아님). 필터는 유사도 계산 전에 후보를 줄이므로
    상위 k_retrieve개가 모두 그 문서에서 나온다. 검색 뒤에 거르면 다른 문서가 상위를 차지할 때 후보가 모자란다.
    page_ids를 주면 그 페이지들의 레코드만 남긴다(점수 채우기). MatchAny는 값이 목록 중 하나와 같은지 본다.
    """
    conditions = [models.FieldCondition(key=DOCUMENT_FIELD, match=models.MatchValue(value=document_name))]
    if page_ids is not None:
        conditions.append(models.FieldCondition(key=PAGE_FIELD, match=models.MatchAny(any=list(page_ids))))
    return models.Filter(must=conditions)


def search_channel(client, channel, queries, config):
    """채널 하나의 질의를 인코딩·검색해 (질의별 페이지 순위, 기록, 질의 벡터)를 돌려준다. 끝나면 모델을 해제한다.

    질의 벡터는 trichef의 점수 채우기에 다시 쓴다. 텍스트 채널은 원격 호출이라 다시 인코딩하면 과금이 한 번 더 생긴다.
    """
    started = perf_counter()
    encoder = (OpenRouterTextEncoder if channel["channel"] == "text" else QwenVLEncoder)(channel["model"])
    vectors, _ = encoder.encode_queries([q["question"] for q in queries])
    encode_seconds = perf_counter() - started
    params = models.SearchParams(exact=config["search"]["exact"], hnsw_ef=config["search"]["hnsw_ef"])
    rankings = []
    search_started = perf_counter()
    for query, vector in zip(queries, vectors):
        hits = client.query_points(channel["collection"], query=vector.tolist(), limit=config["k_retrieve"],
                                   query_filter=document_filter(query["document_name"]),
                                   search_params=params, with_payload=True).points
        rankings.append(pages_by_max([(h.payload[PAGE_FIELD], float(h.score),
                                       h.payload.get("chunk_id") or h.payload[PAGE_FIELD]) for h in hits]))
    record = encoder.record() | {"query_encode_seconds": encode_seconds,
                                 "search_seconds": perf_counter() - search_started}
    del encoder
    gc.collect()
    return rankings, record, vectors


def complete_scores(client, collections, queries, vectors, per_channel):
    """trichef용: 질의마다 후보 합집합에서 채널 목록에 없던 페이지의 채널 점수를 계산한다.

    페이지 점수는 그 페이지 레코드 중 가장 높은 코사인이다(pages_by_max와 같은 정의). (질의, 채널)마다 한 번만 부른다.
    문서 필터와 빠진 페이지 목록(MatchAny)으로 레코드를 줄이고, query_points_groups가 페이지(group_by)마다 가장 높은
    레코드 하나(group_size 1)를 돌려준다. 로컬 모드는 호출마다 컬렉션 전체에 필터를 검사하므로 페이지마다 부르지 않는다.
    exact=True(전수 비교)는 근사 탐색(HNSW)의 결과가 아니라 실제 최댓값을 채우기 위해서다. 채널 검색은 설정(search)대로라
    한 실행 안에서 두 검색 방식이 섞일 수 있어, 채우기 방식(COMPLETION_SEARCH)을 기록에 남긴다.
    결과에 없는 페이지는 그 채널에 레코드가 없다는 뜻이라(청크가 없는 페이지의 텍스트 채널) None이다.
    반환: ({컬렉션: [질의별 {페이지 ID: 점수 또는 None}]}, 기록).
    """
    started = perf_counter()
    exact = models.SearchParams(exact=COMPLETION_SEARCH["exact"])
    completed = {name: [] for name in collections}
    calls = absent = negative = 0
    for i, query in enumerate(queries):
        candidates = candidate_pages([per_channel[name][i] for name in collections])
        for name in collections:
            listed = {page["page_id"]: page["score"] for page in per_channel[name][i]}
            missing = [page_id for page_id in candidates if page_id not in listed]
            extra = dict.fromkeys(missing)
            if missing:
                groups = client.query_points_groups(
                    name, query=vectors[name][i].tolist(), group_by=COMPLETION_SEARCH["group_by"],
                    group_size=COMPLETION_SEARCH["group_size"], limit=len(missing),
                    query_filter=document_filter(query["document_name"], missing),
                    search_params=exact, with_payload=False).groups
                calls += 1
                extra.update({group.id: float(group.hits[0].score) for group in groups})
            completed[name].append(extra)
            absent += sum(score is None for score in extra.values())
            negative += sum(score is not None and score < 0 for score in (listed | extra).values())
    return completed, {"search": COMPLETION_SEARCH, "qdrant_calls": calls, "absent_channel_scores": absent,
                       "negative_channel_scores": negative, "seconds": perf_counter() - started}


def page_texts(chunking_run, max_chars):
    """청킹 실행의 청크 글을 페이지별로 이어 리랭커의 글 입력을 만든다. 청크 순서(파일 순서)를 지키고 빈 줄로 잇는다.

    max_chars보다 길면 앞부분만 쓴다. 리랭커는 쌍마다 모델을 돌리므로 글 길이가 시간과 메모리를 정하기 때문이다.
    잘린 페이지는 숨기지 않고 기록에 남긴다. 반환: ({페이지 ID: 글}, 기록).
    """
    path = chunking_run / CHUNKS_FILE
    pieces = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            chunk = json.loads(line)
            pieces.setdefault(chunk["page_id"], []).append(chunk["text"])
    texts, truncated = {}, []
    for page_id, parts in pieces.items():
        text = "\n\n".join(parts)
        if len(text) > max_chars:
            truncated.append({"page_id": page_id, "characters": len(text)})
            text = text[:max_chars]
        texts[page_id] = text
    return texts, {"chunking_run": str(chunking_run), "chunks_sha256": file_hash(path), "pages": len(texts),
                   "max_chars": max_chars, "truncated_pages": truncated}


def rerank_variants(config, queries, fused, documents, scores_path=None):
    """리랭킹 설정마다 순위를 만든다. 모델마다 한 번만 올리고, (모델, 입력, 질의, 페이지) 점수는 한 번만 계산한다.

    documents(input, page_id): 리랭커에 넘길 페이지 문서를 돌려주는 함수. 이미지 파일은 필요할 때만 연다.
      None을 돌려주면 그 페이지는 그 입력으로 판정할 수 없다는 뜻이다(글 입력인데 페이지 글이 없음).
    scores_path: 점수 매긴 쌍을 한 줄씩 바로 덧붙일 JSONL(이어 하기). 이미 있는 쌍은 다시 계산하지 않고, 점수가 없는 쌍이
      남은 모델만 올린다. None이면 남기지 않는다.
    반환: ({설정 이름: 질의별 순위}, 기록). 순위 원소는 {"page_id", "rerank_score", "fused_rank"}다.
    판정할 수 없는 창 안 페이지는 점수 None으로 점수 받은 페이지 뒤에 결합 순서대로 놓고, 창 밖 페이지는 그 뒤에 붙는다.
    """
    rerank = config["rerank"]
    results = {v["name"]: [None] * len(queries) for v in rerank["variants"]}
    stored = read_rows(scores_path) if scores_path is not None else []
    cache = {(r["model"], r["input"], r["query_id"], r["page_id"]): r["score"] for r in stored}
    seconds = {}
    for row in stored:
        seconds.setdefault(row["model"], []).append(row["seconds"])
    records = {}
    stream = scores_path.open("a", encoding="utf-8") if scores_path is not None else None
    try:
        for model_name in sorted({v["model"] for v in rerank["variants"]}):
            reranker = None
            for variant in [v for v in rerank["variants"] if v["model"] == model_name]:
                for i, query in enumerate(queries):
                    ranking = fused[variant["fusion"]][i]
                    window = [page for page, _ in ranking[:variant["k_rerank"]]]
                    key = lambda page: (model_name, variant["input"], query["query_id"], page)
                    missing = [p for p in window if key(p) not in cache]
                    prepared = [(p, documents(variant["input"], p)) for p in missing]
                    for p, _ in prepared:
                        cache[key(p)] = None
                    scorable = [(p, d) for p, d in prepared if d is not None]
                    if scorable and reranker is None:
                        reranker = QwenVLReranker(rerank["models"][model_name])
                    # 쌍마다 따로 불러 점수와 시간을 바로 남긴다(리랭커도 안에서 한 쌍씩 실행하므로 계산은 같다).
                    for page, document in scorable:
                        began = perf_counter()
                        value = reranker.score(query["question"], [document])[0]
                        pair_seconds = perf_counter() - began
                        cache[key(page)] = value
                        seconds.setdefault(model_name, []).append(pair_seconds)
                        if stream is not None:
                            append_row(stream, {"model": model_name, "input": variant["input"], "query_id": query["query_id"],
                                                "page_id": page, "score": value, "seconds": pair_seconds})
                    ranked = [(p, cache[key(p)], r) for r, p in enumerate(window, start=1)]
                    order = (sorted((x for x in ranked if x[1] is not None), key=lambda x: (-x[1], x[2]))
                             + [x for x in ranked if x[1] is None])
                    results[variant["name"]][i] = (
                        [{"page_id": p, "rerank_score": s, "fused_rank": r} for p, s, r in order]
                        + [{"page_id": p, "rerank_score": None, "fused_rank": r}
                           for r, (p, _) in enumerate(ranking, start=1) if r > len(window)])
                print(json.dumps({"rerank_variant": variant["name"], "queries": len(queries)}, ensure_ascii=False), flush=True)
            # 쌍 수·시간은 이어 하기 전 실행에서 남긴 쌍까지 합친다. 이번 실행에서 모델을 올리지 않았으면 로딩 기록은 없다.
            loaded = reranker.record() if reranker is not None else {"loaded_this_run": False}
            records[model_name] = {**loaded, "pairs": len(seconds.get(model_name, [])),
                                   "pair_seconds_total": sum(seconds.get(model_name, []))}
            del reranker
            gc.collect()
    finally:
        if stream is not None:
            stream.close()
    return results, {"models": records, "pairs_scored": sum(v is not None for v in cache.values()),
                     "pairs_unscorable": sum(v is None for v in cache.values())}


def main(argv=None):
    cli = argparse.ArgumentParser(description="채널별 검색·여러 결합 방식·여러 리랭킹 방식")
    cli.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="검색 설정 JSON")
    cli.add_argument("--check", action="store_true", help="설정·입력 확인만. 모델 호출 없음")
    cli.add_argument("--resume", type=Path, help="도중에 멈춘 검색 실행 폴더. 끝난 채널 검색·리랭킹 쌍은 다시 계산하지 않는다")
    options = cli.parse_args(argv)
    try:
        config, context = load_config(options.config)
        paths = context["paths"]
        selection = load_selection(paths["selection"])
        queries = load_queries(paths["queries"], {d["document_name"] for d in selection["documents"]})
        queries_per_document = dict(Counter(q["document_name"] for q in queries))
        channels, indexing = channel_inputs(paths["indexing_run"], config["collections"])
        check_trichef_distance(config, channels)
        if options.check:
            print(json.dumps({"status": "configuration_valid", "queries": len(queries),
                              "queries_per_document": queries_per_document,
                              "fusion": [v["name"] for v in config["fusion"]["variants"]],
                              "rerank": [v["name"] for v in config["rerank"]["variants"]],
                              "channels": [{k: c[k] for k in ("collection", "channel")} for c in channels]},
                             ensure_ascii=False, indent=2))
            return 0
        started = perf_counter()
        root = Path(__file__).resolve().parents[1]
        code = [p for folder in ("retrieval", "embedding", "indexing", "common") for p in sorted((root / folder).glob("*.py"))]
        code_sha256 = {p.relative_to(root).as_posix(): file_hash(p) for p in code}
        # 이어 할 때 처음 실행과 같아야 하는 필드다. 질의·인덱스·채널이 같아야 남은 결과를 그대로 쓸 수 있다.
        expected = {"config": config, "queries_sha256": file_hash(paths["queries"]),
                    "indexing_run": str(paths["indexing_run"]), **indexing,
                    "channels": [{k: c[k] for k in ("collection", "channel", "embedding_run", "distance")} for c in channels]}
        if options.resume is None:
            stamp = datetime.now(timezone.utc).strftime(RUN_TIMESTAMP_FORMAT)
            output = paths["output_root"] / f"retrieval_{stamp}"
            output.mkdir(parents=True, exist_ok=False)
            write_json(output / RUN_FILE, {
                "schema_version": CONFIG_SCHEMA, "started_at_utc": datetime.now(timezone.utc).isoformat(),
                "config_path": context["path"], "config_sha256": context["sha256"],
                "queries_path": str(paths["queries"]), "code_sha256": code_sha256, "environment": environment(), **expected})
            (output / PROGRESS_DIR).mkdir()
        else:
            output = options.resume.resolve()
            check_resume(output, RUN_FILE, expected, [RANKINGS_FILE, SUMMARY_FILE], required=(PROGRESS_DIR,))
            files = [f"{PROGRESS_DIR}/{CHANNELS_PROGRESS_FILE}", f"{PROGRESS_DIR}/{RERANK_SCORES_FILE}"]
            record_resume(output, files, lambda: {"channels": len(read_rows(output / files[0])),
                                                  "rerank_pairs": len(read_rows(output / files[1]))}, code_sha256)
        announce_output(output)
        progress = output / PROGRESS_DIR

        client, _ = connect(config["qdrant"], paths["base"])
        per_channel, channel_records, vectors = {}, {}, {}
        searched = {row["collection"]: row for row in read_rows(progress / CHANNELS_PROGRESS_FILE)}
        with (progress / CHANNELS_PROGRESS_FILE).open("a", encoding="utf-8") as stream:
            for channel in channels:
                name = channel["collection"]
                if name in searched:
                    vectors[name] = np.load(progress / f"{name}.npy", allow_pickle=False)
                else:
                    rankings, record, vectors[name] = search_channel(client, channel, queries, config)
                    # 벡터 파일을 먼저 쓰고 줄을 나중에 쓴다. 줄이 있으면 벡터 파일도 있다.
                    with (progress / f"{name}.npy").open("wb") as vector_file:
                        np.save(vector_file, np.asarray(vectors[name], dtype=np.float32), allow_pickle=False)
                    searched[name] = {"collection": name, "rankings": rankings, "record": record}
                    append_row(stream, searched[name])
                per_channel[name], channel_records[name] = searched[name]["rankings"], searched[name]["record"]
        names = [c["collection"] for c in channels]
        # 채운 점수는 trichef만 쓴다. 다른 방식만 있으면 Qdrant 호출을 더 하지 않는다.
        completed, completion_record = {name: [{} for _ in queries] for name in names}, None
        if any(v["method"] == "trichef" for v in config["fusion"]["variants"]):
            completed, completion_record = complete_scores(client, names, queries, vectors, per_channel)
        client.close()

        fused = {variant["name"]: [fuse([per_channel[name][i] for name in names], variant, names,
                                        [completed[name][i] for name in names])
                                   for i in range(len(queries))]
                 for variant in config["fusion"]["variants"]}
        reranked, rerank_record = {}, None
        if config["rerank"]["enabled"]:
            inputs = {v["input"] for v in config["rerank"]["variants"]}
            image_by_page, texts, text_record, textless = {}, {}, None, set()
            if inputs & IMAGE_INPUTS:
                records, image_paths, _ = page_image_inputs(paths["page_image_run"], selection)
                image_by_page = {r["page_id"]: p for r, p in zip(records, image_paths)}
            if inputs & TEXT_INPUTS:
                texts, text_record = page_texts(paths["page_text_run"], config["rerank"]["page_text"]["max_chars"])
                # 텍스트 채널이 있으면 그 채널이 임베딩한 청크와 같은 청크 파일이어야 한다. 다르면 리랭커가 검색 후보와
                # 다른 글을 읽는다. 텍스트 채널이 없으면 비교 대상이 없어 기록만 한다.
                indexed = {c["chunks_sha256"] for c in channels if c["channel"] == "text"}
                if indexed and text_record["chunks_sha256"] not in indexed:
                    raise ValueError("rerank.page_text의 청크 파일이 텍스트 채널이 임베딩한 청크와 다릅니다.")
                text_record["matches_text_channel"] = bool(indexed) or None

            def documents(kind, page):
                # 청크가 하나도 없는 페이지(모든 블록이 제외됨)는 글이 없다. 빈 글로 점수를 매기면 그 점수는 뜻이 없으므로,
                # 글 입력은 판정하지 않고(None), 이미지+글 입력은 이미지만 넘긴다. 어느 쪽이든 기록에 남긴다.
                if kind in TEXT_INPUTS and page not in texts:
                    textless.add(page)
                    if kind == "text":
                        return None
                if kind == "text":
                    return texts[page]
                # 이미지 입력과 이미지+글 입력이 같은 페이지를 따로 연다. PNG 해제는 쌍당 리랭커 시간(약 20초)에 비해 작아
                # 이미지를 메모리에 모아 두지 않는다(404쪽 이미지를 모두 들고 있으면 수 GB).
                with Image.open(image_by_page[page]) as image:
                    picture = image.convert("RGB")
                if kind == "image" or page not in texts:
                    return picture
                return {"text": texts[page], "image": picture}

            reranked, rerank_record = rerank_variants(config, queries, fused, documents, progress / RERANK_SCORES_FILE)
            rerank_record["page_text"] = text_record
            rerank_record["pages_without_text"] = sorted(textless)

        with (output / RANKINGS_FILE).open("x", encoding="utf-8") as stream:
            for i, query in enumerate(queries):
                row = {"query_id": query["query_id"], "document_name": query["document_name"],
                       "question": query["question"],
                       "channels": {name: rankings[i] for name, rankings in per_channel.items()},
                       # 채널 목록 밖 후보의 채널 점수(trichef용). None은 그 채널에 그 페이지 레코드가 없다는 뜻이다.
                       "completed_scores": {name: completed[name][i] for name in names},
                       "fused": {name: [{"page_id": p, "score": s} for p, s in rankings[i]]
                                 for name, rankings in fused.items()},
                       "reranked": {name: rankings[i] for name, rankings in reranked.items()}}
                stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
        # 이어 한 실행의 elapsed_seconds는 마지막 실행 시간만이다. 채널·리랭커 시간은 기록(channels·rerank)에 있다.
        summary = {"schema_version": CONFIG_SCHEMA, "status": "completed", "resumed": options.resume is not None,
                   "queries": len(queries),
                   "queries_per_document": queries_per_document, "search_scope": f"payload {DOCUMENT_FIELD} = 질문의 문서",
                   "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                   "elapsed_seconds": perf_counter() - started, "output_dir": str(output),
                   "rankings_sha256": file_hash(output / RANKINGS_FILE),
                   "channels": channel_records, "score_completion": completion_record, "rerank": rerank_record}
        write_json(output / SUMMARY_FILE, summary)
        print(json.dumps({k: summary[k] for k in ("status", "queries", "output_dir", "elapsed_seconds")},
                         ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        cli.exit(2, f"검색 실패: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
