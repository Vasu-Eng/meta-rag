# SPDX-License-Identifier: MIT
"""Offline retrieval-augmented generation (RAG) on top of llama.cpp.

Pipeline:
  ingest:  files -> text (per page) -> chunks -> embeddings -> SQLite (vectors + FTS5)
  ask:     question -> embedding + keyword search -> fused top-k chunks
           -> prompt with numbered sources -> local LLM -> answer with [n] citations

Two llama-server processes do the model work. They listen on UNIX sockets only
(no TCP port), are started on demand through llama-tune (thread count and CPU
pinning) and stay up between calls. Everything else is Python standard library,
numpy and SQLite.
"""

import configparser
import hashlib
import http.client
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import threading
import time

import numpy as np

CONFIG_FILE = os.environ.get("RAG_CONFIG", "/etc/rag.conf")

DEFAULTS = {
    "llm_model": "/usr/share/rag/models/llm.gguf",
    "embed_model": "/usr/share/rag/models/embed.gguf",
    "run_dir": "/run/rag",
    "index": "",
    "ctx_size": "8192",
    "top_k": "4",
    "chunk_chars": "1200",
    "chunk_overlap": "200",
    # Context sent to the LLM: the best sentences of the top passages, at most this many
    # characters (~4 characters per token; prompt reading is the slowest step on a CPU)
    "context_chars": "1100",
    # Answer length: short by default (~12 s at 16 tok/s); longer only when the question
    # asks for detail, a list or a summary
    "max_answer_tokens": "200",
    "max_detail_tokens": "450",
    # Router: questions that do not match the documents are answered by the LLM directly
    "general_answers": "yes",
    # Conversation memory: the last turns sent with each question (kept short: every
    # prompt token costs time; unchanged turns stay in the server's KV cache)
    "history_turns": "4",
    "history_chars": "1600",
    "route_min_sim": "0.79",
    "route_kw_sim": "0.72",
    "temperature": "0",
    "server_wait": "120",
}

TEXT_EXT = {".txt", ".md", ".rst", ".csv", ".log", ".json", ".xml", ".yaml", ".yml",
            ".ini", ".conf", ".cfg", ".tex", ".html", ".htm"}
PDF_EXT = {".pdf"}
# Folders that never hold user documents (Windows, macOS, Android, Linux file systems)
SKIP_DIRS = {"System Volume Information", "$RECYCLE.BIN", "RECYCLER", "lost+found", "LOST.DIR",
             "Android", "__MACOSX"}

NOT_FOUND = "The documents do not contain this information."
NAME = os.environ.get("RAG_ASSISTANT_NAME", "the offline document assistant")

# Kept short: every prompt token costs time on a CPU (the system prompt itself is cached)
SYSTEM_PROMPT = (
    "Answer the question using only the numbered sources. Be brief: 1-3 sentences unless the "
    "user asks for detail or a list. End each sentence with its source number, e.g. "
    "The pump runs at 12 V [2]. Copy numbers, names and dates exactly. Stop after the answer. "
    "Only if none of the sources answers the question, reply with just: " + NOT_FOUND
)
CHAT_PROMPT = (
    "You are %s, running fully offline on this computer with no internet access. "
    "Answer briefly and clearly: 1-3 sentences unless the user asks for detail. "
    "If you are not sure of a fact, say so."
)

# Words that carry no meaning for keyword search or routing
STOPWORDS = set("""a an the and or but if then else of to in on at by for with from into onto about as is are
was were be been being am do does did done have has had having i me my mine you your yours he him his she
her hers it its we us our they them their this that these those what which who whom whose when where why
how can could shall should will would may might must not no yes so than too very just also any all some
each other more most such only own same there here up down out over under again further once please tell
give show explain describe say says said know get got make let hi hello hey thanks thank ok okay""".split())
DOC_WORDS = re.compile(r"\b(documents?|docs?|files?|reports?|pdfs?|manuals?|library|according|sources?|"
                       r"summari[sz]e|summary|attached|uploaded|indexed)\b", re.I)
