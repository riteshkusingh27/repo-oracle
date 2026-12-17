import hashlib
import json
import math
import re
import zlib

EXTS = (".py", ".java", ".js", ".go", ".md")
EXCLUDED_SEGMENTS = {".git", "node_modules", "secrets"}
STOP = {"the", "a", "an", "is", "are", "of", "to", "in", "how", "what", "does", "do"}
MARK_CODE = re.compile(r"^(def|class|func|function|fn)\s+([A-Za-z_]\w*)")
MARK_MD = re.compile(r"^#{1,3}\s+(.*\S)")
K1, B, RRF_K, POOL = 1.2, 0.75, 60, 20


def eligible(path):
    segs = path.split("/")
    return (path.endswith(EXTS) and not segs[-1].startswith(".env")
            and EXCLUDED_SEGMENTS.isdisjoint(segs[:-1]))


def tokens(s):
    out = []
    for w in re.findall(r"[A-Za-z0-9]+", s):
        out.append(w.lower())
        parts = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", w).split()
        if len(parts) > 1:
            out.extend(p.lower() for p in parts)
    return out


def embed(text):
    s = " ".join(text.lower().split())
    grams = [s[i:i + 3] for i in range(len(s) - 2)] if len(s) >= 3 else ([s] if s else [])
    v = [0.0] * 128
    for g in grams:
        v[zlib.crc32(g.encode("utf-8")) % 128] += 1.0
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n else v


def chunk_file(path, text):
    """Split snapshot text, whose line endings were normalized on arrival."""
    lines = text.split("\n")
    if text.endswith("\n"):
        lines.pop()
    marker = MARK_MD if path.endswith(".md") else MARK_CODE
    marks = []
    for i, line in enumerate(lines):
        m = marker.match(line)
        if m:
            marks.append((i, m.group(1) if path.endswith(".md") else m.group(2)))
    segs = []
    first = marks[0][0] if marks else len(lines)
    if first > 0:
        segs.append((0, first - 1, "<header>"))
    for k, (i, sym) in enumerate(marks):
        segs.append((i, (marks[k + 1][0] if k + 1 < len(marks) else len(lines)) - 1, sym))
    out = []
    for a, z, sym in segs:
        while z >= a and not lines[z].strip():
            z -= 1
        while a <= z and not lines[a].strip():
            a += 1
        if z < a:
            continue
        if z - a + 1 <= 30:
            wins = [(a, z, sym)]
        else:
            wins, k = [], 0
            while True:
                ws = a + 20 * k
                we = min(ws + 29, z)
                wins.append((ws, we, f"{sym}#{k}"))
                if we == z:
                    break
                k += 1
        for ws, we, s in wins:
            body = "\n".join(lines[ws:we + 1])
            out.append({"path": path, "symbol": s, "start": ws + 1, "end": we + 1, "text": body,
                        "id": hashlib.sha1(f"{path}\0{ws + 1}\0{we + 1}\0{body}".encode()).hexdigest()[:12]})
    return out


class Index:
    def __init__(self):
        self.files = {}
        self.df = {}
        self.total_len = 0
        self.n = 0

    def clone(self):
        c = Index()
        c.files, c.df, c.total_len, c.n = dict(self.files), dict(self.df), self.total_len, self.n
        return c

    def add_file(self, path, content):
        if not eligible(path):
            return
        chunks = []
        for ch in chunk_file(path, content):
            toks = tokens(path) + tokens(ch["text"])
            tf = {}
            for t in toks:
                tf[t] = tf.get(t, 0) + 1
            ch = dict(ch, tf=tf, dl=len(toks), emb=embed(ch["text"]), tokset=set(tf))
            chunks.append(ch)
            for t in tf:
                self.df[t] = self.df.get(t, 0) + 1
            self.total_len += ch["dl"]
            self.n += 1
        self.files[path] = chunks

    def remove_file(self, path):
        for ch in self.files.pop(path, []):
            self.total_len -= ch["dl"]
            self.n -= 1
            for term in ch["tf"]:
                self.df[term] -= 1
                if self.df[term] == 0:
                    del self.df[term]

    def all_chunks(self):
        return [c for p in sorted(self.files) for c in self.files[p]]

    def hash(self):
        body = {"n": self.n, "total_len": self.total_len, "df": dict(sorted(self.df.items())),
                "chunks": sorted(([c["path"], c["symbol"], c["start"], c["end"], c["id"]] for c in self.all_chunks()))}
        return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def search(self, question, top_k):
        query_terms = set(tokens(question)) - STOP
        chunks = self.all_chunks()
        if not query_terms or not chunks:
            return []
        q = sorted(query_terms)
        avgdl = self.total_len / self.n
        bm = []
        for c in chunks:
            s = 0.0
            for t in q:
                f = c["tf"].get(t, 0)
                if f:
                    n = self.df[t]
                    idf = math.log(1 + (self.n - n + 0.5) / (n + 0.5))
                    s += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * c["dl"] / avgdl))
            bm.append(round(s, 9))
        qe = embed(question)
        cos = [round(sum(a * b for a, b in zip(qe, c["emb"])), 9) for c in chunks]
        fused = {}
        for scores in (bm, cos):
            # all_chunks already orders by path and start, so stable sorting preserves ties.
            candidates = sorted((i for i, score in enumerate(scores) if score > 0),
                                key=lambda i: -scores[i])[:POOL]
            for rank, i in enumerate(candidates, start=1):
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + rank)
        ranked = sorted(fused, key=lambda i: (-round(fused[i], 9), -bm[i], i))[:top_k]
        hits = []
        for rank, i in enumerate(ranked, start=1):
            c = chunks[i]
            cov = len(query_terms & c["tokset"]) / len(q)
            hits.append({"rank": rank, "path": c["path"], "symbol": c["symbol"], "start_line": c["start"], "end_line": c["end"],
                         "chunk_id": c["id"], "score": round(fused[i], 6), "bm25": round(bm[i], 6), "cosine": round(cos[i], 6), "_cov": cov})
        return hits


