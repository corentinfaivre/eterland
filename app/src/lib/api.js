// Small JSON client. Cookies are HttpOnly: the page never sees the session token.
export class ApiError extends Error {
  constructor(status, message, data = null) {
    super(message);
    this.status = status;
    this.data = data;       // the whole answer, for the pages that need more than the message
  }
}

// A file as it is, in the body.
async function raw(path, body) {
  forget();
  const response = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/octet-stream' }, body });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, data.detail || `Erreur ${response.status}`);
  return data;
}

// The last answer of each address, in memory only: coming back to a page shows it at once, then the fresh one
// replaces it. Any change (or ten minutes, or a new day) forgets everything, so nothing out of date is shown.
const kept = new Map();
let writes = 0;
function forget() { writes += 1; kept.clear(); }
export function peek(path) {
  const hit = kept.get(path);
  const fresh = hit && Date.now() - hit.at < 600000 && new Date(hit.at).getDate() === new Date().getDate();
  return fresh ? hit.data : null;
}

async function request(method, path, body) {
  const before = writes;
  if (method !== 'GET') forget();
  const response = await fetch(path, {
    method,
    credentials: 'same-origin',
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) forget();
  if (!response.ok) throw new ApiError(response.status, data.detail || `Erreur ${response.status}`, data);
  if (method !== 'GET') forget();
  else if (before === writes) kept.set(path, { at: Date.now(), data });
  return data;
}

export const api = {
  me: () => request('GET', '/api/me'),
  login: (password) => request('POST', '/api/login', { password }),
  logout: () => request('POST', '/api/logout'),
  history: (agent, before) => request('GET', `/api/chat/${agent}${before ? `?before=${before}` : ''}`),
  life: {
    day: (day) => request('GET', `/api/life${day ? `?day=${day}` : ''}`),
    history: (days = 30) => request('GET', `/api/life/history?days=${days}`),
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
  agenda: {
    range: (first, last) => request('GET', `/api/agenda?first=${first}&last=${last}`),
    overview: () => request('GET', '/api/agenda/overview'),
    day: (day) => request('GET', `/api/agenda/day?day=${day}`),
    sync: () => request('POST', '/api/agenda/sync'),
    addCalendar: (body) => request('POST', '/api/agenda/calendars', body),
    editCalendar: (id, body) => request('PATCH', `/api/agenda/calendars/${id}`, body),
    deleteCalendar: (id) => request('DELETE', `/api/agenda/calendars/${id}`),
    addEvent: (body) => request('POST', '/api/agenda/events', body),
    editEvent: (id, body) => request('PATCH', `/api/agenda/events/${id}`, body),
    deleteEvent: (id, only) => request('DELETE', `/api/agenda/events/${id}${only ? `?only=${only}` : ''}`),
    todo: () => request('GET', '/api/agenda/todo'),
    addTask: (body) => request('POST', '/api/agenda/tasks', body),
    editTask: (id, body) => request('PATCH', `/api/agenda/tasks/${id}`, body),
    deleteTask: (id) => request('DELETE', `/api/agenda/tasks/${id}`),
    addList: (body) => request('POST', '/api/agenda/lists', body),
    editList: (id, body) => request('PATCH', `/api/agenda/lists/${id}`, body),
    deleteList: (id) => request('DELETE', `/api/agenda/lists/${id}`),
    addHabit: (body) => request('POST', '/api/agenda/habits', body),
    editHabit: (id, body) => request('PATCH', `/api/agenda/habits/${encodeURIComponent(id)}`, body),
    deleteHabit: (id) => request('DELETE', `/api/agenda/habits/${encodeURIComponent(id)}`),
    logHabit: (id, day, done) => request('POST', `/api/agenda/habits/${encodeURIComponent(id)}/log`, { day, done }),
    habitStats: (id) => request('GET', `/api/agenda/habits/${encodeURIComponent(id)}/stats`),
    journal: (day) => request('GET', `/api/agenda/journal${day ? `?day=${day}` : ''}`),
    journalMonth: (month) => request('GET', `/api/agenda/journal/month/${month}`),
    saveJournal: (day, body) => request('PUT', `/api/agenda/journal/${day}`, body),
    presets: (page) => request('GET', `/api/agenda/presets/${page}`),
    savePreset: (page, name, modules) => request('POST', `/api/agenda/presets/${page}`, { name, modules }),
    deletePreset: (page, name) => request('DELETE', `/api/agenda/presets/${page}/${encodeURIComponent(name)}`),
  },
  mail: {
    page: () => request('GET', '/api/mail'),
    sort: () => request('POST', '/api/mail/sort'),
    state: (id, done) => request('POST', `/api/mail/${id}/state`, { done }),
    draft: (id, how) => request('POST', `/api/mail/${id}/draft`, { how }),
    keep: (id, body) => request('POST', `/api/mail/drafts/${id}/keep`, { body }),
    drop: (id) => request('POST', `/api/mail/drafts/${id}/drop`),
    file: (id, index, folder = '') => request('POST', `/api/mail/${id}/file`, { index, folder }),
    imap: (body) => request('PUT', '/api/mail/imap', body),
    rclone: (remote) => request('PUT', '/api/mail/rclone', { remote }),
  },
  briefing: {
    get: (day) => request('GET', `/api/briefing${day ? `?day=${day}` : ''}`),
    read: (day) => request('POST', '/api/briefing/read', { day }),
    run: () => request('POST', '/api/briefing/run'),
  },
  system: {
    overview: () => request('GET', '/api/system'),
    metrics: (span) => request('GET', `/api/system/metrics?span=${span}`),
    service: (id) => request('GET', `/api/system/services/${encodeURIComponent(id)}`),
    agent: (id) => request('GET', `/api/system/agents/${encodeURIComponent(id)}`),
    runs: (limit = 40) => request('GET', `/api/system/runs?limit=${limit}`),
    seen: () => request('POST', '/api/system/alerts/seen'),
    backup: () => request('POST', '/api/system/backup'),
  },
  settings: {
    all: () => request('GET', '/api/settings'),
    look: () => request('GET', '/api/settings/look'),
    option: (key, value) => request('PUT', `/api/settings/options/${key}`, { value }),
    addAccount: (body) => request('POST', '/api/settings/accounts', body),
    removeAccount: (id) => request('DELETE', `/api/settings/accounts/${encodeURIComponent(id)}`),
    googleStart: (body) => request('POST', '/api/settings/google/start', body ?? {}),
    mode: (id, mode) => request('PUT', `/api/settings/calendars/${id}/mode`, { mode }),
    sync: () => request('POST', '/api/settings/sync'),
  },
  studio: {
    page: () => request('GET', '/api/atelier'),
    job: (id) => request('GET', `/api/atelier/jobs/${id}`),
    file: (id, name, download) => `/api/atelier/jobs/${id}/files/${encodeURIComponent(name)}${download ? '?download=true' : ''}`,
    add: (body) => request('POST', '/api/atelier/jobs', body),
    // name: preview | feedback | move | published | accept | retry | cancel
    act: (id, name, body) => request('POST', `/api/atelier/jobs/${id}/${name}`, body),
    seen: (id) => request('POST', `/api/atelier/notes/${id}/seen`),
    texts: (id, body) => request('POST', `/api/atelier/jobs/${id}/texts`, body),
    start: (day) => request('PUT', '/api/atelier/start', { day }),
    addStory: (body) => request('POST', '/api/atelier/stories', body),
    dropStory: (id) => request('DELETE', `/api/atelier/stories/${id}`),
    autoPublish: (on) => request('PUT', '/api/atelier/publish', { on }),
    clean: (ids) => request('POST', '/api/atelier/clean', { ids }),
    song: (file) => `/api/atelier/library/${encodeURIComponent(file)}`,
    // A finished video, sent in pieces so that a cut of the network only costs one of them.
    addVideo: async (file, body, onprogress) => {
      const upload = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, '0')).join('');
      let at = 0;
      let misses = 0;
      while (at < file.size) {
        try {
          const { size } = await raw(`/api/atelier/upload/${upload}?at=${at}`, file.slice(at, at + 4e6));
          misses = size > at ? 0 : misses + 1;
          at = size;
          onprogress?.(at / file.size);
        } catch (e) {
          if (e instanceof ApiError && e.status < 500 || e.status === 507) throw e;
          misses += 1;
        }
        if (misses > 5) throw new ApiError(0, "L'envoi s'est arrêté : vérifie ta connexion et recommence.");
        if (misses) await new Promise((ok) => setTimeout(ok, misses * 1500));
      }
      return request('POST', '/api/atelier/own', { ...body, upload, name: file.name });
    },
    addCapture: (file) => raw('/api/atelier/stats', file),
    addSong: (file, title, note) => raw(`/api/atelier/music?${new URLSearchParams({ name: file.name, title, note })}`, file),
  },
  // Notes: the page lists excerpts, `get` reads one text. A change names the version it was made on (`rev`).
  notes: {
    page: () => request('GET', '/api/notes'),
    summary: () => request('GET', '/api/notes/summary'),
    search: (q) => request('GET', `/api/notes/search?${new URLSearchParams({ q })}`),
    get: (id) => request('GET', `/api/notes/${id}`),
    add: (body) => request('POST', '/api/notes', body),
    edit: (id, body) => request('PUT', `/api/notes/${id}`, body),
    pin: (id, on) => request('POST', `/api/notes/${id}/pin`, { on }),
    remove: (id, forever = false) => request('DELETE', `/api/notes/${id}${forever ? '?forever=true' : ''}`),
    restore: (id) => request('POST', `/api/notes/${id}/restore`),
    versions: (id) => request('GET', `/api/notes/${id}/versions`),
    addFolder: (body) => request('POST', '/api/notes/folders', body),
    editFolder: (id, body) => request('PUT', `/api/notes/folders/${id}`, body),
    removeFolder: (id) => request('DELETE', `/api/notes/folders/${id}`),
    picture: (blob) => raw('/api/notes/files', blob),
    look: (file) => raw(`/api/notes/import/look?${new URLSearchParams({ name: file.name })}`, file),
    bringIn: (file, groups) => raw(`/api/notes/import?${new URLSearchParams([['name', file.name], ...groups.map((g) => ['group', g])])}`, file),
  },
  // Finance: every change answers with the whole page.
  finance: {
    page: () => request('GET', '/api/finance'),
    summary: () => request('GET', '/api/finance/summary'),
    refresh: () => request('POST', '/api/finance/refresh'),
    // kind: subs | cards | projects | moves | assets
    add: (kind, body) => request('POST', `/api/finance/${kind}`, body),
    edit: (kind, id, body) => request('PUT', `/api/finance/${kind}/${id}`, body),
    remove: (kind, id) => request('DELETE', `/api/finance/${kind}/${id}`),
    end: (id, endOn, confirmed) => request('POST', `/api/finance/subs/${id}/end`, { end_on: endOn, confirmed }),
    // name: confirm | keep | charged
    act: (id, name) => request('POST', `/api/finance/subs/${id}/${name}`),
    search: (q) => request('GET', `/api/finance/search?${new URLSearchParams({ q })}`),
    price: (id, price) => request('PUT', `/api/finance/assets/${id}/price`, { price }),
    trade: (id, body) => request('POST', `/api/finance/assets/${id}/trades`, body),
    removeTrade: (id) => request('DELETE', `/api/finance/trades/${id}`),
  },
  // The QG: missions given to Athéna, planning of the team, memory the agents share.
  qg: {
    missions: () => request('GET', '/api/qg/missions'),
    send: (text) => request('POST', '/api/qg/missions', { text }),
    answer: (id, step, text) => request('POST', `/api/qg/missions/${id}/steps/${step}`, { text }),
    again: (id) => request('POST', `/api/qg/missions/${id}/again`),
    done: (id) => request('POST', `/api/qg/missions/${id}/done`),
    remove: (id) => request('DELETE', `/api/qg/missions/${id}`),
    planning: () => request('GET', '/api/qg/planning'),
    brain: () => request('GET', '/api/qg/brain'),
    remember: (body, id) => request(id ? 'PUT' : 'POST', `/api/qg/brain${id ? `/${id}` : ''}`, body),
    forget: (id) => request('DELETE', `/api/qg/brain/${id}`),
    guide: (agent, file) => request('GET', `/api/qg/guides/${encodeURIComponent(agent)}/${file.split('/').map(encodeURIComponent).join('/')}`),
  },
  pauses: {
    all: () => request('GET', '/api/pauses'),
    pause: (scope, target, hours, reason = '') => request('POST', '/api/pauses', { scope, target, hours, reason }),
    resume: (scope, target) => request('DELETE', `/api/pauses/${scope}/${encodeURIComponent(target)}`),
  },
  watches: {
    status: () => request('GET', '/api/watches'),
    garminLogin: (email, password) => request('POST', '/api/watches/garmin/login', { email, password }),
    garminCode: (ticket, code) => request('POST', '/api/watches/garmin/code', { ticket, code }),
    sync: (provider) => request('POST', `/api/watches/${provider}/sync`),
    unlink: (provider) => request('DELETE', `/api/watches/${provider}`),
    appleKey: () => request('POST', '/api/watches/apple/key'),
  },
  sport: {
    page: () => request('GET', '/api/sport'),
    list: (before, sport) => request('GET', `/api/sport/activities?${new URLSearchParams({ ...(before ? { before } : {}), ...(sport ? { sport_id: sport } : {}) })}`),
    activity: (id) => request('GET', `/api/sport/activities/${id}`),
    add: (body) => request('POST', '/api/sport/activities', body),
    edit: (id, body) => request('PATCH', `/api/sport/activities/${id}`, body),
    remove: (id) => request('DELETE', `/api/sport/activities/${id}`),
    progress: (sport, days) => request('GET', `/api/sport/progress/${encodeURIComponent(sport)}?days=${days}`),
    goals: (body) => request('PUT', '/api/sport/goals', body),
    addSport: (body) => request('POST', '/api/sport/sports', body),
  },
  nutrition: {
    page: (day, month) => request('GET', `/api/nutrition?${new URLSearchParams({ ...(day ? { day } : {}), ...(month ? { month } : {}) })}`),
    day: (day) => request('GET', `/api/nutrition/day${day ? `?day=${day}` : ''}`),
    foods: (q = '', scope = 'all', limit = 30) => request('GET', `/api/nutrition/foods?${new URLSearchParams({ q, scope, limit })}`),
    offSearch: (q) => request('GET', `/api/nutrition/foods/off?${new URLSearchParams({ q })}`),
    keepOff: (code) => request('POST', `/api/nutrition/foods/off/${encodeURIComponent(code)}`),
    food: (key) => request('GET', `/api/nutrition/foods/${encodeURIComponent(key)}`),
    addFood: (food) => request('POST', '/api/nutrition/foods', food),
    editFood: (key, food) => request('PUT', `/api/nutrition/foods/${encodeURIComponent(key)}`, food),
    deleteFood: (key) => request('DELETE', `/api/nutrition/foods/${encodeURIComponent(key)}`),
    favorite: (key, on) => request('PUT', `/api/nutrition/foods/${encodeURIComponent(key)}/favorite`, { on }),
    barcode: (code) => request('GET', `/api/nutrition/barcode/${encodeURIComponent(code)}`),
    addMeal: (meal) => request('POST', '/api/nutrition/meals', meal),
    meal: (id) => request('GET', `/api/nutrition/meals/${id}`),
    editMeal: (id, changes) => request('PUT', `/api/nutrition/meals/${id}`, changes),
    deleteMeal: (id) => request('DELETE', `/api/nutrition/meals/${id}`),
    fixed: (day, slot, eaten) => request('POST', '/api/nutrition/fixed', { day, slot, eaten }),
    targets: (t) => request('PUT', '/api/nutrition/targets', t),
  },
  health: {
    page: () => request('GET', '/api/health'),
    saveSleep: (body) => request('POST', '/api/health/sleep', body),
    deleteSleep: (day) => request('DELETE', `/api/health/sleep/${day}`),
    corps: () => request('GET', '/api/health/corps'),
    saveCorps: (body) => request('POST', '/api/health/corps', body),
    addPhoto: (body) => request('POST', '/api/health/photos', body),
    deletePhoto: (id) => request('DELETE', `/api/health/photos/${id}`),
    meditation: () => request('GET', '/api/health/meditation'),
    saveMeditation: (body) => request('POST', '/api/health/meditation', body),
    deleteMeditation: (id) => request('DELETE', `/api/health/meditation/${id}`),
    saveMeditationPlan: (days) => request('POST', '/api/health/meditation/plan', { days }),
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
    feats: () => request('GET', '/api/gym/feats'),
    addFeat: (body) => request('POST', '/api/gym/feats', body),
    deleteFeat: (id) => request('DELETE', `/api/gym/feats/${id}`),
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

// A message to Milon from the Sport page (the week as context).
export function sendSportCoach(text, onEvent) {
  return streamPost('/api/sport/coach', { text }, onEvent);
}

// The AI scan of the Nutrition page: photo and/or text -> Coach; the `done` event carries `result`.
export function sendScan(scan, onEvent) {
  return streamPost('/api/nutrition/scan', scan, onEvent);
}

// A message to Coach from the Nutrition page (the day's totals as context).
export function sendNutritionCoach(text, onEvent, day) {
  return streamPost('/api/nutrition/coach', { text, day }, onEvent);
}

// A message to Coach from the Calendrier page (tab and day shown as context).
export function sendAgendaCoach(text, tab, day, onEvent) {
  return streamPost('/api/agenda/coach', { text, tab, day }, onEvent);
}

// A message to Thémis, the Réglages agent (Claude Code on the server; Coach if it is not installed).
export function sendThemis(text, onEvent) {
  return streamPost('/api/settings/themis', { text }, onEvent);
}

// POST a chat message and read the server-sent events of the answer.
export function sendChat(agent, text, onEvent) {
  return streamPost(`/api/chat/${agent}`, { text }, onEvent);
}

// A message to Calliope, with the names of the captures already sent (api.studio.addCapture).
export function sendCalliope(text, images, onEvent) {
  return streamPost('/api/chat/calliope', { text, images }, onEvent);
}

// A message to Joseph, with the state of the Finance page added by the server.
export function sendJoseph(text, onEvent) {
  return streamPost('/api/finance/joseph', { text }, onEvent);
}

// A message to Mnémosyne; `note` is the id of the note open on the page, if any.
export function sendMnemosyne(text, note, onEvent) {
  return streamPost('/api/notes/mnemosyne', { text, note }, onEvent);
}

// A message to Iris, with the sorted mail added by the server.
export function sendIris(text, onEvent) {
  return streamPost('/api/mail/chat', { text }, onEvent);
}

// A meal from the Life page (text and/or photo as a data: URL): Coach answers like in the chat.
export function sendMeal(meal, onEvent) {
  return streamPost('/api/life/meal', meal, onEvent);
}

async function streamPost(path, body, onEvent) {
  try { return await stream(path, body, onEvent); } finally { forget(); }
}

async function stream(path, body, onEvent) {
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
