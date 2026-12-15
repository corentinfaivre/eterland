// Small JSON client. Cookies are HttpOnly: the page never sees the session token.
export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

async function request(method, path, body) {
  const response = await fetch(path, {
    method,
    credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, data.detail || `Erreur ${response.status}`);
  return data;
}

export const api = {
  me: () => request('GET', '/api/me'),
  login: (password) => request('POST', '/api/login', { password }),
  logout: () => request('POST', '/api/logout'),
  history: (agent, before) => request('GET', `/api/chat/${agent}${before ? `?before=${before}` : ''}`),
  life: {
    day: (day) => request('GET', `/api/life${day ? `?day=${day}` : ''}`),
    check: (day, id, checked) => request('POST', '/api/life/check', { day, id, checked }),
    water: (day, count) => request('POST', '/api/life/water', { day, count }),
    waterTarget: (day, target) => request('PUT', `/api/life/water/target?day=${day}`, target ?? {}),
    note: (day, text) => request('POST', '/api/life/note', { day, text }),
    layout: (page) => request('GET', `/api/life/layout/${page}`),
    saveLayout: (page, modules) => request('PUT', `/api/life/layout/${page}`, { modules }),
    level: (day, key, value) => request('POST', `/api/life/${key}`, { day, value }),
    weight: (day, kg) => request('POST', '/api/life/weight', { day, kg }),
    precheck: (day, on) => request('POST', `/api/life/precheck?day=${day}`, { on }),
    addReminder: (day, text) => request('POST', `/api/life/reminders?day=${day}`, { text }),
    doneReminder: (day, id, done) => request('PATCH', `/api/life/reminders/${id}?day=${day}`, { done }),
    deleteReminder: (day, id) => request('DELETE', `/api/life/reminders/${id}?day=${day}`),
  },
  gym: {
    page: (month) => request('GET', `/api/gym${month ? `?month=${month}` : ''}`),
    catalog: () => request('GET', '/api/gym/catalog'),
    addExercise: (body) => request('POST', '/api/gym/catalog', body),
    exercise: (ref) => request('GET', `/api/gym/exercises/${encodeURIComponent(ref)}`),
    info: (refs) => request('GET', `/api/gym/info?refs=${refs.map(encodeURIComponent).join(',')}`),
    workouts: (before) => request('GET', `/api/gym/workouts${before ? `?before=${encodeURIComponent(before)}` : ''}`),
    workout: (id) => request('GET', `/api/gym/workouts/${encodeURIComponent(id)}`),
    deleteWorkout: (id) => request('DELETE', `/api/gym/workouts/${encodeURIComponent(id)}`),
    editWorkout: (id, changes) => request('PUT', `/api/gym/workouts/${encodeURIComponent(id)}`, changes),
    stats: (span = '90') => request('GET', `/api/gym/stats?span=${encodeURIComponent(span)}`),
    addMark: (mark) => request('POST', '/api/gym/marks', mark),
    deleteMark: (id) => request('DELETE', `/api/gym/marks/${id}`),
    live: () => request('GET', '/api/gym/live'),
    start: (session) => request('POST', '/api/gym/live', { session }),
    save: (live) => request('PUT', '/api/gym/live', live),
    discard: () => request('DELETE', '/api/gym/live'),
    finish: (body) => request('POST', '/api/gym/live/finish', body),
    plans: () => request('GET', '/api/gym/plans'),
    adopt: (n) => request('POST', `/api/gym/plans/${n}`),
    importCsv: async (text) => {
      const response = await fetch('/api/gym/import', { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'text/csv' }, body: text });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new ApiError(response.status, data.detail || `Erreur ${response.status}`);
      return data;
    },
  },
};

// A message to Coach from the Salle page (with the live session as context).
export function sendGymCoach(text, onEvent) {
  return streamPost('/api/gym/coach', { text }, onEvent);
}

// POST a chat message and read the server-sent events of the answer.
export function sendChat(agent, text, onEvent) {
  return streamPost(`/api/chat/${agent}`, { text }, onEvent);
}

// A meal from the Life page (text and/or photo as a data: URL): Coach answers like in the chat.
export function sendMeal(meal, onEvent) {
  return streamPost('/api/life/meal', meal, onEvent);
}

async function streamPost(path, body, onEvent) {
  const response = await fetch(path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new ApiError(response.status, data.detail || `Erreur ${response.status}`);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let cut;
    while ((cut = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      for (const line of block.split('\n')) {
        if (line.startsWith('data:')) onEvent(JSON.parse(line.slice(5)));
      }
    }
  }
}
