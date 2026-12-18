
import os
import re
import json
import html
import random
import requests
import feedparser

from bs4 import BeautifulSoup
from urllib.parse import quote_plus
from datetime import datetime, timezone

# =========================================================
# تنظیمات اصلی
# =========================================================

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")

TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"

HISTORY_FILE = "news_history.json"

MAX_POSTS_PER_RUN = 1
MAX_FEED_ITEMS = 35
MIN_NEWS_SCORE = 70

COMPANY_FOOTER = """
━━━━━━━━━━━━━━
🏭 آروند استیل
👤 مدیریت: افشین آورزمانی
📞 021-22122239
🆔 @arvand_aron_steel
"""

# =========================================================
# منابع خبری قبلی
# =========================================================

FEEDS = [
    {
        "name": "فولادبان",
        "url": "https://fouladban.com/feed/"
    },
    {
        "name": "اقتصادنیوز",
        "url": "https://www.eghtesadnews.com/rss"
    },
    {
        "name": "تجارت‌نیوز",
        "url": "https://tejaratnews.com/feed/"
    },
    {
        "name": "اکوایران",
        "url": "https://ecoiran.com/rss"
    }
]

# =========================================================
# جست‌وجوی اخبار ویژه ایران در Google News RSS
# =========================================================

GOOGLE_NEWS_QUERIES = [
    {
        "name": "اخبار تعطیلی ادارات و دولت",
        "query": '(تعطیلی ادارات OR تعطیلی دولت OR دورکاری کارکنان) ایران'
    },
    {
        "name": "اخبار تعطیلی بانک‌ها",
        "query": '(تعطیلی بانک‌ها OR شعب کشیک OR فعالیت بانک‌ها) ایران'
    },
    {
        "name": "اخبار برق شهرک‌های صنعتی",
        "query": '(قطع برق OR خاموشی OR محدودیت برق) (شهرک صنعتی OR صنایع OR کارخانه)'
    },
    {
        "name": "اخبار گاز صنایع",
        "query": '(قطع گاز OR محدودیت گاز) (صنایع OR شهرک صنعتی OR فولاد)'
    },
    {
        "name": "اخبار محدودیت تولید",
        "query": '(محدودیت تولید OR توقف تولید OR کاهش تولید) فولاد ایران'
    },
    {
        "name": "اخبار انرژی و صنایع",
        "query": '(قطعی برق صنایع OR برق فولادسازان OR محدودیت انرژی صنایع) ایران'
    },
    {
        "name": "اخبار اقتصادی ایران",
        "query": '(دلار OR ارز OR طلا OR تورم OR بانک مرکزی) اقتصاد ایران'
    }
]

def google_news_url(query):
    encoded = quote_plus(query)
    return (
        "https://news.google.com/rss/search?q="
        + encoded
        + "&hl=fa&gl=IR&ceid=IR:fa"
    )

for item in GOOGLE_NEWS_QUERIES:
    FEEDS.append({
        "name": item["name"],
        "url": google_news_url(item["query"])
    })

# =========================================================
# کلمات کلیدی تعطیلی و اطلاعیه‌های عمومی
# =========================================================

PUBLIC_ALERT_KEYWORDS = [
    "تعطیلی ادارات",
    "تعطیلی اداره ها",
    "تعطیلی دستگاه های اجرایی",
    "تعطیلی دستگاه‌های اجرایی",
    "تعطیلی دولت",
    "تعطیلی سراسری",
    "تعطیلی استان",
    "تعطیلی تهران",
    "تعطیلی بانک",
    "تعطیلی بانک ها",
    "تعطیلی بانک‌ها",
    "شعب کشیک",
    "شعبه کشیک",
    "فعالیت شعب بانک",
    "فعالیت بانک ها",
    "فعالیت بانک‌ها",
    "ساعت کاری بانک",
    "ساعت کاری ادارات",
    "تغییر ساعت کاری ادارات",
    "دورکاری کارکنان",
    "دورکاری کارمندان",
    "کاهش ساعت کاری",
    "تعطیلی پنجشنبه",
    "تعطیلی شنبه",
    "تعطیلی مدارس",
    "تعطیلی دانشگاه",
    "کارگروه اضطرار",
    "کارگروه شرایط اضطرار",
    "کمیته اضطرار",
    "استانداری اعلام کرد",
    "استانداری",
    "هیئت دولت",
    "هیات دولت"
]

