
import os
import random
import json
import requests
from datetime import datetime, time
from zoneinfo import ZoneInfo

# =========================================================
# تنظیمات اصلی
# =========================================================

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")

TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}"
HISTORY_FILE = "calendar_history.json"

TEHRAN = ZoneInfo("Asia/Tehran")

START_TIME = time(8, 0)
END_TIME = time(9, 0)

# تعطیلات رسمی شمسی را با فرمت YYYY/MM/DD وارد کن
# نمونه: "1405/01/01,1405/01/02"
IRAN_HOLIDAYS = set(
    item.strip()
    for item in os.environ.get("IRAN_HOLIDAYS", "").split(",")
    if item.strip()
)

# =========================================================
# تبدیل تاریخ میلادی به شمسی
# =========================================================

def gregorian_to_jalali(gy, gm, gd):
    g_days_in_month = [
        31, 28, 31, 30, 31, 30,
        31, 31, 30, 31, 30, 31
    ]

    j_days_in_month = [
        31, 31, 31, 31, 31, 31,
        30, 30, 30, 30, 30, 29
    ]

    gy2 = gy - 1600
    gm2 = gm - 1
    gd2 = gd - 1

    g_day_no = (
        365 * gy2
        + (gy2 + 3) // 4
        - (gy2 + 99) // 100
        + (gy2 + 399) // 400
    )

    for i in range(gm2):
        g_day_no += g_days_in_month[i]

    if gm2 > 1 and (
        gy % 4 == 0
        and (gy % 100 != 0 or gy % 400 == 0)
    ):
        g_day_no += 1

    g_day_no += gd2

    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053

    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461

    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365

    i = 0

    while i < 11 and j_day_no >= j_days_in_month[i]:
        j_day_no -= j_days_in_month[i]
        i += 1

    return jy, i + 1, j_day_no + 1


# =========================================================
# جملات انگیزشی
# =========================================================

MOTIVATIONAL_QUOTES = [
    "هر روز یک فرصت تازه برای بهتر شدن است. 🌱",
    "آرام قدم بردار، اما هیچ‌وقت متوقف نشو. 💪",
    "موفقیت نتیجه قدم‌های کوچک اما مداوم است. 🚀",
    "به خودت اعتماد کن؛ مسیرهای بزرگ از قدم‌های کوچک شروع می‌شوند. ✨",
    "امروز را بساز؛ فردا نتیجه انتخاب‌های امروز توست. 🌟",
    "سختی‌ها موقتی‌اند، اما قدرتی که از آن‌ها می‌سازی ماندگار است. 💙",
    "گاهی فقط باید ادامه بدهی؛ حتی وقتی مسیر سخت است. 🏆",
    "هر صبح یعنی یک شروع دوباره. از امروزت بهترین استفاده را ببر. ☀️",
    "هیچ تلاشی که با امید و پشتکار انجام شود، بی‌نتیجه نمی‌ماند. 💪",
    "قدم بعدی را بردار؛ لازم نیست تمام مسیر را از همین حالا ببینی. 🌱"
]

WEEKDAYS = {
    "Saturday": "شنبه",
    "Sunday": "یکشنبه",
    "Monday": "دوشنبه",
    "Tuesday": "سه‌شنبه",
    "Wednesday": "چهارشنبه",
    "Thursday": "پنجشنبه",
    "Friday": "جمعه"
}


# =========================================================
# مدیریت تاریخچه
# =========================================================

def load_history():
    try:
        if not os.path.exists(HISTORY_FILE):
            return {}

        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        return data if isinstance(data, dict) else {}

    except Exception as e:
        print("History read error:", e)
        return {}


def save_history(history):
    try:
        temp_file = HISTORY_FILE + ".tmp"

        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(history, f, ensure_ascii=False, indent=2)

        os.replace(temp_file, HISTORY_FILE)

        return True

    except Exception as e:
        print("History save error:", e)
        return False


def already_sent(jalali_date):
    history = load_history()

    if history.get("last_sent_date") == jalali_date:
        print("Calendar already sent:", jalali_date)
        return True

    return False


# =========================================================
# دریافت عکس
# =========================================================

def get_image():

    if not PEXELS_API_KEY:
        print("PEXELS_API_KEY not found")
        return None

    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": PEXELS_API_KEY},
            params={
                "query": "business success motivation",
                "per_page": 20,
                "orientation": "landscape"
            },
            timeout=30
        )

        if response.status_code != 200:
            print("Pexels error:", response.status_code)
            return None

        photos = response.json().get("photos", [])

        if not photos:
            return None

        photo = random.choice(photos)

        return photo.get("src", {}).get("large")

    except Exception as e:
        print("Pexels error:", e)
        return None


