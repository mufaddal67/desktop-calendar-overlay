"""Month grid helpers."""
import calendar
import datetime

MONTHS = ["January","February","March","April","May","June",
          "July","August","September","October","November","December"]
DAYS = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]


def first_weekday(cfg):
    """0 when weeks start on Monday, 6 when they start on Sunday."""
    return 6 if str((cfg or {}).get("week_start", "monday")).lower() == "sunday" else 0


def month_grid(year, month, first=0):
    """Return list of weeks, each week list of date objects (or None)."""
    cal = calendar.Calendar(firstweekday=first)
    weeks = []
    for week in cal.monthdatescalendar(year, month):
        weeks.append(week)
    return weeks


def today():
    return datetime.date.today()


def format_time(dt):
    return dt.strftime("%I:%M %p").lstrip("0")
