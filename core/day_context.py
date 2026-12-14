"""Compute a day's anchors (times) and text context from the timetable. Pure functions."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Sequence

from .calendar_source import Event
from .config import WEEKDAYS, Config

TRANSPORT_LABEL = {"car": "🚗 voiture", "bus": "🚌 bus"}
WAKE_EVENT_PREFIX = "⏰ Réveil"   # event written for the iPhone alarm shortcut, not a real appointment
WAKE_CHAIN = ("wake", "breakfast", "weigh_in")   # shifted together by a wake-time change
SNACK_DEFAULT = "30 g cajou + 40 g fromage + compote"
LUNCH_LABEL = {"iut": "CROUS", "home": "maison"}


@dataclass
class DayPlan:
    day: date
    day_type: str
    anchors: dict[str, time]
    context: dict[str, str] = field(default_factory=dict)
    classes: list[Event] = field(default_factory=list)
    transport_in: str | None = None
    transport_out: str | None = None
    lunch: str | None = None           # "iut" | "home"
    lunch_uncertain: bool = False      # long gap: worth asking
    calendar_known: bool = True
    warnings: list[str] = field(default_factory=list)   # e.g. wake time too late to leave on time
    departure_from_gym: bool = False   # morning session: home → gym, then gym → IUT
    door_to_door: int | None = None    # minutes from leaving home to the first class (travel + margin)


def _shift(t: time, minutes: int) -> time:
    return (datetime.combine(date(2000, 1, 1), t) + timedelta(minutes=minutes)).time()


def _minutes(a: time, b: time) -> int:
    return int((datetime.combine(date(2000, 1, 1), b) - datetime.combine(date(2000, 1, 1), a)).total_seconds() // 60)


def is_gym(event: Event, config: Config) -> bool:
    return not event.all_day and event.title.lower().startswith(
        tuple(p.lower() for p in config.settings.calendars.gym_title_prefixes))


def session_name(title: str, config: Config) -> str:
    """'Salle — Upper A' -> 'Upper A'."""
    for prefix in config.settings.calendars.gym_title_prefixes:
        if title.lower().startswith(prefix.lower()):
            return title[len(prefix):].strip(" —–-:")
    return ""


def pre_gym_food(start: time, from_school: bool) -> str:
    """What to eat 1–2 h before the session (program, "Jour de salle")."""
    if from_school:
        return "la collation du sac avant de quitter l'IUT"
    if start < time(12, 0):
        return "banane + compote (cajou et fromage après la séance)"
    return "ta collation"


def split_events(events: Sequence[Event], config: Config) -> tuple[list[Event], list[Event], list[Event]]:
    school = config.settings.calendars.school_calendar
    classes = sorted((e for e in events if e.calendar == school and not e.all_day), key=lambda e: e.start)
    gym = sorted((e for e in events if is_gym(e, config)), key=lambda e: e.start)
    others = sorted((e for e in events if e.calendar != school and not is_gym(e, config)
                     and not e.title.startswith(WAKE_EVENT_PREFIX)), key=lambda e: e.start)
    return classes, gym, others


def lunch_gaps(classes: Sequence[Event], config: Config) -> list[tuple[time, time]]:
    """Free intervals inside the lunch window."""
    lo, hi = config.settings.school_day.lunch_window
    busy = [(e.start.time(), e.end.time()) for e in classes]
    gaps, cursor = [], lo
    for start, end in sorted(busy):
        if end <= cursor:
            continue
        if start > cursor:
            gaps.append((cursor, min(start, hi)))
        cursor = max(cursor, end)
        if cursor >= hi:
            break
    if cursor < hi:
        gaps.append((cursor, hi))
    return [(a, b) for a, b in gaps if a < b]


def compute_day(day: date, events: Sequence[Event] | None, config: Config,
                overrides: dict[str, str] | None = None) -> DayPlan:
    """events=None means the calendar is unknown for that day: fall back to the static template."""
    settings = config.settings
    rules = settings.school_day
    overrides = overrides or {}
    day_type = settings.week[WEEKDAYS[day.weekday()]]
    if events is None:
        plan = DayPlan(day, day_type, dict(settings.day_types[day_type]), calendar_known=False)
        school = "departure" in plan.anchors
        plan.context.update(transport_in="🚗 voiture" if school else "", lunch_place=" (CROUS)" if school else "",
                            snack_where=" (sac)" if school else "", gym_bag="", extras="", gym_session="",
                            snack_food=SNACK_DEFAULT,
                            pre_gym_food=pre_gym_food(plan.anchors["gym_start"], False)
                            if "gym_start" in plan.anchors else "")
        if school:
            plan.transport_in, plan.transport_out, plan.lunch = "car", "car", "iut"
        _morning_gym_snack(plan)
        apply_wake(plan, overrides.get("wake"))
        return plan

    classes, gym, others = split_events(events, config)
    if day_type == "school" and not classes:
        day_type = "free"
    anchors = dict(settings.day_types[day_type])
    plan = DayPlan(day, day_type, anchors, classes=classes)
    context = {"gym_bag": "", "extras": "", "gym_session": "", "snack_where": "", "lunch_place": "",
               "transport_in": "", "snack_food": SNACK_DEFAULT,
               "pre_gym_food": pre_gym_food(anchors["gym_start"], False) if "gym_start" in anchors else ""}

    if day_type == "school":
        first, last = classes[0].start.time(), max(e.end for e in classes).time()
        plan.transport_in = overrides.get("transport_in") or (
            "bus" if first >= rules.bus_if_first_class_at_or_after else "car")
        plan.transport_out = overrides.get("transport_out") or (
            "bus" if last < rules.bus_if_last_class_before else "car")
        leg_in = settings.commute.leg(plan.transport_in)
        leg_out = settings.commute.leg(plan.transport_out)
        plan.door_to_door = leg_in.travel + leg_in.margin
        anchors["departure"] = _shift(first, -plan.door_to_door)
        anchors["departure_check"] = _shift(anchors["departure"], -5)
        anchors["first_class"], anchors["last_class"] = first, last

        # Lunch: home when classes end early, else the first free slot in the lunch window
        gaps = [g for g in lunch_gaps(classes, config) if _minutes(*g) >= rules.lunch_min_gap_minutes]
        default_lunch = "home" if last <= rules.lunch_at_home_if_last_class_until else "iut"
        plan.lunch = overrides.get("lunch") or default_lunch
        plan.lunch_uncertain = default_lunch == "home" or any(
            _minutes(*g) >= rules.long_lunch_gap_minutes for g in gaps)
        home_arrival = _shift(last, leg_out.travel)
        if plan.lunch == "home" and last <= rules.lunch_at_home_if_last_class_until:
            anchors["lunch"] = max(home_arrival, rules.lunch_not_before)
        elif plan.lunch == "home" and gaps:
            anchors["lunch"] = _shift(gaps[0][0], leg_out.travel)
        elif plan.lunch == "iut" and last <= rules.lunch_at_home_if_last_class_until:
            anchors["lunch"] = max(last, rules.lunch_not_before)
            home_arrival = _shift(anchors["lunch"], 45 + leg_out.travel)
        else:
            anchors["lunch"] = gaps[0][0] if gaps else rules.lunch_window[0]
        anchors["home_arrival"] = home_arrival

        # Snacks: bag snack before a late end; otherwise afternoon snack at home
        if last >= rules.bag_snack_if_last_class_from:
            anchors["snack"] = _shift(last, -rules.bag_snack_before_end_minutes)
            context["snack_where"] = " (sac)"
        elif home_arrival <= rules.afternoon_snack_at_home:
            anchors["snack"] = rules.afternoon_snack_at_home
            context["snack_where"] = ""
        else:
            anchors.pop("snack", None)
        home_snack = max(home_arrival, rules.home_snack_not_before)
        if home_snack < rules.home_snack_skip_after:
            anchors["home_snack"] = home_snack
        else:
            anchors.pop("home_snack", None)

        context["transport_in"] = TRANSPORT_LABEL[plan.transport_in]
        context["lunch_place"] = f" ({LUNCH_LABEL[plan.lunch]})"

    # Gym: calendar events win over the template
    if gym:
        session = gym[0]
        start, end = session.start.time(), session.end.time()
        anchors.update(gym_start=start, gym_end=end, pre_gym=_shift(start, -rules.pre_gym_minutes))
        from_school = (day_type == "school" and anchors.get("first_class", time(0, 0)) <= start
                       <= anchors.get("home_arrival", time(0, 0)))
        travel = settings.commute.school_to_gym if from_school else settings.commute.home_to_gym
        anchors["gym_departure"] = _shift(start, -travel)
        name = session_name(session.title, config)
        context["gym_session"] = f" ({name})" if name else ""
        context["pre_gym_food"] = pre_gym_food(start, from_school)
        if day_type == "school" and start > anchors.get("departure", time(0, 0)):
            context["gym_bag"] = " · sac de salle + 2e gourde"
        if day_type == "school" and "first_class" in anchors and start < anchors["first_class"]:
            # Session before classes: he leaves home for the gym, then goes from the gym to the IUT.
            # The leg to school starts at the gym, so the home departure no longer applies.
            anchors["departure"] = anchors["gym_departure"]
            anchors["departure_check"] = _shift(anchors["departure"], -5)
            context["gym_bag"] = " · sac de salle + 2e gourde"
            plan.departure_from_gym = True
            arrival = _shift(end, settings.commute.school_to_gym)
            if arrival > anchors["first_class"]:
                plan.warnings.append(
                    f"séance jusqu'à {end:%H:%M} puis ~{settings.commute.school_to_gym} min jusqu'à l'IUT : "
                    f"arrivée vers {arrival:%H:%M} pour un cours à {anchors['first_class']:%H:%M}")

    if others:
        lines = [f"{'' if e.all_day else e.start.strftime('%H:%M') + ' '}{e.title}" for e in others[:4]]
        context["extras"] = " · 📌 " + " / ".join(lines)

    # The evening question is planned by today's plan when tomorrow is a school day: see planner
    plan.context = context
    _morning_gym_snack(plan)
    apply_wake(plan, overrides.get("wake"))
    return plan


def _morning_gym_snack(plan: DayPlan) -> None:
    """Morning session: banana + compote before, so the snack after is cashews + cheese only."""
    a = plan.anchors
    if "gym_start" in a and a["gym_start"] < time(12, 0) and a.get("snack", time(0, 0)) >= a.get("gym_end", time(23, 59)):
        plan.context["snack_food"] = "30 g cajou + 40 g fromage (après la séance)"


def apply_wake(plan: DayPlan, wake_value: str | None) -> None:
    """A wake-time change for this day shifts the morning block (wake, breakfast, weigh-in) as a whole.
    Fixed things (departure for classes, gym session, lunch) stay; what no longer fits is adapted."""
    a = plan.anchors
    if not wake_value or "wake" not in a:
        return
    wake = time.fromisoformat(wake_value)
    delta = _minutes(a["wake"], wake)
    if delta == 0:
        return
    for key in WAKE_CHAIN:
        if key in a:
            a[key] = _shift(a[key], delta)
    # Leaving for classes is fixed by the timetable: squeeze the morning, warn when impossible
    if "departure" in a:
        check = a.get("departure_check", a["departure"])
        if "weigh_in" in a and a["weigh_in"] > _shift(check, -2):
            a["weigh_in"] = _shift(check, -2)
        if "breakfast" in a and a["breakfast"] > _shift(a.get("weigh_in", check), -10):
            a["breakfast"] = max(_shift(a["wake"], 2), _shift(a.get("weigh_in", check), -10))
        for key in ("breakfast", "weigh_in"):  # no room left before leaving
            if key in a and a[key] <= a["wake"]:
                a.pop(key)
        if _minutes(a["wake"], a["departure"]) < 30:
            plan.warnings.append(f"réveil à {wake:%H:%M} : moins de 30 min avant le départ de "
                                 f"{a['departure']:%H:%M}")
    # Gym: breakfast less than 2 h before the session is the pre-session meal
    if "gym_start" in a:
        if a["wake"] >= a["gym_start"]:
            plan.warnings.append(f"réveil à {wake:%H:%M} : après le début de la séance ({a['gym_start']:%H:%M})")
        if "pre_gym" in a and "breakfast" in a and _minutes(a["breakfast"], a["gym_start"]) <= 120:
            a.pop("pre_gym")
            plan.context["pre_gym_food"] = ""
    # Morning snack at home: at least 2 h 30 after breakfast and 1 h before lunch, else dropped
    if "snack" in a and "breakfast" in a and plan.day_type != "school" and a["snack"] < _shift(a["breakfast"], 150):
        later = _shift(a["breakfast"], 150)
        if "lunch" in a and later > _shift(a["lunch"], -60):
            a.pop("snack")
        else:
            a["snack"] = later


def departure_text(plan: DayPlan) -> str:
    """How he gets to classes, as a duration, never as a bus timetable (buses come every 5-20 min)."""
    a = plan.anchors
    if plan.departure_from_gym:
        return f"🏋️ salle d'abord (partir vers {a['departure']:%H:%M}), puis IUT depuis la salle"
    mode = TRANSPORT_LABEL.get(plan.transport_in or "", "")
    extra = f" (~{plan.door_to_door} min porte-à-porte)" if plan.door_to_door else ""
    return f"{mode} · partir vers {a['departure']:%H:%M}{extra}"


def tomorrow_question_needed(tomorrow: DayPlan) -> bool:
    if tomorrow.day_type != "school" or not tomorrow.calendar_known:
        return False
    return "bus" in (tomorrow.transport_in, tomorrow.transport_out) or tomorrow.lunch_uncertain


def describe_tomorrow(plan: DayPlan) -> str:
    if not plan.calendar_known:
        return "📅 Demain : agenda pas encore synchronisé, horaires par défaut."
    if plan.day_type != "school":
        return "📅 Demain : pas de cours."
    first, last = plan.anchors["first_class"], plan.anchors["last_class"]
    lines = [
        f"📅 Demain : cours {first:%H:%M}–{last:%H:%M}",
        f"Aller : {departure_text(plan)}",
        f"Retour : {TRANSPORT_LABEL[plan.transport_out]} · à la maison vers {plan.anchors['home_arrival']:%H:%M}",
        f"Midi : {LUNCH_LABEL[plan.lunch]} vers {plan.anchors['lunch']:%H:%M}",
    ]
    if "gym_start" in plan.anchors:
        lines.append(f"Salle{plan.context.get('gym_session', '')} : {plan.anchors['gym_start']:%H:%M}")
    return "\n".join(lines)
