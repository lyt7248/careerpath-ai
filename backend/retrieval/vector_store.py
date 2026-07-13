import os
import json
import chromadb
from chromadb.utils import embedding_functions

CHROMA_PATH = "chroma_db"
COLLECTION_NAME = "ict_roles"

def build_vector_store():
    print("[VectorStore] Building ChromaDB vector store...")

    # Build the new document set in memory FIRST, before touching the
    # existing collection at all. Previously this loaded the JSON and
    # built the document list AFTER deleting the old collection — so if
    # a role entry was missing an expected field (a plain KeyError here),
    # the old index had already been wiped with nothing to replace it.
    # Now, any failure in this step leaves the existing, working index
    # completely untouched.
    with open("data/role_skills.json") as f:
        roles_data = json.load(f)

    documents = []
    metadatas = []
    ids = []

    for i, role in enumerate(roles_data["roles"]):
        all_skills = (
            role["required_skills"] +
            role["advanced_skills"] +
            role["soft_skills"]
        )
        document = f"""
Role: {role['title']}
Required skills: {', '.join(role['required_skills'])}
Advanced skills: {', '.join(role['advanced_skills'])}
Soft skills: {', '.join(role['soft_skills'])}
Demand trend: {role['demand_trend']}
Average salary MYR: {role['avg_salary_myr']}
Certifications: {', '.join(role['certifications'])}
Related roles: {', '.join(role['related_roles'])}
        """.strip()

        documents.append(document)
        metadatas.append({
            "role_title": role["title"],
            "demand_trend": role["demand_trend"],
            "avg_salary_myr": str(role["avg_salary_myr"]),
            "entry_level_years": str(role["entry_level_years"])
        })
        ids.append(f"role_{i}")

    # Only now that the full new document set has been built successfully
    # do we touch the live collection.
    client = chromadb.PersistentClient(path=CHROMA_PATH)

    embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    )

    try:
        client.delete_collection(COLLECTION_NAME)
    except Exception:
        pass  # No existing collection to delete (first run) — fine.

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_fn
    )

    collection.add(
        documents=documents,
        metadatas=metadatas,
        ids=ids
    )

    print(f"[VectorStore] Stored {len(documents)} roles in ChromaDB.")
    return collection


def get_collection():
    client = chromadb.PersistentClient(path=CHROMA_PATH)

    embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
        model_name="all-MiniLM-L6-v2"
    )

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_fn
    )
    return collection


def query_similar_roles(user_skills: list, target_role: str, n_results: int = 3) -> list:
    collection = get_collection()

    query_text = f"Role: {target_role}. Skills: {', '.join(user_skills)}"

    results = collection.query(
        query_texts=[query_text],
        n_results=n_results
    )

    similar_roles = []
    for i, doc in enumerate(results["documents"][0]):
        similar_roles.append({
            "document": doc,
            "metadata": results["metadatas"][0][i],
            "distance": results["distances"][0][i]
        })

    return similar_roles


def query_role_context(target_role: str) -> str:
    collection = get_collection()

    results = collection.query(
        query_texts=[target_role],
        n_results=1
    )

    if results["documents"][0]:
        return results["documents"][0][0]
    return ""


if __name__ == "__main__":
    build_vector_store()

    print("\n[Test] Querying for Data Analyst with Python and SQL skills...")
    results = query_similar_roles(
        user_skills=["Python", "SQL", "Excel"],
        target_role="Data Analyst"
    )

    for r in results:
        print(f"\nRole: {r['metadata']['role_title']}")
        print(f"Distance: {round(r['distance'], 4)}")

    print("\n[Test] Querying role context for Cybersecurity Analyst...")
    context = query_role_context("Cybersecurity Analyst")
    print(context)