# meta-rag

Software layer for **offline retrieval-augmented generation (RAG)** on embedded Linux
built with the Yocto Project / OpenEmbedded: a local LLM runtime, model packages,
document ingestion and a question-answering tool that shows its sources. Everything
runs without network access.

It is used by the AirEnclave Vault distro (`../meta-airenclave`), but has no distro or
machine settings of its own and can be used with any distro.

## Status

Early development. The layer is in place; recipes follow:

| Planned recipe | Checkpoint |
|---|---|
| `llama-cpp` (runtime, CPU with runtime feature dispatch, Vulkan option) | CP3 |
| Model packages (permissively licensed models only, pinned URL + checksum) | CP3 |
| Embedding model, vector store, ingestion and query tools | CP4 |
| Hardware probe and benchmark suite | CP5 |

## Model licence policy

Model weights are only packaged if their licence permits unrestricted use, including
defence and research use (e.g. Apache-2.0, MIT), verified from the actual licence file
of the exact model and size. Large model files are never stored in git; recipes fetch
them from a pinned URL with a checksum.

## Dependencies

- openembedded-core, branch `wrynose` (layer `core`)

Release: `LAYERSERIES_COMPAT_rag = "wrynose"` (branch `wrynose` of this repository).

## Maintainer

Vasu-Eng <kesharwanivasudev@gmail.com>

## Contributing / sending patches

Send patches as pull requests on the project repository, or with `git send-email`
to the maintainer address above. Use the subject prefix `[meta-rag][wrynose]`.
Patches to upstream source code must carry an `Upstream-Status:` tag, as described in
the OpenEmbedded patch guidelines.

## License

MIT, see `../LICENSE`. Each recipe states the licence of the software or model it packages.
