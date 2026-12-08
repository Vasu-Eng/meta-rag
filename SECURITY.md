# Security policy

This file covers the Yocto layer `meta-rag`.

## Reporting a vulnerability

Please report security issues **privately** by email to the maintainer:
`kesharwanivasudev@gmail.com`. Do not open a public issue for an unfixed
vulnerability. Include the affected branch and commit, how to reproduce, and the impact.
You will get an acknowledgement, and a fix or mitigation plan will be agreed before
public disclosure.

Vulnerabilities in upstream components (llama.cpp, pypdf, OpenEmbedded-Core, Python,
SQLite, OpenSSL, ...) should also be reported to the respective upstream project.

## Supported branches

| Branch | Supported |
|---|---|
| `wrynose` | yes (current development) |

## Security design and current limits

- The model servers (`llama-server`) listen on UNIX sockets only, never on a network port.
- Models are pinned by repository commit and sha256, and checked again at deploy time.
  Their OpenSSF model-signing bundles are packaged but **not yet verified**.
- `rag-vault` encrypts the index and saved conversations at rest (AES-256-GCM per file,
  key derived with scrypt from a passphrase, held in memory only). It protects data on a
  lost or inspected drive; it does **not** protect against an attacker on the running
  system, and the documents themselves are not encrypted.
- Answers come from a local language model and can be wrong; check them against the cited
  sources.
- No security certification or accreditation is claimed.
