import asyncio
from playwright.async_api import async_playwright
from playwright_stealth import Stealth

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, chromium_sandbox=False, args=["--no-sandbox"])
        context = await browser.new_context()
        page = await context.new_page()
        await Stealth().apply_stealth_async(page)
        
        await page.goto('https://wellfound.com/startups', wait_until='domcontentloaded')
        await page.wait_for_timeout(5000)
        
        await page.screenshot(path='screenshot1.png')
        
        location_input = page.locator('input[placeholder*="Location"], input[placeholder*="India"], input[name="location"]')
        if await location_input.count() > 0:
            await location_input.first.fill("India")
            await page.wait_for_timeout(2000)
            await page.keyboard.press("Enter")
            await page.wait_for_timeout(5000)
        
        await page.screenshot(path='screenshot2.png')
        
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())