def _valid_op(o):
    if not isinstance(o, dict) or o.get("op") not in ("ADD", "MODIFY", "DELETE", "RENAME") or not isinstance(o.get("path"), str):
        return False
    if o["op"] in ("ADD", "MODIFY"):
        return isinstance(o.get("content"), str)
    if o["op"] == "RENAME":
        return isinstance(o.get("new_path"), str)
    return True


class Oracle:
    def __init__(self):
        self.head = 0
        self.buffer, self.seen = {}, {}
        self.commit_ids = {0: None}
        self.by_id = {}
        self.snap = {0: {}}
        self.idx = {0: Index()}

    def commit(self, ev):
        ok = isinstance(ev, dict) and isinstance(ev.get("seq"), int) and not isinstance(ev["seq"], bool) and ev["seq"] >= 1 \
            and isinstance(ev.get("commit_id"), str) and isinstance(ev.get("ops"), list) and all(_valid_op(o) for o in ev["ops"])
        if not ok:
            return {"seq": ev.get("seq") if isinstance(ev, dict) else None, "status": "MALFORMED", "head_seq": self.head}
        seq = ev["seq"]
        commit_id = ev["commit_id"]
        canonical = json.dumps([commit_id, ev["ops"]], sort_keys=True, separators=(",", ":"))
        if seq in self.seen:
            return {"seq": seq, "status": "DUPLICATE" if self.seen[seq] == canonical else "CONFLICT", "head_seq": self.head}
        if commit_id in self.by_id:
            return {"seq": seq, "status": "CONFLICT", "head_seq": self.head}
        self.seen[seq] = canonical
        self.by_id[commit_id] = seq
        self.buffer[seq] = {"seq": seq, "commit_id": commit_id, "ops": [op.copy() for op in ev["ops"]]}
        status = "BUFFERED"
        while self.head + 1 in self.buffer:
            nxt = self.buffer.pop(self.head + 1)
            st = self._apply(nxt)
            if nxt["seq"] == seq:
                status = st
        return {"seq": seq, "status": status, "head_seq": self.head}

    def _apply(self, ev):
        seq = ev["seq"]
        files = dict(self.snap[seq - 1])
        idx = self.idx[seq - 1].clone()
        status = "APPLIED"
        try:
            for o in ev["ops"]:
                p = o["path"]
                if o["op"] == "ADD":
                    if p in files:
                        raise ValueError
                    files[p] = o["content"].replace("\r\n", "\n")
                    idx.add_file(p, files[p])
                elif o["op"] == "MODIFY":
                    if p not in files:
                        raise ValueError
                    files[p] = o["content"].replace("\r\n", "\n")
                    idx.remove_file(p)
                    idx.add_file(p, files[p])
                elif o["op"] == "DELETE":
                    if p not in files:
                        raise ValueError
                    del files[p]
                    idx.remove_file(p)
                else:
                    np_ = o["new_path"]
                    if p not in files or np_ in files:
                        raise ValueError
                    files[np_] = files.pop(p)
                    idx.remove_file(p)
                    idx.add_file(np_, files[np_])
        except ValueError:
            files, idx, status = self.snap[seq - 1], self.idx[seq - 1], "REJECTED"
        self.snap[seq], self.idx[seq] = files, idx
        self.commit_ids[seq] = ev["commit_id"]
        self.head = seq
        return status

    def resolve(self, as_of):
        if as_of == "HEAD":
            return self.head
        if isinstance(as_of, int) and not isinstance(as_of, bool):
            seq = as_of
        elif isinstance(as_of, str) and as_of in self.by_id:
            seq = self.by_id[as_of]
        else:
            return -1
        if 0 <= seq <= self.head:
            return seq
        return None if (seq in self.buffer) else -1

    def search(self, question, as_of="HEAD", top_k=5):
        seq = self.resolve(as_of)
        if seq is None:
            return {"status": "NOT_YET_APPLIED", "hits": []}
        if seq == -1:
            return {"status": "UNKNOWN_COMMIT", "hits": []}
        top_k = max(1, min(10, top_k)) if type(top_k) is int else 5
        hits = self.idx[seq].search(question, top_k)
        if not hits or hits[0]["_cov"] < 0.5:
            return {"status": "INSUFFICIENT_EVIDENCE", "seq": seq, "commit_id": self.commit_ids[seq], "hits": []}
        return {"status": "ANSWER", "seq": seq, "commit_id": self.commit_ids[seq],
                "hits": [{k: v for k, v in hit.items() if k != "_cov"} for hit in hits]}

    def index_hash(self, as_of="HEAD"):
        seq = self.resolve(as_of)
        if seq is None or seq == -1:
            return {"status": "NOT_YET_APPLIED" if seq is None else "UNKNOWN_COMMIT"}
        return {"status": "OK", "seq": seq, "index_hash": self.idx[seq].hash()}
