"""Controlled graph recovery cases. The last note is hidden from vector search only."""


def case(key, question, anchor, target, person, fact):
    return dict(id=key, split="graph", category="graph_recovery", difficulty="hard",
                question=question, expected_status="supported", graph_target=target,
                required_source_groups=[[anchor], [target]], required_facts=[person, fact],
                reference_answer=f"{person}. {fact}", forbidden_claims=[])


CASES = [
    case("G01", "Who chose the radio archive for their final project and what did they use to fix Dad's radio?",
         "N256", "N173", "Aziz", "A spare cable"),
    case("G02", "Who held the Porto guesthouse and what did that person stay up building?",
         "N165", "N083", "Ines", "A cardboard model"),
    case("G03", "Who lent me the running belt and how far did that person stay with me during the half marathon?",
         "N210", "N259", "Youssef", "Until kilometer 16"),
    case("G04", "Whose Kindle did Mom borrow and what did that person bring when visiting from France?",
         "N105", "N155", "Mariem", "Tea and three broken biscuits"),
    case("G05", "Who is documenting the Atlas lessons with me and what tool are they using for the accessibility audit?",
         "N277", "N153", "Sara", "A screen reader"),
    case("G06", "Who built the cardboard model and what needs confirming before that person can book accommodation?",
         "N083", "N158", "Ines", "Internship dates"),
]


def graph_scores(target, row, scores):
    recovered = target in row["graph"] and target not in row["vector"]
    passed = (recovered and target in row["ranked"] and row["status"] == "supported"
              and scores.get("citation_validity") == scores["citation_coverage"] == 1
              and scores["correctness"] == scores["groundedness"] == scores.get("completeness") == 1
              and not scores["critical_failure"] and not scores["unsupported_answer"])
    return dict(graph_recovered=int(recovered), graph_pass=int(passed))
