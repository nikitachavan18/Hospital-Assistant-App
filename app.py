"""Orthodontic Assistant: website-style home page + booking chat + doctor view.
Run with:  python -m streamlit run app.py
"""
import itertools
import json
import os
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

st.set_page_config(page_title="Orthodontic Assistant", page_icon="🦷", layout="wide")

BASE = Path(__file__).parent
load_dotenv(BASE / ".env")
load_dotenv(BASE / "Hospital_Assistant" / ".env")

# When deployed online, keys come from Streamlit "Secrets" instead of .env
try:
    for _k in ("GEMINI_API_KEY", "GEMINI_MODEL", "DOCTOR_PIN", "SUPABASE_URL", "SUPABASE_KEY",
               "REQUIRE_DATABASE", "CLINIC_MAP_LINK"):
        if _k in st.secrets:
            os.environ[_k] = str(st.secrets[_k])
except Exception:
    pass  # no secrets file when running locally

import storage  # noqa: E402
from Hospital_Assistant import tools  # noqa: E402
from Hospital_Assistant.agent import OrthoAgent  # noqa: E402
from Hospital_Assistant.data import APPOINTMENTS, DAILY_SLOTS, DOCTORS, VISIT_TYPES  # noqa: E402

# ----------------------------------------------------------------------------
# EDIT YOUR CLINIC DETAILS HERE
# ----------------------------------------------------------------------------
CLINIC_NAME = "New Shree Dental Clinic"
PHONE = "8668992833"
WHATSAPP = "918668992833"  # country code 91 + number, no + or spaces
ADDRESS = ("Shivanjali Lane No 2, Katraj - Ambegaon BK Rd, near Dattanagar, "
           "Dattanagar, chawk, Ambegaon Budruk, Pune, Maharashtra 411046")
TIMING = "10 am to 8 pm"
# Google Maps link used in the reminder messages. Best: open your clinic on Google Maps,
# tap Share, copy the link, and replace everything after "MAP_LINK =" with it, in quotes.
MAP_LINK = os.getenv("CLINIC_MAP_LINK") or "https://maps.app.goo.gl/YXPtwJpuTCwgZTbt8"
DOCTOR_INTRO = ("Dr. Avinash Shankar Sherker is an orthodontist whose care focuses on "
                "precision, aesthetics and comfort. He treats children, teens and adults "
                "with braces, clear aligners and bite correction, and also offers early "
                "treatment to guide jaw growth in children.")

COLLECTIONS = [
    ("Braces & Aligners", [
        ("Metal / Ceramic / Self-Ligating Braces", "Fixed braces to align teeth and correct the bite.", "braces"),
        ("Invisible / Lingual Braces", "Braces placed behind the teeth, hidden from view.", "lingual braces"),
        ("Clear Aligners", "Removable, nearly invisible trays (Invisalign, Flash, etc.).", "clear aligners"),
    ]),
    ("Kids & Growth", [
        ("Early Orthodontic Treatment", "Growth modification to guide jaw development in children.", "early orthodontic treatment"),
        ("Interceptive Orthodontics for Kids", "Early treatment while teeth and jaws are still growing.", "interceptive orthodontics for kids"),
    ]),
    ("Adults & Advanced Care", [
        ("Adult Orthodontics", "Braces and aligners planned for adult smiles.", "adult orthodontics"),
        ("Smile Designing & Aesthetic Corrections", "Improve the look of your smile.", "smile designing"),
        ("Surgical Orthodontics (Orthognathic Cases)", "Jaw surgery combined with braces for suitable cases.", "surgical orthodontics"),
        ("TMJ & Bite Correction", "Care for jaw joint and bite concerns.", "TMJ and bite correction"),
        ("Retention & Relapse Management", "Keep your results in place after treatment.", "retainers and relapse management"),
    ]),
]

APPT_FILE = BASE / "appointments.json"
DOCTOR_PIN = os.getenv("DOCTOR_PIN", "1234")  # set your own in .env or Secrets
DOCTOR = next(iter(DOCTORS.values()))

# ----------------------------------------------------------------------------
# Saving appointments (online database if set up, otherwise a local file)
# ----------------------------------------------------------------------------
@st.cache_resource
def init_storage():
    APPOINTMENTS.update(storage.load_all(APPT_FILE))  # raises an error if the database is down
    nums = [int(k[3:]) for k in APPOINTMENTS if k[3:].isdigit()]
    tools._counter = itertools.count(max(nums, default=0) + 1)  # avoid duplicate IDs
    return True