# =========================================================
# برق و گاز شهرک‌های صنعتی
# =========================================================

INDUSTRIAL_ENERGY_KEYWORDS = [
    "قطع برق شهرک صنعتی",
    "قطعی برق شهرک صنعتی",
    "خاموشی شهرک صنعتی",
    "برق شهرک های صنعتی",
    "برق شهرک‌های صنعتی",
    "قطع برق صنایع",
    "قطعی برق صنایع",
    "محدودیت برق صنایع",
    "خاموشی صنایع",
    "قطع برق کارخانه",
    "قطعی برق کارخانه",
    "قطع برق فولاد",
    "برق فولادسازان",
    "محدودیت برق فولاد",
    "برنامه خاموشی صنایع",
    "برنامه قطعی برق صنایع",
    "زمان بندی قطعی برق",
    "زمان‌بندی قطعی برق",
    "سهمیه برق صنایع",
    "محدودیت مصرف برق",
    "مدیریت مصرف برق صنایع",
    "توقف فعالیت صنایع",
    "توقف فعالیت کارخانه",
    "قطع گاز صنایع",
    "قطعی گاز صنایع",
    "محدودیت گاز صنایع",
    "قطع گاز فولاد",
    "محدودیت گاز فولاد",
    "گاز شهرک صنعتی",
    "محدودیت انرژی صنایع",
    "ناترازی برق",
    "ناترازی گاز",
    "رفع محدودیت برق صنایع",
    "وصل برق صنایع",
    "برق صنایع وصل شد"
]

# =========================================================
# فولاد و بازار آهن
# =========================================================

STEEL_KEYWORDS = [
    "فولاد",
    "بازار فولاد",
    "قیمت فولاد",
    "آهن",
    "بازار آهن",
    "قیمت آهن",
    "میلگرد",
    "قیمت میلگرد",
    "تیرآهن",
    "شمش",
    "شمش فولادی",
    "سنگ آهن",
    "آهن اسفنجی",
    "گندله",
    "کنسانتره",
    "ورق فولادی",
    "ورق گرم",
    "ورق سرد",
    "نبشی",
    "ناودانی",
    "بورس کالا",
    "عرضه فولاد",
    "عرضه شمش",
    "عرضه میلگرد",
    "زنجیره فولاد",
    "فولادسازان",
    "تولید فولاد",
    "صادرات فولاد",
    "واردات فولاد",
    "کارخانه فولاد"
]

# =========================================================
# ارز و اقتصاد
# =========================================================

CURRENCY_KEYWORDS = [
    "دلار",
    "قیمت دلار",
    "نرخ دلار",
    "دلار آزاد",
    "بازار ارز",
    "نرخ ارز",
    "قیمت ارز",
    "مرکز مبادله",
    "ارزش ریال",
    "بانک مرکزی",
    "نرخ بهره",
    "تورم",
    "نقدینگی",
    "بودجه",
    "مالیات",
    "سیاست پولی",
    "بورس تهران"
]

# =========================================================
# طلا و سوخت
# =========================================================

GOLD_KEYWORDS = [
    "طلا",
    "قیمت طلا",
    "طلای ۱۸ عیار",
    "طلای 18 عیار",
    "طلای آبشده",
    "سکه",
    "اونس جهانی",
    "اونس طلا",
    "قیمت جهانی طلا"
]

