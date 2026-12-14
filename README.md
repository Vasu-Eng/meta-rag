# meta-rag

Software layer for **offline retrieval-augmented generation (RAG)** on embedded Linux
built with the Yocto Project / OpenEmbedded: a local LLM runtime, model packages,
document ingestion and a question-answering tool that shows its sources. Everything
runs without network access.

It has no distro or machine settings of its own and can be used with any distro and
any machine that runs Linux (developed and tested on x86-64).

Repository: https://github.com/Vasu-Eng/meta-rag (branch `wrynose`)

Listed on the OpenEmbedded Layer Index:
https://layers.openembedded.org/layerindex/branch/master/layer/meta-rag/

## Recipes

| Recipe | What it provides |
|---|---|
| `llama-cpp` | llama.cpp runtime: all x86 CPU backend variants, picked at run time; `llama-server`, `llama-cli`, `llama-bench`. No HTTPS downloads, no RPC, no web UI. |
| `llama-tune` | Picks llama.cpp thread counts from the CPU topology (physical cores, Intel hybrid P/E cores, low-power E-cores skipped) and pins threads with OpenMP places. `llama-tune`, `llama-tune --env`, `llama-tune run <tool>`, `llama-tune --bench <model>`. |
| `rag` | The `rag` command and the `ragcore` Python module: document ingestion (text, Markdown, HTML; PDF with pypdf or pdftotext), SQLite index with embedding vectors **and** FTS5 keyword search (fused by reciprocal rank), answers with numbered source citations. A router answers general questions with the LLM alone (labelled as such) and document questions from the documents; "not in the documents" when they do not contain the answer. Conversation memory for follow-up questions (`ask(..., history=...)`). Model servers on UNIX sockets only. |
| `rag-vault` (package of `rag`) | The `ragvault` Python module: an encrypted folder for the index and saved conversations on removable storage. AES-256-GCM per file (file name as associated data: swapped or modified files are refused), key from a passphrase with scrypt, held in memory only; the index is decrypted into a RAM file system while in use (`load_index` / `save_index`); `Conversations` stores, lists and continues conversations. Documents themselves are not touched. |
| `python3-pypdf` | Pure-Python PDF text extraction (BSD-3-Clause), recommended by `rag`. |
| `gguf-granite-embedding-small-english-r2` | Embedding model for `rag` (IBM Granite, Apache-2.0, 97 MB F16). Provenance of the GGUF conversion checked tensor by tensor against IBM's weights (see the recipe). |
| `gguf-granite-*` | Language models (IBM Granite, Apache-2.0, pinned commit + sha256, OpenSSF signatures kept). Excluded from `world`. |

### Using rag

```
rag ingest ~/documents                       # add or update files (unchanged files are skipped)
rag ask "How often must the antenna be calibrated?"
rag chat                                     # a conversation with follow-up questions (/new, /quit)
rag search "BP-9 battery"                    # passages only, no LLM
rag docs | rag status | rag prune | rag stop
```

Configuration: `/etc/rag.conf` (models, index path, context size, passages per question,
context and answer length, router thresholds, `general_answers`, conversation memory);
every key can be overridden with `RAG_<KEY>` environment variables, e.g. `RAG_INDEX`.

### Answer latency on a CPU

Reading the prompt is the slowest step on a laptop CPU (~70 tokens/s for a 3B model), so
`ragcore` keeps prompts small: only the best sentences of the top passages (`context_chars`),
short system prompts cached in two llama-server slots (documents / general), short answers
unless the question asks for detail, and a guard that stops a small model when it starts to
repeat itself. Measured with granite-4.2-3b Q4_K_M on an Intel Core i7-12700H, CPU only:
general questions 0.2-0.3 s and document questions 3-5 s to the first word.

### Python API

```python
import ragcore
rag = ragcore.Rag(ragcore.load_config(), "/path/to/index.db")
rag.ingest(["/path/to/documents"])
history = []
r = rag.ask("What is the maximum power draw?", history=history)   # r["answer"], r["mode"], r["sources"]
history.append({"q": "What is the maximum power draw?", "a": r["answer"], "mode": r["mode"]})
r = rag.ask("And how often must it be calibrated?", history=history)  # a follow-up
ragcore.Assistant().chat("Hello")   # the LLM alone, no index needed
```

Encrypted storage (`rag-vault`):

```python
import ragcore, ragvault
vault = ragvault.Vault("/media/usb/vault")
vault.create("a passphrase") if not vault.exists() else vault.unlock("a passphrase")
ragvault.load_index(vault, "/run/rag-index/rag.db")          # decrypt into RAM
rag = ragcore.Rag(ragcore.load_config(), "/run/rag-index/rag.db")
rag.ingest(["/media/usb"])                                    # system folders are skipped
ragvault.save_index(vault, rag)                               # write back, encrypted
convs = ragvault.Conversations(vault)
cid = convs.new_id(); convs.save(cid, history)                # history as passed to ask()
rag.close(); ragvault.wipe_index("/run/rag-index/rag.db"); vault.lock()
```

Not recoverable without the passphrase, by design. The vault protects data at rest on the
drive; it does not protect against an attacker on the running system.
The language model is not installed by `rag`: point `llm_model` (or `RAG_LLM_MODEL`) at a GGUF file.

### Limits

- Small models (1-3B) sometimes mix up related numbers from the same passage; the cited
  source is shown for checking. Larger tiers answer more reliably.
- Scanned PDFs without a text layer cannot be indexed (no OCR).
- One embedding model per index: changing it requires a new index (detected and refused).

## Model licence policy

Model weights are only packaged if their licence permits unrestricted use, including
defence and research use (e.g. Apache-2.0, MIT), verified from the actual licence file
of the exact model and size. Large model files are never stored in git; recipes fetch
them from a pinned URL with a checksum.

## Dependencies

- openembedded-core, branch `wrynose` (layer `core`). Nothing else: Python, numpy,
  SQLite (with FTS5) and python3-cryptography (for `rag-vault`) come from oe-core;
  `python3-pypdf` is in this layer.

Release: `LAYERSERIES_COMPAT_rag = "wrynose"` (branch `wrynose` of this repository).

## Maintainer

Vasu-Eng <kesharwanivasudev@gmail.com>

## Contributing / sending patches

Send patches as pull requests on the project repository, or with `git send-email`
to the maintainer address above. Use the subject prefix `[meta-rag][wrynose]`.
Patches to upstream source code must carry an `Upstream-Status:` tag, as described in
the OpenEmbedded patch guidelines.

## License

MIT, see `COPYING.MIT`. Each recipe states the licence of the software or model it packages.
