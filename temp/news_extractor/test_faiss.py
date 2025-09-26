from sentence_transformers import SentenceTransformer
import faiss
import numpy as np

# Load small model for embeddings
model = SentenceTransformer("all-MiniLM-L6-v2")

# Initialize FAISS index for cosine similarity
dimension = 384
index = faiss.IndexFlatIP(dimension)   # Inner Product for cosine similarity

def normalize(vectors):
    """Normalize vectors to unit length for cosine similarity"""
    faiss.normalize_L2(vectors)  # In-place normalization
    return vectors

# Existing news in DB
published_news = [
    "PM launches new government policy",
    "India wins cricket match against Australia",
    "NASA announces new mission to Mars",
    "PM Modi is thinking abuout the future of villages in india",
    "New AI technology revolutionizes healthcare",
    "Global markets react to US interest rate changes",
    "Prime Minister launched rural scheme for villages"
]

# Encode + normalize
embeddings = normalize(model.encode(published_news, convert_to_numpy=True))
index.add(embeddings)

# New incoming article
new_news = "Prime Minister announces fresh rural scheme for villages"
new_embedding = normalize(model.encode([new_news], convert_to_numpy=True))

# Search for similar news with multiple results
k = len(published_news)  # search against all existing articles
similarities, indices = index.search(new_embedding, k)  # These are now cosine similarities directly

print("\nAll articles with their similarity scores:")
print("-" * 50)
for i in range(k):
    similarity_score = similarities[0][i]
    print(f"Article: {published_news[indices[0][i]]}")
    print(f"Similarity score: {similarity_score:.2f}")
    print("-" * 50)

# Only add if highest similarity is below duplicate threshold
if similarities[0][0] > 0.85:
    print("\n⚠️ Duplicate news detected")
    print(f"Most similar article: {published_news[indices[0][0]]}")
    print(f"Similarity score: {similarities[0][0]:.2f}")
else:
    print("\n✅ Unique news, adding...")
    index.add(new_embedding)
