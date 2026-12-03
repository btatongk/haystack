"""Evaluate Haystack BM25 retrieval against the BEIR SciFact test judgments."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

import haystack
from haystack import Document
from haystack.components.retrievers.in_memory import InMemoryBM25Retriever
from haystack.document_stores.in_memory import InMemoryDocumentStore


DATASET_URL = (
    "https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip"
)
DATASET_MD5 = "5f7d1de60b170fc8027bb7898e2efca1"
TOP_K = 10


def _download_dataset(download_dir: Path) -> Path:
    download_dir.mkdir(parents=True, exist_ok=True)
    archive_path = download_dir / "scifact.zip"

    if not archive_path.exists():
        print(f"Downloading SciFact/BEIR archive from {DATASET_URL}")
        urllib.request.urlretrieve(DATASET_URL, archive_path)

    digest = hashlib.md5(archive_path.read_bytes()).hexdigest()
    print(f"Dataset archive MD5: {digest}")
    if digest != DATASET_MD5:
        raise RuntimeError(
            f"Dataset archive MD5 mismatch: expected {DATASET_MD5}, received {digest}"
        )

    extract_dir = download_dir / "scifact"
    marker = extract_dir / "corpus.jsonl"
    if not marker.exists():
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(download_dir)

    if not marker.exists():
        candidates = list(download_dir.rglob("corpus.jsonl"))
        if len(candidates) != 1:
            raise RuntimeError(f"Expected one extracted SciFact corpus, found {len(candidates)}")
        marker = candidates[0]

    return marker.parent


def _load_jsonl(path: Path) -> dict[str, dict[str, str] | str]:
    records: dict[str, dict[str, str] | str] = {}
    with path.open(encoding="utf-8") as source:
        for line in source:
            record = json.loads(line)
            records[str(record["_id"])] = record
    return records


def _load_queries(path: Path) -> dict[str, str]:
    records = _load_jsonl(path)
    return {
        query_id: str(record["text"])
        if isinstance(record, dict)
        else str(record)
        for query_id, record in records.items()
    }


def _load_qrels(path: Path) -> dict[str, dict[str, int]]:
    qrels: dict[str, dict[str, int]] = {}
    with path.open(encoding="utf-8", newline="", errors="replace") as source:
        reader = csv.reader(source, delimiter="\t")
        next(reader, None)
        for row in reader:
            if len(row) < 3:
                continue
            query_id, document_id, score = row[0], row[1], int(row[2])
            qrels.setdefault(query_id, {})[document_id] = score
    return qrels


def _get_source_commit(checkout: Path) -> str:
    if os.getenv("GITHUB_SHA"):
        return os.getenv("GITHUB_SHA", "not-provided")

    git_executable = shutil.which("git")
    if git_executable is None:
        windows_git = Path(r"C:\Program Files\Git\cmd\git.exe")
        git_executable = str(windows_git) if windows_git.exists() else None

    if git_executable is not None:
        git = subprocess.run(
            [git_executable, "rev-parse", "HEAD"],
            cwd=checkout,
            capture_output=True,
            text=True,
            check=False,
        )
        if git.returncode == 0:
            return git.stdout.strip()
    return "local-or-not-provided"


def _evaluate(
    *,
    corpus: dict[str, dict[str, str]],
    queries: dict[str, str],
    qrels: dict[str, dict[str, int]],
    bm25_algorithm: str,
) -> dict[str, float | int]:
    documents: list[Document] = []
    for document_id, record in corpus.items():
        title = record.get("title", "")
        text = record.get("text", "")
        content = f"{title}\n{text}".strip()
        documents.append(Document(id=document_id, content=content))

    store = InMemoryDocumentStore(
        shared=False,
        bm25_algorithm=bm25_algorithm,
    )
    try:
        written = store.write_documents(documents)
        if written != len(documents):
            raise RuntimeError(
                f"Expected to index {len(documents)} documents, wrote {written}"
            )

        retriever = InMemoryBM25Retriever(document_store=store, top_k=TOP_K)
        mrr_total = 0.0
        recall_total = 0.0
        relevant_pair_count = 0
        queries_with_relevant_results = 0

        per_query: dict[str, dict[str, float | int | list[str]]] = {}
        positive_qids = [
            query_id
            for query_id, judgments in qrels.items()
            if any(score > 0 for score in judgments.values())
        ]

        for query_id in positive_qids:
            relevant_document_ids = {
                document_id
                for document_id, score in qrels[query_id].items()
                if score > 0
            }
            retrieved = retriever.run(query=queries[query_id], top_k=TOP_K)["documents"]
            retrieved_ids = [document.id for document in retrieved]

            reciprocal_rank = 0.0
            for rank, document_id in enumerate(retrieved_ids, start=1):
                if document_id in relevant_document_ids:
                    reciprocal_rank = 1.0 / rank
                    break

            relevant_retrieved = len(set(retrieved_ids) & relevant_document_ids)
            recall = relevant_retrieved / len(relevant_document_ids)

            mrr_total += reciprocal_rank
            recall_total += recall
            relevant_pair_count += len(relevant_document_ids)
            if reciprocal_rank > 0:
                queries_with_relevant_results += 1
            per_query[query_id] = {
                "mrr": reciprocal_rank,
                "recall": recall,
                "judged_relevant": len(relevant_document_ids),
                "retrieved_relevant": relevant_retrieved,
                "retrieved_ids": retrieved_ids,
            }

        query_count = len(positive_qids)
        if query_count == 0:
            raise RuntimeError("No test qrels with positive relevance judgments were found")

        return {
            "mrr_at_10": mrr_total / query_count,
            "recall_at_10": recall_total / query_count,
            "query_count": query_count,
            "corpus_count": len(corpus),
            "positive_qrel_pair_count": relevant_pair_count,
            "queries_with_relevant_result": queries_with_relevant_results,
            "per_query": per_query,
        }
    finally:
        store.shutdown()


def main() -> None:
    checkout = Path.cwd().resolve()
    imported_from = Path(haystack.__file__).resolve()
    if not imported_from.is_relative_to(checkout):
        raise RuntimeError(
            f"Haystack was imported outside the checkout: {imported_from}"
        )

    dataset_dir = _download_dataset(checkout / ".lab8-data")
    corpus = _load_jsonl(dataset_dir / "corpus.jsonl")
    queries = _load_queries(dataset_dir / "queries.jsonl")
    qrels = _load_qrels(dataset_dir / "qrels" / "test.tsv")

    missing_qrel_documents = [
        document_id
        for judgments in qrels.values()
        for document_id in judgments
        if document_id not in corpus
    ]
    if missing_qrel_documents:
        raise RuntimeError("One or more qrel document IDs are missing from the corpus")

    missing_queries = [query_id for query_id in qrels if query_id not in queries]
    if missing_queries:
        raise RuntimeError(
            f"{len(missing_queries)} qrel query IDs are missing from queries.jsonl"
        )

    results: dict[str, object] = {
        "dataset": "BEIR/SciFact",
        "dataset_source": DATASET_URL,
        "dataset_license": "CC BY-SA 4.0",
        "dataset_md5": DATASET_MD5,
        "top_k": TOP_K,
        "checkout": checkout.as_posix(),
        "source_commit": _get_source_commit(checkout),
        "github_run_id": os.getenv("GITHUB_RUN_ID", "local-or-not-provided"),
        "github_run_url": (
            f"https://github.com/{os.getenv('GITHUB_REPOSITORY', 'local/repo')}/"
            f"actions/runs/{os.getenv('GITHUB_RUN_ID')}"
            if os.getenv("GITHUB_RUN_ID")
            else "local-or-not-provided"
        ),
        "runner_os": os.getenv("RUNNER_OS", "local-or-not-provided"),
        "imported_haystack": imported_from.as_posix(),
        "configurations": {},
    }

    for algorithm in ("BM25L", "BM25Okapi"):
        configuration_result = _evaluate(
            corpus={
                document_id: record
                for document_id, record in corpus.items()
                if isinstance(record, dict)
            },
            queries=queries,
            qrels=qrels,
            bm25_algorithm=algorithm,
        )
        configurations = results["configurations"]
        assert isinstance(configurations, dict)
        configurations[algorithm] = configuration_result
        print(
            f"{algorithm}: MRR@10="
            f"{configuration_result['mrr_at_10']:.5f}, "
            f"Recall@10={configuration_result['recall_at_10']:.5f}, "
            f"queries={configuration_result['query_count']}, "
            f"positive_qrels={configuration_result['positive_qrel_pair_count']}"
        )

    report_path = checkout / "lab8_evaluation_report.json"
    report_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Report written to: {report_path}")


if __name__ == "__main__":
    main()
