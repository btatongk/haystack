# Lab #8 - It Runs, But Are Haystack's AI Results Good?

## 1. Stakeholder, goal and selected functionality

**Student / GitHub handle:** [Full name and GitHub handle to confirm]

**Team:** Individual

**Working branch:** `semester-investigation`

**Stakeholder concern:** Maya, AI Quality Lead, needs evidence that Haystack
retrieval surfaces scientifically relevant evidence. A passing execution test is
not enough: Maya needs to know whether judged-relevant abstracts rank near the
top and whether the retriever misses relevant evidence.

**GQM goal:** Analyze **Haystack's `InMemoryBM25Retriever` on SciFact** for the
purpose of **assessing whether it surfaces useful scientific evidence**, with
respect to **the rank of the first judged-relevant document and coverage of
judged-relevant documents in the top 10**, from the viewpoint of **Maya, AI
Quality Lead**, in the context of **the Haystack fork running on a CPU-based
runner**.

| Question | Evidence / metric |
|---|---|
| **Q1:** With BM25L, how effectively does Haystack rank SciFact's judged-relevant abstracts in its top 10? | Primary metric: MRR@10. Complementary metric: Recall@10. Higher values mean better first-relevant ranking and broader relevant-document coverage. |
| **Q2:** On the same corpus and queries, does BM25Okapi improve or worsen ranking or coverage compared with BM25L? | Compare MRR@10 and Recall@10 from identical queries, qrels, document corpus and `top_k=10` settings. |

**Selected component:** [`InMemoryBM25Retriever.run`](haystack/components/retrievers/in_memory/bm25_retriever.py)

**Why it matters:** The retriever is a real Haystack component used for finding
evidence for retrieval-augmented applications. Incorrect or incomplete
retrieval can prevent a downstream fact-checking or question-answering component
from seeing the most useful information.

## 2. Evidence, dataset and metric protocol

**Dataset:** BEIR/SciFact public benchmark archive:

