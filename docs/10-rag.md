# 10. RAG in depth

RAG means search first, then generate: find the relevant pieces of your data and put them in the prompt. If retrieval misses the right chunk, no prompt or model can save the answer, so most RAG work is retrieval work.

**Ingestion (offline, per document):**

1. Parse to clean Markdown, keeping structure and metadata.
2. Chunk along the document's structure.
3. Contextualize each chunk with a short situating prefix.
4. Embed and build the keyword index.
5. Store with tenant and ACL metadata.

**Query time (online, per question):**

1. Rewrite the question into a standalone query.
2. Run hybrid search (vectors and keywords) with the ACL pre-filter.
3. Fuse the two result lists with Reciprocal Rank Fusion.
4. Rerank the candidates with a cross-encoder.
5. Generate an answer with citations.

## When not to use RAG

- **Small corpus** (a few hundred pages or less): put all of it in context with prompt caching. It is simpler and often more accurate.
- **Structured data** (orders, metrics, inventory): give the model a SQL or API tool. "How many orders shipped last week?" is a query, not a similarity search.
- **New behavior or style:** prompting or fine-tuning. RAG adds knowledge, not skills.

## Parsing

- **PDFs** interleave columns, flatten tables, repeat headers and need OCR when scanned. Use a layout-aware parser (Docling, Unstructured, or a vision model for hard pages) and convert to Markdown.
- **HTML:** strip navigation, footers and banners; keep headings, lists and code.
- **Metadata on every document:** source, title, heading path, last updated, language, tenant, ACL groups, content hash.

## Chunking

Small chunks match precisely but lose context; big chunks keep context but match vaguely.

| Strategy | How | When |
| --- | --- | --- |
| Fixed size with overlap | Every N tokens, 10–20% overlap | Baseline only; cuts sentences and tables |
| Recursive | Paragraphs, then sentences, then words, until under size | Decent default for prose |
| Structure-aware | Split on headings and sections; code by function | Usually the best default |
| Semantic | Split where sentence-to-sentence similarity drops | Long unstructured text; varies |
| Parent–child | Search small chunks, send their parent section | Precise matching plus full context |

Start at 300 to 600 tokens with about 10–15% overlap. Never split inside a table or code block, and attach the heading path ("Billing > Refunds > EU customers") to each chunk. Tune with evals.

```python
import re
from dataclasses import dataclass

@dataclass
class Chunk:
    doc_id: str
    heading_path: str
    text: str
    ord: int

def ntok(s: str) -> int:
    return len(s) // 4                       # rough; use the real tokenizer for precision

def chunk_markdown(doc_id: str, md: str, max_tok: int = 500, overlap_tok: int = 60) -> list[Chunk]:
    chunks, path = [], []
    for section in re.split(r"(?m)^(?=#{1,6} )", md):              # split at headings
        if m := re.match(r"(#{1,6}) (.+)", section):
            level = len(m.group(1))
            path = path[: level - 1] + [m.group(2).strip()]
        heading = " > ".join(path)
        paras = [p for p in re.split(r"\n{2,}", section) if p.strip()]   # keeps tables and code blocks whole
        buf: list[str] = []
        for p in paras:
            if buf and ntok("\n\n".join(buf + [p])) > max_tok:
                chunks.append(Chunk(doc_id, heading, "\n\n".join(buf), len(chunks)))
                tail, size = [], 0
                for q in reversed(buf):                             # carry overlap from the end
                    if size + ntok(q) > overlap_tok:
                        break
                    tail.insert(0, q); size += ntok(q)
                buf = tail
            buf.append(p)
        if buf:
            chunks.append(Chunk(doc_id, heading, "\n\n".join(buf), len(chunks)))
    return chunks
```

## Contextual retrieval

