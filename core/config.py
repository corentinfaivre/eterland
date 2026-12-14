"""Load and validate Eterland configuration (settings + modules)."""
from __future__ import annotations

import dataclasses

import re
from dataclasses import dataclass, field
from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

CHANNELS = {"telegram", "telegram_silent", "pushover_high", "pushover_emergency", "coach"}
EXPECTS = {"buttons", "weight", "tomorrow", "session", "none"}
CONDITIONS = {"at_school", "lunch_at_iut", "lunch_at_home", "long_day", "prep_needed"}
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
AT_PATTERN = re.compile(r"^(?:(?P<clock>\d{2}:\d{2})|(?P<anchor>[a-z_]+)(?P<offset>[+-]\d+m)?)$")


class ConfigError(ValueError):
    pass


def parse_clock(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


@dataclass(frozen=True)
class Reminder:
    id: str
    module: str
    at: str
    text: str
    channel: str = "telegram"
    label: str = "Fait"
    expects: str = "buttons"
    retry: str = "standard"
    days: tuple[str, ...] = ()
    only_if: tuple[str, ...] = ()   # all must hold: at_school, lunch_at_iut, lunch_at_home, long_day
    weekdays: tuple[int, ...] = ()  # 0 = Monday; empty = every day

    @property
    def tracked(self) -> bool:
        """Tracked reminders wait for an answer (buttons, weight or Pushover ack)."""
        return self.channel in {"telegram", "pushover_emergency", "coach"}


@dataclass(frozen=True)
class Module:
    id: str
    enabled: bool
    description: str
    reminders: tuple[Reminder, ...]


@dataclass
class Settings:
    timezone: ZoneInfo
    quiet_start: time
    quiet_end: time
    retry_policies: dict[str, list[int]]
    snooze_minutes: int
    emergency_retry: int
    emergency_expire: int
    week: dict[str, str]
    day_types: dict[str, dict[str, time]]
    calendars: "CalendarSettings"
    commute: "CommuteSettings"
    school_day: "SchoolDaySettings"
    rich_views: bool = True        # /today, /demain, /agenda, /bilan, /semaine, /modules, /help
    rich_reminders: bool = True    # the reminder messages themselves (and Coach prompts)


@dataclass(frozen=True)
class CalendarSettings:
    school_calendar: str
    agent_calendar: str
    gym_title_prefixes: tuple[str, ...]
    refresh_minutes: int
    days_ahead: int


@dataclass(frozen=True)
class Leg:
    travel: int
    margin: int


@dataclass(frozen=True)
class CommuteSettings:
    car: Leg
    bus: Leg
    home_to_gym: int
    school_to_gym: int

    def leg(self, mode: str) -> Leg:
        return self.bus if mode == "bus" else self.car


@dataclass(frozen=True)
class SchoolDaySettings:
    bus_if_first_class_at_or_after: time
    bus_if_last_class_before: time
    lunch_window: tuple[time, time]
    lunch_min_gap_minutes: int
    lunch_at_home_if_last_class_until: time
    lunch_not_before: time
    long_lunch_gap_minutes: int
    bag_snack_if_last_class_from: time
    bag_snack_before_end_minutes: int
    afternoon_snack_at_home: time
    home_snack_not_before: time
    home_snack_skip_after: time
    pre_gym_minutes: int
    tomorrow_question: time


@dataclass
class Config:
    settings: Settings
    modules: dict[str, Module] = field(default_factory=dict)

    def reminder(self, reminder_id: str) -> Reminder | None:
        for module in self.modules.values():
            for reminder in module.reminders:
                if reminder.id == reminder_id:
                    return reminder
        return None


def _load_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: expected a mapping at top level")
    return data


def load_settings(path: Path, db=None) -> Settings:
    """settings.yaml, with the changes made from the Réglages bot when `db` is given."""
    data = _load_yaml(path)
    if db is not None:
        from .overrides import apply_to
        data = apply_to(data, db, "settings")
    return load_settings_data(data, path)


def load_settings_data(data: dict, path) -> Settings:
    try:
        week = {day: data["week"][day] for day in WEEKDAYS}
        day_types = {
            name: {anchor: parse_clock(value) for anchor, value in anchors.items()}
            for name, anchors in data["day_types"].items()
        }
        settings = Settings(
            timezone=ZoneInfo(data["timezone"]),
            quiet_start=parse_clock(data["quiet_hours"]["start"]),
            quiet_end=parse_clock(data["quiet_hours"]["end"]),
            retry_policies={k: [int(x) for x in v] for k, v in data["retry_policies"].items()},
            snooze_minutes=int(data["snooze_minutes"]),
            emergency_retry=int(data["pushover"]["emergency_retry_seconds"]),
            emergency_expire=int(data["pushover"]["emergency_expire_seconds"]),
            week=week,
            day_types=day_types,
            calendars=CalendarSettings(
                school_calendar=data["calendars"]["school_calendar"],
                agent_calendar=data["calendars"]["agent_calendar"],
                gym_title_prefixes=tuple(data["calendars"]["gym_title_prefixes"]),
                refresh_minutes=int(data["calendars"]["refresh_minutes"]),
                days_ahead=int(data["calendars"]["days_ahead"]),
            ),
            commute=CommuteSettings(
                car=Leg(**data["commute"]["car"]),
                bus=Leg(**data["commute"]["bus"]),
                home_to_gym=int(data["commute"]["home_to_gym"]),
                school_to_gym=int(data["commute"]["school_to_gym"]),
            ),
            school_day=_school_day(data["school_day"]),
            rich_views=bool((data.get("telegram") or {}).get("rich_views", True)),
            rich_reminders=bool((data.get("telegram") or {}).get("rich_reminders", True)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ConfigError(f"{path}: {exc!r}") from exc
    for required in ("school", "free"):
        if required not in day_types:
            raise ConfigError(f"{path}: day type '{required}' is required")
    for day, day_type in week.items():
        if day_type not in day_types:
            raise ConfigError(f"{path}: day type '{day_type}' used by {day} is not defined")
    if settings.emergency_retry < 30 or settings.emergency_expire > 10800:
        raise ConfigError(f"{path}: Pushover needs retry >= 30 s and expire <= 10800 s")
    return settings


def _school_day(raw: dict) -> SchoolDaySettings:
    clock = parse_clock
    return SchoolDaySettings(
        bus_if_first_class_at_or_after=clock(raw["bus_if_first_class_at_or_after"]),
        bus_if_last_class_before=clock(raw["bus_if_last_class_before"]),
        lunch_window=(clock(raw["lunch_window"][0]), clock(raw["lunch_window"][1])),
        lunch_min_gap_minutes=int(raw["lunch_min_gap_minutes"]),
        lunch_at_home_if_last_class_until=clock(raw["lunch_at_home_if_last_class_until"]),
        lunch_not_before=clock(raw["lunch_not_before"]),
        long_lunch_gap_minutes=int(raw["long_lunch_gap_minutes"]),
        bag_snack_if_last_class_from=clock(raw["bag_snack_if_last_class_from"]),
        bag_snack_before_end_minutes=int(raw["bag_snack_before_end_minutes"]),
        afternoon_snack_at_home=clock(raw["afternoon_snack_at_home"]),
        home_snack_not_before=clock(raw["home_snack_not_before"]),
        home_snack_skip_after=clock(raw["home_snack_skip_after"]),
        pre_gym_minutes=int(raw["pre_gym_minutes"]),
        tomorrow_question=clock(raw["tomorrow_question"]),
    )


def load_module(path: Path, settings: Settings) -> Module:
    data = _load_yaml(path)
    module_id = data.get("id") or path.stem
    if module_id != path.stem:
        raise ConfigError(f"{path}: id '{module_id}' must match the file name")
    reminders = []
    for raw in data.get("reminders", []):
        reminder = Reminder(
            id=raw["id"],
            module=module_id,
            at=str(raw["at"]),
            text=raw["text"],
            channel=raw.get("channel", "telegram"),
            label=raw.get("label", "Fait"),
            expects=raw.get("expects", "buttons"),
            retry=raw.get("retry", "standard"),
            days=tuple(raw.get("days", ())),
            only_if=tuple(raw.get("only_if", ())),
            weekdays=_weekdays(raw.get("weekdays", ()), path, raw["id"]),
        )
        unknown_conditions = set(reminder.only_if) - CONDITIONS
        if unknown_conditions:
            raise ConfigError(f"{path}: {reminder.id}: unknown only_if {sorted(unknown_conditions)}")
        if reminder.channel not in CHANNELS:
            raise ConfigError(f"{path}: {reminder.id}: unknown channel '{reminder.channel}'")
        if reminder.expects not in EXPECTS:
            raise ConfigError(f"{path}: {reminder.id}: unknown expects '{reminder.expects}'")
        if reminder.retry not in settings.retry_policies:
            raise ConfigError(f"{path}: {reminder.id}: unknown retry policy '{reminder.retry}'")
        if not AT_PATTERN.match(reminder.at):
            raise ConfigError(f"{path}: {reminder.id}: invalid 'at' value '{reminder.at}'")
        unknown_days = set(reminder.days) - set(settings.day_types)
        if unknown_days:
            raise ConfigError(f"{path}: {reminder.id}: unknown day types {sorted(unknown_days)}")
        reminders.append(reminder)
    return Module(
        id=module_id,
        enabled=bool(data.get("enabled", True)),
        description=data.get("description", ""),
        reminders=tuple(reminders),
    )


def load_config(config_dir: Path, enable_all: bool = False, db=None) -> Config:
    """enable_all: every module on, whatever its file says (tests of the reminder machinery).
    db: apply the settings changed from the Réglages bot (core.overrides)."""
    settings = load_settings(config_dir / "settings.yaml", db)
    config = Config(settings=settings)
    seen: set[str] = set()
    for path in sorted((config_dir / "modules").glob("*.yaml")):
        module = load_module(path, settings)
        for reminder in module.reminders:
            if reminder.id in seen:
                raise ConfigError(f"{path}: duplicate reminder id '{reminder.id}'")
            seen.add(reminder.id)
        if enable_all and not module.enabled:
            module = dataclasses.replace(module, enabled=True)
        config.modules[module.id] = module
    return config


SHORT_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _weekdays(values, path, reminder_id: str) -> tuple[int, ...]:
    out = []
    for value in values:
        if str(value).lower() not in SHORT_WEEKDAYS:
            raise ConfigError(f"{path}: {reminder_id}: unknown weekday '{value}' (mon … sun)")
        out.append(SHORT_WEEKDAYS.index(str(value).lower()))
    return tuple(sorted(out))
