# News Dashboard

This project is a simple Streamlit application that displays news articles from a JSON data source. The dashboard allows users to view articles, filter them, and see various metrics related to the news content.

## Project Structure

```
news-dashboard
├── src
│   ├── app.py                # Main entry point for the Streamlit application
│   ├── components            # Contains reusable components for the dashboard
│   │   ├── __init__.py
│   │   ├── article_card.py    # Defines the article card display
│   │   ├── sidebar.py         # Sidebar for filters and navigation
│   │   └── metrics.py         # Functions to display metrics
│   ├── data                  # Data loading and processing
│   │   ├── __init__.py
│   │   └── loader.py          # Loads and parses the JSON data
│   └── utils                 # Utility functions for formatting and filtering
│       ├── __init__.py
│       ├── formatters.py      # Functions for formatting data
│       └── filters.py         # Functions to filter articles
├── data
│   └── news_articles_20250820_193028.json  # JSON data file with news articles
├── requirements.txt          # Project dependencies
├── config.py                 # Configuration settings
└── README.md                 # Project documentation
```

## Setup Instructions

1. Clone the repository:
   ```
   git clone <repository-url>
   cd news-dashboard
   ```

2. Install the required dependencies:
   ```
   pip install -r requirements.txt
   ```

3. Run the Streamlit application:
   ```
   streamlit run src/app.py
   ```

## Usage

Once the application is running, you can interact with the dashboard to view the latest news articles. Use the sidebar to filter articles based on your preferences.

## Contributing

Contributions are welcome! Please feel free to submit a pull request or open an issue for any suggestions or improvements.

## License

This project is licensed under the MIT License. See the LICENSE file for more details.