(() => {
  const toggle = document.querySelector('[data-study-toggle]');
  if (!toggle) return;
  const key = 'granthadb_study_v1';
  const status = document.querySelector('[data-study-status]');
  const order = new Map([
    ['Padaccheda (Sandhi Split)', 1],
    ['Anvaya (Prose Order)', 2],
    ['Word-by-Word Meanings', 3],
    ['Sanskrit Grammar & Pada Breakdown (व्याकरणम् / ವ್ಯಾಕರಣ)', 3],
    ['English Translation', 4],
    ['Kannada Anuvada', 4],
    ['Overall Summary', 5],
  ]);
  const rawLabels = new Set(['Original Text', 'Transliteration', 'Transliteration (IAST)', 'Kannada Transliteration']);
  const records = new WeakMap();
  let state = {mode: false, studied: {}};

  function readState() {
    try {
      const saved = localStorage.getItem(key);
      if (!saved) return;
      const parsed = JSON.parse(saved);
      if (!parsed || typeof parsed.mode !== 'boolean' || !parsed.studied ||
          typeof parsed.studied !== 'object' || Array.isArray(parsed.studied) ||
          Object.values(parsed.studied).some(value => typeof value !== 'boolean')) {
        throw new Error('Invalid saved study progress');
      }
      state.studied = parsed.studied;
    } catch (error) {
      status.textContent = 'Saved study progress could not be read: ' + error.message;
    }
  }
  function save() {
    try {
      localStorage.setItem(key, JSON.stringify({mode: false, studied: state.studied}));
      status.textContent = '';
    } catch (error) {
      status.textContent = 'Progress is available for this visit but could not be saved: ' + error.message;
    }
  }
  function visible(card) {
    return !card.closest('[hidden]');
  }
  function paint(card) {
    const record = records.get(card);
    record.raw.forEach(layer => {
      layer.label.hidden = state.mode ? false : layer.labelHidden;
      layer.value.hidden = state.mode ? false : layer.valueHidden;
    });
    const steps = [...new Set(record.layers
      .filter(layer => !layer.label.hidden && !layer.value.hidden)
      .map(layer => layer.step))].sort((a, b) => a - b);
    record.layers.forEach(layer => {
      const concealed = state.mode && steps.indexOf(layer.step) >= record.revealed;
      layer.label.classList.toggle('study-concealed', concealed);
      layer.value.classList.toggle('study-concealed', concealed);
    });
    record.controls.hidden = !state.mode;
    record.next.disabled = record.revealed >= steps.length;
    record.all.disabled = record.next.disabled;
    record.counter.textContent = steps.length
      ? `Revealed: ${Math.min(record.revealed, steps.length)} / ${steps.length}`
      : 'No analytical layers in this view';
    record.mark.setAttribute('aria-pressed', String(state.studied[card.dataset.studyCard] === true));
    record.mark.textContent = state.studied[card.dataset.studyCard] === true ? 'Studied ✓' : 'Mark Studied';
  }
  function init() {
    toggle.checked = state.mode;
    document.querySelector('[data-study-mode-label]').textContent =
      state.mode ? 'Study Mode — recall before revealing' : 'Reading Mode';
    const cards = [...document.querySelectorAll('[data-study-card]')];
    cards.forEach(card => {
      if (!records.has(card)) {
        const body = card.querySelector('.reader-body') || card;
        const layers = [];
        const raw = [];
        [...body.querySelectorAll('.section-label')].filter(label =>
          label.closest('[data-study-card]') === card &&
          (label.parentElement === body || label.parentElement.classList.contains('study-section') ||
           label.parentElement.classList.contains('study-raw-section'))
        ).forEach(label => {
          const step = order.get(label.textContent.trim());
          const value = label.nextElementSibling;
          if (label.classList.contains('section-label') && step && value &&
              value.textContent.trim()) layers.push({label, value, step});
          if (label.classList.contains('section-label') && rawLabels.has(label.textContent.trim()) && value) {
            raw.push({label, value, labelHidden: label.hidden, valueHidden: value.hidden});
          }
        });
        const controls = document.createElement('div');
        controls.className = 'study-controls d-flex flex-wrap align-items-center gap-2 mt-3';
        controls.innerHTML =
          '<button type="button" class="btn btn-sm btn-outline-primary" data-study-action="next">Reveal Next</button>' +
          '<button type="button" class="btn btn-sm btn-outline-primary" data-study-action="all">Reveal All</button>' +
          '<button type="button" class="btn btn-sm btn-outline-secondary" data-study-action="reset">Reset</button>' +
          '<button type="button" class="btn btn-sm btn-outline-success" data-study-action="mark" aria-pressed="false">Mark Studied</button>' +
          '<span class="small text-muted" data-study-counter aria-live="polite"></span>';
        body.append(controls);
        records.set(card, {
          layers, raw, controls, revealed: 0,
          next: controls.querySelector('[data-study-action="next"]'),
          all: controls.querySelector('[data-study-action="all"]'),
          mark: controls.querySelector('[data-study-action="mark"]'),
          counter: controls.querySelector('[data-study-counter]'),
        });
      }
      paint(card);
    });
    const selected = cards.filter(visible);
    const studied = selected.filter(card => state.studied[card.dataset.studyCard] === true);
    document.querySelector('[data-study-progress]').textContent = `Studied: ${studied.length} / ${selected.length}`;
    window.initGlossaryPopovers?.();
    window.initStudyPanels?.();
  }
  toggle.addEventListener('change', () => {
    state.mode = toggle.checked;
    document.querySelectorAll('[data-study-card]').forEach(card => {
      if (records.has(card)) records.get(card).revealed = 0;
    });
    save();
    init();
  });
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-study-action]');
    if (!button) return;
    const card = button.closest('[data-study-card]');
    const record = records.get(card);
    if (button.dataset.studyAction === 'next') record.revealed++;
    if (button.dataset.studyAction === 'all') record.revealed = 5;
    if (button.dataset.studyAction === 'reset') record.revealed = 0;
    if (button.dataset.studyAction === 'mark') {
      const id = card.dataset.studyCard;
      state.studied[id] = state.studied[id] !== true;
      save();
    }
    init();
  });
  window.addEventListener('storage', event => {
    if (event.key === key || event.key === null) {
      state.studied = {};
      readState();
      init();
    }
  });
  window.initStudyMode = init;
  readState();
  init();
})();
