from .oracle import Oracle


def run_script(script):
    o, out = Oracle(), []
    for step in script:
        op = step["op"]
        if op == "commits":
            out.append([o.commit(c) for c in step["commits"]])
        elif op == "search":
            out.append(o.search(step["question"], step.get("as_of", "HEAD"), step.get("top_k", 5)))
        elif op == "index_hash":
            out.append(o.index_hash(step.get("as_of", "HEAD")))
        elif op == "head":
            out.append({"head_seq": o.head, "head_commit_id": o.commit_ids[o.head]})
    return o, out
