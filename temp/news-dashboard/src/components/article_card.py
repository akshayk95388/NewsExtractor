from streamlit import container, image, title, subtitle, markdown

def article_card(article):
    with container():
        title(article['article_title'], anchor=None)
        subtitle(article['published_date'])
        markdown(article['summary'])
        if 'first_image' in article:
            image(article['first_image'], use_column_width=True)