def save_appointments():
    if not storage.save_changes(APPOINTMENTS, APPT_FILE):
        st.error("Could not save your appointment. Please contact the clinic.")


# On the online app, never run without the database (bookings would be lost on restart).
if os.getenv("REQUIRE_DATABASE", "").lower() in ("1", "true", "yes") and not storage.using_database():
    st.error("The appointment database is not connected, so bookings would be lost. "
             "Please contact the clinic.")
    st.stop()

try:
    init_storage()
except Exception as e:
    st.error(f"Could not connect to the appointment database: {e}")
    st.stop()

# ----------------------------------------------------------------------------
# Look and feel (same colours as the clinic website)
# ----------------------------------------------------------------------------
CSS = """<style>
.stApp, [data-testid="stAppViewContainer"]{background:#F4F8F7}
[data-testid="stSidebar"]{background:#E6F1EF}
.block-container{max-width:1100px;padding-top:4.5rem}
button[kind="primary"], [data-testid="stBaseButton-primary"]{background-color:#0F766E !important;border:0 !important;color:#fff !important;font-weight:700 !important;padding:0.6rem 1.6rem !important}
button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover{background-color:#0B544F !important}
button[kind="secondary"], [data-testid="stBaseButton-secondary"]{background-color:#fff !important;border:1.5px solid #0F766E !important;font-weight:700 !important;white-space:nowrap !important}
[data-testid="stBaseButton-secondary"] p, button[kind="secondary"] p{color:#0F766E !important;font-weight:700 !important}
button[kind="secondary"]:hover, [data-testid="stBaseButton-secondary"]:hover{background-color:#D8ECE8 !important}
button[kind="secondary"]:disabled, [data-testid="stBaseButton-secondary"]:disabled{background-color:#E5E7EB !important;border:1.5px solid #D1D5DB !important;opacity:1 !important}
[data-testid="stBaseButton-secondary"]:disabled p, button[kind="secondary"]:disabled p{color:#9CA3AF !important}
.legend{font-size:14px;color:#2D4448;margin:4px 0 12px}.dot{display:inline-block;width:14px;height:14px;border-radius:4px;vertical-align:-2px;margin:0 6px 0 16px}.dot:first-child{margin-left:0}
.hdr{background:#10282B;color:#fff;font-weight:700;font-size:28px;padding:18px 24px;border-radius:12px;margin-bottom:40px}
.eyebrow{font-weight:700;color:#0F766E;margin-bottom:12px}
.hero-h{font-family:Georgia,serif;font-weight:600;font-size:52px;line-height:1.1;color:#10282B;max-width:760px;margin-bottom:18px}
.hero-p{font-size:19px;line-height:1.6;color:#2D4448;max-width:620px;margin-bottom:24px}
.sec-h{font-family:Georgia,serif;font-weight:600;font-size:32px;color:#10282B;margin:48px 0 18px}
.card{background:#fff;border:1px solid #D5E3E0;border-radius:12px;padding:22px;color:#2D4448}
.card h3{margin:0 0 6px;font-size:19px;color:#10282B}
.card p{margin:0;line-height:1.6}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:18px}
.collhead{display:flex;justify-content:space-between;align-items:baseline;margin:24px 0 12px}
.collhead b{font-size:21px;color:#10282B}.collhead span{font-size:14px;color:#4B6468}
.item{display:flex;align-items:center;gap:16px;background:#fff;border:1px solid #D5E3E0;border-radius:12px;padding:14px;margin-bottom:12px}
.tile{flex:none;width:60px;height:60px;border-radius:10px;background:#D8ECE8;color:#0B544F;font-family:Georgia,serif;font-size:26px;font-weight:600;display:flex;align-items:center;justify-content:center}
.itext{flex:1;min-width:0;color:#2D4448}.itext b{display:block;font-size:17px;color:#10282B;margin-bottom:3px}.itext span{font-size:14px}
.add{flex:none;width:42px;height:42px;border-radius:8px;background:#F4F8F7;border:1px solid #D5E3E0;color:#0F766E !important;font-size:26px;text-decoration:none !important;display:flex;align-items:center;justify-content:center}
.num{width:34px;height:34px;border-radius:17px;background:#D8ECE8;color:#0B544F;font-weight:700;display:flex;align-items:center;justify-content:center;margin-bottom:10px}
.contact{background:#10282B;color:#E6F1EF;border-radius:12px;padding:32px;margin:48px 0 24px}
.contact h3{color:#fff;margin:0 0 6px;font-size:19px}.contact p{margin:0;line-height:1.6}
.wa{display:inline-block;margin-top:24px;background:#25D366;color:#10282B !important;font-weight:700;padding:13px 26px;border-radius:8px;text-decoration:none !important}
@media(max-width:600px){.hero-h{font-size:34px}.sec-h{font-size:26px}.hdr{font-size:22px}}
</style>"""
st.markdown(CSS, unsafe_allow_html=True)