# =========================================================
# ارسال تلگرام
# =========================================================

def send_calendar(image_url, message):

    try:
        if image_url:
            response = requests.post(
                f"{TELEGRAM_URL}/sendPhoto",
                data={
                    "chat_id": CHANNEL_ID,
                    "photo": image_url,
                    "caption": message,
                    "parse_mode": "HTML"
                },
                timeout=40
            )
        else:
            response = requests.post(
                f"{TELEGRAM_URL}/sendMessage",
                data={
                    "chat_id": CHANNEL_ID,
                    "text": message,
                    "parse_mode": "HTML"
                },
                timeout=30
            )

        print("Telegram:", response.status_code)
        print(response.text)

        if not response.ok:
            return False

        return response.json().get("ok", False)

    except Exception as e:
        print("Telegram error:", e)
        return False


# =========================================================
# اجرای اصلی
# =========================================================

def main():

    print("======================================")
    print("Starting Daily Calendar")
    print("======================================")

    iran_time = datetime.now(TEHRAN)

    print("Tehran time:", iran_time.isoformat())

    # -----------------------------------------------------
    # کنترل ساعت انتشار
    # -----------------------------------------------------

    current_time = iran_time.time().replace(tzinfo=None)

    if not (START_TIME <= current_time < END_TIME):

        print("OUTSIDE ALLOWED POSTING WINDOW")
        print("Allowed time: 08:00 to 09:00 Tehran")
        print("No message will be sent.")

        return

    print("Posting window confirmed.")

    # -----------------------------------------------------
    # تاریخ شمسی
    # -----------------------------------------------------

    jy, jm, jd = gregorian_to_jalali(
        iran_time.year,
        iran_time.month,
        iran_time.day
    )

    jalali_date = f"{jy:04d}/{jm:02d}/{jd:02d}"

    print("Iran date:", jalali_date)

    # -----------------------------------------------------
    # جلوگیری از ارسال جمعه
    # -----------------------------------------------------

    weekday = iran_time.strftime("%A")
    weekday_fa = WEEKDAYS.get(weekday, weekday)

    if weekday == "Friday":

        print("Friday detected.")
        print("No calendar will be published.")

        return

    # -----------------------------------------------------
    # جلوگیری از ارسال تعطیلات رسمی
    # -----------------------------------------------------

    if jalali_date in IRAN_HOLIDAYS:

        print("Official holiday detected:", jalali_date)
        print("No calendar will be published.")

        return

    # -----------------------------------------------------
    # جلوگیری از ارسال تکراری
    # -----------------------------------------------------

    if already_sent(jalali_date):

        print("Duplicate calendar detected.")
        return

    # -----------------------------------------------------
    # ساخت متن
    # -----------------------------------------------------

    quote = random.choice(MOTIVATIONAL_QUOTES)

    message = f"""
📅 <b>تقویم روز</b>
🗓 <b>{weekday_fa}</b>
📆 <b>{jalali_date}</b>
💬 <b>جمله امروز:</b>
«{quote}»
━━━━━━━━━━━━━━
🏭 آروند آرون استیل
👤 مدیریت: افشین آورزمانی
📞 021-22122239
🆔 @arvand_aron_steel
""".strip()

    # -----------------------------------------------------
    # دریافت عکس
    # -----------------------------------------------------

    print("Getting image...")

    image_url = get_image()

    if image_url:
        print("Image found.")
    else:
        print("No image found. Sending text.")

    # -----------------------------------------------------
    # کنترل دوباره ساعت پیش از ارسال
    # -----------------------------------------------------

    final_time = datetime.now(TEHRAN)

    if not (START_TIME <= final_time.time().replace(tzinfo=None) < END_TIME):

        print("Posting window expired before sending.")
        return

    # -----------------------------------------------------
    # ارسال
    # -----------------------------------------------------

    success = send_calendar(image_url, message)

    # -----------------------------------------------------
    # ثبت تاریخچه
    # -----------------------------------------------------

    if success:

        sent_at = datetime.now(TEHRAN)

        history = load_history()

        history["last_sent_date"] = jalali_date
        history["last_sent_at"] = sent_at.isoformat()

        if save_history(history):
            print("Calendar history saved.")
        else:
            print("WARNING: History save failed.")

        print("SUCCESSFUL POST")
        print("Actual Tehran posting time:", sent_at.isoformat())

    else:

        print("Calendar was NOT sent successfully.")

    print("======================================")
    print("Calendar job finished")
    print("======================================")


if __name__ == "__main__":
    main()
