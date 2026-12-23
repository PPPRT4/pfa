import os

from Langgraph_agent.langgraph_agent import build_graph

graph_app = build_graph()


def run_my_agent(inputs):
    result = graph_app.invoke({
        "user_id": int(os.environ["EVAL_USER_ID"]),
        "query": inputs["question"]
    })

    return {"answer" : result["answer"]}