from datetime import date, timedelta


def add_years(d: date, years: int) -> date:
    """Same month and day in a later year; a Feb 29 anniversary rolls to Mar 1."""
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return date(d.year + years, 3, 1)


def first_qualifying_day(start: date, transfer: date) -> date:
    """Later of start + 2 years + 1 day and transfer + 1 year + 1 day (reg 1.422-1(a)(1)(i)(A))."""
    one = timedelta(days=1)
    return max(add_years(start, 2) + one, add_years(transfer, 1) + one)
