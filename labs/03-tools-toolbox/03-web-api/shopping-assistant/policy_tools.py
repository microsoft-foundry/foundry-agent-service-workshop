import os

from azure.identity import DefaultAzureCredential
from azure.search.documents.knowledgebases import KnowledgeBaseRetrievalClient
from azure.search.documents.knowledgebases.models import (
    KnowledgeBaseMessage,
    KnowledgeBaseMessageTextContent,
    KnowledgeBaseRetrievalRequest,
)
from langchain.tools import tool

_credential = DefaultAzureCredential()


@tool
def knowledge_base_retrieve(question: str) -> dict[str, object]:
    """Answer a question about Street Archive return and refund policies.

    Returns a grounded answer with citations and the source document names.
    """
    with KnowledgeBaseRetrievalClient(
        endpoint=os.environ["AZURE_AI_SEARCH_ENDPOINT"],
        knowledge_base_name=os.environ["AZURE_AI_SEARCH_KNOWLEDGE_BASE"],
        credential=_credential,
    ) as client:
        result = client.retrieve(
            retrieval_request=KnowledgeBaseRetrievalRequest(
                messages=[
                    KnowledgeBaseMessage(
                        role="user",
                        content=[KnowledgeBaseMessageTextContent(text=question)],
                    )
                ]
            )
        )
    return {
        "answer": result.response[0].content[0].text,
        "sources": sorted(
            {ref.doc_name for ref in result.references or [] if getattr(ref, "doc_name", None)}
        ),
    }
