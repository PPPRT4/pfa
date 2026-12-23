"""Keep test data local even when a developer has tracing configured."""
import os

os.environ.update(LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
