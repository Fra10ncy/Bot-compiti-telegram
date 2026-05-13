import asyncio
from datetime import datetime
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
import aiosqlite
from playwright.async_api import async_playwright
import os

# ================== CONFIGURAZIONE (da Render) ==================
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

CODICE_SCUOLA = os.getenv("CODICE_SCUOLA")
USERNAME = os.getenv("ARGO_USERNAME")
PASSWORD = os.getenv("ARGO_PASSWORD")
# ===================================================

bot = Bot(token=TELEGRAM_TOKEN)
dp = Dispatcher()

async def init_db():
    async with aiosqlite.connect("compiti.db") as db:
        await db.execute("""CREATE TABLE IF NOT EXISTS compiti (
            id TEXT PRIMARY KEY, testo TEXT, data TEXT, notificato INTEGER
        )""")
        await db.commit()

async def controlla_compiti():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=['--no-sandbox'])
        page = await browser.new_page()
        
        try:
            await page.goto("https://www.portaleargo.it/argoweb/famiglia/", wait_until="domcontentloaded", timeout=60000)
            
            await page.fill('input[name="codice"]', CODICE_SCUOLA)
            await page.fill('input[name="username"]', USERNAME)
            await page.fill('input[name="password"]', PASSWORD)
            await page.click('button[type="submit"]')
            
            await page.wait_for_timeout(8000)

            await page.goto("https://www.portaleargo.it/argoweb/famiglia/compiti.php", wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_timeout(6000)

            elementi = await page.query_selector_all("tr, div, td, .compito")
            compiti = []
            for el in elementi:
                testo = await el.inner_text()
                testo = testo.strip()
                if len(testo) > 20:
                    compiti.append(testo[:800])
            
            await browser.close()
            return compiti

        except Exception as e:
            await bot.send_message(CHAT_ID, f"❌ Errore Argo:\n{str(e)[:400]}")
            await browser.close()
            return []

async def invia_notifiche():
    compiti = await controlla_compiti()
    if not compiti:
        return

    async with aiosqlite.connect("compiti.db") as db:
        for testo in compiti:
            cid = str(hash(testo[:150]))
            async with db.execute("SELECT id FROM compiti WHERE id=?", (cid,)) as cur:
                if await cur.fetchone():
                    continue

            await bot.send_message(CHAT_ID, f"📚 **Nuovo compito**\n\n{testo}", parse_mode="Markdown")
            
            await db.execute("INSERT INTO compiti VALUES (?, ?, ?, 1)", 
                           (cid, testo, datetime.now().strftime("%Y-%m-%d")))
            await db.commit()

@dp.message(Command("start"))
async def start(message: types.Message):
    await message.answer("✅ Bot Argo attivo su Render!\n/controlla per verificare ora.")

@dp.message(Command("controlla"))
async def controlla(message: types.Message):
    await message.answer("🔍 Controllo in corso su Argo...")
    await invia_notifiche()

async def scheduler():
    await init_db()
    while True:
        now = datetime.now()
        if now.minute % 30 == 0:   # ogni 30 minuti
            await invia_notifiche()
        await asyncio.sleep(60)

async def main():
    asyncio.create_task(scheduler())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
