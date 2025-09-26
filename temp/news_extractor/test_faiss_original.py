from sentence_transformers import SentenceTransformer
import faiss
import numpy as np

# Load small model for embeddings
model = SentenceTransformer("all-MiniLM-L6-v2")

# Initialize FAISS index
dimension = 384
index = faiss.IndexFlatIP(dimension)   # IP = inner product (cosine if normalized)

def normalize(vectors):
    faiss.normalize_L2(vectors)
    return vectors

# Existing news in DB
published_news = [
    "PM launches new government policy",
    "India wins cricket match against Australia",
    "NASA announces new mission to Mars",
    # "Prime Minister announces fresh rural scheme villages"
     "Prime Minister launched rural scheme for villages"
]

# Encode + normalize
embeddings = normalize(model.encode(published_news, convert_to_numpy=True))
index.add(embeddings)

# New incoming article
new_news = "Prime Minister announces fresh rural scheme for villages"
new_embedding = normalize(model.encode([new_news], convert_to_numpy=True))

# Search for similar news
D, I = index.search(new_embedding, k=1)  # top-1 match
similarity = D[0][0]

print(f"Most similar article: {published_news[I[0][0]]}")
print(f"Similarity score: {similarity:.2f}")

if similarity > 0.85:
    print("⚠️ Duplicate news detected")
else:
    print("✅ Unique news, adding...")
    index.add(new_embedding)
