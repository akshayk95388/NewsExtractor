from playwright.sync_api import sync_playwright
import time
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def chat_with_gpt(question):
    """Function to interact with ChatGPT"""
    with sync_playwright() as p:
        # Launch browser
        browser = p.chromium.launch(headless=False)  # Set to True for headless mode
        context = browser.new_context()
        page = context.new_page()

        try:
            # Navigate to ChatGPT
            print("Navigating to ChatGPT...")
            page.goto("https://chat.openai.com")
            page.wait_for_load_state("networkidle")

            # Check if we need to log in
            if page.get_by_text("Log in").is_visible():
                print("Logging in...")
                page.get_by_text("Log in").click()
                
                # Fill in login credentials
                page.get_by_label("Email address").fill(os.getenv('OPENAI_EMAIL'))
                page.get_by_label("Password").fill(os.getenv('OPENAI_PASSWORD'))
                page.get_by_role("button", name="Continue").click()
                
                # Wait for login to complete
                page.wait_for_url("https://chat.openai.com/")
                time.sleep(2)  # Additional wait for content to load

            # Wait for chat input to be ready - using updated selector
            input_box = page.query_selector('p[data-placeholder="Ask anything"]')
            if not input_box:
                print("Could not find chat input box")
                return
            
            # Type and send question
            print(f"Asking: {question}")
            input_box.click()  # Ensure focus
            input_box.type(question)
            input_box.press("Enter")

            # Wait for response
            print("Waiting for response...")
            # Wait for the "Regenerate" button to appear (indicates response is complete)
            page.wait_for_selector('button:has-text("Regenerate")', timeout=30000)
            
            # Get the last response
            response_elements = page.query_selector_all('div[class*="markdown"]')
            if response_elements:
                response = response_elements[-1].inner_text()
                print("\nChatGPT Response:")
                print("-" * 50)
                print(response)
                print("-" * 50)
            else:
                print("No response found")

            # Optional: Save screenshot
            page.screenshot(path="chatgpt_response.png")

        except Exception as e:
            print(f"Error: {str(e)}")
        finally:
            # Cleanup
            browser.close()

def main():
    # Example questions to ask
    questions = [
        "What is Python?",
        "How do I use Playwright?",
        "What are the best practices for web scraping?"
    ]
    
    for question in questions:
        chat_with_gpt(question)
        time.sleep(5)  # Wait between questions

if __name__ == "__main__":
    main()