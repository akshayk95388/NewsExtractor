def filter_articles_by_date(articles, date):
    return [article for article in articles if article['published_date'].startswith(date)]

def filter_articles_by_keyword(articles, keyword):
    return [article for article in articles if keyword.lower() in article['summary'].lower()]

def filter_articles_by_source(articles, source):
    return [article for article in articles if article['publisher_url'] == source]