def format_date(date_string):
    from datetime import datetime
    date_object = datetime.strptime(date_string, "%a, %d %b %Y %H:%M:%S %Z")
    return date_object.strftime("%B %d, %Y")

def format_summary(summary):
    return summary if len(summary) <= 150 else summary[:147] + '...'

def format_article(article):
    return {
        "title": article.get("article_title", "No Title"),
        "summary": format_summary(article.get("summary", "")),
        "published_date": format_date(article.get("published_date", "")),
        "image": article.get("first_image", "")
    }