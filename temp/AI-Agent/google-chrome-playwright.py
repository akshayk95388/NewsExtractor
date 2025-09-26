from playwright.async_api import async_playwright

async def main():
    chrome_path = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"  # Example for macOS
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=False,
            executable_path=chrome_path  # Use your detected Chrome path here
        )
        page = await browser.new_page()
        await page.goto("https://www.google.com")
        print(await page.title())
        await browser.close()

import asyncio
asyncio.run(main())