# -*- coding: utf-8 -*-
"""
مقایسه شماره پرونده‌های فایل مخابرات با فایل اصلی ما — نسخه اصلاح‌شده

فایل مخابرات:  data/صدوری  9-1405 موسسه ملل.xlsx   (صورتحساب 1405/9 موسسه ملل)
فایل ما:       data/14050924.xlsx                  (فایل مبنا / موجودی)
خروجی:         data/مقایسه_پرونده_مخابرات_فایل_ما_140509.xlsx

منطق (طبق اصلاحات اعلام‌شده توسط کاربر):
1) شماره‌های پرونده از دو ستون «پرونده (ها)ی صمصام» و «پرونده (های) کاروان»
   فایل مخابرات خوانده می‌شوند. مقدار «0» نامعتبر/خالی تلقی و حذف می‌شود.
2) هر شماره مخابرات در **تمام سلول‌های تمام شیت‌های** فایل ما جستجو می‌شود
   (نه فقط یک ستون خاص). تطبیق به‌صورت «توکن کامل عددی» است:
   - ارقام فارسی/عربی به لاتین تبدیل می‌شوند؛
   - متن هر سلول با جداکننده‌های غیرعددی (خط‌تیره، اسلش، فاصله، خط جدید و...)
     به توکن‌های عددی شکسته می‌شود؛
   - پس سلولی مثل «661840-960111434479» شامل توکن‌های 661840 و 960111434479
     است و شماره 661840 مخابرات «یافت‌شده» محسوب می‌شود (مغایرت نیست)؛
   - برعکس، زیررشتهٔ داخل یک عدد طولانی‌تر تطبیق محسوب نمی‌شود
     (مثلاً 3013948 داخل شناسه پرداخت 3013948708847 تطبیق نیست).
3) جهت اول (مخابرات ← فایل ما): ردیف کامل مخابرات در شیت اول می‌آید اگر
   دست‌کم یکی از شماره‌هایش (صمصام یا کاروان) در هیچ سلولی از فایل ما یافت نشود.
   ستون‌های وضعیت/محل یافت‌شدن برای هر دو شماره اضافه شده تا ردیف‌های
   «کاملاً غایب» از «نیمه‌مطابق» (فقط یک شماره یافت شده) قابل تشخیص باشند.
4) جهت دوم (فایل ما ← مخابرات): شماره‌های پروندهٔ *موجودی ما* از ستون‌های
   پرونده در همه شیت‌ها (ش پرونده / شماره پرونده) گرفته می‌شوند، به‌جز:
   - ستون‌های «شماره پرونده فیبر...» (سیستم شماره‌گذاری فیبر، متفاوت است)؛
   - دو شیت کپی صورتحساب قدیمی مخابرات داخل فایل ما
     («هزینه های سرویس مخابرات تهران» و «... تهران2») — این‌ها موجودی نیستند،
     هرچند در جهت اول به‌عنوان محل جستجو لحاظ شده‌اند؛
   - ستون آمیختهٔ «شماره پرونده /شماره کارکن» در شیت «شبکه نوری ملل وفام»
     (بخشی از مقادیر آن شماره کارکنان است)؛
   - ستون توضیحی با عنوان جمله‌ای در «سازمان های حاکمیتی» (ستون Q).
   توکن‌ها با همان شکستن خط‌تیره‌ای استخراج می‌شوند و فقط توکن‌های حداقل
   ۶ رقمی لحاظ می‌شوند (شماره‌های مخابرات حداقل ۶ رقمی‌اند، به‌جز «0»؛
   توکن‌های کوتاه‌تر در این ستون‌ها تکه‌های IP و مانند آن هستند).
   اگر سلولی چند توکن داشته باشد و دست‌کم یکی از آن‌ها در مخابرات باشد،
   بقیهٔ توکن‌های همان سلول «هم‌سلولِ مطابق» علامت‌گذاری می‌شوند
   (مدل خط‌تیره‌ای مثل 661840-960111434479 مغایرت خدمتی محسوب نمی‌شود).
   اصلاح بعدی (فقط جهت دوم/شیت دوم): بعضی شماره پرونده‌های ما در ستون
   «شماره درخواست» مخابرات هم هست؛ پس برای تطبیق معکوس، توکن‌های آن ستون هم
   «یافت‌شده در مخابرات» محسوب می‌شوند و از شیت دوم حذف می‌شوند. شیت اول
   بدون تغییر بر اساس صمصام/کاروان است.
   دلیل اینکه جهت دوم روی همهٔ توکن‌های همهٔ سلول‌ها نیست: آن مجموعه شامل
   مبالغ، شناسه‌های قبض/پرداخت، شماره تجمیع صورتحساب‌های قدیمی و تکه‌های IP
   می‌شود و «شماره پرونده» نیست.
   نمایش شیت دوم دقیقاً با فرمت خود فایل ماست (درخواست کاربر): ردیف‌ها به‌ازای
   هر شیت مبدأ گروه‌بندی شده‌اند؛ زیر عنوان هر گروه، ردیف عنوان همان شیت و بعد
   ردیف‌های داده عیناً سلول‌به‌سلول (همان ستون‌ها، همان ترتیب، همان مقادیر)
   کپی می‌شوند و فقط چهار ستون توضیحی ثابت در انتهای شیت (AH:AK) به هر گروه
   اضافه شده است (نام شیت مبدأِ همان ردیف در فایل ما، شماره‌های یافت‌نشده همان
   ردیف، ردیف در شیت مبدأ، وضعیت هم‌سلول). علاوه بر آن، ستون «نام شیت» بلافاصله
   بعد از ستون شاخص (و در شیت‌های بدون شاخص، بعد از ردیف) در هر گروه درج شده
   است تا نام شیت کنار ردیف/شاخص، در اولین ستون‌های سمت راست، دیده شود.
   هر ردیف مبدأ فقط یک بار می‌آید.
   ستون‌های انتهایی کاملاً خالی هر
   شیت مبدأ (فقط قالب‌بندی بدون داده) کپی نشده‌اند؛ هیچ سلول داده‌ای حذف نشده.
   ردیف‌هایی که فقط توکن دومِ هم‌سلولِ مطابق دارند (مدل خط‌تیره‌ای) در بخش
   پایانی جداگانهٔ همان شیت آمده‌اند تا هیچ توکنی پنهان نماند، ولی مغایرت
   خدمتی محسوب نمی‌شوند.
"""

