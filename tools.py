import re
import time
from urllib.parse import quote

import anthropic
import httpx
from bs4 import BeautifulSoup
from dotenv import load_dotenv

load_dotenv()
client = anthropic.Anthropic(timeout=60, max_retries=1)

MODEL = "claude-haiku-5-5"
REQUEST_TIMEOUT = 10
MAX_TEXT_LENGTH = 8000
AGENT_TEXT_LENGTH = 3000
BRIEF_PATH = "data/brief.md"


def read_brief(path=BRIEF_PATH):
    with open(path, "r", encoding="utf-8") as brief_file:
        return brief_file.read()


def ask_claude_diagnosis(brief, page_text, measured_data):
    prompt = f"""Este es el brief de mi agencia, TML Studio: a quién le vendemos y qué ofrecemos.
{brief}

Analicé la web de un negocio que podría ser cliente. Estos son los datos que medí:
{measured_data}

Este es el texto de su web:
{page_text}

Dame un diagnóstico corto, en 3 o 4 viñetas:
- ¿La web se ve actual o vieja?
- ¿El texto vende bien?
- ¿Qué señales del brief tiene?
- ¿Cuál de nuestros servicios le ofrecerías y por qué?"""

    try:
        response = client.messages.create(
            model=MODEL,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.APIError as e:
        return f"No se pudo obtener el diagnóstico: {e}"

    diagnosis = "".join(block.text for block in response.content if block.type == "text").strip()
    return diagnosis or "La IA no llegó a responder."


def analyze_site(url, brief=None, include_diagnosis=True):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    start_time = time.time()
    try:
        response = httpx.get(
            url,
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X) TMLStudioBot/1.0"},
        )
        response.raise_for_status()
    except httpx.HTTPError as e:
        return {"url": url, "error": f"No pude entrar a la web. Motivo: {e}"}

    load_time = round(time.time() - start_time, 2)

    soup = BeautifulSoup(response.text, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else "Sin título"
    is_https = str(response.url).startswith("https://")
    is_mobile_friendly = soup.find("meta", attrs={"name": "viewport"}) is not None

    links = [a.get("href", "") for a in soup.find_all("a", href=True)]
    instagram_links = [link for link in links if "instagram.com" in link]
    has_instagram = len(instagram_links) > 0
    has_whatsapp = any("wa.me" in link or "whatsapp.com" in link for link in links)

    page_text = soup.get_text(" ", strip=True)
    has_prices = "$" in page_text or "carrito" in page_text.lower()

    measured_data = {
        "title": title,
        "load_time": load_time,
        "is_https": is_https,
        "is_mobile_friendly": is_mobile_friendly,
        "has_instagram": has_instagram,
        "instagram_url": instagram_links[0] if has_instagram else "",
        "has_whatsapp": has_whatsapp,
        "has_prices": has_prices,
    }

    if not include_diagnosis:
        return {"url": url, **measured_data, "page_text": page_text[:AGENT_TEXT_LENGTH]}

    diagnosis = ask_claude_diagnosis(brief, page_text[:MAX_TEXT_LENGTH], measured_data)
    return {"url": url, **measured_data, "diagnosis": diagnosis}


def build_whatsapp_link(phone, message):
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return ""
    if digits.startswith("00"):
        digits = digits[2:]
    if digits.startswith("0"):
        digits = digits[1:]
    if digits.startswith("54"):
        digits = digits[2:]
        if digits.startswith("9"):
            digits = digits[1:]
    if len(digits) == 12:
        for area_length in (2, 3, 4):
            if digits[area_length:area_length + 2] == "15":
                digits = digits[:area_length] + digits[area_length + 2:]
                break
    digits = "549" + digits
    return f"https://wa.me/{digits}?text={quote(message or '')}"