FUEL_KEYWORDS = [
    "بنزین",
    "قیمت بنزین",
    "سهمیه بنزین",
    "کارت سوخت",
    "گازوئیل",
    "سهمیه سوخت",
    "قیمت سوخت",
    "جایگاه سوخت"
]

# =========================================================
# اخبار مهم ایران و آمریکا
# =========================================================

WAR_KEYWORDS = [
    "ایران و آمریکا",
    "جنگ ایران و آمریکا",
    "درگیری ایران و آمریکا",
    "حمله آمریکا به ایران",
    "حمله ایران به آمریکا",
    "تنش ایران و آمریکا",
    "مذاکرات ایران و آمریکا",
    "تحریم ایران",
    "تحریم‌های آمریکا",
    "تنگه هرمز",
    "خلیج فارس",
    "آتش بس ایران",
    "آتش‌بس ایران"
]

# =========================================================
# رویدادهای مهم
# =========================================================

MAJOR_EVENT_KEYWORDS = [
    "جهش",
    "سقوط",
    "شوک",
    "رکورد",
    "رکوردشکنی",
    "افزایش شدید",
    "کاهش شدید",
    "افزایش چشمگیر",
    "کاهش چشمگیر",
    "تصمیم جدید",
    "تصمیم مهم",
    "مصوبه جدید",
    "ابلاغ شد",
    "ابلاغیه",
    "تصویب شد",
    "ممنوع شد",
    "اعلام شد",
    "اعلام کرد",
    "قطع برق",
    "قطعی برق",
    "قطع گاز",
    "تعطیل شد",
    "تعطیلی",
    "محدودیت شدید",
    "توقف تولید",
    "کاهش تولید",
    "افزایش تولید",
    "محدودیت صادرات",
    "ممنوعیت صادرات"
]

# =========================================================
# اخبار ضعیف و تحلیلی
# =========================================================

WEAK_NEWS_KEYWORDS = [
    "پیش بینی",
    "پیش‌بینی",
    "کارشناس گفت",
    "کارشناسان گفتند",
    "ممکن است",
    "احتمالا",
    "احتمالاً",
    "تحلیل بازار",
    "بررسی بازار",
    "آخرین قیمت",
    "قیمت امروز",
    "قیمت لحظه ای",
    "قیمت لحظه‌ای",
    "گزارش بازار",
    "معاملات امروز"
]

# =========================================================
# تاریخچه
# =========================================================

def load_history():
    if not os.path.exists(HISTORY_FILE):
        return []

    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        return data if isinstance(data, list) else []

    except Exception as error:
        print("History load error:", error)
        return []


def save_history(history):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as file:
            json.dump(
                history[-500:],
                file,
                ensure_ascii=False,
                indent=2
            )
    except Exception as error:
        print("History save error:", error)


history = load_history()

# =========================================================
# پاک‌سازی و نرمال‌سازی
# =========================================================

def clean_text(text):
    text = BeautifulSoup(
        html.unescape(text or ""),
        "html.parser"
    ).get_text(" ", strip=True)

    text = re.sub(r"\s+", " ", text)

    return text.strip()


