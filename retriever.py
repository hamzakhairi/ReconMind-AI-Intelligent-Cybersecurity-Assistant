from pathlib import Path
from langchain_core.documents import Document
from langchain_community.retrievers import BM25Retriever
import re
from nltk.stem import SnowballStemmer


stemmer = SnowballStemmer("english")


def tokenize(text: str) -> list[str]:
    return [
        stemmer.stem(word)
        for word in re.findall(r"\w+", text.lower())
    ]



def load_skills() -> list[Document]:

    documents = []

    for file in Path("skills").glob("*.md"):

        documents.append(
            Document(
                page_content=file.read_text(),
                metadata={"filename": file.name}
            )
        )

    return documents


retriever = BM25Retriever.from_documents(
    load_skills(),
    preprocess_func=tokenize
)

retriever.k = 1

def search_skill(query: str) -> str:

    tokens = set(tokenize(query))

    if len(retriever.docs) == 1:

        document = retriever.docs[0]

        document_tokens = set(
            tokenize(document.page_content)
        )

        matches = tokens & document_tokens

        if not matches:
            return ""

        return document.page_content

    scores = retriever.vectorizer.get_scores(
        list(tokens)
    )

    best_index = scores.argmax()

    if scores[best_index] <= 0:
        return ""

    return retriever.docs[best_index].page_content