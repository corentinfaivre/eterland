"""What the Rappels bot shows: each view is built as rich HTML and as plain text. Pure functions."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Sequence

from . import stats
from .config import Config
from .day_context import LUNCH_LABEL, TRANSPORT_LABEL, DayPlan, departure_text
from .db import Database
from .planner import build_day_plan, calendar_known, plan_reminders
from .program import Program
from .review import current_day
from .rich import (View, bar, bullets, checklist, details, esc, footer, heading, para, table,
                   text_to_html)

WEEKDAYS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
             "octobre", "novembre", "décembre"]
STATUS_ICONS = {
    "pending": "⏳", "sent": "📨", "done": "✅", "skipped": "⏭️", "missed": "❌",
    "expired": "💤", "paused": "⏸️", "info": "ℹ️", "failed": "⚠️", "cancelled": "🚫",
}
STATUS_WORDS = {
    "done": "fait", "skipped": "sauté", "missed": "raté", "expired": "pas envoyé (trop tard)",
    "paused": "en pause", "info": "info", "failed": "échec d'envoi", "cancelled": "retiré",
}
CHANNEL_MARKS = {"pushover_high": "🔔 ", "pushover_emergency": "🚨 ", "telegram_silent": "🔕 ", "coach": "💬 "}
DAY_TYPE_LABEL = {"school": "🏫 Journée de cours", "free": "🏠 Pas de cours",
                  "saturday": "🏋️ Samedi", "sunday": "☀️ Dimanche"}
LEGEND = "🔔 Pushover · 🚨 Pushover urgent · 🔕 silencieux · 💬 dans Coach"
MODULE_LABELS = {
    "breakfast": "🍳 Petit-déj", "creatine": "💊 Créatine", "departure": "🎒 Départ", "evening_prep": "🎒 Prépa soir",
    "gym": "🏋️ Salle", "meals": "🍽️ Repas", "posture": "🧘 Posture", "breathing": "🌬️ Respiration", "sleep": "😴 Sommeil",
    "snacks": "🥜 Collations", "transport": "🚌 Transport", "water": "💧 Eau", "weigh_in": "⚖️ Pesée",
}
HELP_ROWS = [
    ("70.9", "Ton poids, à n'importe quel moment"),
    ("/today (ou /bilan)", "La journée : repas, total, séance, poids, demain"),
    ("/semaine", "Les 7 derniers jours : poids, kcal, séances"),
    ("/suivi", "Régularité : séries, records, % sur 4 semaines, tendance du poids"),
    ("/salle", "Prochaine séance avec l'objectif série par série · 📈 progression"),
    ("/demain", "Demain : cours, transport, midi, salle (modifiables)"),
    ("/agenda", "Les événements du jour"),
    ("/courses · /courses 14", "Liste de courses des 7 (ou 14) prochains jours, à transférer"),
    ("/reveil 8h · /reveil off", "Décaler le réveil d'un jour (l'alarme iPhone suit)"),
    ("workouts.csv", "Envoie l'export Hevy ici : séances importées"),
    ("/modules", "Ce qui est actif (rappels désactivés en mode bilan)"),
]


# ---------------------------------------------------------------------- small helpers
def day_label(day: date, today: date | None = None) -> str:
    base = f"{WEEKDAYS_FR[day.weekday()]} {day.day} {MONTHS_FR[day.month - 1]}"
    if today is not None:
        relative = {0: "Aujourd'hui", 1: "Demain", -1: "Hier"}.get((day - today).days)
        if relative:
            return f"{relative} · {base}"
    return base[0].upper() + base[1:]


def first_line(text: str, limit: int = 90) -> str:
    line = text.split("\n", 1)[0].strip()
    return line if len(line) <= limit else line[: limit - 1] + "…"


def hhmm(iso: str) -> str:
    return datetime.fromisoformat(iso).strftime("%H:%M")


def kcal_range(low: float, high: float) -> str:
    return f"{low:.0f}" if round(low) == round(high) else f"{low:.0f}–{high:.0f}"


def num(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def plan_summary(plan: DayPlan) -> list[str]:
    """Short facts about a day, used by /today and /demain."""
    a = plan.anchors
    facts = [DAY_TYPE_LABEL.get(plan.day_type, plan.day_type)]
    if not plan.calendar_known:
        facts.append("agenda pas encore synchronisé (horaires par défaut)")
    if plan.day_type == "school" and "first_class" in a:
        facts.append(f"cours {a['first_class']:%H:%M}–{a['last_class']:%H:%M}")
    if plan.transport_in:
        facts.append(f"aller {departure_text(plan)}")
    if plan.transport_out and "home_arrival" in a:
        facts.append(f"retour {TRANSPORT_LABEL[plan.transport_out]} · maison {a['home_arrival']:%H:%M}")
    if plan.lunch and "lunch" in a:
        facts.append(f"midi {LUNCH_LABEL[plan.lunch]} {a['lunch']:%H:%M}")
    if "gym_start" in a:
        facts.append(f"salle{plan.context.get('gym_session', '')} {a['gym_start']:%H:%M}")
    return facts


# ---------------------------------------------------------------------- reminders (sent messages)
def reminder_view(items: Sequence, retry: bool) -> View:
    """A group of reminders sent together. Re-rendered after each answer (boxes get ticked)."""
    prefix_html = para("<b>🔁 Rappel</b>") if retry else ""
    prefix_text = "🔁 Rappel\n" if retry else ""
    closed = [i for i in items if i["status"] not in ("pending", "sent")]
    if len(items) == 1:
        item = items[0]
        body = text_to_html(item["text"])
        state = "" if not closed else para(f"{STATUS_ICONS.get(item['status'], '')} "
                                           f"<i>{esc(STATUS_WORDS.get(item['status'], item['status']).capitalize())}</i>")
        text = prefix_text + item["text"] + (f"\n{STATUS_ICONS.get(item['status'], '')} "
                                             f"{STATUS_WORDS.get(item['status'], '')}" if closed else "")
        return View(prefix_html + body + state, text)
    entries = []
    for item in items:
        line = esc(item["text"].replace("\n", " · "))
        if item["status"] == "skipped":
            line = f"<s>{line}</s>"
        mark = "" if item["status"] in ("pending", "sent", "done") else f"{STATUS_ICONS.get(item['status'], '')} "
        entries.append((item["status"] == "done", mark + line))
    done = sum(i["status"] == "done" for i in items)
    html_out = prefix_html + checklist(entries)
    if closed:
        html_out += footer(f"{done}/{len(items)} fait(s)")
    text = prefix_text + "\n".join(
        f"{STATUS_ICONS[i['status']] + ' ' if i['status'] not in ('pending', 'sent') else ''}{i['text']}"
        for i in items)
    return View(html_out, text)


# ---------------------------------------------------------------------- /today
def today_view(db: Database, config: Config, program: Program | None, day: date, now: datetime) -> View:
    items = db.items_for_date(day.isoformat())
    plan = build_day_plan(db, config, day)
    title = f"📅 {day_label(day, now.date())}"
    facts = plan_summary(plan)
    html_parts = [heading(title), para(esc(" · ".join(facts)))]
    text_parts = [title, " · ".join(facts)]

    paused = db.get_state("paused_until")
    if paused and day >= now.date():
        notice = f"⏸️ En pause jusqu'au {datetime.fromisoformat(paused):%d/%m à %H:%M} (/pause off)"
        html_parts.append(f"<blockquote>{esc(notice)}</blockquote>")
        text_parts.append(notice)

    if not items:
        message = "Rien de prévu ce jour-là." if day <= now.date() else "Les rappels sont créés à 00:05."
        html_parts.append(para(esc(message)))
        text_parts.append(message)
        return View("".join(html_parts), "\n\n".join(text_parts))

    counts: dict[str, int] = {}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    order = ["done", "sent", "pending", "skipped", "missed", "expired", "info", "paused", "failed"]
    rows = [["Rappels", esc(" · ".join(f"{STATUS_ICONS[s]} {counts[s]}" for s in order if s in counts) or "—")]]
    if program is not None:
        meals = stats.meals_summary(db, program, day.isoformat())
        low, high = meals["kcal_total"]
        target = meals["target_kcal"]
        ratio = ((low + high) / 2) / target[0] if target[0] else 0
        rows.append(["Calories", f"{esc(kcal_range(low, high))} / {target[0]}–{target[1]} "
                                 f"<code>{bar(ratio)}</code>"])
        rows.append(["Protéines", f"{esc(num(meals['protein_total_g'], 0))} / "
                                  f"{meals['target_protein_g'][0]}–{meals['target_protein_g'][1]} g"])
    weight = db.weights_between(day.isoformat(), day.isoformat())
    if weight:
        rows.append(["Poids", f"{esc(num(weight[0]['kg']))} kg"])
    html_parts.append(table(rows))
    text_parts.append("\n".join(f"{r[0]} : {_strip(r[1])}" for r in rows))

    def entry(item) -> tuple[bool, str]:
        line = (f"<b>{hhmm(item['due_at'])}</b> {CHANNEL_MARKS.get(item['channel'], '')}"
                f"{esc(first_line(item['text']))}")
        if item["status"] in ("pending", "sent", "done"):
            return item["status"] == "done", line
        if item["status"] == "skipped":
            return False, f"{STATUS_ICONS['skipped']} <s>{line}</s>"
        return False, f"{STATUS_ICONS.get(item['status'], '?')} {line}"

    waiting = [i for i in items if i["status"] == "sent"]
    upcoming = [i for i in items if i["status"] == "pending"]
    past = [i for i in items if i["status"] not in ("pending", "sent", "cancelled")]
    cancelled = [i for i in items if i["status"] == "cancelled"]
    if waiting:
        html_parts.append(heading("📨 En attente de ta réponse", 3) + checklist(entry(i) for i in waiting))
    if upcoming:
        html_parts.append(heading(f"⏳ À venir ({len(upcoming)})", 3) + checklist(entry(i) for i in upcoming))
    if past:
        html_parts.append(details(f"Déjà passé ({len(past)})", checklist(entry(i) for i in past),
                                  opened=not upcoming and not waiting))
    if cancelled:
        html_parts.append(details(f"🚫 Retirés du plan ({len(cancelled)})",
                                  bullets(f"{hhmm(i['due_at'])} {esc(first_line(i['text']))}" for i in cancelled)))
    html_parts.append(footer(f"{LEGEND} · maj {now:%H:%M}"))
    text_parts.append("\n".join(
        f"{hhmm(i['due_at'])} {STATUS_ICONS.get(i['status'], '?')} {CHANNEL_MARKS.get(i['channel'], '')}"
        f"{first_line(i['text'])}" for i in items))
    text_parts.append(LEGEND)
    return View("".join(html_parts), "\n\n".join(text_parts))


def _strip(cell: str) -> str:
    """Plain version of a table cell (only <code>/<b> are used in cells)."""
    for tag in ("<code>", "</code>", "<b>", "</b>"):
        cell = cell.replace(tag, "")
    return cell.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


# ---------------------------------------------------------------------- /demain
def tomorrow_view(db: Database, config: Config, day: date, today: date) -> View:
    plan = build_day_plan(db, config, day)
    a = plan.anchors
    title = f"📅 {day_label(day, today)}"
    rows: list[list[str]] = [["Type", esc(DAY_TYPE_LABEL.get(plan.day_type, plan.day_type))]]
    if not plan.calendar_known:
        rows.append(["Agenda", "pas encore synchronisé, horaires par défaut"])
    if plan.day_type == "school" and "first_class" in a:
        rows.append(["Cours", f"<b>{a['first_class']:%H:%M}–{a['last_class']:%H:%M}</b>"])
    if plan.transport_in:
        rows.append(["Aller", esc(departure_text(plan))])
    if plan.transport_out and "home_arrival" in a:
        rows.append(["Retour", esc(f"{TRANSPORT_LABEL[plan.transport_out]} · maison vers {a['home_arrival']:%H:%M}")])
    if plan.lunch and "lunch" in a:
        rows.append(["Midi", esc(f"{LUNCH_LABEL[plan.lunch]} vers {a['lunch']:%H:%M}")])
    if "gym_start" in a:
        rows.append(["Salle", esc(f"{plan.context.get('gym_session', '').strip(' ()') or 'séance'} "
                                  f"{a['gym_start']:%H:%M}")])
    html_parts = [heading(title), table(rows)]
    if plan.classes:
        html_parts.append(details(f"🏫 Cours ({len(plan.classes)})", bullets(
            f"<b>{e.start:%H:%M}–{e.end:%H:%M}</b> {esc(e.title)}"
            + (f" · <i>{esc(e.location)}</i>" if e.location else "") for e in plan.classes)))
    preview = plan_reminders(plan, config, db.module_overrides())
    if preview:
        html_parts.append(details(f"⏰ Rappels prévus ({len(preview)})", bullets(
            f"<b>{due:%H:%M}</b> {CHANNEL_MARKS.get(r.channel, '')}{esc(first_line(text))}"
            for r, due, text in preview)))
    if plan.day_type == "school" and plan.calendar_known:
        html_parts.append(footer("Touche un bouton pour corriger le transport ou le midi."))
    text = "\n".join([title] + [f"{r[0]} : {_strip(r[1])}" for r in rows])
    return View("".join(html_parts), text)


# ---------------------------------------------------------------------- /agenda
def agenda_view(db: Database, day: date, now: datetime) -> View:
    title = f"🗓️ Agenda · {day_label(day, now.date())}"
    if not calendar_known(db, day):
        message = "Agenda pas encore synchronisé pour ce jour : j'utilise les horaires par défaut."
        return View(heading(title) + para(esc(message)), f"{title}\n{message}")
    events = db.events_for_date(day)
    synced = db.get_state("calendar_synced_at")
    source = db.get_state("school_source") or "?"
    note = (f"Synchro {datetime.fromisoformat(synced):%H:%M} · cours depuis {source}" if synced else "")
    if not events:
        return View(heading(title) + para("Aucun événement.") + (footer(note) if note else ""),
                    f"{title}\nAucun événement.\n{note}")
    rows = [[f"<b>{'Journée' if e.all_day else f'{e.start:%H:%M}–{e.end:%H:%M}'}</b>",
             esc(e.title) + (f" · <i>{esc(e.location)}</i>" if e.location else ""), esc(e.calendar)]
            for e in events]
    html_out = heading(title) + table(rows, header=["Heure", "Événement", "Agenda"]) + (footer(note) if note else "")
    text = "\n".join([title] + [f"{'Journée' if e.all_day else f'{e.start:%H:%M}–{e.end:%H:%M}'} "
                                f"{e.title} ({e.calendar})" for e in events] + ([note] if note else []))
    return View(html_out, text)


# ---------------------------------------------------------------------- /bilan
def day_report_view(db: Database, program: Program, day: date, now: datetime) -> View:
    title = f"📊 Bilan · {day_label(day, now.date())}"
    meals = stats.meals_summary(db, program, day.isoformat())
    html_parts, text_parts = [heading(title)], [title]

    labels = {slot: m.label for slot, m in program.meals.items()}
    meal_rows = [[esc(labels.get(m["slot"], m["slot"])),
                  esc(first_line(m["description"], 50)) + (" <i>(appoint)</i>" if m["topup"] else ""),
                  esc(kcal_range(*m["kcal"])), esc(num(m["protein_g"], 0))] for m in meals["logged"]]
    low, high = meals["kcal_total"]
    meal_rows.append(["<b>Total</b>", "", f"<b>{esc(kcal_range(low, high))}</b>",
                      f"<b>{esc(num(meals['protein_total_g'], 0))}</b>"])
    html_parts.append(heading("🍽️ Repas", 3))
    if meals["logged"]:
        html_parts.append(table(meal_rows, header=["Repas", "Détail", "kcal", "Prot. (g)"]))
    else:
        html_parts.append(para("Aucun repas enregistré."))
    text_parts.extend(f"{_strip(r[0])} : {_strip(r[1])} · {_strip(r[2])} kcal · {_strip(r[3])} g"
                      for r in meal_rows)

    target_k, target_p = meals["target_kcal"], meals["target_protein_g"]
    ratio = ((low + high) / 2) / target_k[0] if target_k[0] else 0
    p_ratio = meals["protein_total_g"] / target_p[0] if target_p[0] else 0
    goal_rows = [
        ["Calories", f"{target_k[0]}–{target_k[1]}", esc(kcal_range(*meals["kcal_remaining"])),
         f"<code>{bar(ratio)}</code> {round(ratio * 100)} %"],
        ["Protéines", f"{target_p[0]}–{target_p[1]} g", esc(kcal_range(*meals["protein_remaining_g"])) + " g",
         f"<code>{bar(p_ratio)}</code> {round(p_ratio * 100)} %"],
    ]
    html_parts.append(heading("🎯 Objectifs", 3) + table(goal_rows, header=["", "Cible", "Reste", "Avancement"]))
    text_parts.extend(f"{r[0]} : cible {r[1]}, reste {_strip(r[2])}" for r in goal_rows)
    if meals["missing_slots"]:
        missing = ", ".join(labels.get(s, s) for s in meals["missing_slots"])
        html_parts.append(para(f"<i>Pas encore enregistré : {esc(missing)}</i>"))
        text_parts.append(f"Pas encore enregistré : {missing}")

    weight = db.weights_between(day.isoformat(), day.isoformat())
    if weight:
        html_parts.append(para(f"⚖️ Poids : <b>{esc(num(weight[0]['kg']))} kg</b>"))
        text_parts.append(f"Poids : {num(weight[0]['kg'])} kg")

    items = db.items_for_date(day.isoformat())
    per_module = stats.adherence(items)
    if per_module:
        rows = [[esc(MODULE_LABELS.get(m, m)), f"{s['done']}/{s['total']}",
                 f"<code>{bar(s['done'] / s['total'], 5)}</code>"] for m, s in per_module.items()]
        html_parts.append(heading("✅ Régularité", 3) + table(rows))
        text_parts.append(" · ".join(f"{MODULE_LABELS.get(m, m)} {s['done']}/{s['total']}"
                                     for m, s in per_module.items()))
    missed = [i for i in items if i["status"] == "missed"]
    if missed:
        html_parts.append(details(f"❌ Ratés ({len(missed)})", bullets(
            f"<b>{hhmm(i['due_at'])}</b> {esc(first_line(i['text']))}" for i in missed)))
    html_parts.append(footer("Estimations : fourchettes, pas des valeurs exactes."))
    return View("".join(html_parts), "\n".join(text_parts))


# ---------------------------------------------------------------------- /semaine
def week_view(db: Database, program: Program, end: date, now: datetime) -> View:
    data = stats.week_stats(db, program, end)
    start = end - timedelta(days=6)
    title = f"📈 Semaine du {start.day}/{start.month:02d} au {end.day}/{end.month:02d}"
    weights = {w["date"]: w["kg"] for w in data["weights"]}
    kcal = data["kcal_per_day_estimated"]
    target = program.raw["daily"]["kcal"]
    rows, text_rows = [], []
    for offset in range(7):
        day = start + timedelta(days=offset)
        key = day.isoformat()
        items = db.items_for_date(key)
        adh = stats.adherence(items)
        done = sum(s["done"] for s in adh.values())
        total = sum(s["total"] for s in adh.values())
        k = kcal.get(key)
        k_cell = "—" if k is None else (f"<b>{k}</b>" if k >= target[0] else str(k))
        rows.append([f"{WEEKDAYS_FR[day.weekday()][:3]}. {day.day}",
                     esc(num(weights[key])) if key in weights else "—", k_cell,
                     f"{done}/{total}" if total else "—", "🏋️" if key in data["gym_days"] else ""])
        text_rows.append(f"{rows[-1][0]} · {rows[-1][1]} kg · {_strip(k_cell)} kcal · {rows[-1][3]}"
                         + (" · salle" if key in data["gym_days"] else ""))
    html_parts = [heading(title), table(rows, header=["Jour", "Poids", "kcal≈", "Rappels", "Salle"])]
    summary = []
    if data["weight_avg"] is not None:
        summary.append(f"Poids moyen <b>{esc(num(data['weight_avg'], 2))} kg</b>")
    if data["weekly_gain_kg"] is not None:
        gain = data["weekly_gain_kg"]
        summary.append(f"{'+' if gain >= 0 else ''}{esc(num(gain, 2))} kg vs semaine d'avant")
    if kcal:
        summary.append(f"≈ {round(sum(kcal.values()) / len(kcal))} kcal/jour (jours suivis)")
    sessions = program.raw["training"]["sessions_per_week"]
    summary.append(f"Séances {data['gym_sessions_done']}/{sessions}")
    html_parts.append(bullets(summary))
    adh_rows = [[esc(MODULE_LABELS.get(m, m)), value] for m, value in data["adherence"].items()]
    if adh_rows:
        html_parts.append(details("✅ Régularité par module", table(adh_rows)))
    html_parts.append(footer(f"kcal en gras = cible atteinte ({target[0]}+) · maj {now:%H:%M}"))
    text = "\n".join([title] + text_rows + [_strip(s) for s in summary])
    return View("".join(html_parts), text)


# ---------------------------------------------------------------------- /modules, /help
def modules_view(config: Config, overrides: dict[str, bool]) -> View:
    rows, text_rows = [], []
    for module in config.modules.values():
        on = overrides.get(module.id, module.enabled)
        rows.append([("🟢" if on else "⚪️"), f"<b>{esc(module.id)}</b>", esc(module.description)])
        text_rows.append(f"{'🟢' if on else '⚪️'} {module.id} – {module.description}")
    html_out = (heading("🧩 Modules") + table(rows)
                + footer("Touche un bouton pour activer / couper. Couper retire aussi les rappels restants du jour."))
    return View(html_out, "\n".join(text_rows))


def help_view() -> View:
    rows = [[f"<code>{esc(cmd)}</code>", esc(what)] for cmd, what in HELP_ROWS]
    html_out = (heading("🤖 Eterland Rappels") + table(rows, header=["Commande", "Effet"])
                + para("📸 Repas, photos, séance du carnet, questions : écris au bot <b>Coach</b>. "
                       "Bilan chaque soir à 21:30."))
    text = ("Commandes :\n" + "\n".join(f"{cmd} – {what}" for cmd, what in HELP_ROWS)
            + "\n\nRepas, photos, séance du carnet, questions : bot Coach. Bilan chaque soir à 21:30.")
    return View(html_out, text)


# ---------------------------------------------------------------------- training (phase 4)
def _superset_mark(exercises, index: int) -> str:
    current = exercises[index].superset
    if current is None:
        return ""
    following = index + 1 < len(exercises) and exercises[index + 1].superset == current
    return " ➕" if following else ""


def session_view(db: Database, training, name: str, day: date | None = None, is_next: bool = False) -> View:
    from .training import first_target, fmt_rest, fmt_sets, suggestion  # avoid a cycle at import time
    exercises = training.sessions[name]
    before = day.isoformat() if day else None
    duration = training.durations.get(name)
    title = (f"🏋️ {name}" + (f" · ~{duration // 60}h{duration % 60:02d}" if duration else "")
             + (" · prochaine séance" if is_next else ""))
    rows, text_rows = [], []
    for index, ex in enumerate(exercises):
        last_day, last = db.last_sets(ex.id, before)
        last_cell = fmt_sets(last) if last else "—"
        if last and day and (day - date.fromisoformat(last_day)).days > 10:
            last_cell += f" ({date.fromisoformat(last_day):%d/%m})"  # old data: show when
        goal = suggestion(ex, last, training.increment_kg) if last else first_target(ex)
        star = "⭐ " if ex.key else ""
        opt = " <i>(option)</i>" if ex.optional else ""
        rest = f" · {fmt_rest(ex.rest, ex.rest_note)}" if ex.rest else ""
        rows.append([f"{star}<b>{esc(ex.name)}</b>{opt}{_superset_mark(exercises, index)}",
                     esc(ex.scheme) + f"<i>{esc(rest)}</i>", esc(last_cell), esc(goal)])
        text_rows.append(f"{star}{ex.name} · {ex.scheme} · {fmt_rest(ex.rest, ex.rest_note)} · dernière : {last_cell} · {goal}")
    html_parts = [heading(title), table(rows, header=["Exercice", "Séries · repos", "Dernière fois", "Objectif"])]
    alts = [f"<b>{esc(ex.name)}</b> → {esc(ex.alt)}" for ex in exercises if ex.alt]
    if alts:
        html_parts.append(details("🔁 Si la machine est prise", bullets(alts)))
    rules = training.rules
    if rules:
        labels = {"warmup": "Échauffement", "effort": "Effort", "progression": "Progression", "rest": "Repos",
                  "deload": "Semaine allégée", "stall": "Stagnation"}
        html_parts.append(details("📏 Règles", bullets(
            f"<b>{labels.get(k, k)}</b> : {esc(v)}" for k, v in rules.items())))
    legend = ("Objectif : vise +1 rep par série, les séries en retard au niveau de la meilleure "
              "(min = +1 sur la plus faible), "
              "sans dépasser 1 RIR ; "
              "toutes au haut de la fourchette → +2 kg. "
              "⭐ exercice clé · PDC = poids du corps · (jj/mm) = dernière fois ancienne")
    if any(ex.superset is not None for ex in exercises):
        legend += " · ➕ enchaîné avec le suivant"
    html_parts.append(footer(legend))
    return View("".join(html_parts), "\n".join([title] + text_rows))


def workout_view(db: Database, training, workout_id: str) -> View:
    from .training import fmt_sets, suggestion
    workout = db.workout(workout_id)
    sets = db.workout_sets(workout_id)
    start = datetime.fromisoformat(workout["start"])
    duration = ""
    if workout["end"]:
        minutes = int((datetime.fromisoformat(workout["end"]) - start).total_seconds() // 60)
        duration = f" · {minutes} min"
    label = workout["session"] or f"{workout['title']} (hors programme)"
    title = f"🏋️ {label} · {WEEKDAYS_FR[start.weekday()][:3]}. {start.day}/{start.month:02d}{duration}"
    groups: dict[int, list] = {}
    for s in sets:
        groups.setdefault(s["exercise_idx"], []).append(s)
    rows, text_rows = [], []
    for group in groups.values():
        key = group[0]["exercise_key"]
        exercise = training.by_id.get(key) if key else None
        name = exercise.name if exercise else group[0]["exercise"]
        goal = suggestion(exercise, group, training.increment_kg) if exercise else "—"
        star = "⭐ " if exercise and exercise.key else ""
        rows.append([f"{star}<b>{esc(name)}</b>", esc(fmt_sets(group)), esc(goal)])
        text_rows.append(f"{star}{name} : {fmt_sets(group)} → {goal}")
    planned = training.sessions.get(workout["session"] or "", [])
    done_keys = {s["exercise_key"] for s in sets}
    missing = [ex.name for ex in planned if ex.id not in done_keys and not ex.optional]
    source = {"hevy": "Hevy", "csv": "export Hevy", "photo": "photo du carnet", "manual": "saisie"}.get(
        workout["source"], workout["source"])
    html_parts = [heading(title), table(rows, header=["Exercice", "Séries", "Prochaine fois"])]
    if missing:
        html_parts.append(para(f"<i>Pas fait : {esc(', '.join(missing))}</i>"))
        text_rows.append(f"Pas fait : {', '.join(missing)}")
    html_parts.append(footer(f"Source : {source} · séries de travail seulement (échauffement exclu)"))
    return View("".join(html_parts), "\n".join([title] + text_rows))


# ---------------------------------------------------------------------- /reveil
def wake_view(result: dict, alarm: str, now: datetime) -> View:
    day = date.fromisoformat(result["day"])
    changed = result["wake"] != result["usual_wake"]
    title = f"⏰ {day_label(day, now.date())} : réveil {result['wake']}" + ("" if changed else " (habituel)")
    rows = [[f"<b>{esc(m['time'])}</b>", f"{CHANNEL_MARKS.get(m['channel'], '')}{esc(first_line(m['text']))}"]
            for m in result["morning"]]
    html_parts = [heading(title)]
    for warning in result["warnings"]:
        html_parts.append(f"<blockquote>⚠️ {esc(warning)}</blockquote>")
    html_parts.append(table(rows, header=["Heure", "Matinée"]) if rows else para("Rien avant midi."))
    notes = []
    if result.get("bedtime_unchanged"):
        notes.append(f"Coucher inchangé : {result['bedtime_unchanged']}")
    if result.get("program_note"):
        notes.append(result["program_note"])
    notes.append(f"Alarme iPhone : {alarm}")
    html_parts.append(bullets(esc(n) for n in notes))
    text = "\n".join([title] + [f"⚠️ {w}" for w in result["warnings"]]
                     + [f"{m['time']} {first_line(m['text'])}" for m in result["morning"]] + notes)
    return View("".join(html_parts), text)


# ---------------------------------------------------------------------- review mode (cards)
def _kcal_cell(meal: dict) -> str:
    return esc(kcal_range(*meal["kcal"]))


def tomorrow_lines(t: dict) -> list[str]:
    """The "Demain" block of the 21:30 card, one fact per line (HTML-escaped, <b> allowed)."""
    lines = []
    head = DAY_TYPE_LABEL.get(t.get("day_type", ""), "")
    if t.get("classes"):
        head = f"🏫 Cours <b>{esc(t['classes'])}</b>"
    if head:
        lines.append(head)
    if t.get("note"):
        lines.append(f"<i>{esc(t['note'])}</i>")
    morning = []
    if t.get("wake"):
        morning.append(f"réveil <b>{esc(t['wake'])}</b>")
    if t.get("weigh_in"):
        morning.append(f"pesée {esc(t['weigh_in'])}")
    if morning:
        lines.append("⏰ " + " · ".join(morning))
    if t.get("departure"):
        lines.append(f"🎒 {esc(t['departure'])}")
    if t.get("back") and t.get("home_arrival"):
        lines.append(f"🏠 retour {esc(t['back'])} · maison vers {esc(t['home_arrival'])}")
    if t.get("lunch"):
        lunch = f"🍽️ midi {esc(t['lunch'])}" + (f" vers {esc(t['lunch_time'])}" if t.get("lunch_time") else "")
        lines.append(lunch)
    if "bag_snack" in t:
        lines.append(f"🥜 collation à emporter : {esc(t['bag_snack'])}")
    if t.get("gym"):
        gym = f"🏋️ <b>{esc(t['gym'])}</b>"
        if t.get("gym_minutes"):
            gym += f" (~{t['gym_minutes'] // 60}h{t['gym_minutes'] % 60:02d})"
        if t.get("gym_targets"):
            gym += " · " + " · ".join(f"{esc(g['name'])} {esc(g['target'])}" for g in t["gym_targets"])
        lines.append(gym)
    if t.get("habits"):
        lines.append("🧘 le soir : " + esc(", ".join(t["habits"])))
    if t.get("prep"):
        lines.append(f"📦 à préparer ce soir : {esc(t['prep'])}")
    return lines


def review_view(data: dict, now: datetime, footer_text: str | None = None) -> View:
    """21:30 card (also /today): meals, totals, session, weight, tomorrow."""
    day = date.fromisoformat(data["date"])
    meals = data["meals"]
    labels = data["meal_labels"]
    title = f"📋 Bilan · {day_label(day, current_day(now))}"
    rows, text_rows = [], []
    order = list(labels)
    for meal in sorted(meals["logged"], key=lambda m: (order.index(m["slot"]) if m["slot"] in order else 99)):
        tag = " <i>(prévu)</i>" if meal["source"] == "prévu" else (" 📸" if meal["source"] == "photo" else "")
        if meal["topup"]:
            tag += " <i>(appoint)</i>"
        rows.append([esc(labels.get(meal["slot"], meal["slot"])), esc(first_line(meal["description"], 48)) + tag,
                     _kcal_cell(meal), esc(num(meal["protein_g"], 0))])
        text_rows.append(f"{labels.get(meal['slot'], meal['slot'])} : {meal['description']}"
                         f"{' (prévu)' if meal['source'] == 'prévu' else ''} · {kcal_range(*meal['kcal'])} kcal")
    for slot in meals["missing_slots"]:
        if slot in ("lunch", "dinner"):
            rows.append([esc(labels[slot]), "<i>pas encore reçu</i>", "", ""])
            text_rows.append(f"{labels[slot]} : pas encore reçu")
    low, high = meals["kcal_total"]
    rows.append(["<b>Total</b>", "", f"<b>{esc(kcal_range(low, high))}</b>",
                 f"<b>{esc(num(meals['protein_total_g'], 0))}</b>"])
    target_k, target_p = meals["target_kcal"], meals["target_protein_g"]
    ratio = ((low + high) / 2) / target_k[0] if target_k[0] else 0
    remaining = meals["kcal_remaining"]
    goal = (f"Cible {target_k[0]}–{target_k[1]} kcal · {target_p[0]}–{target_p[1]} g "
            f"<code>{bar(ratio)}</code> {round(ratio * 100)} %"
            + (f" · reste {esc(kcal_range(*remaining))} kcal" if remaining[1] > 0 else " · cible atteinte"))
    html_parts = [heading(title), table(rows, header=["Repas", "Ce que tu as mangé", "kcal", "Prot."]), para(goal)]
    text_parts = [title, *text_rows, f"Total {kcal_range(low, high)} kcal · {num(meals['protein_total_g'], 0)} g",
                  _strip(goal)]

    gym_lines = []
    for w in data["workouts"]:
        name = w["session"] or f"{w['title']} (hors programme)"
        line = f"🏋️ <b>{esc(name)}</b> ✅"
        if w["key_lifts"]:
            line += " · " + " · ".join(f"{esc(k['name'])} {esc(k['done'])} → {esc(k['next'])}" for k in w["key_lifts"])
        gym_lines.append(line)
    if data.get("planned_gym"):
        gym_lines.append(f"🏋️ {esc(data['planned_gym'])} prévue : pas encore enregistrée")
    weight = data["weight"]
    if weight["kg"] is not None or weight["avg_7d"] is not None:
        bits = [f"<b>{esc(num(weight['kg']))} kg</b>" if weight["kg"] is not None else "pas de pesée aujourd'hui"]
        if weight["avg_7d"] is not None:
            bits.append(f"moyenne 7 j {esc(num(weight['avg_7d'], 2))}")
        if weight["weekly_change"] is not None:
            change = weight["weekly_change"]
            bits.append(f"{'+' if change >= 0 else ''}{esc(num(change, 2))} / sem.")
        gym_lines.append("⚖️ " + " · ".join(bits))
    else:
        gym_lines.append("⚖️ pas de pesée")
    habit_bits = []
    for h in data.get("habits", []):
        if h["done"] is True:
            habit_bits.append(f"{esc(h['label'])} ✅")
        elif h["done"] is False:
            habit_bits.append(f"{esc(h['label'])} ✗")
        elif h["planned"]:
            habit_bits.append(f"{esc(h['label'])} ?")
    if habit_bits:
        gym_lines.append("🧘 " + " · ".join(habit_bits))
    html_parts.append(bullets(gym_lines))
    text_parts.extend(_strip_tags(line) for line in gym_lines)

    tomorrow = data["tomorrow"]
    lines = tomorrow_lines(tomorrow)
    html_parts.append(heading("📅 Demain", 3) + (bullets(lines) if lines else para("Rien de prévu.")))
    for warning in tomorrow.get("warnings", []):
        html_parts.append(f"<blockquote>⚠️ {esc(warning)}</blockquote>")
    text_parts.append("Demain :")
    text_parts.extend(f"- {_strip_tags(line)}" for line in lines)
    text_parts.extend(f"⚠️ {w}" for w in tomorrow.get("warnings", []))
    if footer_text:
        html_parts.append(footer(footer_text))
        text_parts.append(footer_text)
    return View("".join(html_parts), "\n".join(text_parts))


def _strip_tags(text: str) -> str:
    import re
    return re.sub(r"<[^>]+>", "", text).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


def week_review_view(data: dict, now: datetime) -> View:
    start, end = (date.fromisoformat(d) for d in data["period"])
    title = f"📈 Semaine du {start.day}/{start.month:02d} au {end.day}/{end.month:02d}"
    target = data["target_kcal"]
    rows, text_rows = [], []
    for d in data["days"]:
        day = date.fromisoformat(d["date"])
        kcal = "—" if not d["kcal"] else kcal_range(*d["kcal"])
        mid = (d["kcal"][0] + d["kcal"][1]) / 2 if d["kcal"] else 0
        kcal_cell = f"<b>{esc(kcal)}</b>" if mid >= target[0] else esc(kcal)
        if not d.get("tracked", True):
            rows.append([f"{WEEKDAYS_FR[day.weekday()][:3]}. {day.day}", "<i>hors suivi</i>", "", "",
                         esc(d["session"]) if d["session"] else ""])
            text_rows.append(f"{rows[-1][0]} · hors suivi")
            continue
        rows.append([f"{WEEKDAYS_FR[day.weekday()][:3]}. {day.day}" + ("" if d["confirmed"] else " ·"),
                     esc(num(d["weight"])) if d["weight"] else "—", kcal_cell,
                     esc(str(d["protein_g"])) if d["protein_g"] is not None else "—",
                     esc(d["session"]) if d["session"] else ""])
        text_rows.append(f"{rows[-1][0]} · {_strip_tags(rows[-1][1])} kg · {kcal} kcal · {d['session'] or '-'}")
    summary = []
    if data["weight_avg"] is not None:
        summary.append(f"Poids moyen <b>{esc(num(data['weight_avg'], 2))} kg</b>")
    if data["weekly_gain_kg"] is not None:
        gain = data["weekly_gain_kg"]
        lo, hi = data["target_gain_kg"]
        verdict = "dans la cible" if lo <= gain <= hi else ("trop lent" if gain < lo else "trop rapide")
        summary.append(f"{'+' if gain >= 0 else ''}{esc(num(gain, 2))} kg vs semaine d'avant ({verdict} : "
                       f"+{num(lo)} à +{num(hi)})")
    if data["kcal_avg_confirmed_days"]:
        summary.append(f"≈ {data['kcal_avg_confirmed_days']} kcal/jour (jours confirmés) · cible {target[0]}–{target[1]}")
    summary.append(f"Séances {data['sessions']}/{data['sessions_target']}")
    if data.get("habits"):
        summary.append(" · ".join(f"{esc(h['label'])} {h['done']}/{h['target']}" for h in data["habits"]))
    html_parts = [heading(title), table(rows, header=["Jour", "Poids", "kcal", "Prot.", "Séance"]), bullets(summary),
                  footer(f"kcal en gras = cible atteinte · « · » = jour non confirmé au bilan · maj {now:%H:%M}")]
    return View("".join(html_parts), "\n".join([title] + text_rows + [_strip_tags(s) for s in summary]))


def progress_view(db: Database, training, today: date, weeks: int = 8) -> View:
    """Key lifts over the last weeks: best set of each session (charge × reps, e1RM)."""
    from .training import key_lift_history
    history = key_lift_history(db, training, today - timedelta(days=7 * weeks), today)
    html_parts = [heading(f"📈 Progression · {weeks} semaines")]
    text_parts = [f"Progression · {weeks} semaines"]
    for key, rows in history.items():
        name = training.by_id[key].name
        if not rows:
            html_parts.append(para(f"<b>{esc(name)}</b> : pas encore de données"))
            text_parts.append(f"{name} : pas encore de données")
            continue
        table_rows = [[f"{date.fromisoformat(r['date']):%d/%m}", f"{esc(_kg(r['weight_kg']))} × {r['reps']}",
                       esc(num(r["e1rm"]))] for r in rows[-8:]]
        first, last = rows[0]["e1rm"], rows[-1]["e1rm"]
        change = f"{'+' if last >= first else ''}{num(last - first)} kg de 1RM estimé"
        html_parts.append(heading(f"⭐ {name}", 3) + table(table_rows, header=["Date", "Meilleure série", "1RM est."])
                          + para(f"<i>{esc(change)}</i>"))
        text_parts.append(f"{name} : " + ", ".join(f"{r['date'][5:]} {_kg(r['weight_kg'])}×{r['reps']}" for r in rows[-8:]))
    html_parts.append(footer("1RM estimé (formule d'Epley) : sert à comparer les séances, pas à tester ton max."))
    return View("".join(html_parts), "\n".join(text_parts))


def _kg(value) -> str:
    return (f"{value:.2f}".rstrip("0").rstrip(".")).replace(".", ",") if value else "PDC"


# ---------------------------------------------------------------------- /courses
def shopping_view(data: dict) -> View:
    """The shopping list for the coming days (core.shopping), meant to be forwarded as is."""
    from .shopping import quantity_text, to_buy_text
    start, end = date.fromisoformat(data["start"]), date.fromisoformat(data["end"])
    title = f"🛒 Courses · du {WEEKDAYS_FR[start.weekday()]} {start.day}/{start.month:02d} " \
            f"au {WEEKDAYS_FR[end.weekday()]} {end.day}/{end.month:02d}"
    rows, text_rows = [], []
    for line in data["items"]:
        need = quantity_text(line)
        buy = to_buy_text(line)
        rows.append([f"<b>{esc(line['label'])}</b>", esc(need), f"<b>{esc(buy)}</b>" if "packs" in line else ""])
        text_rows.append(f"{line['label']} : {buy}" + (f" ({need})" if "packs" in line else ""))
    meals = data["meals"]
    detail = (f"{meals.get('breakfast', 0)} petits-déj · {meals.get('snack', 0)} collations · "
              f"{meals.get('home_snack', 0)} goûters")
    notes = [f"Pour {data['days']} jours : {detail}."]
    if data["default_days"]:
        notes.append(f"{data['default_days']} jour(s) sans emploi du temps connu : semaine type.")
    html_parts = [heading(title),
                  table(rows, header=["Article", "Besoin", "À acheter"]) if rows else para("Rien à prévoir."),
                  footer(" ".join(notes) + " Retire ce qui reste à la maison.")]
    return View("".join(html_parts), "\n".join([title, *text_rows, *notes]))


# ---------------------------------------------------------------------- /suivi
MONTHS_SHORT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def _mark(value) -> str:
    return "✅" if value is True else ("❌" if value is False else "▫️")


def consistency_view(data: dict) -> View:
    """Streaks, best streaks and 4-week rates per habit, plus the weight trend (core.consistency)."""
    since = date.fromisoformat(data["since"])
    title = f"📊 Suivi · depuis le {since.day}/{since.month:02d}"
    rows, text_rows = [], []

    def add(label: str, current: str, best: str, rate: str) -> None:
        rows.append([f"<b>{esc(label)}</b>", esc(current), esc(best), esc(rate)])
        text_rows.append(f"{label} : série {current} · record {best} · {rate}")

    def rate_text(m: dict) -> str:
        return f"{m['rate']} % ({m['done']}/{m['judged']})" if m["rate"] is not None else "—"

    gym = data["gym"]
    add(f"🏋️ Salle (≥ {gym['target']}/sem.)", f"{gym['current']} sem.", f"{gym['best']} sem.", rate_text(gym))
    icons = {"posture": "🧘", "neck": "🦒", "kcal": "🍽️", "weigh_in": "⚖️"}
    for m in data["metrics"]:
        label = f"{icons.get(m['id'], '•')} {m['label']}"
        if m.get("weekly"):
            add(f"{label} (≥ {m['target']}/sem.)", f"{m['current']} sem.", f"{m['best']} sem.", rate_text(m))
        else:
            if m["id"] == "kcal":
                label += " (≥ 90 %)"
            add(label, f"{m['current']} j", f"{m['best']} j", rate_text(m))
    html_parts = [heading(title), table(rows, header=["", "Série", "Record", "4 sem."])]
    text_parts = [title, *text_rows]

    week_bits = [f"cette semaine : salle {gym['this_week']}/{gym['target']}"]
    for m in data["metrics"]:
        if m.get("weekly"):
            week_bits.append(f"{m['label'].lower()} {m['this_week']}/{m['target']}")
    html_parts.append(para(esc(" · ".join(week_bits).capitalize())))
    text_parts.append(" · ".join(week_bits).capitalize())

    w = data["weight"]
    if w["avg_7d"] is not None:
        bits = [f"moyenne 7 j <b>{esc(num(w['avg_7d'], 2))} kg</b> ({w['weigh_ins_7d']} pesées)"]
        if w["weekly_change_kg"] is not None:
            lo, hi = w["target_weekly_gain_kg"]
            change = w["weekly_change_kg"]
            bits.append(f"{'+' if change >= 0 else ''}{esc(num(change, 2))} kg/sem. ({esc(w['verdict'])} : "
                        f"+{esc(num(lo))} à +{esc(num(hi))})")
        if w["goal_date"] == "atteint":
            bits.append(f"objectif {esc(num(w['goal_kg']))} kg atteint")
        elif w["goal_date"]:
            goal = date.fromisoformat(w["goal_date"])
            bits.append(f"{esc(num(w['goal_kg']))} kg vers {MONTHS_SHORT[goal.month - 1]} {goal.year} à ce rythme")
        line = "⚖️ " + " · ".join(bits)
    else:
        line = "⚖️ pas encore assez de pesées pour une tendance"
    html_parts.append(para(line))
    text_parts.append(_strip_tags(line))

    daily = [m for m in data["metrics"] if not m.get("weekly")]
    window = date.fromisoformat(data["window_start"])
    first_monday = window - timedelta(days=window.weekday())
    today = date.fromisoformat(data["date"])
    grid = []
    monday = first_monday
    while monday <= today:
        cells = [f"{monday.day}/{monday.month:02d}"]
        for m in daily:
            marks = ""
            for i in range(7):
                d = monday + timedelta(days=i)
                marks += _mark(m["days"].get(d.isoformat())) if d.isoformat() in m["days"] else "　"
            cells.append(marks)
        grid.append(cells)
        monday += timedelta(days=7)
    if grid:
        html_parts.append(details("📅 Jour par jour (lun → dim)", table(
            [[esc(c) for c in row] for row in grid], header=["Sem.", *[m["label"] for m in daily]])))
    html_parts.append(footer("Série = jours (ou semaines) d'affilée, record = meilleure série depuis le début. "
                             "▫️ = pas jugé (jour pas encore fini, pas prévu, ou repas non envoyés) : "
                             "ne casse pas la série. Un jour raté ne défait pas une habitude : regarde le %."))
    return View("".join(html_parts), "\n".join(text_parts))