def wa_link(text: str) -> str:
    return f"https://wa.me/{WHATSAPP}?text={quote(text)}"


def home_top_html() -> str:
    return (f'<div class="hdr">{escape(CLINIC_NAME)}</div>'
            '<div class="eyebrow">Orthodontics &amp; Dentofacial Orthopedics</div>'
            '<div class="hero-h">Straighter teeth, a healthier bite, a confident smile.</div>'
            '<div class="hero-p">Ask about braces, aligners and retainers, or book a visit '
            'in a few minutes with our appointment assistant.</div>')


def home_bottom_html() -> str:
    doc_name = escape(DOCTOR.get("name", ""))
    qual = escape(DOCTOR.get("qualification", ""))
    parts = ['<div class="sec-h">Meet the doctor</div>',
             f'<div class="card"><h3>{doc_name}</h3>'
             f'<p style="font-weight:500;margin-bottom:10px">{qual}</p>'
             f'<p>{escape(DOCTOR_INTRO)}</p></div>',
             '<div class="sec-h">Treatment catalogue</div>',
             '<p style="color:#2D4448;margin:0 0 4px">Tap + on any treatment to ask about it on WhatsApp.</p>']
    for title, items in COLLECTIONS:
        parts.append(f'<div class="collhead"><b>{escape(title)}</b><span>{len(items)} treatments</span></div>')
        for name, desc, topic in items:
            link = wa_link(f"Hello, I would like to know more about {topic}.")
            parts.append(
                f'<div class="item"><div class="tile">{escape(name[0])}</div>'
                f'<div class="itext"><b>{escape(name)}</b><span>{escape(desc)}</span></div>'
                f'<a class="add" href="{link}" target="_blank" rel="noopener" '
                f'aria-label="Ask about {escape(topic)} on WhatsApp">+</a></div>')
    parts.append('<div class="sec-h">How booking works</div><div class="grid">'
                 '<div class="card"><div class="num">1</div><h3>Open the assistant</h3><p>Tap the Book an appointment button.</p></div>'
                 '<div class="card"><div class="num">2</div><h3>Choose a day and time</h3><p>The assistant shows the free slots.</p></div>'
                 '<div class="card"><div class="num">3</div><h3>Get your confirmation</h3><p>You receive an appointment ID for your visit.</p></div></div>')
    parts.append('<div class="contact"><div class="sec-h" style="color:#fff;margin-top:0">Visit the clinic</div>'
                 '<div class="grid">'
                 f'<div><h3>Phone</h3><p>{escape(PHONE)}</p></div>'
                 f'<div><h3>Address</h3><p>{escape(ADDRESS)}</p></div>'
                 f'<div><h3>Time</h3><p>{escape(TIMING)}</p></div></div>'
                 f'<a class="wa" href="{wa_link("Hello, I would like to book an appointment.")}" '
                 'target="_blank" rel="noopener">Chat on WhatsApp</a></div>')
    return "".join(parts)


# ----------------------------------------------------------------------------
# Reminders: 1 day, 6 hours, 4 hours and 2 hours before the appointment
# ----------------------------------------------------------------------------
IST = timezone(timedelta(hours=5, minutes=30))  # India time (no daylight saving)
STAGES = [(24, "1 day"), (6, "6 hours"), (4, "4 hours"), (2, "2 hours")]