import re
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parent  # پوشهٔ data
OUR_FILE = BASE / "14050924.xlsx"
TELECOM_FILE = BASE / "صدوری  9-1405 موسسه ملل.xlsx"
OUTPUT_FILE = BASE / "مقایسه_پرونده_مخابرات_فایل_ما_140509.xlsx"

# ---------------------------------------------------------------- helpers
FA_TABLE = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_digits(text):
    return str(text).translate(FA_TABLE)


def tokens_of(value):
    """توکن‌های عددی یک سلول (به ترتیب ظهور، بدون تکرار)."""
    if value is None or isinstance(value, bool):
        return []
    if isinstance(value, int):
        return [str(value)]
    if isinstance(value, float):
        if value.is_integer():
            return [str(int(value))]
        return list(dict.fromkeys(re.findall(r"\d+", normalize_digits(value))))
    return list(dict.fromkeys(re.findall(r"\d+", normalize_digits(value))))


def cell_to_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def is_reverse_candidate_header(value):
    """آیا این عنوان ستون، ستون «شماره پرونده موجودی ما» است؟"""
    if value is None:
        return False
    s = str(value).strip()
    if "پرونده" not in s:
        return False
    if "فیبر" in s:  # شماره پرونده فیبر / فیبر اختصاصی ...
        return False
    if "کارکن" in s:  # شماره پرونده / شماره کارکن (شبکه نوری)
        return False
    if s.startswith("شماره پرونده وسیم"):  # ستون توضیحی سازمان های حاکمیتی
        return False
    return True


# شیت‌های کپی صورتحساب قدیمی مخابرات داخل فایل ما: موجودی نیستند (جهت دوم)
EXCLUDE_REVERSE_SHEETS = {
    "هزینه های سرویس مخابرات تهران",
    "هزینه های سرویس مخابرات تهران2",
}

# ---------------------------------------------------------------- load telecom
wb_t = openpyxl.load_workbook(TELECOM_FILE, read_only=True, data_only=True)
ws_t = wb_t[wb_t.sheetnames[0]]
telecom_rows = list(ws_t.iter_rows(values_only=True))
telecom_header = list(telecom_rows[0])
telecom_data = telecom_rows[1:]

# ستون‌های پرونده: یافتن بر اساس عنوان، پشتیبان=اندیس 9 و 10 (J و K درج‌شده در فایل)
idx_samsam = idx_karvan = None
for i, h in enumerate(telecom_header):
    if h and "صمصام" in str(h):
        idx_samsam = i
    if h and "کاروان" in str(h):
        idx_karvan = i
if idx_samsam is None:
    idx_samsam = 9
if idx_karvan is None:
    idx_karvan = 10
assert telecom_header[idx_samsam] and "صمصام" in str(telecom_header[idx_samsam])
assert telecom_header[idx_karvan] and "کاروان" in str(telecom_header[idx_karvan])


def telecom_numbers(row):
    """(شماره‌های صمصام، شماره‌های کاروان) بدون «0»."""
    def clean(idx):
        return [t for t in tokens_of(row[idx]) if t != "0"]
    return clean(idx_samsam), clean(idx_karvan)


telecom_number_set = set()
for r in telecom_data:
    s_nums, k_nums = telecom_numbers(r)
    telecom_number_set.update(s_nums)
    telecom_number_set.update(k_nums)

# ستون «شماره درخواست» مخابرات: فقط برای جهت دوم (شیت «فایل-ما-نه-در-مخابرات»)
# در نظر گرفته می‌شود؛ شیت اول همچنان فقط بر اساس صمصام/کاروان است.
idx_request = None
for i, h in enumerate(telecom_header):
    if h and "درخواست" in str(h):
        idx_request = i
assert idx_request is not None and "درخواست" in str(telecom_header[idx_request])

telecom_request_set = set()
for r in telecom_data:
    telecom_request_set.update(t for t in tokens_of(r[idx_request]) if t != "0")

# دامنه تطبیق معکوس = صمصام/کاروان + شماره درخواست
telecom_reverse_set = telecom_number_set | telecom_request_set

# ---------------------------------------------------------------- load ours
wb_o = openpyxl.load_workbook(OUR_FILE, read_only=True, data_only=True)
our_rows_by_sheet = {}          # sheet -> list of rows (values)
our_token_locations = defaultdict(list)  # token -> [(sheet, row, col, value_text)]
our_sheet_order = {}

for si, ws in enumerate(wb_o.worksheets):
    rows = list(ws.iter_rows(values_only=True))
    our_rows_by_sheet[ws.title] = rows
    our_sheet_order[ws.title] = si
    max_locs = 3  # برای ستون «محل یافت‌شدن» فقط اولین موردها لازم است
    for ri, row in enumerate(rows, start=1):
        for ci, v in enumerate(row, start=1):
            if v is None:
                continue
            for t in set(tokens_of(v)):
                if len(our_token_locations[t]) < max_locs:
                    our_token_locations[t].append(
                        (ws.title, ri, ci, cell_to_text(v)[:120])
                    )

