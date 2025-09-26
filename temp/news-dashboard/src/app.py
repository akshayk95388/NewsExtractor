import streamlit as st
import json
import pandas as pd
from datetime import datetime
import os
import requests
from PIL import Image
from io import BytesIO

# Page configuration
st.set_page_config(
    page_title="News Dashboard",
    page_icon="📰",
    layout="wide",
    initial_sidebar_state="expanded"
)

@st.cache_data
def load_data():
    """Load news data from JSON file"""
    # Try multiple possible paths
    possible_paths = [
        "../data/news_articles_20250821_075137.json",
        "data/news_articles_20250821_075137.json",
        "/Users/akshaykumar/Projects/SaaS/NewsExtractor/news_articles_20250820_193028.json",
        "/Users/akshaykumar/Projects/SaaS/NewsExtractor/news-dashboard/data/news_articles_20250820_193028.json"
    ]
    
    for path in possible_paths:
        if os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                st.success(f"✅ Data loaded from: {path}")
                return data
            except json.JSONDecodeError as e:
                st.error(f"JSON decode error in {path}: {e}")
                continue
            except Exception as e:
                st.error(f"Error reading {path}: {e}")
                continue
    
    st.error("❌ Could not find or load the JSON file from any expected location")
    st.write("**Expected locations:**")
    for path in possible_paths:
        exists = "✅" if os.path.exists(path) else "❌"
        st.write(f"{exists} {path}")
    return None

# Simple image display function
def display_article_image(image_url):
    """Display article image"""
    if not image_url:
        st.write("📄 No image")
        return
    
    # Show the complete URL without truncation
    st.write("🔗 **Image URL:**")
    st.code(image_url)  # Use st.code instead of st.text to show full URL
    st.link_button("🖼️ View Image", image_url)

def main():
    # Title and header
    st.title("📰 News Dashboard")
    st.markdown("---")

    # Load data
    data = load_data()
    if data is None:
        st.stop()

    articles = data.get('articles', [])
    
    # Sidebar filters
    st.sidebar.header("📊 Dashboard Stats")
    st.sidebar.metric("Total Articles", len(articles))
    st.sidebar.metric("Extraction Date", data.get('extraction_date', '').split('T')[0])
    
    # Articles with images
    articles_with_images = len([art for art in articles if art.get('first_image')])
    st.sidebar.metric("Articles with Images", f"{articles_with_images}/{len(articles)}")

    st.sidebar.markdown("---")
    st.sidebar.header("🔍 Filters")
    
    # Search filter
    search_term = st.sidebar.text_input("Search articles", "")
    
    # Main content area
    col1, col2, col3 = st.columns([2, 2, 1])
    
    with col1:
        st.metric("📄 Total Articles", len(articles))
    with col2:
        st.metric("🖼️ With Images", articles_with_images)
    with col3:
        st.metric("📅 Sources", len(data.get('sources', [])))

    st.markdown("---")

    # Filter articles based on search
    filtered_articles = articles
    if search_term:
        filtered_articles = [
            art for art in articles 
            if search_term.lower() in art.get('article_title', '').lower() 
            or search_term.lower() in art.get('article_text', '').lower()
        ]

    # Display articles
    st.header(f"📰 News Articles ({len(filtered_articles)} articles)")
    
    for idx, article in enumerate(filtered_articles):
        with st.container():
            col1, col2 = st.columns([1, 3])
            
            with col1:
                display_article_image(article.get('first_image'))
            
            with col2:
                # Article title and content
                st.subheader(article.get('article_title', 'No Title'))
                
                # Metadata
                col_meta1, col_meta2 = st.columns(2)
                with col_meta1:
                    st.caption(f"📅 Published: {article.get('published_date', 'Unknown')}")
                with col_meta2:
                    st.caption(f"⏰ Extracted: {article.get('extraction_time', '').split('T')[0]}")
                
                # Summary
                st.write("**Summary:**")
                st.write(article.get('summary', 'No summary available'))
                
                # Links
                col_link1, col_link2 = st.columns(2)
                with col_link1:
                    if article.get('publisher_url'):
                        st.link_button("🔗 Read Full Article", article['publisher_url'])
                with col_link2:
                    if article.get('google_link'):
                        st.link_button("🌐 Google News", article['google_link'])
                
                # Full text in expander
                with st.expander("📖 Read Full Text"):
                    st.write(article.get('article_text', 'No content available'))
    
    st.markdown("---")

    # Footer
    st.markdown("### 📊 Data Sources")
    for idx, source in enumerate(data.get('sources', []), 1):
        st.write(f"{idx}. {source}")

if __name__ == "__main__":
    main()