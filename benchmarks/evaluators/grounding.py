from .retrieval import coverage


def grounding_scores(question, row, originals):
    expected = question["expected_status"]
    status = row["status"]
    sources = row["sources"]
    scores = dict(status_accuracy=int(status == expected))
    if expected == "insufficient":
        scores["correct_abstention"] = int(status == "insufficient" and not sources)
    else:
        scores["false_abstention"] = int(status == "insufficient")
    valid_ids = []
    for source in sources:
        key = source["id"]
        quote = source["evidence"]
        if not quote.strip():
            continue
        if key == "message":
            if quote in question["question"]:
                valid_ids.append(key)
        elif (key in row["ranked"] and key in originals and source["revision"] == 1
              and quote in originals[key]):
            valid_ids.append(key)
    if sources or status != "insufficient":
        scores["citation_validity"] = int(bool(sources) and len(valid_ids) == len(sources)
                                          and status != "insufficient")
    groups = question["required_source_groups"]
    if groups and expected != "insufficient":
        scores["citation_coverage"] = coverage(groups, valid_ids)
    return scores