our_token_set = set(our_token_locations.keys())


def first_location(token):
    locs = our_token_locations.get(token) or []
    if not locs:
        return ""
    sheet, r, c, val = locs[0]
    return f"{sheet}!{get_column_letter(c)}{r} = {val}"


# ---------------------------------------------------------------- direction 1
sheet1_rows = []       # هر عضو: (ردیف مخابرات، نتیجه، وضعیت صمصام، وضعیت کاروان، محل صمصام، محل کاروان)
completely_missing = 0
partial_rows = 0
for r in telecom_data:
    s_nums, k_nums = telecom_numbers(r)
    all_nums = list(dict.fromkeys(s_nums + k_nums))
    if not all_nums:
        continue
    present = [n in our_token_set for n in all_nums]
    if all(present):
        continue
    # دست‌کم یک شماره یافت نشده → ردیف کامل مخابرات وارد شیت اول می‌شود
    if not any(present):
        result = "هیچ‌کدام یافت نشد"
        completely_missing += 1
    else:
        result = "نیمه‌مطابق (فقط یک شماره یافت شد)"
        partial_rows += 1

    def status(nums):
        nums = [n for n in nums if n != "0"]
        if not nums:
            return "۰ / خالی (لحاظ نشد)"
        return "یافت شد در فایل ما" if all(n in our_token_set for n in nums) else "یافت نشد در فایل ما"

    def loc(nums):
        for n in nums:
            if n in our_token_set:
                return first_location(n)
        return ""

    sheet1_rows.append((r, result, status(s_nums), status(k_nums), loc(s_nums), loc(k_nums)))

missing_telecom_numbers = sorted(
    [n for n in telecom_number_set if n not in our_token_set],
    key=lambda x: (len(x), x),
)

# ---------------------------------------------------------------- direction 2
reverse_occurrences = []  # dict per occurrence
candidate_tokens = set()
candidate_sheets_used = []
candidate_header_row = {}  # sheet -> row index (0-based) ردیف عنوان در شیت مبدأ

for sheet, rows in our_rows_by_sheet.items():
    if sheet in EXCLUDE_REVERSE_SHEETS:
        continue
    headers = []  # (row_idx0, col_idx0, header_text)
    for ri, row in enumerate(rows[:5]):
        for ci, v in enumerate(row):
            if is_reverse_candidate_header(v):
                headers.append((ri, ci, str(v).strip()))
    if not headers:
        continue
    candidate_sheets_used.append(sheet)
    candidate_header_row[sheet] = headers[0][0]
    for hr, hc, hname in headers:
        for ri, row in enumerate(rows):
            if ri <= hr or hc >= len(row):
                continue
            v = row[hc]
            if v is None:
                continue
            if isinstance(v, str) and v.strip() in ("ش پرونده", "شماره پرونده"):
                continue  # ردیف عنوان تکراری داخل داده‌ها
            toks = [t for t in tokens_of(v) if len(t) >= 6]
            if not toks:
                continue
            candidate_tokens.update(toks)
            same_cell_matched = [t for t in toks if t in telecom_reverse_set]
            for t in toks:
                if t in telecom_reverse_set:
                    continue
                reverse_occurrences.append(
                    {
                        "token": t,
                        "sheet": sheet,
                        "row": ri + 1,
                        "col": hc + 1,
                        "header": hname,
                        "cell_value": cell_to_text(v),
                        "all_tokens": toks,
                        "same_cell_matched": same_cell_matched,
                    }
                )

reverse_companion_count = sum(1 for o in reverse_occurrences if o["same_cell_matched"])
reverse_true_count = len(reverse_occurrences) - reverse_companion_count
reverse_unique = {o["token"] for o in reverse_occurrences}
candidate_in_telecom = len(candidate_tokens & telecom_reverse_set)
candidate_not_in_telecom = len(candidate_tokens - telecom_reverse_set)
candidate_only_via_request = sorted(
    (candidate_tokens & telecom_request_set) - telecom_number_set
)

# تجمیع به‌ازای ردیف مبدأ: هر ردیف فایل ما در شیت دوم فقط یک بار می‌آید
# (عیناً با فرمت خودمان)؛ شماره‌های یافت‌نشدهٔ همان ردیف در ستون توضیحی کنارش می‌آیند.
reverse_rows_by_key = {}
for o in reverse_occurrences:
    key = (o["sheet"], o["row"])
    entry = reverse_rows_by_key.setdefault(
        key,
        {
            "sheet": o["sheet"],
            "row": o["row"],
            "true_tokens": [],
            "companion_tokens": [],
            "matched_tokens": [],
            "cell_values": [],
        },
    )
    bucket = entry["companion_tokens"] if o["same_cell_matched"] else entry["true_tokens"]
    if o["token"] not in bucket:
        bucket.append(o["token"])
    for mt in o["same_cell_matched"]:
        if mt not in entry["matched_tokens"]:
            entry["matched_tokens"].append(mt)
    if o["cell_value"] not in entry["cell_values"]:
        entry["cell_values"].append(o["cell_value"])


def _row_sort_key(e):
    return (our_sheet_order[e["sheet"]], e["row"])


