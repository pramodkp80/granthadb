(() => {
  if (!document.getElementById('practice-card')) return;
  fetch('/data/practice_deck.json')
    .then(response => {
      if (!response.ok) throw new Error(`Practice deck: HTTP ${response.status}`);
      return response.json();
    })
    .then(deck => {
      if (!deck || !Array.isArray(deck.cards) || !Array.isArray(deck.grantha_options)) {
        throw new Error('Practice deck has an invalid format.');
      }
      initialize(deck);
    })
    .catch(error => {
      const empty = document.getElementById('practice-empty');
      empty.hidden = false;
      empty.className = 'alert alert-danger';
      empty.textContent = 'Practice data could not be loaded. Please reload the page.';
      document.getElementById('practice-card').hidden = true;
      console.error(error);
    });

  function initialize(deck) {
  const key = 'granthadb_practice_v1';
  const scripts = new Set(['devanagari', 'kannada', 'iast']);
  const granthaSelect = document.getElementById('practice-grantha');
  const modeSelect = document.getElementById('practice-mode');
  const front = document.getElementById('practice-front');
  const back = document.getElementById('practice-back');
  const source = document.getElementById('practice-source');
  const sourceLink = document.getElementById('practice-source-link');
  const flipButton = document.getElementById('practice-flip');
  const ratings = [...document.querySelectorAll('[data-rating]')];
  const empty = document.getElementById('practice-empty');
  const cardElement = document.getElementById('practice-card');
  let state = {cards: {}, script: 'devanagari'};
  let selected = 'devanagari';
  let current = null;
  let flipped = false;
  let lastId = '';
  const escape = value => String(value ?? '').replace(/[&<>"']/g, char =>
    ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
  const displayed = variants => variants?.[selected] || variants?.iast || '';

  function report(message) {
    let node = document.getElementById('practice-status');
    if (!node) {
      node = document.createElement('p');
      node.id = 'practice-status';
      node.className = 'text-danger small';
      node.setAttribute('role', 'status');
      cardElement.before(node);
    }
    node.textContent = message;
  }

  try {
    const saved = localStorage.getItem(key);
    if (saved) {
      const parsed = JSON.parse(saved);
      if (!parsed || typeof parsed !== 'object' ||
          !parsed.cards || typeof parsed.cards !== 'object' ||
          (parsed.script && !scripts.has(parsed.script))) {
        throw new Error('Stored practice progress has an invalid format.');
      }
      state = {cards: parsed.cards, script: parsed.script || 'devanagari'};
      selected = state.script;
    }
  } catch (error) {
    report(`Practice progress could not be loaded: ${error.message}`);
    state = {cards: {}, script: 'devanagari'};
    selected = 'devanagari';
  }

  function persist() {
    state.script = selected;
    try {
      localStorage.setItem(key, JSON.stringify(state));
      const statusNode = document.getElementById('practice-status');
      if (statusNode) statusNode.textContent = '';
      return true;
    } catch (error) {
      report(`Progress is active for this page but could not be saved: ${error.message}`);
      return false;
    }
  }

  function activeCards() {
    return deck.cards.filter(card =>
      card.mode === modeSelect.value &&
      (!granthaSelect.value || String(card.grantha_id) === granthaSelect.value));
  }

  function updateStats() {
    const now = Date.now();
    const cards = deck.cards.filter(card =>
      !granthaSelect.value || String(card.grantha_id) === granthaSelect.value);
    const due = cards.filter(card => (state.cards[card.id]?.dueAt || 0) <= now).length;
    const mastered = cards.filter(card => (state.cards[card.id]?.intervalDays || 0) >= 21).length;
    document.getElementById('practice-due').textContent = String(due);
    document.getElementById('practice-mastered').textContent = String(mastered);
  }

  function frontMarkup(card) {
    const primary = card.mode === 'pada' ? displayed(card.front.word)
      : card.mode === 'sandhi' ? displayed(card.front.surface)
        : displayed(card.front.verse);
    const context = card.mode === 'pada'
      ? displayed(deck.contexts[card.front.context_id]) : '';
    return `<div class="practice-main-prompt">${escape(primary || '—')}</div>` +
      (context ? `<div class="practice-context">${escape(context)}</div>` : '');
  }

  function backMarkup(card) {
    if (card.mode === 'pada') {
      const rows = [
        ['Root / Dhātu', displayed(card.back.root)],
        ['Grammar', displayed(card.back.grammar)],
        ['Samāsa', displayed(card.back.samasa)],
        ['Vigraha', displayed(card.back.vigraha)],
        ['Meaning · English', card.back.meaning_en],
        ['ಅರ್ಥ · ಕನ್ನಡ', card.back.meaning_kn],
        ['Meaning', card.back.meaning],
      ].filter(([, value]) => value);
      return rows.map(([label, value]) =>
        `<div><strong>${escape(label)}:</strong> ${escape(value)}</div>`).join('');
    }
    if (card.mode === 'sandhi') {
      const rules = card.back.rules.map(rule =>
        `<div><strong>${escape(selected === 'kannada' ? rule.name_kn :
          selected === 'iast' ? rule.name_en : rule.name_sa)}</strong> — ${escape(rule.sutra)}</div>`).join('');
      return `<div><strong>Split / सन्धिविच्छेदः:</strong> ${escape(displayed(card.back.split))}</div>${rules}`;
    }
    return `<div><strong>Padaccheda:</strong><div class="practice-context">${escape(displayed(card.back.padaccheda))}</div></div>` +
      `<div><strong>Anvaya:</strong><div class="practice-context">${escape(displayed(card.back.anvaya))}</div></div>`;
  }

  function showCard(card) {
    current = card;
    flipped = false;
    cardElement.dataset.cardId = card?.id || '';
    cardElement.hidden = !card;
    empty.hidden = !!card;
    if (!card) {
      source.textContent = '';
      front.textContent = '';
      back.textContent = '';
      return;
    }
    source.textContent = `${card.record_label} · ${card.grantha_name}`;
    sourceLink.href = card.url;
    sourceLink.textContent = 'Open record';
    front.innerHTML = frontMarkup(card);
    back.innerHTML = backMarkup(card);
    back.hidden = true;
    flipButton.firstChild.textContent = 'Show answer ';
    ratings.forEach(button => { button.disabled = true; });
  }

  function chooseCard() {
    const cards = activeCards();
    if (!cards.length) {
      showCard(null);
      updateStats();
      return;
    }
    const now = Date.now();
    const due = cards.filter(card => (state.cards[card.id]?.dueAt || 0) <= now);
    const candidates = due.length ? due : cards;
    let choices = candidates.filter(card => card.id !== lastId);
    if (!choices.length) choices = candidates;
    const card = choices[Math.floor(Math.random() * choices.length)];
    lastId = card.id;
    showCard(card);
    updateStats();
  }

  function flip() {
    if (!current) return;
    flipped = !flipped;
    front.hidden = flipped;
    back.hidden = !flipped;
    flipButton.firstChild.textContent = flipped ? 'Show prompt ' : 'Show answer ';
    ratings.forEach(button => { button.disabled = !flipped; });
  }

  function rate(rating) {
    if (!current || !flipped) return;
    const previous = state.cards[current.id] || {};
    let ease = Number.isFinite(previous.easeFactor) ? previous.easeFactor : 2.5;
    let repetitions = previous.repetitions || 0;
    let intervalDays = previous.intervalDays || 0;
    if (rating === 'again') {
      repetitions = 0;
      intervalDays = 0;
      ease = Math.max(1.3, ease - 0.2);
      state.cards[current.id] = {
        dueAt: Date.now() + 60_000, intervalDays, easeFactor: ease,
        repetitions, updatedAt: Date.now(),
      };
    } else {
      intervalDays = rating === 'easy'
        ? (repetitions === 0 ? 4 : Math.max(4, Math.round(intervalDays * (ease + 0.15))))
        : (repetitions === 0 ? 1 : repetitions === 1 ? 6 : Math.max(1, Math.round(intervalDays * ease)));
      repetitions += 1;
      if (rating === 'easy') ease = Math.min(3.0, ease + 0.15);
      state.cards[current.id] = {
        dueAt: Date.now() + intervalDays * 86_400_000, intervalDays,
        easeFactor: ease, repetitions, updatedAt: Date.now(),
      };
    }
    persist();
    chooseCard();
  }

  document.querySelectorAll('[data-practice-script]').forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.practiceScript === selected));
    button.addEventListener('click', () => {
      selected = button.dataset.practiceScript;
      document.querySelectorAll('[data-practice-script]').forEach(item =>
        item.setAttribute('aria-pressed', String(item === button)));
      persist();
      showCard(current);
    });
  });
  granthaSelect.addEventListener('change', chooseCard);
  modeSelect.addEventListener('change', chooseCard);
  flipButton.addEventListener('click', flip);
  document.getElementById('practice-next').addEventListener('click', chooseCard);
  ratings.forEach(button => button.addEventListener('click', () => rate(button.dataset.rating)));
  document.getElementById('practice-reset').addEventListener('click', () => {
    if (!confirm('Reset all Practice Workbench progress on this browser?')) return;
    state = {cards: {}, script: selected};
    persist();
    chooseCard();
  });
  document.addEventListener('keydown', event => {
    if (event.altKey || event.ctrlKey || event.metaKey ||
        ['INPUT', 'SELECT', 'TEXTAREA', 'A'].includes(event.target.tagName) ||
        event.target.isContentEditable) return;
    if (event.code === 'Space') {
      event.preventDefault();
      flip();
    } else if (event.key === '1') rate('again');
    else if (event.key === '2') rate('good');
    else if (event.key === '3') rate('easy');
  });
  chooseCard();
  }
})();
