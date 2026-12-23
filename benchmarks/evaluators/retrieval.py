def coverage(groups, ids):
    return sum(bool(set(group).intersection(ids)) for group in groups) / len(groups)


def retrieval_scores(question, row):
    groups = [g for g in question["required_source_groups"] if "message" not in g]
    if not groups:
        return {}
    ranked = row["ranked"][:10]
    recall = coverage(groups, ranked)
    rr = next((1 / i for i, key in enumerate(ranked, 1) if any(key in g for g in groups)), 0)
    # A shared note may have different atoms in each channel. Count its ID once.
    vector = set(row["vector"])
    extra = set(row["graph"]).difference(vector).intersection(row["candidates"])
    missing = [g for g in groups if vector.isdisjoint(g)]
    recovered = [g for g in missing if extra.intersection(g)]
    retained = [g for g in recovered if extra.intersection(g).intersection(ranked)]
    return dict(graph_only_recall=len(recovered)/len(groups),
                graph_only_ranked_recall=len(retained)/len(groups),
                graph_helped=int(bool(recovered)), graph_helped_after_rank=int(bool(retained)),
                recall_at_10=recall, mrr_at_10=rr, complete_evidence=int(recall == 1),
                vector_recall=coverage(groups, row["vector"]),
                graph_recall=coverage(groups, row["graph"]),
                candidate_recall=coverage(groups, row["candidates"]))