# ردیف‌هایی که دست‌کم یک توکنِ واقعاً یافت‌نشده دارند = مغایرت اصلی شیت دوم
true_reverse_rows = sorted(
    [e for e in reverse_rows_by_key.values() if e["true_tokens"]], key=_row_sort_key
)
# ردیف‌هایی که فقط توکن دومِ هم‌سلولِ مطابق دارند (مدل خط‌تیره‌ای) = مغایرت نیستند؛
# در بخش پایانی شیت دوم فقط برای شفافیت می‌آیند تا هیچ توکنی پنهان نماند.
companion_reverse_rows = sorted(
    [
        e
        for e in reverse_rows_by_key.values()
        if not e["true_tokens"] and e["companion_tokens"]
    ],
    key=_row_sort_key,
)

# ---------------------------------------------------------------- write output
wb = openpyxl.Workbook()

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14)
SECTION_FONT = Font(bold=True, size=11, color="1F4E78")


def style_header(ws):
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 32
    ws.freeze_panes = "A2"
    ws.sheet_properties.pageSetUpPr.fitToPage = True


# ----- Sheet 1: مخابرات-نه-در-فایل-ما -----
ws1 = wb.active
ws1.title = "مخابرات-نه-در-فایل-ما"
extra_headers = [
    "وضعیت پرونده صمصام در فایل ما",
    "وضعیت پرونده کاروان در فایل ما",
    "نتیجه تطبیق ردیف",
    "محل یافت‌شدن صمصام (اولین مورد)",
    "محل یافت‌شدن کاروان (اولین مورد)",
]
ws1.append(list(telecom_header) + extra_headers)
for r, result, st_s, st_k, loc_s, loc_k in sheet1_rows:
    ws1.append(list(r) + [st_s, st_k, result, loc_s, loc_k])
style_header(ws1)
ws1.auto_filter.ref = ws1.dimensions
for col in range(1, ws1.max_column + 1):
    letter = get_column_letter(col)
    title = str(ws1.cell(row=1, column=col).value or "")
    if col <= len(telecom_header) and title in ("نام واحد", "نشانی مشترک"):
        ws1.column_dimensions[letter].width = 38
    elif col > len(telecom_header):
        ws1.column_dimensions[letter].width = 30
    else:
        ws1.column_dimensions[letter].width = 16
ws1.column_dimensions[get_column_letter(idx_samsam + 1)].width = 18
ws1.column_dimensions[get_column_letter(idx_karvan + 1)].width = 18

# ----- Sheet 2: فایل-ما-نه-در-مخابرات -----
# دقیقاً مثل فرمت خودمان: به‌ازای هر شیت مبدأ یک گروه؛ ردیف عنوان همان شیت
# عیناً و بعد ردیف‌های داده عیناً سلول‌به‌سلول (همان ستون‌ها و ترتیب) کپی می‌شوند.
# فقط چهار ستون توضیحی ثابت در AH:AK (ستون‌های ۳۴ تا ۳۷) به هر گروه اضافه شده است؛
# ستون AG (۳۳) جداکننده خالی است. ستون‌های انتهایی کاملاً خالی مبدأ برش خورده‌اند.
# ستون AH همان ستونی است که می‌گوید هر ردیف در کدام شیت فایل ما بوده است.
# علاوه بر آن ستون «نام شیت» بلافاصله بعد از شاخص/ردیف (ابتدای هر گروه) درج می‌شود.
ws2 = wb.create_sheet("فایل-ما-نه-در-مخابرات")
EXTRA_COLS = (34, 35, 36, 37)  # AH, AI, AJ, AK
EXTRA_HEADERS = [
    "نام شیت در فایل ما (شیت مبدأ این ردیف) — اضافه‌شده (جزو فرمت اصلی نیست)",
    "شماره پرونده(های) یافت‌نشده در مخابرات — اضافه‌شده (جزو فرمت اصلی نیست)",
    "ردیف در شیت مبدأ — اضافه‌شده",
    "وضعیت هم‌سلول / مقدار سلول پرونده — اضافه‌شده",
]
SECTION_FILL = PatternFill("solid", fgColor="D9E2F3")
COMPANION_FILL = PatternFill("solid", fgColor="FCE4D6")
EXTRA_FILL = PatternFill("solid", fgColor="FFF2CC")
N_COLS2 = 37
INSERTED_SHEET_COL_HEADER = "نام شیت"


def _last_nonempty_col(row):
    m = 0
    for i, v in enumerate(row):
        if v is not None and str(v).strip() != "":
            m = i + 1
    return m


def _style_row(ws, r, cols, fill=None, font=None, alignment=None):
    for c in cols:
        cell = ws.cell(row=r, column=c)
        if fill is not None:
            cell.fill = fill
        if font is not None:
            cell.font = font
        if alignment is not None:
            cell.alignment = alignment