def normalize_text(text):
    text = clean_text(text).lower()

    replacements = {
        "‌": " ",
        "ي": "ی",
        "ك": "ک",
        "ۀ": "ه",
        "ة": "ه"
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    return re.sub(r"\s+", " ", text).strip()


def contains_keyword(text, keyword):
    text = normalize_text(text)
    keyword = normalize_text(keyword)

    if not keyword:
        return False

    if " " in keyword:
        return keyword in text

    return re.search(
        rf"(?<!\w){re.escape(keyword)}(?!\w)",
        text
    ) is not None


def find_hits(text, keywords):
    return [
        keyword
        for keyword in keywords
        if contains_keyword(text, keyword)
    ]


# =========================================================
# تشخیص فارسی
# =========================================================

def is_persian_text(text):
    persian = len(re.findall(r"[\u0600-\u06FF]", text or ""))
    latin = len(re.findall(r"[A-Za-z]", text or ""))

    return persian >= latin


# =========================================================
# دسته‌بندی اخبار
# =========================================================

def detect_categories(title, description):
    text = normalize_text(title + " " + description)

    public_hits = find_hits(text, PUBLIC_ALERT_KEYWORDS)
    industrial_hits = find_hits(text, INDUSTRIAL_ENERGY_KEYWORDS)
    steel_hits = find_hits(text, STEEL_KEYWORDS)
    currency_hits = find_hits(text, CURRENCY_KEYWORDS)
    gold_hits = find_hits(text, GOLD_KEYWORDS)
    fuel_hits = find_hits(text, FUEL_KEYWORDS)
    war_hits = find_hits(text, WAR_KEYWORDS)
    major_hits = find_hits(text, MAJOR_EVENT_KEYWORDS)
    weak_hits = find_hits(text, WEAK_NEWS_KEYWORDS)

    categories = []

    if public_hits:
        categories.append("تعطیلی و اطلاعیه عمومی")

    if industrial_hits:
        categories.append("برق و گاز صنایع")

    if steel_hits:
        categories.append("فولاد و بازار آهن")

    if currency_hits:
        categories.append("ارز و اقتصاد")

    if gold_hits:
        categories.append("طلا")

    if fuel_hits:
        categories.append("سوخت و انرژی")

    if war_hits:
        categories.append("تحولات سیاسی و منطقه‌ای")

    return {
        "categories": categories,
        "public_hits": public_hits,
        "industrial_hits": industrial_hits,
        "steel_hits": steel_hits,
        "currency_hits": currency_hits,
        "gold_hits": gold_hits,
        "fuel_hits": fuel_hits,
        "war_hits": war_hits,
        "major_hits": major_hits,
        "weak_hits": weak_hits
    }


# =========================================================
# امتیازدهی خبر
# =========================================================

def score_news(title, description, source):
    analysis = detect_categories(title, description)

    text = normalize_text(title + " " + description)

    score = 0

    public_hits = analysis["public_hits"]
    industrial_hits = analysis["industrial_hits"]
    steel_hits = analysis["steel_hits"]
    currency_hits = analysis["currency_hits"]
    gold_hits = analysis["gold_hits"]
    fuel_hits = analysis["fuel_hits"]
    war_hits = analysis["war_hits"]
    major_hits = analysis["major_hits"]
    weak_hits = analysis["weak_hits"]

    # خبرهای تحلیلی معمولی
    if weak_hits:
        score -= 20

    # تعطیلی دولت و بانک‌ها
    if public_hits:
        score += 85

    # برق و گاز شهرک‌های صنعتی
    if industrial_hits:
        score += 90

    # فولاد
    if steel_hits:
        score += 35

    if steel_hits and major_hits:
        score += 25

    # ارز
    if currency_hits:
        score += 20

    if currency_hits and major_hits:
        score += 25

    # طلا
    if gold_hits:
        score += 20

    # سوخت
    if fuel_hits:
        score += 20

    if fuel_hits and major_hits:
        score += 25

    # تحولات ایران و آمریکا
    if war_hits:
        score += 50

    if war_hits and major_hits:
        score += 25

    # اتفاق مهم
    if major_hits:
        score += 15

    # ترکیب برق صنایع و فولاد
    if industrial_hits and steel_hits:
        score += 35

    # اولویت منبع
    source_bonus = {
        "فولادبان": 15,
        "اقتصادنیوز": 10,
        "تجارت‌نیوز": 8,
        "اکوایران": 8
    }

    score += source_bonus.get(source, 0)

    # خبر باید حداقل یک موضوع مرتبط داشته باشد
    if not (
        public_hits
        or industrial_hits
        or steel_hits
        or currency_hits
        or gold_hits
        or fuel_hits
        or war_hits
    ):
        score = 0

    return {
        "score": score,
        **analysis
    }


# =========================================================
# تشخیص خبرهای تأییدنشده و شایعه
# =========================================================

UNCONFIRMED_KEYWORDS = [
    "شایعه شده",
    "شنیده ها حاکی",
    "شنیده‌ها حاکی",
    "احتمال تعطیلی",
    "احتمال دارد تعطیل",
    "هنوز تأیید نشده",
    "هنوز تایید نشده",
    "تکذیب شد",
    "خبر جعلی"
]


def is_unconfirmed(text):
    return bool(find_hits(text, UNCONFIRMED_KEYWORDS))


# =========================================================
# شناسه و جلوگیری از تکرار
# =========================================================

def make_news_id(title, link):
    if link:
        return "url:" + link.strip().lower()

    return "title:" + normalize_text(title)


def is_duplicate_title(title, history):
    new_words = set(normalize_text(title).split())

    if len(new_words) < 5:
        return False

    for old_id in history[-300:]:
        if not isinstance(old_id, str):
            continue

        if not old_id.startswith("title:"):
            continue

        old_words = set(old_id[6:].split())

        if not old_words:
            continue

        common = len(new_words & old_words)

        similarity = common / max(len(new_words), len(old_words))

        if similarity >= 0.70:
            return True

    return False


# =========================================================
# دریافت منبع اصلی خبر
# =========================================================

def get_item_source(item, feed_name):
    source = item.get("source", {})

    if isinstance(source, dict):
        source_name = source.get("title", "")
        if source_name:
            return clean_text(source_name)

    return feed_name


# =========================================================
# دریافت اخبار
# =========================================================

def get_news():
    results = []

    session = requests.Session()

    session.headers.update({
        "User-Agent": "Mozilla/5.0 ArvandSteelNewsBot/1.0"
    })

    for feed_info in FEEDS:

        print("Checking:", feed_info["name"])

        try:
            response = session.get(
                feed_info["url"],
                timeout=25
            )

            response.raise_for_status()

            feed = feedparser.parse(response.content)

            if not feed.entries:
                print("No entries:", feed_info["name"])
                continue

            for item in feed.entries[:MAX_FEED_ITEMS]:

                title = clean_text(item.get("title", ""))
                description = clean_text(item.get("summary", ""))
                link = item.get("link", "")

                if not title:
                    continue

                combined_text = title + " " + description

                # حذف خبرهای آشکارا تکذیب‌شده یا شایعه
                if is_unconfirmed(combined_text):
                    print("UNCONFIRMED:", title)
                    continue

                analysis = score_news(
                    title,
                    description,
                    feed_info["name"]
                )

                print(
                    "NEWS SCORE:",
                    analysis["score"],
                    "|",
                    feed_info["name"],
                    "|",
                    title
                )

                if analysis["score"] < MIN_NEWS_SCORE:
                    continue

                news_id = make_news_id(title, link)

                if news_id in history:
                    print("DUPLICATE URL:", title)
                    continue

                if is_duplicate_title(title, history):
                    print("DUPLICATE TITLE:", title)
                    continue

                # خبرهای مهم عملیاتی در اولویت بالاتر
                priority = 0

                if analysis["industrial_hits"]:
                    priority += 200

                if analysis["public_hits"]:
                    priority += 180

                if analysis["steel_hits"]:
                    priority += 30

                priority += analysis["score"]

                results.append({
                    "source": get_item_source(item, feed_info["name"]),
                    "feed": feed_info["name"],
                    "title": title,
                    "description": description,
                    "link": link,
                    "id": news_id,
                    "score": analysis["score"],
                    "priority": priority,
                    "categories": analysis["categories"],
                    "industrial": bool(analysis["industrial_hits"]),
                    "public_alert": bool(analysis["public_hits"]),
                    "steel": bool(analysis["steel_hits"])
                })

        except Exception as error:
            print(
                f"Feed error {feed_info['name']}: {error}"
            )

    # اولویت خبرهای عملیاتی و تعطیلی
    results.sort(
        key=lambda item: (
            item["priority"],
            item["score"]
        ),
        reverse=True
    )

    return results


# =========================================================
# ترجمه تیتر انگلیسی
# =========================================================

def translate_title(title):
    title = clean_text(title)

    if is_persian_text(title):
        return title

    try:
        url = (
            "https://translate.googleapis.com/"
            "translate_a/single"
            "?client=gtx&sl=auto&tl=fa&dt=t&q="
            + quote_plus(title)
        )

        response = requests.get(url, timeout=20)

        if response.status_code != 200:
            return title

        data = response.json()

        translated = "".join(
            part[0]
            for part in data[0]
            if part and part[0]
        )

        return clean_text(translated) or title

    except Exception as error:
        print("Translation error:", error)
        return title


# =========================================================
# تحلیل اثر خبر بر بازار فولاد
# =========================================================

def impact_analysis(news):

    # خبر تعطیلی و محدودیت صنعتی
    if news["industrial"]:

        return (
            "⚡ اثر احتمالی بر بازار فولاد:\n"
            "محدودیت انرژی می‌تواند تولید، عرضه و "
            "برنامه فعالیت کارخانه‌ها را تحت تأثیر قرار دهد."
        )

    if news["public_alert"]:

        return (
            "🏛 اثر احتمالی بر فعالیت اقتصادی:\n"
            "این تصمیم می‌تواند بر فعالیت ادارات، "
            "بانک‌ها و روند خدمات اقتصادی اثر بگذارد."
        )

    text = normalize_text(
        news["title"] + " " + news["description"]
    )

    positive_words = [
        "افزایش قیمت",
        "افزایش تقاضا",
        "کاهش تولید",
        "کاهش عرضه",
        "رشد قیمت",
        "جهش دلار",
        "تحریم",
        "تشدید تنش",
        "price rise",
        "production cut",
        "supply cut"
    ]

    negative_words = [
        "کاهش قیمت",
        "کاهش تقاضا",
        "افزایش تولید",
        "مازاد عرضه",
        "افت قیمت",
        "سقوط دلار",
        "آتش بس",
        "آتش‌بس",
        "price fall",
        "oversupply"
    ]

    positive = any(
        contains_keyword(text, word)
        for word in positive_words
    )

    negative = any(
        contains_keyword(text, word)
        for word in negative_words
    )

    if positive and not negative:
        return (
            "🟢 اثر احتمالی بر بازار فولاد:\n"
            "عوامل این خبر می‌توانند فشار افزایشی ایجاد کنند."
        )

    if negative and not positive:
        return (
            "🔴 اثر احتمالی بر بازار فولاد:\n"
            "عوامل این خبر می‌توانند فشار کاهشی ایجاد کنند."
        )

    return (
        "🟡 اثر احتمالی بر بازار فولاد:\n"
        "اثر مشخص و مستقیمی از این خبر قابل نتیجه‌گیری نیست."
    )


# =========================================================
# جستجوی عکس
# =========================================================

def make_image_query(news):

    text = normalize_text(
        news["title"] + " " + news["description"]
    )

    if news["industrial"]:
        if contains_keyword(text, "گاز"):
            return "industrial gas factory power plant"

        return "industrial factory electricity power lines"

    if news["public_alert"]:
        return "Iran government office bank building"

    if contains_keyword(text, "سنگ آهن"):
        return "iron ore mining"

    if contains_keyword(text, "میلگرد"):
        return "steel rebar construction"

    if contains_keyword(text, "شمش"):
        return "steel billet factory"

    if news["steel"]:
        return "steel factory steel industry"

    if contains_keyword(text, "دلار"):
        return "currency dollar financial market"

    if contains_keyword(text, "طلا"):
        return "gold bars gold market"

    if contains_keyword(text, "بنزین"):
        return "gas station fuel"

    return "Iran economy financial market"


# =========================================================
# دریافت عکس از Pexels
# =========================================================

def get_image(query):

    if not PEXELS_API_KEY:
        print("Pexels API key not configured.")
        return None

    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            headers={
                "Authorization": PEXELS_API_KEY
            },
            params={
                "query": query,
                "per_page": 20,
                "orientation": "landscape"
            },
            timeout=20
        )

        if response.status_code != 200:
            print("Pexels status:", response.status_code)
            return None

        photos = response.json().get("photos", [])

        if not photos:
            return None

        photo = random.choice(photos)

        return photo.get("src", {}).get("large")

    except Exception as error:
        print("Pexels error:", error)
        return None


