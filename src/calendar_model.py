"""Month grid helpers."""
import calendar
import datetime

MONTHS = ["January","February","March","April","May","June",
          "July","August","September","October","November","December"]
DAYS = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]


def month_grid(year, month):
    """Return list of weeks, each week list of date objects (or None)."""
    cal = calendar.Calendar(firstweekday=0)  # Monday
    weeks = []
    for week in cal.monthdatescalendar(year, month):
        weeks.append(week)
    return weeks


def today():
    return datetime.date.today()


def format_time(dt):
    return dt.strftime("%I:%M %p").lstrip("0")