def write_reverse_section(ws, entries, companion=False):
    """گروه‌بندی بر اساس شیت مبدأ؛ هر گروه: عنوان گروه + ردیف عنوان عینی + ردیف‌های عینی."""
    grouped = {}
    for e in entries:
        grouped.setdefault(e["sheet"], []).append(e)
    for sheet in sorted(grouped, key=lambda s: our_sheet_order[s]):
        group = sorted(grouped[sheet], key=lambda e: e["row"])
        src_rows = our_rows_by_sheet[sheet]
        hr = candidate_header_row[sheet]
        trim = _last_nonempty_col(src_rows[hr])
        for e in group:
            trim = max(trim, _last_nonempty_col(src_rows[e["row"] - 1]))
        trim = min(trim, 31)  # ستون‌های توضیحی از AH شروع می‌شوند (۳۴)
        # جای درج ستون «نام شیت»: بلافاصله بعد از «شاخص»، وگرنه بعد از «ردیف»
        _hdr = src_rows[hr]

        def _find_col(name):
            for _i, _v in enumerate(_hdr):
                if _v is not None and str(_v).strip() == name:
                    return _i
            return None

        _idx_shakhes = _find_col("شاخص")
        _idx_radif = _find_col("ردیف")
        insert_at = (
            _idx_shakhes + 1
            if _idx_shakhes is not None
            else (_idx_radif + 1 if _idx_radif is not None else 0)
        )

        # عنوان گروه
        ws.append(
            [f"شیت مبدأ: {sheet} — {len(group)} ردیف"
             + (" (هم‌سلولِ مطابق؛ مغایرت خدمتی نیست)" if companion else "")]
            + [None] * (N_COLS2 - 1)
        )
        r = ws.max_row
        _style_row(
            ws, r, range(1, N_COLS2 + 1),
            fill=COMPANION_FILL if companion else SECTION_FILL,
            font=Font(bold=True, size=11),
        )
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=N_COLS2)
        ws.cell(row=r, column=1).alignment = Alignment(vertical="center", wrap_text=True)

        # ردیف عنوان عینیِ شیت مبدأ (+ ستون درج‌شده «نام شیت» کنار ردیف/شاخص)
        header_src = src_rows[hr]
        vals = [None] * N_COLS2
        for i in range(trim):
            vals[i if i < insert_at else i + 1] = (
                header_src[i] if i < len(header_src) else None
            )
        vals[insert_at] = INSERTED_SHEET_COL_HEADER
        for j, c in enumerate(EXTRA_COLS):
            vals[c - 1] = EXTRA_HEADERS[j]
        ws.append(vals)
        r = ws.max_row
        _style_row(
            ws, r, list(range(1, trim + 2)) + list(EXTRA_COLS),
            fill=HEADER_FILL, font=HEADER_FONT,
            alignment=Alignment(horizontal="center", vertical="center", wrap_text=True),
        )
        ws.row_dimensions[r].height = 54

        # ردیف‌های داده عینی
        for e in group:
            src = src_rows[e["row"] - 1]
            vals = [None] * N_COLS2
            for i in range(trim):
                vals[i if i < insert_at else i + 1] = src[i] if i < len(src) else None
            vals[insert_at] = sheet  # نام شیت کنار ردیف/شاخص (درخواست کاربر)
            missing_tokens = list(
                dict.fromkeys(e["true_tokens"] + e["companion_tokens"])
            )
            vals[EXTRA_COLS[0] - 1] = sheet  # نام شیت مبدأ در فایل ما (درخواست کاربر)
            vals[EXTRA_COLS[1] - 1] = "، ".join(missing_tokens)
            vals[EXTRA_COLS[2] - 1] = e["row"]
            if e["matched_tokens"]:
                parts = [
                    "شماره مطابق هم‌سلول: "
                    + "، ".join(e["matched_tokens"])
                    + " در مخابرات یافت شد (مدل خط‌تیره‌ای)"
                ]
                if e["companion_tokens"]:
                    parts.append(
                        "توکن هم‌سلولِ یافت‌نشده: " + "، ".join(e["companion_tokens"])
                    )
                parts.append("مقدار سلول پرونده: " + " | ".join(e["cell_values"]))
                status = "؛ ".join(parts)
            else:
                status = "هیچ شمارۀ هم‌سلولی در مخابرات نیست"
            vals[EXTRA_COLS[3] - 1] = status
            ws.append(vals)
            r = ws.max_row
            _style_row(ws, r, EXTRA_COLS, fill=EXTRA_FILL)
            ws.cell(row=r, column=insert_at + 1).fill = EXTRA_FILL
            ws.cell(row=r, column=EXTRA_COLS[1]).number_format = "@"
            ws.cell(row=r, column=EXTRA_COLS[3]).alignment = Alignment(
                vertical="top", wrap_text=True
            )
            # ارتفاع تقریبی برای دیده‌شدن متن وضعیت
            ws.row_dimensions[r].height = max(16, min(90, 14 + (len(status) // 60) * 14))

        ws.append([None] * N_COLS2)  # جداکننده بین گروه‌ها


# ردیف عنوان کلی شیت (ردیف ۱، ثابت می‌ماند)
ws2.append(
    [
        "فایل ما — ردیف‌هایی که شمارۀ پرونده‌شان در فایل مخابرات نیست؛ "
        "هر گروه عیناً با فرمت شیت مبدأی خودش (همان عنوان و همان ستون‌ها) آمده و "
        "علاوه بر ستون «نام شیت» کنار ردیف/شاخص در ابتدای هر گروه، فقط چهار ستون توضیحی AH تا AK به انتهای هر گروه اضافه شده است. "
        "بخش پایانی: ردیف‌های هم‌سلولِ مطابق که مغایرت نیستند."
    ]
    + [None] * (N_COLS2 - 1)
)
ws2.merge_cells(start_row=1, start_column=1, end_row=1, end_column=N_COLS2)
c1 = ws2.cell(row=1, column=1)
c1.font = Font(bold=True, size=12)
c1.fill = SECTION_FILL
c1.alignment = Alignment(vertical="center", wrap_text=True)
ws2.row_dimensions[1].height = 42

write_reverse_section(ws2, true_reverse_rows, companion=False)

if companion_reverse_rows:
    ws2.append(
        [
            "بخش پایانی — فقط برای شفافیت: ردیف‌هایی که فقط توکن دومِ هم‌سلولِ مطابق دارند؛ "
            "طبق مدل خط‌تیره‌ای (مثل 661840-960111434479) مغایرت محسوب نمی‌شوند و در شمارش مغایرت‌های اصلی نیستند."
        ]
        + [None] * (N_COLS2 - 1)
    )
    r = ws2.max_row
    _style_row(ws2, r, range(1, N_COLS2 + 1), fill=COMPANION_FILL, font=Font(bold=True, size=11))
    ws2.merge_cells(start_row=r, start_column=1, end_row=r, end_column=N_COLS2)
    ws2.cell(row=r, column=1).alignment = Alignment(vertical="center", wrap_text=True)
    ws2.row_dimensions[r].height = 36
    write_reverse_section(ws2, companion_reverse_rows, companion=True)

ws2.freeze_panes = "A2"
ws2.sheet_properties.pageSetUpPr.fitToPage = True
for col in range(1, 33):
    ws2.column_dimensions[get_column_letter(col)].width = 16
ws2.column_dimensions["A"].width = 12
# ستون درج‌شده «نام شیت» بسته به گروه در B، C یا D می‌نشیند؛ هر سه را پهن می‌گذاریم تا نام شیت خوانا باشد
for _c in ("B", "C", "D"):
    ws2.column_dimensions[_c].width = 34
ws2.column_dimensions[get_column_letter(33)].width = 3  # AG: جداکننده
ws2.column_dimensions[get_column_letter(EXTRA_COLS[0])].width = 34  # AH: نام شیت مبدأ
ws2.column_dimensions[get_column_letter(EXTRA_COLS[1])].width = 28
ws2.column_dimensions[get_column_letter(EXTRA_COLS[2])].width = 16
ws2.column_dimensions[get_column_letter(EXTRA_COLS[3])].width = 62

# ----- Sheet 3: خلاصه -----
ws3 = wb.create_sheet("خلاصه")
ws3.sheet_properties.pageSetUpPr.fitToPage = True
ws3.column_dimensions["A"].width = 42
ws3.column_dimensions["B"].width = 115

loc_661840 = our_token_locations.get("661840", [])

summary = [
    ("TITLE", "خلاصه مقایسه پرونده‌های مخابرات و فایل اصلی — نسخه اصلاح‌شده"),
    ("تاریخ تهیه گزارش", "2026-12-26"),
    ("", ""),
    ("SECTION", "فایل‌های مبنا"),
    ("فایل ما (اصلی)", "data/14050924.xlsx"),
    ("فایل مخابرات", "data/صدوری  9-1405 موسسه ملل.xlsx — صورتحساب ماه 9 سال 1405 موسسه ملل"),
    ("این فایل خروجی", "data/مقایسه_پرونده_مخابرات_فایل_ما_140509.xlsx (جایگزین نسخه قبلی)"),
    ("روش بازتولید", "اسکریپت data/telecom_case_comparison.py — اجرای مجدد آن همین فایل را بازتولید می‌کند"),
    ("", ""),
    ("SECTION", "روش تطبیق (اصلاح‌شده طبق توضیح کاربر)"),
    (
        "شماره‌های مخابرات",
        "از دو ستون «پرونده (ها)ی صمصام» و «پرونده (های) کاروان» فایل مخابرات. "
        "مقدار «0» نامعتبر/خالی تلقی و حذف شد.",
    ),
    (
        "محل جستجو در فایل ما",
        "تمام سلول‌های تمام شیت‌های فایل اصلی (همه ستون‌ها، از جمله ستون‌های فیبر، "
        "یادداشت‌ها و شیت‌های هزینه/صورتحساب داخل فایل) — نه فقط ستون «ش پرونده».",
    ),
    (
        "نوع تطبیق",
        "توکن کامل عددی: ارقام فارسی/عربی به لاتین تبدیل می‌شوند و متن هر سلول روی "
        "هر جداکننده غیرعددی (خط‌تیره، اسلش، فاصله، خط جدید و…) به توکن‌های عددی شکسته می‌شود. "
        "زیررشته داخل یک عدد طولانی‌تر تطبیق حساب نمی‌شود (مثلاً 3013948 داخل شناسه پرداخت "
        "3013948708847 در شیت قدیمی «هزینه های سرویس مخابرات تهران» تطبیق نیست).",
    ),
    (
        "مثال 661840",
        "شماره 661840 مخابرات در فایل ما یافت شده محسوب می‌شود: در شیت «ساختمان اداری فام» "
        "سلول E3 به‌صورت «661840-960111434479» و در شیت «هزینه سرویس مخابرات» سلول B699 به‌صورت «661840» هست. "
        "بنابراین در شیت اول نیست (در نسخه قبلی به‌اشتباه مغایرت خورده بود).",
    ),
    ("", ""),
    ("SECTION", "شیت ۱: ردیف‌های مخابرات که در فایل ما نیستند"),
    (
        "تعریف",
        "کل ردیف مخابرات (هر ۵۵ ستون اصلی، بدون تغییر) آورده شده اگر دست‌کم یکی از دو شماره‌اش "
        "در هیچ سلولی از فایل ما یافت نشود. سه ستون وضعیت برای تشخیص «کاملاً غایب» از "
        "«نیمه‌مطابق» (فقط یکی از دو شماره یافت شده) اضافه شده است؛ با فیلتر روی ستون "
        "«نتیجه تطبیق ردیف» می‌توان هر گروه را جدا دید.",
    ),
    ("تعداد ردیف در شیت ۱ (کل)", sheet1_rows.__len__()),
    ("— از این تعداد کاملاً غایب (هیچ‌کدام یافت نشد)", completely_missing),
    ("— از این تعداد نیمه‌مطابق (فقط یک شماره یافت شد)", partial_rows),
    ("تعداد شماره یکتای مخابرات یافت‌نشده در فایل ما", len(missing_telecom_numbers)),
    ("", ""),
    ("SECTION", "شیت ۲: پرونده‌های فایل ما که در مخابرات نیستند"),
    (
        "تعریف شمارۀ پرونده‌های ما",
        "توکن‌های عددی (حداقل ۶ رقم) استخراج‌شده از سلول‌های ستون‌های «ش پرونده»/«شماره پرونده» "
        "در همه شیت‌های فایل ما — با همان شکستن خط‌تیره‌ای (مثلاً 661840 از 661840-960111434479). "
        "استثناها: ستون‌های «شماره پرونده فیبر…» (سیستم متفاوت فیبر)، دو شیت کپی صورتحساب قدیمی "
        "مخابرات داخل فایل ما («هزینه های سرویس مخابرات تهران/تهران2» — این‌ها در شیت ۱ به‌عنوان "
        "محل جستجو لحاظ شده‌اند ولی موجودی ما نیستند)، ستون آمیخته «شماره پرونده /شماره کارکن» "
        "در «شبکه نوری ملل وفام» و ستون توضیحی جمله‌ای در «سازمان های حاکمیتی». "
        "توکن‌های کمتر از ۶ رقم حذف شده‌اند چون شماره‌های مخابرات حداقل ۶ رقمی‌اند و توکن‌های "
        "کوتاه در این ستون‌ها تکه‌های IP هستند. "
        "اگر جهت دوم روی همه توکن‌های همه سلول‌ها تعریف می‌شد، مبالغ و شناسه‌های قبض/پرداخت و "
        "تکه‌های IP هم وارد می‌شدند و فهرست بی‌معنی می‌شد؛ به همین دلیل تعریف بالا مستند شده است.",
    ),
    (
        "ستون «شماره درخواست» مخابرات (فقط برای شیت ۲)",
        "بعضی از شماره پرونده‌های ما در ستون «شماره درخواست» فایل مخابرات هم هست؛ پس برای تطبیق معکوس، "
        "توکن‌های آن ستون هم «یافت‌شده در مخابرات» محسوب می‌شوند و شماره‌ای که آنجا باشد از شیت ۲ حذف می‌شود. "
        f"در این ستون {len(telecom_request_set)} شماره یکتا هست که {len(telecom_request_set - telecom_number_set)} تای آن "
        "در صمصام/کاروان نیست و به دامنه تطبیق شیت ۲ اضافه شد. از شماره پرونده‌های ما، "
        f"فقط {len(candidate_only_via_request)} شماره فقط از طریق «شماره درخواست» یافت شد و از فهرست یافت‌نشده‌ها کنار رفت: "
        + ("، ".join(candidate_only_via_request) if candidate_only_via_request else "—")
        + " (در ردیف ۴ شیت «شبکه SIP ملل وفام»؛ آن ردیف به‌خاطر توکن هم‌سلولِ دیگرش در بخش پایانی هم‌سلول می‌ماند). "
        "بقیهٔ شماره‌هایی که در «شماره درخواست» هم بودند، در صمصام/کاروان هم بودند و قبلاً هم یافت‌شده محسوب می‌شدند. "
        "شیت ۱ بدون تغییر و همچنان فقط بر اساس صمصام/کاروان است.",
    ),
    (
        "فرمت نمایش در شیت ۲ (دقیقاً مثل فرمت خودمان)",
        "ردیف‌ها به‌ازای هر شیت مبدأ گروه‌بندی شده‌اند (به ترتیب شیت‌ها در فایل اصلی، و داخل هر گروه به ترتیب "
        "شماره ردیف اصلی). زیر عنوان هر گروه، ردیف عنوان همان شیت و بعد ردیف‌های داده عیناً سلول‌به‌سلول — "
        "همان ستون‌ها، همان ترتیب و همان مقادیر شیت مبدأ — کپی شده‌اند؛ پیش‌نمایش چسبیده حذف شده است. "
        "علاوه بر آن یک ستون «نام شیت» بلافاصله بعد از شاخص (و در شیت‌های بدون شاخص، بعد از ردیف) در ابتدای هر گروه "
        "درج شده تا نام شیت کنار ردیف/شاخص دیده شود (سلول‌هایش زرد کم‌رنگ‌اند و ستون‌های اصلی بعد از آن یک خانه جابه‌جا "
        "شده‌اند). فقط چهار ستون توضیحی ثابت در انتهای شیت (AH تا AK، با پس‌زمینه زرد کم‌رنگ) اضافه شده: ستون AH نام شیت "
        "در فایل ما (شیت مبدأ همان ردیف — هم در عنوان گروه، هم کنار ردیف/شاخص و هم برای هر ردیف جداگانه در این ستون آمده "
        "تا با کپی یا مرتب‌سازی ردیف‌ها هم معلوم باشد هر ردیف از کدام شیت ما آمده)، بعد شماره‌های یافت‌نشده همان ردیف، "
        "ردیف در شیت مبدأ و "
        "وضعیت هم‌سلول/مقدار سلول پرونده. هر ردیف مبدأ فقط یک بار می‌آید (اگر در یک ردیف دو "
        "شماره یافت‌نشده باشد، هر دو در ستون توضیحی همان ردیف ذکر می‌شوند). ستون‌های انتهایی کاملاً خالیِ قالب‌بندیِ "
        "شیت مبدأ (بدون داده) کپی نشده‌اند؛ هیچ سلول داده‌ای حذف نشده است. چون هر گروه عنوان خودش را دارد، روی کل "
        "شیت ۲ فیلتر سراسری گذاشته نشده؛ هر گروه را جداگانه می‌توان فیلتر/کپی کرد.",
    ),
    ("تعداد شماره یکتای پرونده در فایل ما (دامنه شیت ۲)", len(candidate_tokens)),
    ("— از این تعداد در فایل مخابرات هست (صمصام/کاروان یا شماره درخواست)", candidate_in_telecom),
    ("— از این تعداد در مخابرات نیست (یکتا)", candidate_not_in_telecom),
    (
        "تعداد ردیف داده در بخش اصلی شیت ۲ (مغایرت واقعی، هر ردیف مبدأ یک بار)",
        len(true_reverse_rows),
    ),
    (
        "— بخش پایانی هم‌سلولِ مطابق (فقط توکن دوم مدل خط‌تیره‌ای؛ مغایرت نیست، برای شفافیت)",
        len(companion_reverse_rows),
    ),
    ("تعداد وقوع توکن یافت‌نشده (به‌ازای هر توکن در هر سلول پرونده)", len(reverse_occurrences)),
    (
        "— از این تعداد مغایرت واقعی (هیچ شمارۀ هم‌سلولی در مخابرات نیست)",
        reverse_true_count,
    ),
    (
        "— از این تعداد هم‌سلولِ مطابق دارد (توکن دوم مدل خط‌تیره‌ای که شمارۀ اولش در مخابرات هست)",
        reverse_companion_count,
    ),
    ("شیت‌هایی که ستون پرونده‌شان در دامنه شیت ۲ لحاظ شد", "، ".join(candidate_sheets_used)),
    ("", ""),
    ("SECTION", "آمار مبنا"),
    ("تعداد ردیف‌های داده فایل مخابرات", len(telecom_data)),
    ("تعداد شماره یکتای مخابرات (صمصام/کاروان، بدون 0)", len(telecom_number_set)),
    (
        "تعداد شماره یکتای ستون «شماره درخواست» مخابرات (فقط برای تطبیق شیت ۲)",
        len(telecom_request_set),
    ),
    (
        "تعداد شماره مخابرات که در فایل ما یافت شد (همه سلول‌ها)",
        len(telecom_number_set) - len(missing_telecom_numbers),
    ),
    ("تعداد شماره مخابرات که در فایل ما یافت نشد (یکتا)", len(missing_telecom_numbers)),
    ("", ""),
    (
        "تفاوت با نسخه قبلی",
        "در نسخه قبلی جستجو فقط در ستون «ش پرونده» شیت‌های شعب و فقط مقادیر عددی خالص بود و "
        "سلول‌های خط‌تیره‌ای حذف شده بودند؛ برای همین شیت ۱ قبلی ۲۳۱ ردیف داشت و 661840 هم "
        "اشتباهاً در آن بود. در این نسخه با جستجوی همه‌سلولی و شکستن خط‌تیره، آن مغایرت‌های کاذب حذف شده‌اند.",
    ),
    (
        "یادداشت ردیف‌های نیمه‌مطابق",
        "در ردیف‌های نیمه‌مطابق شیت ۱، یکی از دو شماره (صمصام یا کاروان) در فایل ما هست و دیگری نیست؛ "
        "محل یافت‌شدن شمارۀ موجود در دو ستون انتهایی شیت ۱ آمده است. این ردیف‌ها نگه داشته شده‌اند تا "
        "هیچ شماره یکتای یافت‌نشده‌ای از قلم نیفتد، ولی با برچسب «نیمه‌مطابق» از ردیف‌های کاملاً غایب جدا هستند.",
    ),
]

r = 1
for label, value in summary:
    if label == "TITLE":
        cell = ws3.cell(row=r, column=1, value=value)
        cell.font = TITLE_FONT
    elif label == "SECTION":
        cell = ws3.cell(row=r, column=1, value=value)
        cell.font = SECTION_FONT
    elif label == "":
        pass
    else:
        a = ws3.cell(row=r, column=1, value=label)
        a.font = Font(bold=True)
        a.alignment = Alignment(vertical="top", wrap_text=True)
        b = ws3.cell(row=r, column=2, value=value)
        b.alignment = Alignment(vertical="top", wrap_text=True)
        # تخمین ارتفاع بر اساس طول متن
        text_len = len(str(value))
        ws3.row_dimensions[r].height = max(16, min(150, 14 + text_len // 105 * 14))
    r += 1

ws3.freeze_panes = "A2"
ws3.sheet_properties.pageSetUpPr.fitToPage = True

wb.save(OUTPUT_FILE)
print(f"Output: {OUTPUT_FILE}")
print(f"Telecom rows: {len(telecom_data)}, unique numbers: {len(telecom_number_set)}")
print(f"Missing unique numbers in ours: {len(missing_telecom_numbers)}")
print(
    f"Sheet1 rows: {len(sheet1_rows)} (completely missing={completely_missing}, partial={partial_rows})"
)
print(
    f"Reverse candidates: unique={len(candidate_tokens)}, in telecom={candidate_in_telecom}, "
    f"not in telecom={candidate_not_in_telecom}"
)
print(
    f"Sheet2 occurrences: {len(reverse_occurrences)} (true={reverse_true_count}, companion={reverse_companion_count})"
)
print(
    f"Sheet2 source rows (exact-format groups): main={len(true_reverse_rows)}, "
    f"companion_section={len(companion_reverse_rows)}"
)
print(f"661840 in telecom? {'661840' in telecom_number_set}; in ours? {'661840' in our_token_set}; locations={loc_661840}")
