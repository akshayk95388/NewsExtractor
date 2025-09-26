import json

def load_articles(file_path):
    with open(file_path, 'r') as file:
        data = json.load(file)
    return data['articles']

def load_json_data():
    return load_articles('../data/news_articles_20250820_193028.json')