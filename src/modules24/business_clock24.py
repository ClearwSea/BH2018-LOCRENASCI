"""SEA offline economy limits and Beijing 04:00 business periods."""
from datetime import date, datetime, time, timedelta, timezone
import time as wall_clock

BEIJING = timezone(timedelta(hours=8))
DAY_START = time(4)
DAY_TIME_OFFSET = 4 * 3600
SCOIN_LIMIT = 100_000_000
FRIENDS_POINT_LIMIT = 100_000
SKILL_POINT_LIMIT = 50


def timestamp(ctx=None, override=None):
    ctx = ctx or {}
    source = ctx.get(override, ctx.get('business_now', wall_clock.time))
    return int(source() if callable(source) else source)


def request_context(ctx=None):
    """Use one wall-clock instant for every step of a request."""
    now = timestamp(ctx)
    result = {**(ctx or {}), 'business_now': now}
    result.setdefault('weekday_now', lambda: now)
    return result


def business_date(now=None):
    local = datetime.fromtimestamp(timestamp() if now is None else now, BEIJING)
    return (local - timedelta(seconds=DAY_TIME_OFFSET)).date()


def today(ctx=None, override=None):
    ctx = ctx or {}
    configured = ctx.get(override) if override else None
    day = configured() if callable(configured) else configured
    if day is None:
        return business_date(timestamp(ctx))
    if type(day) is not date:
        raise ValueError('invalid business date')
    return day


def week_start(day):
    return day - timedelta(days=day.weekday())


def start_timestamp(day):
    return int(datetime.combine(day, DAY_START, BEIJING).timestamp())


def retained_date(saved, day, *, legacy=False):
    """Preserve one early rollover written by the legacy calendar clock."""
    if not saved:
        return day
    previous = date.fromisoformat(saved)
    if previous > day and (not legacy or previous != day + timedelta(days=1)):
        raise ValueError('business clock moved backwards')
    return max(previous, day)


def clamp_scoin(value):
    if type(value) is not int or value < 0:
        raise ValueError('invalid scoin balance')
    return min(SCOIN_LIMIT, value)


def credit_scoin(main, amount):
    """Credit the available portion and return the actual increase."""
    if type(amount) is not int or amount < 0:
        raise ValueError('invalid scoin credit')
    before = clamp_scoin(main.get('scoin', 0))
    main['scoin'] = clamp_scoin(before + amount)
    return main['scoin'] - before


def minimum_equipment_capacity(level, equipment_count):
    if type(level) is not int or level < 1:
        raise ValueError('invalid player level')
    return max(500 + (level - 1) * 20, equipment_count + 100)
