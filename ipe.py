
import os
import re
import sys
import json
import time
import requests

from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

from holiday import is_non_working_day, get_holiday_name


# =========================================================
# SETTINGS
# =========================================================

SOURCE_URL = (
    "https://www.digiahan.com/Category/42/"
    "%D8%AA%DB%8C%D8%B1%D8%A2%D9%87%D9%86"
)

TOKEN = os.environ.get("BOT_TOKEN")
CHANNEL = os.environ.get("CHANNEL_ID")

TEHRAN = ZoneInfo("Asia/Tehran")

TIMEOUT = 60000
MAX_PAGES = 30

STATE_FILE = os.environ.get(
    "IPE_STATE_FILE",
    ".ipe_state/state.json"
)

FONT_FILE = "NotoSansArabic-Regular.ttf"

FONT_URL = (
    "https://github.com/googlefonts/noto-fonts/"
    "raw/main/hinted/ttf/NotoSansArabic/"
    "NotoSansArabic-Regular.ttf"
)

PUBLISH_HOUR = 14

WATERMARK = "@arvand_aron_steel"

FACTORY_GROUP = "zob"
OTHER_GROUP = "other"


# =========================================================
# NUMBER AND TEXT
# =========================================================

def normalize_number(value):

    text = str(value or "")

    persian = "۰۱۲۳۴۵۶۷۸۹"
    arabic = "٠١٢٣٤٥٦٧٨٩"

    for i, char in enumerate(persian):
        text = text.replace(char, str(i))

    for i, char in enumerate(arabic):
        text = text.replace(char, str(i))

    return text


def clean_text(value):

    text = normalize_number(value)

    text = text.replace("\u200c", " ")
    text = text.replace("\xa0", " ")

    text = re.sub(r"[ \t]+", " ", text)

    return text.strip()


def normalize_key(value):

    text = clean_text(value).lower()

    text = text.replace("ي", "ی")
    text = text.replace("ك", "ک")

    text = re.sub(r"\s+", " ", text)

    return text.strip()


# =========================================================
# PRODUCT IDENTIFICATION
# =========================================================

def is_product_title(line):

    text = normalize_key(line)

    return bool(
        re.search(
            r"(تیرآهن|تیر آهن|ipe)\s*[-]?\s*\d{1,2}",
            text,
            re.IGNORECASE
        )
    )


def extract_size(title):

    text = normalize_key(title)

    match = re.search(
        r"(?:تیرآهن|تیر آهن|ipe)\s*[-]?\s*(\d{1,2})",
        text,
        re.IGNORECASE
    )

    if not match:
        return None

    size = int(match.group(1))

    if not 8 <= size <= 60:
        return None

    return str(size)


def is_zob_ahan(text):

    text = normalize_key(text)

    return any(
        name in text
        for name in (
            "ذوب آهن",
            "ذوباهن",
            "اصفهان",
        )
    )


def extract_weight(title):

    text = normalize_number(title)

    match = re.search(
        r"[-–]\s*(\d{2,4})\s*$",
        text
    )

    return match.group(1) if match else None


def extract_price(block):

    text = normalize_number(block)

    if "تماس بگیرید" in text:
        return "تماس بگیرید"

    if "تماس بگیرید" in text.replace(" ", ""):
        return "تماس بگیرید"

    lines = [
        clean_text(line)
        for line in text.splitlines()
        if clean_text(line)
    ]

    candidates = []

    for line in lines:

        if re.search(r"[a-zA-Z]", line):
            continue

        numbers = re.findall(
            r"(?<!\d)\d[\d,٬،.]*",
            line
        )

        for number in numbers:

            number = (
                number.replace(",", "")
                .replace("٬", "")
                .replace("،", "")
                .replace(".", "")
            )

            try:
                price = int(number)
            except ValueError:
                continue

            if price >= 10000:
                candidates.append(price)

    if not candidates:
        return None

    return candidates[-1]


def detect_unit(text):

    text = normalize_key(text)

    if "کیلو" in text:
        return "کیلوگرم"

    if "شاخه" in text:
        return "شاخه"

    return "مشخص نشده"


def detect_delivery(text):

    text = normalize_key(text)

    if "کارخانه" in text:
        return "کارخانه"

    if "تهران" in text:
        return "تهران"

    if "بنگاه" in text:
        return "بنگاه"

    return "مشخص نشده"


# =========================================================
# PARSE PRODUCT BLOCKS
# =========================================================