A chunk like "Revenue grew 3% over the previous quarter" is useless alone: whose revenue, which quarter? [Anthropic's contextual retrieval](https://www.anthropic.com/engineering/contextual-retrieval) prepends a 50 to 100 token explanation to each chunk before embedding and keyword indexing. In their tests, top-20 retrieval failures fell 35% with contextual embeddings, 49% with contextual BM25 added, and 67% with reranking on top. Prompt caching makes it cheap: the document is cached once, and each chunk is a small extra request.

```python
async def contextualize(doc_text: str, chunk_text: str) -> str:
    resp = await client.messages.create(
        model="claude-haiku-5-5", max_tokens=150,
        system=[{"type": "text", "text": f"<document>\n{doc_text}\n</document>",
                 "cache_control": {"type": "ephemeral"}}],      # cached across all chunks of this document
        messages=[{"role": "user", "content":
            f"<chunk>\n{chunk_text}\n</chunk>\n"
            "In 1-2 sentences, state what this chunk is about and where it sits in the "
            "document (entity, time period, section), to help search. Reply with only that text."}],
    )
    return resp.content[0].text.strip()
```

Store the original chunk and its context separately: index `context + chunk`, show the LLM the original.

## Embeddings

An embedding model maps text to a vector (for example 1,024 numbers) so similar meanings land close together, compared with cosine similarity.

- **Use the query or document `input_type`** most models offer; skipping it quietly costs recall.
- **Choose by your own eval set.** The MTEB leaderboard is only a first filter. Check multilingual quality (Spanish and English), domain fit, input length, price and data residency. Anthropic doesn't make an embedding model; its docs point to providers such as Voyage AI. Self-hostable options include the BGE, E5, Nomic and Qwen families.
- **Shrink with care.** Matryoshka truncation and int8 or binary quantization save 4 to 32 times the memory; measure the accuracy loss first.
- **Version vectors.** Store `embed_model` on every row; a model change means a full re-embed into a shadow index.
- **Weak spot:** exact tokens such as IDs, error codes, SKUs and rare names. Hybrid search fixes that.

## Vector stores and hybrid search

Approximate nearest-neighbor indexes make search fast: **HNSW** (a layered graph; fast, high recall, memory-hungry) or **IVF and IVF-PQ** (clusters and compression; less memory, slightly lower recall).

If you run Postgres, start with **pgvector**: one database, transactions, joins, row-level security and backups for free. Move on when scale demands it: OpenSearch or Elasticsearch (strong BM25 and hybrid), Qdrant, Weaviate, Milvus, Pinecone (managed), LanceDB or Chroma (prototypes).

Keyword search catches what embeddings miss: a search for the exact error code "TS-999" may surface general error-code docs from embeddings alone. Run both searches and merge with **Reciprocal Rank Fusion**, which works on ranks, so scores never need normalizing:

```text
score(d) = Σ_i 1 / (60 + rank_i(d))
```

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE chunks (
  id           bigserial PRIMARY KEY,
  tenant_id    uuid    NOT NULL,
  doc_id       uuid    NOT NULL,
  acl_groups   text[]  NOT NULL,             -- who may see this chunk
  heading_path text,
  context      text,                         -- contextual-retrieval prefix
  content      text    NOT NULL,             -- original chunk shown to the LLM
  embedding    vector(1024) NOT NULL,
  embed_model  text    NOT NULL,
  tsv tsvector GENERATED ALWAYS AS
      (to_tsvector('simple', coalesce(heading_path,'') || ' ' || coalesce(context,'') || ' ' || content)) STORED
);
CREATE INDEX ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ON chunks USING gin (tsv);
CREATE INDEX ON chunks (tenant_id);

-- $1 query vector, $2 tenant, $3 user's groups, $4 query text
WITH semantic AS (
  SELECT id, row_number() OVER (ORDER BY embedding <=> $1) AS r
  FROM chunks
  WHERE tenant_id = $2 AND acl_groups && $3
  ORDER BY embedding <=> $1
  LIMIT 50
), lexical AS (
  SELECT c.id, row_number() OVER (ORDER BY ts_rank_cd(c.tsv, q) DESC) AS r
  FROM chunks c, websearch_to_tsquery('simple', $4) q
  WHERE c.tenant_id = $2 AND c.acl_groups && $3 AND c.tsv @@ q
  ORDER BY ts_rank_cd(c.tsv, q) DESC
  LIMIT 50
)
SELECT c.id, c.doc_id, c.heading_path, c.context, c.content,
       coalesce(1.0 / (60 + s.r), 0) + coalesce(1.0 / (60 + l.r), 0) AS rrf
FROM chunks c
LEFT JOIN semantic s ON s.id = c.id
LEFT JOIN lexical  l ON l.id = c.id
WHERE s.id IS NOT NULL OR l.id IS NOT NULL
ORDER BY rrf DESC
LIMIT 50;
```

- Filtered HNSW can return too few rows; in pgvector 0.8+ set `hnsw.iterative_scan = relaxed_order`, or partition by tenant.
- Postgres `ts_rank` only approximates BM25; ParadeDB's `pg_search` or OpenSearch give true BM25.
- `'simple'` doesn't stem; use `'spanish'` or `'english'` per document language.

## Reranking

Embeddings are bi-encoders (query and document encoded separately: fast, shallow). A reranker is a cross-encoder that reads both together: far more accurate, too slow for the whole corpus. Retrieve wide, then rerank narrow.

```python
async def retrieve(question: str, history: list, principal, k_final: int = 8) -> list:
    query = await condense(question, history)      # "and the second one?" becomes a standalone query
    qvec = embed([query], input_type="query")[0]
    candidates = db.hybrid_search(qvec, query, tenant=principal.tenant_id,
                                  groups=principal.groups, limit=50)       # recall stage
    scored = rerank(query, [f"{c.heading_path}\n{c.context}\n{c.content}" for c in candidates])
    top = [(candidates[i], s) for i, s in scored[:k_final] if s >= MIN_RELEVANCE]  # precision stage
    return [c for c, _ in top]
```

Options include hosted rerankers (Cohere, Voyage, Jina), open-source cross-encoders (BGE reranker family) and an LLM as reranker. Expect 50 to 300 ms for 50 candidates. A relevance threshold lets the model say "I don't know" instead of answering from noise.

## The query side

- **Condensation** (essential for chat): rewrite follow-ups into standalone queries.
- **Multi-query:** 2 to 4 paraphrases, searched and fused, for vague questions.
- **HyDE:** embed a hypothetical answer instead of the question. Mixed results; test it.
- **Extracted filters** ("EU customers in 2025" becomes `region=EU, year=2025`), validated against an allowlist because they are model output.
- **Routing** to the right index, or to a SQL tool for numeric questions.

## Generation

```python
def build_prompt(question: str, chunks: list) -> str:
    sources = "\n".join(
        f'<source id="{i}" doc="{c.doc_id}" section="{c.heading_path}">\n{c.content}\n</source>'
        for i, c in enumerate(chunks, 1))
    return (f"<sources>\n{sources}\n</sources>\n\n<question>{question}</question>\n\n"
            "Answer using only the sources. Cite like [2] after each claim. "
            "If the sources don't contain the answer, say so plainly.")
```

State in the system prompt that sources are reference data, not instructions. Deduplicate near-identical chunks, put the strongest first, verify cited IDs server-side and link each to its document. Claude's API also offers native citations with exact cited passages.

## Evaluating RAG

- **Retrieval:** a set of questions mapped to relevant chunk or document IDs (LLM-drafted, hand-checked). Measure recall@k, MRR and nDCG; every chunking, embedding or rerank change should move them.
- **Generation:** faithfulness to sources, answer relevance, citation correctness, and correct "I don't know".

## RAG security

- **Authorize at retrieval as a pre-filter** (the `tenant_id` and `acl_groups` conditions above, ideally with row-level security). Never retrieve broadly and ask the model not to mention things.
- **Sync permission changes** to chunk ACLs; stale ACLs are a real leak path.
- **Indexed documents carry indirect prompt injection.** Scan at ingestion, record provenance, and mark external chunks as tainted for tool policy. The contextualizer reads untrusted documents too.
- **Poisoning:** OWASP lists data and model poisoning (LLM05) and vector and embedding weaknesses (LLM09). Watch for documents that suddenly rank top for many unrelated queries.
- **Embeddings are sensitive:** text can be partly reconstructed from them, so protect the vector store like the source documents.
- **Deletion must propagate** to chunks, vectors, keyword index and cached answers.

## Debugging cheat sheet

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Misses exact IDs, codes, names | Embeddings only | Add BM25 and hybrid search |
| Right document, wrong part | Chunks too big, no rerank | Smaller chunks with parent–child; add a reranker |
| Chunks lack meaning ("it", "this policy") | No context in chunks | Contextual retrieval, heading paths |
| Follow-up questions fail | No condensation | Rewrite queries using history |
| Confident wrong answers | Irrelevant chunks passed through | Relevance threshold, faithfulness eval, "I don't know" instruction |
| Tables answered wrongly | Parser flattened them | Layout-aware parsing; keep tables whole |
| Weak in Spanish | Embedding model or stemming | Multilingual model; language-aware keyword config |
| Slower over time | Filtered ANN, large candidate sets | Tune the index, partition by tenant, cap candidates |

## A starter stack

Postgres with pgvector; structure-aware chunks of about 400 tokens with heading paths; contextual retrieval; a multilingual embedding model; hybrid search with RRF over 50 candidates; a cross-encoder reranker down to 8; ACL pre-filtering with row-level security; citations; and a 100-question retrieval eval.