# =========================================================
# ساخت متن خبر
# =========================================================

def make_post(news):

    original_title = news["title"]
    translated = translate_title(original_title)

    if news["industrial"]:
        heading = "⚡ خبر فوری انرژی و صنایع"

    elif news["public_alert"]:
        heading = "🏛 اطلاعیه مهم اقتصادی و اداری"

    elif news["steel"]:
        heading = "🏭 خبر مهم بازار آهن و فولاد"

    else:
        heading = "📰 خبر اقتصادی و بازار"

    post = f"""
{heading}

📰 منبع انتشار:
{news["source"]}

🔹 خبر:
{original_title}
"""

    if not is_persian_text(original_title):
        post += f"""
🇮🇷 ترجمه:
{translated}
"""

    post += f"""
📌 دسته‌بندی:
{"، ".join(news["categories"])}

{impact_analysis(news)}

🔗 لینک خبر:
{news["link"] if news["link"] else "لینک در دسترس نیست"}

"""

    post += COMPANY_FOOTER

    return post.strip()


# =========================================================
# ارسال پیام تلگرام
# =========================================================

def send_message(text):

    try:
        response = requests.post(
            f"{TELEGRAM_URL}/sendMessage",
            data={
                "chat_id": CHANNEL_ID,
                "text": text,
                "disable_web_page_preview": True
            },
            timeout=30
        )

        print(
            "Telegram:",
            response.status_code,
            response.text[:500]
        )

        return response.ok

    except Exception as error:
        print("Telegram error:", error)
        return False