def parse_product_blocks(page_text, page_number):

    lines = [
        clean_text(line)
        for line in page_text.splitlines()
        if clean_text(line)
    ]

    starts = [
        index
        for index, line in enumerate(lines)
        if is_product_title(line)
    ]

    products = []

    for position, start in enumerate(starts):

        end = (
            starts[position + 1]
            if position + 1 < len(starts)
            else min(start + 12, len(lines))
        )

        block_lines = lines[start:end]

        if not block_lines:
            continue

        title = block_lines[0]

        block = "\n".join(block_lines)

        size = extract_size(title)

        if not size:
            continue

        price = extract_price(block)

        if price is None:
            continue

        weight = extract_weight(title)

        unit = detect_unit(block)

        delivery = detect_delivery(block)

        product = {
            "title": title,
            "size": size,
            "weight": weight,
            "unit": unit,
            "delivery": delivery,
            "price": price,
            "factory": (
                "ذوب آهن اصفهان"
                if is_zob_ahan(block)
                else "سایر کارخانه‌ها"
            ),
            "page": page_number,
            "raw": block,
        }

        products.append(product)

    return products


# =========================================================
# BROWSER SCRAPER
# =========================================================

def scrape_digiahan():

    all_products = []
    seen = set()

    empty_pages = 0

    print("Opening Digiahan with Chromium...")

    with sync_playwright() as playwright:

        browser = playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox"]
        )

        page = browser.new_page(
            locale="fa-IR",
            viewport={
                "width": 1440,
                "height": 1000,
            }
        )

        page.set_default_timeout(TIMEOUT)

        for page_number in range(1, MAX_PAGES + 1):

            url = (
                SOURCE_URL
                + f"#/filters/page/{page_number}"
            )

            print("Loading page:", page_number)

            try:

                page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=TIMEOUT
                )

                try:
                    page.wait_for_load_state(
                        "networkidle",
                        timeout=15000
                    )
                except PlaywrightTimeout:
                    pass

                page.wait_for_timeout(2500)

                page_text = page.locator(
                    "body"
                ).inner_text(timeout=TIMEOUT)

            except Exception as error:

                browser.close()

                raise RuntimeError(
                    f"Page {page_number} could not be read: {error}"
                )

            products = parse_product_blocks(
                page_text,
                page_number
            )

            new_count = 0

            for product in products:

                key = (
                    product["title"],
                    product["price"],
                    product["delivery"],
                    product["unit"],
                )

                if key in seen:
                    continue

                seen.add(key)
                all_products.append(product)
                new_count += 1

            print(
                f"Page {page_number}: "
                f"{len(products)} detected, "
                f"{new_count} new"
            )

            if new_count == 0:
                empty_pages += 1
            else:
                empty_pages = 0

            if empty_pages >= 2:
                break

        browser.close()

    if not all_products:
        raise RuntimeError(
            "No products were extracted. Nothing will be published."
        )

    return all_products


# =========================================================
# VALIDATION
# =========================================================

def validate_products(products):

    if len(products) < 2:
        raise RuntimeError(
            "Too few products detected."
        )

    for product in products:

        if not product.get("title"):
            raise RuntimeError("Product title is missing.")

        if not product.get("size"):
            raise RuntimeError("Product size is missing.")

        if product.get("price") is None:
            raise RuntimeError("Product price is missing.")

        if product["price"] != "تماس بگیرید":

            if not isinstance(product["price"], int):
                raise RuntimeError("Invalid price format.")

            if product["price"] < 10000:
                raise RuntimeError("Invalid price value.")

    titles = [
        product["title"]
        for product in products
    ]

    if len(titles) != len(set(titles)):
        raise RuntimeError(
            "Duplicate product titles detected."
        )

    print("VALIDATION OK")
    print("TOTAL PRODUCTS:", len(products))


# =========================================================
# FONT
# =========================================================

def get_font(size):

    if not os.path.exists(FONT_FILE):

        response = requests.get(
            FONT_URL,
            timeout=30
        )

        response.raise_for_status()

        with open(FONT_FILE, "wb") as file:
            file.write(response.content)

    return ImageFont.truetype(
        FONT_FILE,
        size
    )


# =========================================================
# IMAGE GENERATION
# =========================================================

