import os
import random
import string
import asyncio
import re
import aiohttp
import logging
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
from playwright.async_api import async_playwright
from aiohttp import web

# Konfigurasi Log
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Environment Variables
TOKEN = os.getenv("TELEGRAM_TOKEN", "8824915756:AAHddIgJ0VIebRt5Z4kjISNi935YWKtbf0M")
GROUP_ID = int(os.getenv("GROUP_ID", "-1004339334563"))
PORT = int(os.getenv("PORT", "8000"))
RAILWAY_ENV = os.getenv("RAILWAY_ENVIRONMENT", "local")

# Fungsi sensor 3 karakter terakhir
def sensor_text(text):
    if not text or text == '-':
        return '-'
    if len(text) <= 3: 
        return "***"
    return text[:-3] + "***"

class MailTMBot:
    def __init__(self):
        self.base_url = "https://api.mail.tm"
        self.email = ""
        self.token = ""
        self.session = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def create_account(self):
        try:
            async with self.session.get(f"{self.base_url}/domains") as r:
                domains = await r.json()
                domain = domains['hydra:member'][0]['domain']
                user = ''.join(random.choices(string.ascii_lowercase + string.digits, k=8))
                self.email = f"{user}@{domain}"
            
            payload = {"address": self.email, "password": "Password123!"}
            await self.session.post(f"{self.base_url}/accounts", json=payload)
            async with self.session.post(f"{self.base_url}/token", json=payload) as r:
                data = await r.json()
                self.token = data.get('token', '')
            logger.info(f"Akun Mail.tm dibuat: {self.email}")
            return True
        except Exception as e:
            logger.error(f"Error membuat akun mail.tm: {e}")
            return False

    async def fetch_otp(self, timeout=60):
        if not self.session:
            self.session = aiohttp.ClientSession()
        
        headers = {"Authorization": f"Bearer {self.token}"}
        start_time = asyncio.get_event_loop().time()
        
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            try:
                async with self.session.get(
                    f"{self.base_url}/messages", 
                    headers={**headers, "Cache-Control": "no-cache"}
                ) as r:
                    if r.status == 200:
                        data = await r.json()
                        if data.get('hydra:totalItems', 0) > 0:
                            for msg in data['hydra:member']:
                                msg_id = msg['id']
                                async with self.session.get(
                                    f"{self.base_url}/messages/{msg_id}", 
                                    headers=headers
                                ) as r2:
                                    if r2.status == 200:
                                        msg_detail = await r2.json()
                                        raw_text = msg_detail.get('text', '') or ''
                                        raw_html = msg_detail.get('html', '') or ''
                                        subject = msg_detail.get('subject', '') or ''
                                        
                                        if isinstance(raw_text, list): 
                                            raw_text = "\n".join(str(x) for x in raw_text)
                                        if isinstance(raw_html, list): 
                                            raw_html = "\n".join(str(x) for x in raw_html)
                                        if isinstance(subject, list): 
                                            subject = " ".join(str(x) for x in subject)

                                        combined_content = f"{subject} {raw_text} {raw_html}"
                                        
                                        # Pattern matching untuk OTP
                                        patterns = [
                                            r'(?:otp\s*code|kode\s*konfirmasi|otp|kode\s*verifikasi|verification\s*code)[:\s\-]*([A-Za-z0-9]{6})',
                                            r'\b([A-Z0-9]{6})\b'
                                        ]
                                        
                                        for pattern in patterns:
                                            matches = re.findall(pattern, combined_content, re.IGNORECASE)
                                            for match in matches:
                                                if isinstance(match, str) and len(match) == 6:
                                                    # Filter kata yang tidak relevan
                                                    invalid_words = ['emalupe', 'mail', 'http', 'com', 'xlsmart', 'telkom', 'indonesia']
                                                    if not any(word in match.lower() for word in invalid_words):
                                                        logger.info(f"OTP berhasil dibaca: {match}")
                                                        return match.strip()
            except Exception as e:
                logger.error(f"Error saat fetch OTP: {e}")
            await asyncio.sleep(0.5)
        return None

    async def fetch_xl_confirmation_email(self, timeout=60):
        if not self.session:
            self.session = aiohttp.ClientSession()
        
        headers = {"Authorization": f"Bearer {self.token}"}
        start_time = asyncio.get_event_loop().time()
        
        logger.info("Menunggu email konfirmasi eSIM dari XL...")
        while (asyncio.get_event_loop().time() - start_time) < timeout:
            try:
                async with self.session.get(
                    f"{self.base_url}/messages", 
                    headers={**headers, "Cache-Control": "no-cache"}
                ) as r:
                    if r.status == 200:
                        data = await r.json()
                        if data.get('hydra:totalItems', 0) > 0:
                            for msg in data['hydra:member']:
                                msg_id = msg['id']
                                async with self.session.get(
                                    f"{self.base_url}/messages/{msg_id}", 
                                    headers=headers
                                ) as r2:
                                    if r2.status == 200:
                                        msg_detail = await r2.json()
                                        raw_text = msg_detail.get('text', '') or ''
                                        raw_html = msg_detail.get('html', '') or ''
                                        subject = msg_detail.get('subject', '') or ''
                                        
                                        if isinstance(raw_text, list): 
                                            raw_text = "\n".join(str(x) for x in raw_text)
                                        if isinstance(raw_html, list): 
                                            raw_html = "\n".join(str(x) for x in raw_html)
                                        if isinstance(subject, list): 
                                            subject = " ".join(str(x) for x in subject)

                                        if not raw_text.strip() and raw_html.strip():
                                            raw_text = re.sub('<[^<]+?>', '', raw_html)

                                        combined_content = f"{subject}\n{raw_text}\n{raw_html}"
                                        
                                        # Cek apakah ini email dari XL
                                        if any(keyword in combined_content.lower() for keyword in ['esim', 'xl', 'msisdn', 'activation code', 'puk']):
                                            logger.info("Email eSIM XL ditemukan, mengekstrak detail...")
                                            
                                            # Extract MSISDN
                                            msisdn_match = re.search(r'MSISDN\s*[:\s\-]*([0-9+\s]{8,15})', combined_content, re.IGNORECASE)
                                            msisdn = msisdn_match.group(1).strip() if msisdn_match else '-'
                                            
                                            # Extract PUK
                                            puk_match = re.search(r'(?:Kode\s*PUK|PUK)\s*[:\s\-]*([0-9\s]{8,})', combined_content, re.IGNORECASE)
                                            puk = puk_match.group(1).strip() if puk_match else '-'
                                            
                                            # Extract SM-DP+ Address
                                            smdp_match = re.search(r'SM[-]?DP\+?\s*Address\s*[:\s\-]*([a-zA-Z0-9\.\-\_]+)', combined_content, re.IGNORECASE)
                                            smdp = smdp_match.group(1).strip() if smdp_match else '-'
                                            
                                            # Extract Activation Code
                                            act_match = re.search(r'Activation\s*Code\s*[:\s\-]*([a-zA-Z0-9\-]+)', combined_content, re.IGNORECASE)
                                            act_code = act_match.group(1).strip() if act_match else '-'
                                            
                                            extracted_info = (
                                                "📱 **Detail eSIM Kamu**\n"
                                                f"📞 MSISDN\t: `{msisdn}`\n"
                                                f"🔑 Kode PUK\t: `{puk}`\n"
                                                f"🌐 SM-DP+ Address\t: `{smdp}`\n"
                                                f"🔐 Activation Code\t: `{act_code}`\n\n"
                                                "✨ CREATED : @forariey\n"
                                                "💳 Donation : Dana : 082151916181"
                                            )
                                            return extracted_info, msisdn, puk, smdp, act_code
            except Exception as e:
                logger.error(f"Error saat ekstrak detail email XL: {e}")
            await asyncio.sleep(2)
        
        return (
            f"⏰ Email konfirmasi dari XL belum diterima (timeout)\n"
            f"📧 Akun terdaftar: `{self.email}`",
            None, None, None, None
        )