# =========================================================
# ارسال عکس تلگرام
# =========================================================

def send_photo(image_url, caption):

    try:
        response = requests.post(
            f"{TELEGRAM_URL}/sendPhoto",
            data={
                "chat_id": CHANNEL_ID,
                "photo": image_url,
                "caption": caption
            },
            timeout=40
        )

        print(
            "Telegram photo:",
            response.status_code,
            response.text[:500]
        )

        return response.ok

    except Exception as error:
        print("Telegram photo error:", error)
        return False


# =========================================================
# اجرای اصلی
# =========================================================

def main():

    print("========================================")
    print("ARVAND STEEL NEWS BOT")
    print("SPECIAL INDUSTRIAL ALERT MODE")
    print("========================================")

    print("Current UTC:", datetime.now(timezone.utc).isoformat())

    news_items = get_news()

    print("Qualified news:", len(news_items))

    if not news_items:
        print("No sufficiently important news.")
        print("Nothing will be posted.")
        return

    # فقط مهم‌ترین خبر
    news_items = news_items[:MAX_POSTS_PER_RUN]

    for news in news_items:

        print("Processing:", news["score"])
        print("Priority:", news["priority"])
        print("Title:", news["title"])

        post = make_post(news)

        image_query = make_image_query(news)

        print("Image search:", image_query)

        image_url = get_image(image_query)

        if image_url:
            success = send_photo(image_url, post)
        else:
            success = send_message(post)

        if success:

            history.append(news["id"])

            history.append(
                "title:" + normalize_text(news["title"])
            )

            save_history(history)

            print("POSTED:", news["title"])

        else:
            print("FAILED:", news["title"])

    print("========================================")
    print("Bot finished.")
    print("========================================")


if __name__ == "__main__":
    main()