- [BEIR dataset page](https://github.com/beir-cellar/beir/wiki/Datasets-available)
- [BEIR SciFact dataset card](https://huggingface.co/datasets/BeIR/scifact)
- [BEIR direct archive](https://public.ukp.informatik.tu-darmstadt.de/thakur/BEIR/datasets/scifact.zip)
- [Original SciFact repository](https://github.com/allenai/scifact)

The BEIR dataset card identifies the SciFact resource as **CC BY-SA 4.0**. The
evaluation used the public BEIR archive, not the original hidden SciFact test
labels.

**Reference outcomes:** Per-query relevance judgments from `qrels/test.tsv`.
A qrel score greater than zero identifies a judged-relevant document. The
corpus abstracts and query claims are public reference data.

**Evaluation scope:**

| Item | Value |
|---|---:|
| Corpus documents | 5,183 |
| Test queries with at least one positive qrel | 300 |
| Positive qrel pairs | 339 |
| Retrieval cutoff | 10 |
| Archive MD5 | `5f7d1de60b170fc8027bb7898e2efca1` |

**Protocol:**

1. Index the complete 5,183-document BEIR SciFact corpus.
2. Evaluate only the 300 test queries represented by positive qrels.
3. Treat qrel scores greater than zero as relevant.
4. For MRR@10, find the first relevant result in the top 10 and add
   `1/rank`; add zero if no relevant result appears.
5. For Recall@10, divide the number of distinct relevant documents retrieved
   in the top 10 by the query's total number of judged-relevant documents.
6. Macro-average both metrics over all 300 queries, including zero values.
7. Run BM25L and BM25Okapi against the identical corpus, queries and top-10
   cutoff.

**Controlled comparison:** Same checkout, corpus, query text, positive qrels,
document-store implementation and cutoff. Only `bm25_algorithm` varies.

**Validity risk:** BEIR qrels can be incomplete. An unjudged document is scored
as non-relevant even if it could contain useful evidence. The 300-query sample
is also a benchmark subset, not proof of behavior on every scientific domain or
on Haystack's real production traffic.

## 3. Local and GitHub evidence

**Source checkout:** commit
`ece3a66226abc9bb04d2f3c68168ed675a98aec9`

**Hosted Lab 8 checkout:** commit
[`f7b3d871698b255d0bdef66fe0de387e35a78396`](https://github.com/btatongk/haystack/commit/f7b3d871698b255d0bdef66fe0de387e35a78396)

**Hosted run:** [GitHub Actions run 47124612207](https://github.com/btatongk/haystack/actions/runs/47124612207)

**Hosted artifact:** [`lab8-evaluation-report`](https://github.com/btatongk/haystack/actions/runs/47124612207),
artifact ID `15731927776`

**Hosted environment:** `ubuntu-24.04`, Python 3.11, Hatch 1.16.5.

**Local environment:** Windows local runner, Python 3.15 Pylance environment,
Hatch 1.16.5 test environment.

**Code under test:**

- [`scripts/lab8_retrieval_evaluation.py`](scripts/lab8_retrieval_evaluation.py)
- [`InMemoryBM25Retriever`](haystack/components/retrievers/in_memory/bm25_retriever.py)
- [Lab 7/8 Actions workflow](.github/workflows/lab7-retrieval.yml)
- [`lab8_evaluation_report.json`](lab8_evaluation_report.json)

The script verified the archive MD5, confirmed all qrel document IDs exist in
the corpus, confirmed all qrel query IDs exist in `queries.jsonl`, confirmed
Haystack was imported from the checkout, indexed 5,183 documents and calculated
both metrics.

The focused Lab 7 script also passed in the Hatch test environment and returned
`["active-solar-guide"]`, with Haystack imported from
`C:\Users\JossT\source\repos\haystack\haystack\__init__.py`.

### Numerical results

| BM25 setting | MRR@10 | Recall@10 | Queries | Positive qrel pairs | Queries with a relevant top-10 result |
|---|---:|---:|---:|---:|---:|
| BM25L | 0.62253 | 0.78511 | 300 | 339 | 242 |
| BM25Okapi | 0.62124 | 0.77733 | 300 | 339 | 240 |

**Difference (BM25L minus BM25Okapi):**

- MRR@10: `+0.00129` (BM25L higher)
- Recall@10: `+0.00778` (BM25L higher)

The differences are small. BM25L returned at least one relevant document for
two more queries, but neither metric provides a large quality advantage for
BM25Okapi.

**GitHub Actions evidence:** Complete. Run
[47124612207](https://github.com/btatongk/haystack/actions/runs/47124612207)
completed successfully on `ubuntu-24.04` in 73 seconds. It checked out
`f7b3d871698b255d0bdef66fe0de387e35a78396`, passed the Lab 7 baseline,
calculated identical BM25L/BM25Okapi metrics and uploaded
`lab8_evaluation_report.json` as artifact `15731927776`.

## 4. Engineering decision

### Answer to Q1

BM25L achieved MRR@10 `0.62253` and Recall@10 `0.78511` over 300 SciFact test
queries. It placed a judged-relevant document in the top 10 for 242 queries and
retrieved about 78.5% of judged-relevant evidence on average. This is meaningful
non-random evidence of retrieval quality, but it is not evidence that every
query or every retrieved result is correct.

### Answer to Q2

BM25Okapi did not improve either selected metric. BM25L was slightly better on
MRR@10 (`0.62253` versus `0.62124`) and Recall@10 (`0.78511` versus
`0.77733`). BM25L also found a relevant top-10 result for two additional
queries. Because the differences are small, the observed benchmark evidence does
not justify a strong claim that BM25L is generally superior.

**Decision:** Provisionally retain BM25L as the Haystack in-memory BM25
default. It already matches the existing configuration and produced slightly
better measured ranking and coverage. Do not switch to BM25Okapi based only on
this bounded local comparison.

**One important limitation:** The public test judgments may omit relevant
documents, and the 300-query benchmark is not representative of every domain or
real user behavior. Consequently, these scores estimate ranked retrieval quality
on the selected SciFact subset, not final production quality.

**Next step:** Commit and push this implementation, run the extended workflow
on GitHub Actions, preserve the numerical JSON artifact, and record the exact
run URL and hosted source SHA. If hosted results agree, expand to another
bounded relevance-judged corpus or inspect BM25L failures by query before making
a production recommendation.

## 5. Completion record

| Evidence item | Status |
|---|---|
| Evaluation implementation | Complete |
| Local actual numerical results | Complete |
| GitHub Actions hosted run | Complete: [47124612207](https://github.com/btatongk/haystack/actions/runs/47124612207) |
| Pull request within fork | Not applicable: the approved working branch `semester-investigation` was updated directly, so it cannot be a PR base for itself |
| Final investigation commit on `semester-investigation` | [`8d65f91f04f1181074dcc766970d70ede01bf367`](https://github.com/btatongk/haystack/commit/8d65f91f04f1181074dcc766970d70ede01bf367) |
| Final analysis URL | [LAB8_ANALYSIS.md](https://github.com/btatongk/haystack/blob/semester-investigation/LAB8_ANALYSIS.md) |
| Individual meaningful commits | [`f7b3d8716`](https://github.com/btatongk/haystack/commit/f7b3d871698b255d0bdef66fe0de387e35a78396) implements and reports the evaluation; [`8d65f91f0`](https://github.com/btatongk/haystack/commit/8d65f91f04f1181074dcc766970d70ede01bf367) records the hosted evidence |

**LLM use and verification:** Copilot assisted with scoping, protocol design,
implementation planning and document drafting. The data source, IDs, metric
calculations and actual local outputs were checked against the downloaded BEIR
archive and Haystack runtime. No credentials or private data were used.

