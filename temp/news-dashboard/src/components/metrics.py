from typing import List, Dict

def display_metrics(articles: List[Dict]) -> None:
    total_articles = len(articles)
    categories = set(article.get('feed_title', '').split(' - ')[-1] for article in articles)

    st.metric(label="Total Articles", value=total_articles)
    st.metric(label="Unique Categories", value=len(categories))

    category_counts = {category: 0 for category in categories}
    for article in articles:
        category = article.get('feed_title', '').split(' - ')[-1]
        category_counts[category] += 1

    st.write("Articles per Category:")
    for category, count in category_counts.items():
        st.write(f"{category}: {count}")