def create_image(products, group_name, filename):

    if not products:
        raise RuntimeError(
            f"No products for image group: {group_name}"
        )

    width = 1500

    row_height = 105

    header_height = 310

    footer_height = 190

    height = (
        header_height
        + len(products) * row_height
        + footer_height
    )

    if height > 9000:
        raise RuntimeError(
            "Too many rows for one Telegram image."
        )

    image = Image.new(
        "RGB",
        (width, height),
        (16, 29, 43)
    )

    draw = ImageDraw.Draw(image)

    title_font = get_font(48)
    header_font = get_font(27)
    row_font = get_font(25)
    small_font = get_font(22)

    # Main panel

    draw.rounded_rectangle(
        (35, 35, width - 35, height - 35),
        radius=35,
        fill=(244, 247, 250)
    )

    title = (
        "تیرآهن ذوب‌آهن اصفهان"
        if group_name == FACTORY_GROUP
        else "تیرآهن سایر کارخانه‌ها"
    )

    draw.text(
        (width - 100, 95),
        title,
        font=title_font,
        fill=(22, 43, 61),
        anchor="ra",
        direction="rtl"
    )

    draw.text(
        (width - 100, 175),
        "قیمت روز محصولات دیجی‌آهن",
        font=header_font,
        fill=(90, 105, 117),
        anchor="ra",
        direction="rtl"
    )

    now = datetime.now(TEHRAN)

    draw.text(
        (100, 190),
        now.strftime("%Y/%m/%d  %H:%M"),
        font=small_font,
        fill=(90, 105, 117)
    )

    # Table header

    y = 270

    draw.rounded_rectangle(
        (80, y, width - 80, y + 75),
        radius=16,
        fill=(28, 54, 75)
    )

    columns = [
        (width - 120, "نام محصول"),
        (940, "سایز"),
        (700, "وزن"),
        (460, "محل تحویل"),
        (230, "قیمت"),
    ]

    for x, label in columns:

        draw.text(
            (x, y + 21),
            label,
            font=header_font,
            fill=(255, 255, 255),
            anchor="ra",
            direction="rtl"
        )

    y += 95

    # Product rows

    for index, product in enumerate(products):

        if index % 2 == 0:
            row_color = (232, 238, 243)
        else:
            row_color = (250, 251, 252)

        draw.rounded_rectangle(
            (80, y, width - 80, y + 85),
            radius=12,
            fill=row_color
        )

        weight = product["weight"] or "—"

        price = (
            f"{product['price']:,}"
            if isinstance(product["price"], int)
            else product["price"]
        )

        values = [
            (width - 120, product["title"]),
            (940, product["size"]),
            (700, weight),
            (460, product["delivery"]),
            (230, price),
        ]

        for x, value in values:

            draw.text(
                (x, y + 27),
                str(value),
                font=row_font,
                fill=(25, 40, 52),
                anchor="ra",
                direction="rtl"
            )

        y += row_height

    # Footer

    footer_y = height - 135

    draw.line(
        (100, footer_y - 20, width - 100, footer_y - 20),
        fill=(190, 200, 210),
        width=2
    )

    draw.text(
        (width - 100, footer_y + 10),
        "آروند آرون استیل",
        font=header_font,
        fill=(30, 55, 75),
        anchor="ra",
        direction="rtl"
    )

    draw.text(
        (100, footer_y + 15),
        WATERMARK,
        font=small_font,
        fill=(30, 55, 75)
    )

    image.save(
        filename,
        "JPEG",
        quality=92,
        optimize=True
    )

    return filename


# =========================================================
# CAPTION
# =========================================================

def build_caption(products, title):

    now = datetime.now(TEHRAN)

    return (
        f"🏗 <b>{title}</b>\n"
        f"📅 {now.strftime('%Y/%m/%d')} "
        f"⏰ {now.strftime('%H:%M')}\n"
        f"📦 تعداد محصولات: {len(products)}\n\n"
        "منبع قیمت: دیجی‌آهن\n"
        "━━━━━━━━━━━━━━\n"
        "🏭 آروند آرون استیل\n"
        "👤 مدیریت: افشین آورزمانی\n"
        "📞 021-22122239\n"
        "🆔 @arvand_aron_steel"
    )


# =========================================================
# STATE MANAGEMENT
# =========================================================

