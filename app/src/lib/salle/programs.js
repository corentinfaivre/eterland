// Colours of the calendar: each program period (a "program" mark starts one) gets its colour, start and note
// marks show as a dot.
export const BASE = 'var(--heat-3)';
export const PALETTE = ['#4f7fe0', '#2f9e80', '#a66ad9', '#d99a2b', '#d6455d'];
export const DOTS = { start: 'var(--good)', note: 'var(--class)' };

export function periods(marks = []) {
  const programs = marks.filter((m) => m.kind === 'program').sort((a, b) => a.date.localeCompare(b.date));
  // the program in use keeps the page colour, older ones take the palette
  const list = [{ from: '', label: programs.length ? 'Avant' : 'Programme actuel' },
    ...programs.map((m) => ({ from: m.date, label: m.label, mark: m }))];
  return list.map((p, i) => ({ ...p, color: i === list.length - 1 ? BASE : PALETTE[(list.length - 2 - i) % PALETTE.length] }));
}

export function programAt(list, iso) {
  let found = list[0];
  for (const p of list) if (p.from <= iso) found = p;
  return found;
}

// { iso: { fill, dot, title } } for MonthGrid
export function calendarDays(sessions = [], marks = []) {
  const list = periods(marks);
  const out = {};
  for (const s of sessions) {
    const p = programAt(list, s.date);
    const prev = out[s.date];
    out[s.date] = { fill: p.color, title: prev ? `${prev.title}, ${s.title}` : s.title };
  }
  for (const m of marks) {
    const color = m.kind === 'program' ? programAt(list, m.date).color : DOTS[m.kind] ?? DOTS.note;
    out[m.date] = { ...(out[m.date] ?? {}), dot: color, title: [out[m.date]?.title, m.label].filter(Boolean).join(' · ') };
  }
  return out;
}
