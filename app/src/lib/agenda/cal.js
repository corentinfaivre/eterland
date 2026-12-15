// Dates for the Calendrier page: local ISO days (YYYY-MM-DD), weeks from Monday, French labels.
export const MONTHS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
export const MONTHS_SHORT = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
export const WEEKDAYS = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi', 'Samedi', 'Dimanche'];
export const WD_SHORT = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
export const WD_LETTER = ['L', 'M', 'M', 'J', 'V', 'S', 'D'];
export const DAY_KEYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

export const parse = (iso) => { const [y, m, d] = iso.slice(0, 10).split('-').map(Number); return new Date(y, m - 1, d); };
export const iso = (date) => `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
export const add = (day, n) => { const d = parse(day); d.setDate(d.getDate() + n); return iso(d); };
export const addMonths = (day, n) => { const d = parse(day); const t = new Date(d.getFullYear(), d.getMonth() + n, 1); t.setDate(Math.min(d.getDate(), new Date(t.getFullYear(), t.getMonth() + 1, 0).getDate())); return iso(t); };
export const weekday = (day) => (parse(day).getDay() + 6) % 7;            // 0 = Monday
export const monday = (day) => add(day, -weekday(day));
export const monthStart = (day) => `${day.slice(0, 7)}-01`;
export const monthEnd = (day) => { const d = parse(day); return iso(new Date(d.getFullYear(), d.getMonth() + 1, 0)); };
export const days = (first, last) => { const out = []; for (let d = first; d <= last; d = add(d, 1)) out.push(d); return out; };
export const hhmm = (isoTime) => isoTime.slice(11, 16);
export const minutesOf = (isoTime) => Number(isoTime.slice(11, 13)) * 60 + Number(isoTime.slice(14, 16));

// The 6 weeks (42 days) shown for a month, Monday first.
export function monthGrid(day) {
  const first = monday(monthStart(day));
  return Array.from({ length: 42 }, (_, i) => add(first, i));
}

export function label(day, today) {
  if (day === today) return "Aujourd'hui";
  if (day === add(today, 1)) return 'Demain';
  if (day === add(today, -1)) return 'Hier';
  const d = parse(day);
  return `${WEEKDAYS[weekday(day)]} ${d.getDate()} ${MONTHS[d.getMonth()]}`;
}

export function short(day) {
  const d = parse(day);
  return `${WD_SHORT[weekday(day)]}. ${d.getDate()} ${MONTHS_SHORT[d.getMonth()]}`;
}

export const timeRange = (e) => (e.all_day ? 'Journée' : `${hhmm(e.start)} – ${hhmm(e.end)}`);

// Events of one timed day laid out side by side when they overlap: each gets col / cols.
export function columns(list) {
  const timed = list.filter((e) => !e.all_day).map((e) => ({ ...e, a: minutesOf(e.start), b: Math.max(minutesOf(e.start) + 20, e.end.slice(0, 10) > e.start.slice(0, 10) ? 1440 : minutesOf(e.end)) }))
    .sort((x, y) => x.a - y.a || y.b - x.b);
  const out = [];
  let group = [], end = -1;
  const flush = () => {
    const cols = [];
    for (const e of group) {
      let c = cols.findIndex((last) => last <= e.a);
      if (c === -1) { c = cols.length; cols.push(e.b); } else cols[c] = e.b;
      e.col = c;
    }
    for (const e of group) { e.cols = cols.length; out.push(e); }
    group = [];
  };
  for (const e of timed) {
    if (e.a >= end && group.length) flush();
    group.push(e);
    end = Math.max(end, e.b);
  }
  if (group.length) flush();
  return out;
}

export const vibrate = (ms = 8) => { try { navigator.vibrate?.(ms); } catch { /* not on iOS */ } };