def load_state():

    os.makedirs(
        os.path.dirname(STATE_FILE) or ".",
        exist_ok=True
    )

    if not os.path.exists(STATE_FILE):
        return {}

    try:

        with open(
            STATE_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            state = json.load(file)

            if isinstance(state, dict):
                return state

    except Exception:
        pass

    return {}


def save_state(state):

    os.makedirs(
        os.path.dirname(STATE_FILE) or ".",
        exist_ok=True
    )

    temporary = STATE_FILE + ".tmp"

    with open(
        temporary,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            state,
            file,
            ensure_ascii=False,
            indent=2
        )

    os.replace(
        temporary,
        STATE_FILE
    )


# =========================================================
# TELEGRAM
# =========================================================

def send_photo(filename, caption):

    if not TOKEN or not CHANNEL:
        raise RuntimeError(
            "BOT_TOKEN or CHANNEL_ID is missing."
        )

    url = (
        f"https://api.telegram.org/"
        f"bot{TOKEN}/sendPhoto"
    )

    with open(filename, "rb") as photo:

        response = requests.post(
            url,
            data={
                "chat_id": CHANNEL,
                "caption": caption,
                "parse_mode": "HTML",
            },
            files={
                "photo": photo
            },
            timeout=90
        )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            f"Telegram rejected message: {result}"
        )

    return result


# =========================================================
# WORKING DAY
# =========================================================

def check_working_day(now):

    if now.weekday() == 4:
        print("Friday: publication disabled.")
        return False

    try:

        holiday = is_non_working_day(now.date())

    except Exception as error:

        raise RuntimeError(
            f"Holiday verification failed: {error}"
        )

    if holiday:

        try:
            name = get_holiday_name(now.date())
        except Exception:
            name = "تعطیل رسمی"

        print("HOLIDAY:", name)

        return False

    return True


# =========================================================
# MAIN
# =========================================================

def main():

    now = datetime.now(TEHRAN)

    print("=" * 50)
    print("DIGIAHAN IPE PRICE BOT")
    print("IRAN TIME:", now.strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 50)

    if not TOKEN or not CHANNEL:
        raise RuntimeError(
            "Telegram environment variables are missing."
        )

    if not check_working_day(now):
        print("Non-working day. No publication.")
        return

    if now.hour != PUBLISH_HOUR or now.minute > 9:
        print("Outside publication window. No publication.")
        return

    state = load_state()

    today = now.strftime("%Y-%m-%d")

    if state.get("date") != today:
        state = {
            "date": today,
            "zob": False,
            "other": False,
        }

    if state.get("zob") and state.get("other"):
        print("Both posts have already been sent today.")
        return

    # 1. Scrape

    products = scrape_digiahan()

    # 2. Validate

    validate_products(products)

    # 3. Split

    zob_products = [
        item for item in products
        if is_zob_ahan(item["raw"])
    ]

    other_products = [
        item for item in products
        if not is_zob_ahan(item["raw"])
    ]

    if not zob_products:
        raise RuntimeError(
            "No Zob Ahan products detected. No publication."
        )

    if not other_products:
        raise RuntimeError(
            "No other-factory products detected. No publication."
        )

    # 4. Prepare posts

    jobs = [
        (
            "zob",
            zob_products,
            "تیرآهن ذوب‌آهن اصفهان",
            "ipe_zob.jpg",
            FACTORY_GROUP,
        ),
        (
            "other",
            other_products,
            "تیرآهن سایر کارخانه‌ها",
            "ipe_other.jpg",
            OTHER_GROUP,
        ),
    ]

    for key, group_products, title, filename, group in jobs:

        if state.get(key):
            print(f"{key}: already sent; skipping.")
            continue

        # Final checks before each send

        current = datetime.now(TEHRAN)

        if not check_working_day(current):
            raise RuntimeError(
                "Working-day check failed before sending."
            )

        if current.hour != PUBLISH_HOUR or current.minute > 9:
            raise RuntimeError(
                "Publication time window passed."
            )

        # Create image

        create_image(
            group_products,
            group,
            filename
        )

        caption = build_caption(
            group_products,
            title
        )

        # Send

        print("Sending:", key)

        send_photo(
            filename,
            caption
        )

        # Save immediately after successful send

        state[key] = True
        state["date"] = today

        save_state(state)

        print("SUCCESS:", key)

    print("=" * 50)
    print("IPE PUBLICATION COMPLETED")
    print("=" * 50)


if __name__ == "__main__":

    try:
        main()

    except Exception as error:

        print("=" * 50)
        print("IPE BOT ERROR")
        print(type(error).__name__, str(error))
        print("NO FURTHER POSTS WILL BE SENT")
        print("=" * 50)

        sys.exit(1)