def appt_start(a: dict):
    try:
        return datetime.strptime(f'{a["date"]} {a["time"]}', "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    except Exception:
        return None


def due_stage(hours_left: float):
    """Which reminder is due now: the smallest window (24, 6, 4, 2) that still fits."""
    if hours_left <= 0 or hours_left > 24:
        return None
    return min(h for h, _ in STAGES if hours_left <= h)


def reminder_text(a: dict, stage: int, start: datetime) -> str:
    name = a.get("patient_name", "")
    doctor = DOCTOR.get("name", "the doctor")
    time_txt = start.strftime("%I:%M %p").lstrip("0")
    date_txt = start.strftime("%a, %d %b")
    if stage == 24:
        return (f"Hello {name}, reminder from {CLINIC_NAME}: your appointment with {doctor} "
                f"is tomorrow, {date_txt} at {time_txt}.\nLocation: {MAP_LINK}\n"
                f"To reschedule or cancel, please reply to this message or call {PHONE}.")
    if stage == 6:
        return (f"Hello {name}, reminder: your appointment with {doctor} is today at "
                f"{time_txt}. {CLINIC_NAME}")
    if stage == 4:
        return (f"Hello {name}, your appointment with {doctor} is today at {time_txt}. "
                "Please arrive 10 minutes early.")
    return (f"Hello {name}, your appointment is in about 2 hours, at {time_txt}.\n"
            f"Location: {MAP_LINK}")


def reminders_block():
    st.subheader("Reminders to send")
    st.caption("Reminders are due 1 day, 6, 4 and 2 hours before each visit (India time). "
               "Tap Send on WhatsApp, press Send in WhatsApp, then Mark as sent.")
    now = datetime.now(IST)
    due = []
    for appt_id, a in APPOINTMENTS.items():
        if a.get("status") != "confirmed":
            continue
        start = appt_start(a)
        if start is None:
            continue
        stage = due_stage((start - now).total_seconds() / 3600)
        if stage is None:
            continue
        if str(stage) in (a.get("reminders_sent") or "").split(","):
            continue
        due.append((start, appt_id, a, stage))
    if not due:
        st.info("No reminders due right now.")
        return
    labels = dict(STAGES)
    for start, appt_id, a, stage in sorted(due, key=lambda x: x[0]):
        cols = st.columns([4, 2, 2])
        cols[0].markdown(f"**{a['patient_name']}**, {start.strftime('%d %b, %I:%M %p')}: "
                         f"{labels[stage]} reminder")
        number = a.get("patient_contact")
        if number:
            link = f"https://wa.me/91{number}?text={quote(reminder_text(a, stage, start))}"
            cols[1].markdown(f"[Send on WhatsApp]({link})")
        else:
            cols[1].write("No mobile number")
        if cols[2].button("Mark as sent", key=f"sent_{appt_id}_{stage}"):
            sent = [s for s in (a.get("reminders_sent") or "").split(",") if s]
            a["reminders_sent"] = ",".join(sent + [str(stage)])
            save_appointments()
            st.rerun()


SLOT_MINUTES = 30  # length of one appointment slot


def progress_of(a: dict, now: datetime) -> str:
    """Completed / Pending (today), Upcoming (later days), Cancelled."""
    if a.get("status") != "confirmed":
        return "Cancelled"
    start = appt_start(a)
    if start is None:
        return ""
    if start.date() < now.date():
        return "Completed"
    if start.date() > now.date():
        return "Upcoming"
    return "Completed" if start + timedelta(minutes=SLOT_MINUTES) <= now else "Pending"


def color_rows(row):
    """Green = completed, red = not completed yet (today), grey = cancelled."""
    styles = {"Completed": "background-color:#D1FAE5;color:#065F46",
              "Pending": "background-color:#FEE2E2;color:#991B1B",
              "Cancelled": "background-color:#E5E7EB;color:#6B7280"}
    return [styles.get(row["Progress"], "")] * len(row)


# ----------------------------------------------------------------------------
# Navigation
# ----------------------------------------------------------------------------
PAGES = ["Home", "Book appointment", "Doctor view"]
if "page" not in st.session_state:
    st.session_state.page = "Home"


def go_book():
    st.session_state.page = "Book appointment"


def go_home():
    st.session_state.page = "Home"


with st.sidebar:
    st.radio("Go to", PAGES, key="page")

page = st.session_state.page

# ============================================================================
# HOME (website style)
# ============================================================================
if page == "Home":
    st.markdown(home_top_html(), unsafe_allow_html=True)
    st.button("Book an appointment", type="primary", on_click=go_book, key="hero_book")
    st.markdown(home_bottom_html(), unsafe_allow_html=True)
    st.stop()

# ============================================================================
# DOCTOR VIEW
# ============================================================================
if page == "Doctor view":
    st.title("🩺 Doctor view")
    if not st.session_state.get("doctor_ok"):
        pin = st.text_input("Enter doctor PIN", type="password")
        if st.button("Open"):
            if pin == DOCTOR_PIN:
                st.session_state.doctor_ok = True
                st.rerun()
            else:
                st.error("Wrong PIN.")
        st.stop()

    if DOCTOR_PIN == "1234":
        st.warning("Default PIN in use. Set DOCTOR_PIN in your secrets or .env.")
    st.subheader(f"Appointments for {DOCTOR.get('name', '')}")

    now = datetime.now(IST)
    rows = [{"ID": i, "Patient": a["patient_name"],
             "Age": "" if a.get("patient_age") is None else str(a["patient_age"]),
             "Mobile": a.get("patient_contact") or "",
             "Date": a["date"], "Time": a["time"],
             "Visit type": a["visit_type"], "Status": a["status"],
             "Progress": progress_of(a, now)}
            for i, a in APPOINTMENTS.items()]
    all_columns = ["ID", "Patient", "Age", "Mobile", "Date", "Time", "Visit type", "Status", "Progress"]
    shown_columns = ["ID", "Patient", "Age", "Mobile", "Date", "Time", "Visit type", "Progress"]
    df = pd.DataFrame(rows, columns=all_columns)
    all_df = df.copy()  # everything, including earlier days, for the backup file

    # The table shows only today and upcoming days. Earlier days stay in the backup file.
    today_text = now.date().isoformat()
    earlier = int((df["Date"] < today_text).sum())
    df = df[df["Date"] >= today_text]
    if not st.checkbox("Show cancelled"):
        df = df[df["Status"] == "confirmed"]
    pick_date = st.text_input("Filter by date (YYYY-MM-DD), leave empty for all")
    if pick_date.strip():
        df = df[df["Date"] == pick_date.strip()]
    if not df.empty:
        df = df.sort_values(["Date", "Time"])

    st.metric("Appointments shown", len(df))
    st.caption("Today: green = completed, red = not completed yet. Later days are plain. "
               f"{earlier} earlier appointment(s) are not shown here. "
               "They are saved in the database and in the backup file below.")
    if df.empty:
        st.info("No appointments to show.")
    else:
        st.dataframe(df[shown_columns].style.apply(color_rows, axis=1), hide_index=True)
        open_ids = [i for i, prog in zip(df["ID"], df["Progress"]) if prog in ("Pending", "Upcoming")]
        if open_ids:
            st.markdown("**Cancel an appointment**")
            cancel_id = st.selectbox("Appointment ID", open_ids)
            if st.button("Cancel this appointment"):
                tools.cancel_appointment(cancel_id)
                save_appointments()
                st.rerun()
    st.divider()
    reminders_block()
    st.divider()
    st.download_button("Download backup (CSV)", data=all_df.to_csv(index=False),
                       file_name="appointments_backup.csv", mime="text/csv")
    if storage.using_database():
        st.caption("Saved in: online database")
    else:
        missing = [n for n in ("SUPABASE_URL", "SUPABASE_KEY") if not os.getenv(n, "").strip()]
        try:
            seen = ", ".join(sorted(str(k) for k in st.secrets.keys())) or "none"
        except Exception:
            seen = "none"
        st.error("Bookings are NOT saved permanently. They are kept in a temporary file "
                 "that is erased when the app restarts. Connect the database in Secrets.\n\n"
                 f"Missing in Secrets: {', '.join(missing) or 'nothing'}.\n\n"
                 f"Secret names the app can see: {seen}")
    if st.button("Refresh"):
        st.rerun()
    st.stop()

# ============================================================================
# BOOK APPOINTMENT: pick a time slot, or chat with the assistant
# ============================================================================
DOCTOR_ID = next(iter(DOCTORS))
WELCOME = ("Hello! I can help you book or cancel an appointment and answer general "
           "questions about braces, aligners and retainers. How can I help?")


def pick_slot(date_str: str, slot: str):
    st.session_state.selected_slot = (date_str, slot)


def slot_picker():
    now = datetime.now(IST)
    today = now.date()

    done = st.session_state.get("last_booking")
    if done:
        st.success(f"Booked! Your appointment ID is {done['appointment_id']}: "
                   f"{done['doctor']}, {done['date']} at {done['time']}.")
        st.session_state.last_booking = None

    picked = st.date_input("Choose a date", value=today, min_value=today,
                           max_value=today + timedelta(days=60), key="slot_date")
    date_str = picked.isoformat()
    if picked.weekday() == 6:
        st.warning("The clinic is closed on Sundays. Please choose another date.")
        return

    free = set(tools.check_availability(DOCTOR_ID, date_str).get("available_slots", []))
    selected = st.session_state.get("selected_slot")
    open_slots = []
    st.markdown("**Choose a time**")
    cols = st.columns(4)
    for n, slot in enumerate(DAILY_SLOTS):
        passed = picked == today and datetime.strptime(
            f"{date_str} {slot}", "%Y-%m-%d %H:%M").replace(tzinfo=IST) <= now
        available = slot in free and not passed
        if available:
            open_slots.append(slot)
        with cols[n % 4]:
            st.button(slot, key=f"slot_{date_str}_{slot}", disabled=not available,
                      type="primary" if selected == (date_str, slot) else "secondary",
                      on_click=pick_slot, args=(date_str, slot))
    st.markdown('<div class="legend"><span class="dot" style="background:#fff;border:1.5px solid #0F766E">'
                '</span>Available<span class="dot" style="background:#0F766E"></span>Selected'
                '<span class="dot" style="background:#E5E7EB"></span>Booked or time passed</div>',
                unsafe_allow_html=True)
    st.caption(f"{len(open_slots)} of {len(DAILY_SLOTS)} slots remaining on {date_str}")

    if not (selected and selected[0] == date_str and selected[1] in open_slots):
        if not open_slots:
            st.info("No slots left on this date. Please choose another date.")
        return

    st.success(f"Selected: {date_str} at {selected[1]}")
    with st.form("slot_form"):
        name = st.text_input("Patient name")
        age = st.number_input("Age", min_value=1, max_value=120, value=25, step=1)
        mobile = st.text_input("Mobile number (10 digits)")
        visit = st.selectbox("Visit type", VISIT_TYPES)
        submitted = st.form_submit_button("Confirm booking", type="primary")
    if submitted:
        if not name.strip():
            st.error("Please enter the patient name.")
            return
        result = tools.book_appointment(name.strip(), int(age), mobile, DOCTOR_ID,
                                        date_str, selected[1], visit)
        if "error" in result:
            st.error(result["error"])
            return
        save_appointments()
        st.session_state.selected_slot = None
        st.session_state.last_booking = result
        st.rerun()


def new_chat():
    try:
        st.session_state.agent = OrthoAgent()
    except RuntimeError as e:
        st.error(str(e))
        st.stop()
    st.session_state.messages = [{"role": "assistant", "content": WELCOME}]


with st.sidebar:
    st.header("Clinic")
    st.markdown(f"**{DOCTOR.get('name', '')}**  \n{DOCTOR.get('qualification', '')}")

st.button("\u2190 Back to home", on_click=go_home, key="back_home")
st.title("\U0001F9B7 Book an appointment")
st.caption("Demo project. Not medical advice. In an emergency call 112 (ambulance 108). "
           "Please do not enter real patient data.")
mode = st.radio("How would you like to book?", ["Pick a time slot", "Chat with the assistant"],
                horizontal=True, key="book_mode")

if mode == "Pick a time slot":
    slot_picker()
    st.stop()

# ---- chat with the assistant ----
if "agent" not in st.session_state:
    new_chat()

with st.sidebar:
    st.divider()
    if st.button("Start new chat"):
        new_chat()
        st.rerun()

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

if prompt := st.chat_input("Type your message..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            reply = st.session_state.agent.chat(prompt)
        st.markdown(reply)
    st.session_state.messages.append({"role": "assistant", "content": reply})
    save_appointments()  # keep the file up to date after every message