SLOT_DOCS, SLOT_CHAT = 0, 1
HELD = (NOT_FOUND, "<think>", "</think>")
# A question that refers back to the conversation ("and its power draw?", "who signed it?")
FOLLOW_UP = re.compile(r"^\s*(and|also|what about|how about|so|then|but)\b|\b(it|its|it's|they|them|their|this|"
                       r"that|these|those|he|him|his|she|her|there|same|above|previous|earlier|former|latter)\b",
                       re.I)


def history_messages(history, cfg):
    """The most recent turns of a conversation as chat messages, oldest first, within
    history_turns / history_chars. history: [{"q": ..., "a": ...}, ...]. Source numbers are
    removed from earlier answers: they referred to that turn's sources."""
    turns = list(history or [])[-int(cfg["history_turns"]):]
    budget = int(cfg["history_chars"])
    out = []
    for t in reversed(turns):
        q = (t.get("q") or "")[:400]
        a = re.sub(r"\s*\[\d+\]", "", t.get("a") or "")[:600]
        if not q or len(q) + len(a) > budget:
            break
        budget -= len(q) + len(a)
        out[:0] = [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
    return out
DETAIL_WORDS = re.compile(r"\b(detail(ed|s)?|explain|elaborate|list|all|every|summari[sz]e|summary|"
                          r"overview|step[- ]by[- ]step|compare|describe)\b", re.I)


def runaway(text):
    """True when a small model starts looping: the 'not found' sentence after a cited answer,
    or a paragraph that repeats. Generation is stopped there (saves seconds on a CPU)."""
    i = text.find(NOT_FOUND)
    if i > 0 and re.search(r"\[\d+\]", text[:i]):
        return True
    paras = [p.strip() for p in text.split("\n") if len(p.strip()) > 20]
    return len(paras) > len(set(paras))


def strip_reasoning(text):
    """Granite 4.x may emit reasoning tags even with reasoning off: keep only the final answer."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    if "</think>" in text:
        text = text.rsplit("</think>", 1)[1]
    return text.replace("<think>", "").strip()


def trim_to_sentence(text):
    """A length-capped answer ends at its last complete sentence (or citation)."""
    m = list(re.finditer(r"[.!?](\s*\[\d+\])*(?=\s|$)", text))
    return text[:m[-1].end()].strip() if m and m[-1].end() > len(text) // 3 else text.rstrip() + " ..."


class RagError(Exception):
    pass


class ServerError(RagError):
    """A model server could not be started or failed: affects every request."""


def load_config(path=None):
    cp = configparser.ConfigParser()
    cp["rag"] = DEFAULTS
    cp.read(path or CONFIG_FILE)
    cfg = dict(cp["rag"])
    # Environment overrides: RAG_INDEX, RAG_LLM_MODEL, ...
    for k in DEFAULTS:
        v = os.environ.get("RAG_" + k.upper())
        if v:
            cfg[k] = v
    return cfg


def _have_pypdf():
    try:
        import pypdf  # noqa: F401
        return True
    except ImportError:
        return False


def supported_formats():
    fmts = sorted(TEXT_EXT)
    if _have_pypdf() or shutil.which("pdftotext"):
        fmts += sorted(PDF_EXT)
    return fmts


# --------------------------------------------------------------------------- servers

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout=600):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self._path)


class Server:
    """One llama-server on a UNIX socket, started on demand and reused."""

    def __init__(self, name, model, run_dir, args, wait):
        self.name = name
        self.model = model
        self.sock = os.path.join(run_dir, name + ".sock")
        self.pidfile = os.path.join(run_dir, name + ".pid")
        self.logfile = os.path.join(run_dir, name + ".log")
        self.run_dir = run_dir
        self.args = args
        self.wait = wait
        self._proc = None
        if len(self.sock) > 100:
            raise ServerError("socket path too long (max ~100 bytes): %s" % self.sock)

    def _conn(self, timeout=600):
        return _UnixHTTPConnection(self.sock, timeout=timeout)

    def healthy(self):
        if not os.path.exists(self.sock):
            return False
        try:
            c = self._conn(timeout=2)
            c.request("GET", "/health")
            r = c.getresponse()
            r.read()
            return r.status == 200
        except OSError:
            return False

    def pid(self):
        try:
            with open(self.pidfile) as f:
                p = int(f.read().strip())
            os.kill(p, 0)
            return p
        except (OSError, ValueError):
            return None

    def start(self):
        if self.healthy():
            return
        if not os.path.exists(self.model):
            raise ServerError("%s model not found: %s" % (self.name, self.model))
        os.makedirs(self.run_dir, mode=0o700, exist_ok=True)
        if self.pid() is None:
            if os.path.exists(self.sock):
                os.unlink(self.sock)
            tune = shutil.which("llama-tune")
            cmd = ([tune, "run"] if tune else []) + [
                "llama-server", "-m", self.model, "--host", self.sock, "--no-webui",
            ] + self.args
            with open(self.logfile, "ab") as log:
                self._proc = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                              start_new_session=True)
            with open(self.pidfile, "w") as f:
                f.write(str(self._proc.pid))
        deadline = time.time() + self.wait
        while time.time() < deadline:
            if self.healthy():
                return
            exited = self._proc.poll() is not None if self._proc else self.pid() is None
            if exited:
                self._cleanup()
                raise ServerError("%s server exited, see %s" % (self.name, self.logfile))
            time.sleep(0.3)
        raise ServerError("%s server did not become ready in %ss, see %s"
                       % (self.name, self.wait, self.logfile))

    def stop(self):
        p = self.pid()
        if p:
            try:
                os.kill(p, signal.SIGTERM)
            except OSError:
                pass
        self._cleanup()

    def _cleanup(self):
        for f in (self.pidfile, self.sock):
            try:
                os.unlink(f)
            except OSError:
                pass

    def post(self, path, body):
        self.start()
        c = self._conn()
        c.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        r = c.getresponse()
        data = r.read()
        if r.status != 200:
            raise ServerError("%s server: HTTP %d %s" % (self.name, r.status, data[:300]))
        return json.loads(data)

    def stream(self, path, body):
        """Yield the JSON objects of a server-sent-events response."""
        self.start()
        c = self._conn()
        body = dict(body, stream=True)
        c.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        try:
            r = c.getresponse()
            if r.status != 200:
                raise ServerError("%s server: HTTP %d %s" % (self.name, r.status, r.read()[:300]))
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload == "[DONE]":
                    break
                yield json.loads(payload)
        finally:
            # Also when the caller stops early: closing the connection makes llama-server
            # cancel the generation
            c.close()


# --------------------------------------------------------------------------- text

def _strip_html(s):
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    return s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def extract_pages(path):
    """Return a list of (page_number, text). Text files are one page."""
    ext = os.path.splitext(path)[1].lower()
    if ext in PDF_EXT and _have_pypdf():
        import pypdf
        try:
            reader = pypdf.PdfReader(path)
            if reader.is_encrypted:
                raise RagError("PDF is encrypted")
            pages = [(i + 1, pg.extract_text() or "") for i, pg in enumerate(reader.pages)]
        except RagError:
            raise
        except Exception as e:  # pypdf raises many exception types on damaged files
            raise RagError("cannot read PDF: %s" % e)
        return [(n, t) for n, t in pages if t.strip()]
    if ext in PDF_EXT:
        if not shutil.which("pdftotext"):
            raise RagError("PDF support is not installed (pypdf or pdftotext)")
        out = subprocess.run(["pdftotext", "-layout", "-enc", "UTF-8", path, "-"],
                             capture_output=True, check=False)
        if out.returncode != 0:
            raise RagError("pdftotext failed: %s" % out.stderr.decode(errors="replace")[:200])
        pages = out.stdout.decode("utf-8", "replace").split("\f")
        return [(i + 1, p) for i, p in enumerate(pages) if p.strip()]
    with open(path, "rb") as f:
        text = f.read().decode("utf-8", "replace")
    if ext in (".html", ".htm"):
        text = _strip_html(text)
    return [(1, text)]


def chunk_text(text, size, overlap):
    """Split into chunks of about `size` characters at paragraph/sentence borders."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return []
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces = []
    for p in paras:
        if len(p) <= size:
            pieces.append(p)
            continue
        # Long paragraph: split at sentence ends, then hard-split what is left
        sent = re.split(r"(?<=[.!?;:])\s+", p)
        buf = ""
        for s in sent:
            while len(s) > size:
                pieces.append(s[:size])
                s = s[size - overlap:]
            if len(buf) + len(s) + 1 > size and buf:
                pieces.append(buf)
                buf = buf[-overlap:] + " " + s if overlap else s
            else:
                buf = (buf + " " + s).strip()
        if buf:
            pieces.append(buf)
    chunks, buf = [], ""
    for p in pieces:
        if len(buf) + len(p) + 2 > size and buf:
            chunks.append(buf)
            tail = buf[-overlap:] if overlap else ""
            buf = (tail + "\n\n" + p).strip() if tail else p
        else:
            buf = (buf + "\n\n" + p).strip()
    if buf:
        chunks.append(buf)
    return chunks


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


# --------------------------------------------------------------------------- engine

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS docs (
    id INTEGER PRIMARY KEY, path TEXT UNIQUE, sha256 TEXT, size INTEGER,
    pages INTEGER, chunks INTEGER, added REAL);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY, doc_id INTEGER REFERENCES docs(id) ON DELETE CASCADE,
    page INTEGER, ord INTEGER, text TEXT, emb BLOB);
CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    text, content='chunks', content_rowid='id', tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text) VALUES (new.id, new.text); END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text) VALUES ('delete', old.id, old.text); END;
"""


def servers(cfg):
    """(embedding server, LLM server) for a configuration; usable without an index
    (e.g. to start the LLM at boot, before any document is available)."""
    run_dir = cfg["run_dir"]
    wait = int(cfg["server_wait"])
    embed = Server("embed", cfg["embed_model"], run_dir,
                   ["--embedding", "-c", "8192", "-b", "8192", "-ub", "8192", "-np", "1"], wait)
    # Two slots, one per prompt type (documents, general), so each keeps its system
    # prompt in the KV cache and never has to read it again
    llm = Server("llm", cfg["llm_model"], run_dir,
                 ["-c", str(2 * int(cfg["ctx_size"])), "-np", "2", "--reasoning", "off",
                  "--cache-reuse", "256"], wait)
    return embed, llm


class Assistant:
    """The language model alone: general answers, no documents (usable without an index)."""

    def __init__(self, cfg=None):
        self.cfg = cfg or load_config()
        self.embed, self.llm = servers(self.cfg)

    def _generate(self, messages, slot, on_token, question=""):
        detail = bool(DETAIL_WORDS.search(question))
        limit = int(self.cfg["max_detail_tokens" if detail else "max_answer_tokens"])
        body = {"messages": messages, "id_slot": slot,
                # Granite 4.x templates think by default; --reasoning off does not reach them
                "chat_template_kwargs": {"enable_thinking": False},
                "temperature": float(self.cfg["temperature"]),
                "max_tokens": limit,
                "cache_prompt": True}
        parts, timings, t_first, finish = [], {}, None, None
        shown = 0  # characters of the reply already passed to on_token

        def safe_end(full):
            """Where streaming may go up to: text that could be the start of a phrase removed
            afterwards (the "not found" sentence after an answer, reasoning tags) is held back."""
            end = len(full)
            for i in range(shown, len(full)):
                rest = full[i:]
                if any(m.startswith(rest) or rest.startswith(m) for m in HELD):
                    end = i
                    break
            while end > shown and full[end - 1].isspace():
                end -= 1
            return end

        for ev in self.llm.stream("/v1/chat/completions", body):
            for ch in ev.get("choices", []):
                finish = ch.get("finish_reason") or finish
                tok = (ch.get("delta") or {}).get("content")
                if tok:
                    if t_first is None:
                        t_first = time.time()
                    parts.append(tok)
            if "timings" in ev:
                timings = ev["timings"]
            full = "".join(parts)
            if runaway(full):
                finish = "loop"
                break
            end = safe_end(full)
            if on_token and end > shown:
                on_token(full[shown:end])
            shown = max(shown, end)
        text = strip_reasoning("".join(parts))
        i = text.find(NOT_FOUND)
        if i > 0 and re.search(r"\[\d+\]", text[:i]):
            text = text[:i].strip()  # an answer with sources, then the stray "not found" sentence
        if finish == "loop":  # a repeating paragraph: keep the first occurrence only
            paras, seen = [], set()
            for line in text.split("\n"):
                key = line.strip()
                if len(key) > 20 and key in seen:
                    break
                seen.add(key)
                paras.append(line)
            text = "\n".join(paras).strip()
            timings = dict(timings, predicted_n=len(parts))
        if finish == "length":
            text = trim_to_sentence(text)
        if on_token:
            done = "".join(parts)[:shown]
            if text.startswith(done.strip()) and len(text) > len(done.strip()):
                on_token(text[len(done.strip()):] if done.strip() else text)
        return text, timings, t_first

    def chat(self, question, on_token=None, history=None):
        """A general answer from the language model, without documents: (text, timings, t_first)."""
        msgs = ([{"role": "system", "content": CHAT_PROMPT % NAME}] + history_messages(history, self.cfg) +
                [{"role": "user", "content": question}])
        return self._generate(msgs, SLOT_CHAT, on_token, question)

    def ask_general(self, question, on_token=None, history=None):
        """Like Rag.ask, for when there is no index: always a general answer."""
        t0 = time.time()
        answer, timings, t_first = self.chat(question, on_token, history)
        return {"answer": answer, "mode": "general", "found": False, "sources": [], "retrieved": [],
                "timings": _timings(t0, 0.0, t_first, timings)}


def _timings(t0, t_search, t_first, timings):
    return {
        "search_s": round(t_search, 2),
        "first_token_s": round((t_first or time.time()) - t0, 2),
        "total_s": round(time.time() - t0, 2),
        "prompt_tokens": timings.get("prompt_n"),
        "prompt_tok_s": round(timings.get("prompt_per_second", 0) or 0, 1),
        "answer_tokens": timings.get("predicted_n"),
        "answer_tok_s": round(timings.get("predicted_per_second", 0) or 0, 1),
    }


class Rag(Assistant):
    def __init__(self, cfg=None, index=None):
        super().__init__(cfg)
        self.index_path = index or self.cfg["index"]
        if not self.index_path:
            raise RagError("no index: use --index PATH, RAG_INDEX or 'index =' in %s" % CONFIG_FILE)
        d = os.path.dirname(os.path.abspath(self.index_path))
        os.makedirs(d, exist_ok=True)
        # One connection shared by the threads of an application (e.g. a UI and its
        # background jobs); every access holds self.lock.
        self.lock = threading.RLock()
        # timeout: another process (rag CLI, console) may be writing the same index
        self.db = sqlite3.connect(self.index_path, timeout=30, check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)
        self._mat = None
        self._ids = None

    # ---- embeddings
    def embed_texts(self, texts, batch=32):
        out = []
        for i in range(0, len(texts), batch):
            r = self.embed.post("/v1/embeddings", {"input": texts[i:i + batch]})
            vecs = [d["embedding"] for d in sorted(r["data"], key=lambda d: d["index"])]
            out.extend(vecs)
        a = np.asarray(out, dtype=np.float32)
        n = np.linalg.norm(a, axis=1, keepdims=True)
        n[n == 0] = 1.0
        return a / n

    def close(self):
        with self.lock:
            self.db.close()

    def _check_embed_model(self):
        """An index must not mix embedding models: record and compare model file name and size."""
        real = os.path.realpath(self.cfg["embed_model"])
        tag = os.path.basename(real) + ":" + str(os.path.getsize(real))
        with self.lock, self.db:
            row = self.db.execute("SELECT value FROM meta WHERE key='embed_model'").fetchone()
            if row is None:
                self.db.execute("INSERT INTO meta VALUES ('embed_model', ?)", (tag,))
            elif row[0] != tag:
                raise RagError("index was built with embedding model %s, now %s: rebuild the index"
                               % (row[0], tag))

    # ---- ingest
    def ingest(self, paths, progress=None):
        """Add or update files/directories. Returns counts."""
        self._check_embed_model()
        files = []
        for p in paths:
            if os.path.isdir(p):
                for root, dirs, names in os.walk(p):
                    dirs[:] = [d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS]
                    for n in sorted(names):
                        files.append(os.path.join(root, n))
            else:
                files.append(p)
        fmts = set(supported_formats())
        files = [os.path.abspath(f) for f in files if os.path.splitext(f)[1].lower() in fmts]
        stats = {"files": len(files), "added": 0, "updated": 0, "unchanged": 0,
                 "failed": 0, "chunks": 0, "errors": []}
        size = int(self.cfg["chunk_chars"])
        overlap = int(self.cfg["chunk_overlap"])
        t0 = time.time()
        for i, f in enumerate(files):
            if progress:
                progress(i, len(files), f)
            try:
                sha = file_sha256(f)
                with self.lock:
                    row = self.db.execute("SELECT id, sha256 FROM docs WHERE path=?", (f,)).fetchone()
                if row and row[1] == sha:
                    stats["unchanged"] += 1
                    continue
                pages = extract_pages(f)
                items = []
                for pno, text in pages:
                    for c in chunk_text(text, size, overlap):
                        items.append((pno, c))
                if not items:
                    raise RagError("no text found (scanned PDF without text layer?)")
                name = os.path.basename(f)
                # The file name helps both search methods find the right document
                vecs = self.embed_texts(["%s\n%s" % (name, c) for _, c in items])
                with self.lock, self.db:
                    if row:
                        self.db.execute("DELETE FROM docs WHERE id=?", (row[0],))
                    cur = self.db.execute(
                        "INSERT INTO docs (path, sha256, size, pages, chunks, added) VALUES (?,?,?,?,?,?)",
                        (f, sha, os.path.getsize(f), len(pages), len(items), time.time()))
                    did = cur.lastrowid
                    self.db.executemany(
                        "INSERT INTO chunks (doc_id, page, ord, text, emb) VALUES (?,?,?,?,?)",
                        [(did, p, k, c, vecs[k].tobytes()) for k, (p, c) in enumerate(items)])
                stats["updated" if row else "added"] += 1
                stats["chunks"] += len(items)
            except ServerError:
                raise
            except (RagError, OSError, UnicodeError) as e:
                stats["failed"] += 1
                stats["errors"].append("%s: %s" % (f, e))
        stats["seconds"] = round(time.time() - t0, 1)
        self._mat = None
        if progress:
            progress(len(files), len(files), "")
        return stats

    def remove_missing(self):
        with self.lock:
            rows = self.db.execute("SELECT id, path FROM docs").fetchall()
        gone = [(i, p) for i, p in rows if not os.path.exists(p)]
        with self.lock, self.db:
            for i, _ in gone:
                self.db.execute("DELETE FROM docs WHERE id=?", (i,))
        self._mat = None
        return [p for _, p in gone]

    def documents(self):
        with self.lock:
            return self.db.execute(
                "SELECT path, pages, chunks, size, added FROM docs ORDER BY path").fetchall()

    def status(self):
        with self.lock:
            d, c = self.db.execute("SELECT COUNT(*), COALESCE(SUM(chunks),0) FROM docs").fetchone()
        return {"index": self.index_path, "documents": d, "chunks": c,
                "llm_model": self.cfg["llm_model"], "embed_model": self.cfg["embed_model"],
                "llm_running": self.llm.healthy(), "embed_running": self.embed.healthy(),
                "formats": supported_formats()}

    # ---- retrieval
    def _matrix(self):
        if self._mat is None:
            with self.lock:
                rows = self.db.execute("SELECT id, emb FROM chunks").fetchall()
            self._ids = np.array([r[0] for r in rows], dtype=np.int64)
            self._mat = (np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32)
                         .reshape(len(rows), -1) if rows else np.zeros((0, 1), np.float32))
        return self._ids, self._mat

    @staticmethod
    def _fts_query(q):
        # Words and identifiers as quoted terms joined by OR: no FTS syntax injection
        terms = re.findall(r"[\w][\w\-./]*", q, flags=re.UNICODE)
        terms = [t for t in terms if len(t) > 1 and t.lower() not in STOPWORDS][:32]
        return " OR ".join('"%s"' % t.replace('"', "") for t in terms)

    def search(self, query, k=None):
        """Hybrid search: vector similarity + BM25, fused with reciprocal rank fusion."""
        k = k or int(self.cfg["top_k"])
        ids, mat = self._matrix()
        if len(ids) == 0:
            return []
        qv = self.embed_texts([query])[0]
        sims = mat @ qv
        n = min(len(ids), 50)
        vec_top = np.argsort(-sims)[:n]
        ranks = {}
        for r, j in enumerate(vec_top):
            ranks.setdefault(int(ids[j]), {})["vec"] = r
        fq = self._fts_query(query)
        if fq:
            with self.lock:
                kw = self.db.execute(
                    "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT 50",
                    (fq,)).fetchall()
            for r, (cid,) in enumerate(kw):
                ranks.setdefault(cid, {})["kw"] = r
        K = 60.0
        fused = sorted(ranks.items(),
                       key=lambda kv: -sum(1.0 / (K + v) for v in kv[1].values()))[:k]
        sim_of = {int(i): float(s) for i, s in zip(ids, sims)}
        out = []
        for cid, rk in fused:
            with self.lock:
                path, page, text = self.db.execute(
                    "SELECT d.path, c.page, c.text FROM chunks c JOIN docs d ON d.id = c.doc_id WHERE c.id=?",
                    (cid,)).fetchone()
            out.append({"id": cid, "path": path, "page": page, "text": text,
                        "similarity": round(sim_of.get(cid, 0.0), 3),
                        "keyword": "kw" in rk})
        return out

    # ---- answer
    def route(self, question, hits):
        """'docs' when the question is about the documents, else 'chat'."""
        if not hits:
            return "chat"
        if self.cfg["general_answers"].lower() in ("no", "false", "0"):
            return "docs"
        if DOC_WORDS.search(question):
            return "docs"
        top = max(h["similarity"] for h in hits)
        if top >= float(self.cfg["route_min_sim"]):
            return "docs"
        # A weaker match counts when a meaningful word of the question is found in the passage
        if top >= float(self.cfg["route_kw_sim"]) and any(h["keyword"] for h in hits[:2]):
            return "docs"
        return "chat"

    ABBREV = set("lt col gen maj capt cpt sgt cpl pte adm cdr brig dr mr mrs ms prof st no nos fig figs "
                 "vs etc approx ref refs vol sec ch art para e.g i.e jan feb mar apr jun jul aug sep sept "
                 "oct nov dec inc ltd co corp dept".split())

    @classmethod
    def _sentences(cls, text):
        """Split into sentences; titles, initials and abbreviations ("Lt. K. Rao") stay together."""
        out = []
        for block in re.split(r"\n{2,}|\n(?=[-*\u2022#\d])", text):
            sents = []
            for piece in re.split(r"(?<=[.!?])\s+(?=[\"'(\[A-Z0-9])", " ".join(block.split())):
                prev = sents[-1].rsplit(" ", 1)[-1].rstrip(".").lower() if sents else ""
                if sents and sents[-1].endswith(".") and (
                        prev in cls.ABBREV or (len(prev) == 1 and prev.isalpha())):
                    sents[-1] += " " + piece
                else:
                    sents.append(piece)
            out.extend(sents)
        return [p for p in out if len(p.strip()) > 2]

    def compress(self, question, hits, qv=None):
        """Keep only the sentences of the passages that matter for the question, within
        context_chars, in their original order. Returns hits with shortened text."""
        budget = int(self.cfg["context_chars"])
        sents = []  # (hit index, position, sentence)
        for i, h in enumerate(hits):
            for j, t in enumerate(self._sentences(h["text"])):
                sents.append((i, j, t))
        if not sents:
            return hits
        if qv is None:
            qv = self.embed_texts([question])[0]
        sv = self.embed_texts([t for _, _, t in sents])
        words = {w.lower() for w in re.findall(r"\w+", question) if w.lower() not in STOPWORDS and len(w) > 2}
        score = []
        for k, (i, j, t) in enumerate(sents):
            tw = {w.lower() for w in re.findall(r"\w+", t)}
            # The sentence's own similarity, the similarity of its passage (facts of one passage
            # belong together), and a bonus for shared meaningful words
            score.append(0.5 * float(sv[k] @ qv) + 0.5 * hits[i]["similarity"] + 0.04 * len(words & tw))
        chosen, used = set(), 0
        # A short best passage goes in whole: its sentences often answer the question together
        best = [k for k, (i, _, _) in enumerate(sents) if i == 0]
        if sum(len(sents[k][2]) + 1 for k in best) <= budget // 2:
            chosen.update(best)
            used = sum(len(sents[k][2]) + 1 for k in best)
        for k in sorted(range(len(sents)), key=lambda k: -score[k]):
            n = len(sents[k][2]) + 1
            if k in chosen or used + n > budget:
                continue
            chosen.add(k)
            used += n
        out = []
        for i, h in enumerate(hits):
            keep = [sents[k][2] for k in sorted(chosen) if sents[k][0] == i]
            if keep:
                out.append(dict(h, text=" ".join(keep)))
        return out

    def build_messages(self, question, hits, history=None):
        src = []
        for i, h in enumerate(hits, 1):
            src.append("[%d] %s, p.%d: %s" % (i, os.path.basename(h["path"]), h["page"], h["text"]))
        user = "Sources:\n" + "\n".join(src) + "\n\nQuestion: " + question
        return ([{"role": "system", "content": SYSTEM_PROMPT}] + history_messages(history, self.cfg) +
                [{"role": "user", "content": user}])

    def ask(self, question, k=None, on_token=None, history=None):
        """Answer a question. Returns dict(answer, mode, found, sources, retrieved, timings).
        mode: 'documents' (answer from the documents, with sources), 'general' (the question
        is not about the documents: the LLM answers by itself), 'not_found' (about the
        documents, but they do not contain the answer; followed by a general answer if allowed).
        history: earlier turns of the conversation [{"q", "a", "mode"}], for follow-up questions."""
        t0 = time.time()
        last = history[-1] if history else None
        follow = bool(last and FOLLOW_UP.search(question))
        # A follow-up is searched together with the question it refers to
        query = (last["q"] + " " + question) if follow else question
        hits = self.search(query, k)
        mode = self.route(query, hits)
        if follow and mode == "chat" and hits and last.get("mode") in ("documents", "not_found"):
            mode = "docs"  # a follow-up on a document answer stays with the documents
        t_search = time.time() - t0
        sources, cited, timings, t_first = [], [], {}, None
        if mode == "docs":
            ctx = self.compress(query, hits)
            for i, h in enumerate(ctx, 1):
                h["n"] = i
            answer, timings, t_first = self._generate(self.build_messages(question, ctx, history), SLOT_DOCS,
                                                      on_token, question)
            cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer) if 0 < int(n) <= len(ctx)})
            if cited and NOT_FOUND in answer:
                # a cited answer followed by the "not found" sentence: the answer stands
                answer = answer.replace(NOT_FOUND, "").strip()
            if NOT_FOUND.lower().rstrip(".") in answer.lower() and not cited:
                mode, answer = "not_found", NOT_FOUND
            else:
                mode, sources = "documents", [ctx[n - 1] for n in cited]
            hits = ctx
        if mode in ("chat", "not_found") and self.cfg["general_answers"].lower() not in ("no", "false", "0"):
            prefix = ""
            if mode == "not_found":
                prefix = NOT_FOUND + " General answer: "
                if on_token:
                    on_token("\n" + "General answer: ")
            gen, timings, tf = self.chat(question, on_token, history)
            t_first = t_first or tf
            answer = prefix + gen
            mode = "general" if mode == "chat" else "not_found"
        elif mode == "chat":  # general answers disabled
            mode, answer = "not_found", NOT_FOUND
        return {"answer": answer, "mode": mode, "found": mode == "documents", "sources": sources,
                "retrieved": hits, "timings": _timings(t0, t_search, t_first, timings)}

    def stop_servers(self):
        self.llm.stop()
        self.embed.stop()