async def process_xl_esim(chat_id, status_callback):
    """Proses utama pembuatan eSIM XL"""
    temp_mail = MailTMBot()
    
    async with temp_mail:
        if not await temp_mail.create_account():
            return None, "❌ Gagal membuat akun mail.tm", None, None, None, None

        full_name = f"mhmdsari{''.join(random.choices(string.ascii_lowercase + string.digits, k=4))}xlstore"
        whatsapp = "08" + ''.join(random.choices(string.digits, k=9))
        
        screenshot_path = f"/tmp/esim_{chat_id}.png"
        debug_path = f"/tmp/debug_{chat_id}.png"

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox", 
                    "--disable-setuid-sandbox", 
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-software-rasterizer",
                    "--single-process",
                    "--no-zygote"
                ]
            )
            page = await browser.new_page(viewport={"width": 1280, "height": 720})
            
            try:
                logger.info("Membuka halaman XL...")
                await status_callback("🌐 [LOG: 1/7] Membuka halaman XL eSIM Trial...")
                await page.goto("https://www.xl.co.id/esim-trial/claim", timeout=60000, wait_until="domcontentloaded")

                logger.info("Klik mulai...")
                await status_callback("🖱️ [LOG: 2/7] Klik tombol mulai...")
                try:
                    await page.wait_for_selector("text=Mulai Isi Data", timeout=20000)
                    await page.get_by_text("Mulai Isi Data").first.click()
                except Exception:
                    await page.click("button:has-text('Mulai Isi Data')", timeout=5000)
                
                await asyncio.sleep(2)

                logger.info("Isi data...")
                await status_callback("📝 [LOG: 3/7] Mengisi data diri otomatis...")
                try:
                    inputs = await page.locator("input").all()
                    if len(inputs) >= 3:
                        await inputs[0].fill(full_name)
                        await inputs[1].fill(temp_mail.email)
                        await inputs[2].fill(whatsapp)
                    else:
                        raise Exception("Gagal mendeteksi input form")
                except Exception as e:
                    logger.error(f"Error isi data: {e}")
                    raise Exception("Error: Form input tidak ditemukan.")

                logger.info("Kirim OTP...")
                await status_callback("📤 [LOG: 4/7] Mengirim permintaan OTP...")
                try:
                    await page.get_by_role("button", name="Lanjut").click(timeout=15000)
                except Exception:
                    await page.click("button:has-text('Lanjut'), button:has-text('Kirim')")

                logger.info("Menunggu OTP...")
                await status_callback(f"⏳ [LOG: 5/7] Menunggu OTP masuk ke `{temp_mail.email}`...")
                otp = await temp_mail.fetch_otp(timeout=60)
                
                if not otp: 
                    await page.screenshot(path=debug_path)
                    raise Exception("Error: Waktu tunggu OTP habis (Timeout).")
                
                logger.info(f"Input OTP: {otp}")
                await status_callback(f"✅ [LOG: OTP OK] Kode: `{otp}`. Memasukkan ke sistem...")
                
                try:
                    await page.locator("input").first.click()
                except Exception:
                    pass
                
                await page.keyboard.type(otp, delay=150)

                logger.info("Konfirmasi OTP...")
                await status_callback("📤 [LOG: Konfirmasi OTP] Menekan tombol Lanjut...")
                await asyncio.sleep(1.5)
                try:
                    await page.get_by_role("button", name="Lanjut").click(timeout=10000)
                except Exception:
                    await page.click("button:has-text('Lanjut'), button:has-text('Konfirmasi')")

                logger.info("Pilih nomor...")
                await status_callback("📱 [LOG: 6/7] Menunggu dan memilih nomor eSIM...")
                
                try:
                    await page.wait_for_selector('input[type="radio"], text=/08/', timeout=25000)
                except Exception:
                    logger.warning("Elemen nomor tidak terdeteksi via wait_for_selector, mencoba lanjut...")

                await asyncio.sleep(2) 
                
                await page.evaluate("""() => {
                    const boxes = Array.from(document.querySelectorAll('input[type="radio"]'));
                    if (boxes.length > 0) {
                        boxes[0].checked = true;
                        boxes[0].click();
                        boxes[0].dispatchEvent(new Event('change', { bubbles: true }));
                    } else {
                        const allElements = Array.from(document.querySelectorAll('div, label, span')).filter(el => {
                            return el.innerText && el.innerText.trim().startsWith('08') && el.innerText.length >= 10 && el.innerText.length <= 15 && el.children.length === 0;
                        });
                        if (allElements.length > 0) {
                            allElements[0].click();
                        }
                    }
                }""")

                logger.info("Lanjut ke QR...")
                await status_callback("📤 [LOG: 7/7] Menekan tombol Lanjut...")
                await asyncio.sleep(1)

                await page.evaluate("""() => {
                    const btns = Array.from(document.querySelectorAll('button'));
                    const target = btns.find(b => b.innerText && (b.innerText.toLowerCase().includes('lanjut') || b.innerText.toLowerCase().includes('konfirmasi')));
                    if (target) {
                        target.click();
                    }
                }""")

                logger.info("Proses akhir QR...")
                await status_callback("⏳ Sedang memproses eSIM di server XL (Menunggu QR & Email)...")
                await asyncio.sleep(10) 
                
                await status_callback("✨ QR Code berhasil dimuat! Mengambil screenshot & membaca detail email...")
                await page.screenshot(path=screenshot_path, full_page=True)
                await browser.close()
                
                if os.path.exists(debug_path):
                    os.remove(debug_path)
                    
                info, ms, pk, sm, ac = await temp_mail.fetch_xl_confirmation_email(timeout=60)
                    
                return screenshot_path, info, ms, pk, sm, ac

            except Exception as e:
                logger.error(f"Error di proses utama: {e}")
                try:
                    await page.screenshot(path=debug_path)
                    await browser.close()
                except Exception:
                    pass
                return debug_path, str(e), None, None, None, None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handler untuk command /start"""
    user = update.effective_user
    username = f"@{user.username}" if user.username else user.first_name
    chat_id = update.effective_chat.id
    msg = await update.message.reply_text("🚀 Bot Telegram aktif! Memproses klaim eSIM...")
    
    async def update_status(text):
        try:
            await context.bot.edit_message_text(
                text=text, 
                chat_id=chat_id, 
                message_id=msg.message_id, 
                parse_mode="Markdown"
            )
        except Exception as e:
            logger.warning(f"Gagal update status: {e}")

    try:
        path, info, ms, pk, sm, ac = await process_xl_esim(chat_id, update_status)
        
        if path and "esim_" in path and os.path.exists(path):
            await context.bot.send_photo(
                chat_id=chat_id, 
                photo=open(path, 'rb'), 
                caption=info, 
                parse_mode="Markdown"
            )
            
            # Kirim notifikasi ke grup
            if ms:
                grup_text = (
                    f"Halo {username}\n\n"
                    f"✅ Esim berhasil dibuat\n\n"
                    f"📱 Detail eSIM Kamu\n"
                    f"📞 MSISDN : {sensor_text(ms)}\n"
                    f"🔑 Kode PUK : {sensor_text(pk)}\n"
                    f"🌐 SM-DP+ Address : {sm}\n"
                    f"🔐 Activation Code : {sensor_text(ac)}\n\n"
                    f"✨ CREATED : @forariey\n"
                    f"💳 Donation : Dana : 082151916181"
                )
                try:
                    await context.bot.send_message(chat_id=GROUP_ID, text=grup_text)
                except Exception as e:
                    logger.error(f"Gagal kirim ke grup: {e}")
                
            try:
                os.remove(path)
            except Exception:
                pass
        else:
            if path and os.path.exists(path):
                await context.bot.send_photo(
                    chat_id=chat_id,
                    photo=open(path, 'rb'),
                    caption=f"❌ **Gagal Memproses:**\n`{info}`",
                    parse_mode="Markdown"
                )
                os.remove(path)
            else:
                await context.bot.send_message(
                    chat_id=chat_id, 
                    text=f"❌ **Gagal Memproses:**\n`{info}`", 
                    parse_mode="Markdown"
                )
    except Exception as e:
        logger.error(f"Error di handler start: {e}")
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"❌ **Error:**\n`{str(e)}`",
            parse_mode="Markdown"
        )

async def health_check(request):
    """Health check endpoint untuk Railway"""
    return web.Response(text="Bot is running!")

async def main():
    """Main function untuk menjalankan bot dan web server"""
    # Setup Telegram Bot
    application = ApplicationBuilder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    
    # Setup web server untuk Railway
    app = web.Application()
    app.router.add_get('/', health_check)
    app.router.add_get('/health', health_check)
    
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', PORT)
    await site.start()
    
    logger.info(f"Web server running on port {PORT}")
    logger.info(f"Environment: {RAILWAY_ENV}")
    logger.info("Bot Telegram berjalan dengan sukses...")
    
    # Jalankan bot
    await application.run_polling()

if __name__ == '__main__':
    asyncio.run(main())