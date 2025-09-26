from st.sidebar import title, checkbox, multiselect
import json

def sidebar(articles):
    title("News Dashboard")
    
    # Filter options
    categories = set(article['feed_title'] for article in articles)
    selected_categories = multiselect("Select Categories", options=list(categories), default=list(categories))
    
    return selected_categories