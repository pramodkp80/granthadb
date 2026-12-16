
(() => {
  const form = document.querySelector('select[name="grantha_id"]').closest('form');
  const filterCard = form.closest('.card');
  const output = document.createElement('div');
  filterCard.after(output);
  const clear = document.createElement('a');
  clear.href = '/reader/';
  clear.className = 'btn btn-outline-secondary';
  clear.innerHTML = '<i class="bi bi-x-lg me-1"></i>Clear';
  clear.hidden = true;
  form.querySelector('button[type="submit"]').parentElement.append(clear);
  const labels = {
    'Original Text':'original_text', 'Transliteration (IAST)':'transliteration',
    'Kannada Transliteration':'kannada_transliteration',
    'Padaccheda (Sandhi Split)':'padaccheda', 'Anvaya (Prose Order)':'anvaya',
    'Padapāṭha (पदपाठः)':'padaccheda',
    'English Translation':'english_translation', 'Kannada Anuvada':'kannada_anuvada',
    'Word-by-Word Meanings':'word_meanings', 'Overall Summary':'overall_summary',
    'Sanskrit Grammar & Pada Breakdown (व्याकरणम् / ವ್ಯಾಕರಣ)':'grammar'
  };
  const levels = {
    shloka:['shloka'], teeka:['teeka'], shloka_teeka:['shloka','teeka'],
    tippani:['tippani'], all:['shloka','teeka','tippani']
  };
  const cache = {};
  let request = 0;
  function fetchJSON(url) {
    return fetch(url).then(r => {
      if (!r.ok) throw new Error(`Reader data ${url}: HTTP ${r.status}`);
      return r.json();
    });
  }
  function load(gid) {
    cache[gid] ||= fetchJSON('/data/reader/' + encodeURIComponent(gid) + '.json').then(async manifest => {
      const chunks = await Promise.all(manifest.shlokas.map(item => fetchJSON(item.url)));
      return {...manifest, chunks};
    });
    return cache[gid];
  }
  function show() {
    const params = new URLSearchParams(location.search);
    form.elements.grantha_id.value = params.get('grantha_id') || '';
    form.elements.level.value = params.get('level') || 'shloka';
    if (!form.elements.level.value) form.elements.level.value = 'shloka';
    window.syncTippaniAuthors(params.get('tippani_author') || '');
    const author = form.elements.tippani_author.disabled ? '' : form.elements.tippani_author.value;
    let sections = params.getAll('sections');
    if (params.get('grantha_id') && !sections.length) sections = Object.values(labels);
    form.querySelectorAll('input[name="sections"]').forEach(c => {
      c.checked = sections.includes(c.value);
      c.closest('.form-check').style.background = c.checked ? '#fff3cd' : '#fff';
    });
    output.querySelectorAll('.glossary-term').forEach(button => {
      bootstrap.Popover.getInstance(button)?.dispose();
    });
    output.replaceChildren();
    window.initStudyMode?.();
    output.className = '';
    clear.hidden = !params.has('grantha_id');
    const gid = form.elements.grantha_id.value;
    const mine = ++request;
    if (!gid || !sections.length) return;
    output.innerHTML = '<div class="text-center py-5 text-muted" role="status"><div class="spinner-border mb-2" aria-hidden="true"></div><div>Loading Reader content…</div></div>';
    load(gid).then(grantha => {
      if (mine !== request) return;
      output.replaceChildren();
      render(grantha, sections, author);
    }).catch(error => {
      delete cache[gid];
      if (mine !== request) return;
      output.className = 'alert alert-danger';
      output.textContent = 'Unable to load the reader data. Check your connection and press Show again.';
      console.error(error);
    });
  }
  function render(grantha, sections, author) {
    const page = new DOMParser().parseFromString(grantha.rendered, 'text/html');
    const results = page.querySelector('#readerResults');
    if (!results) {
      output.innerHTML = '<div class="text-center py-5 text-muted border rounded">No content found for the selected sections and level.</div>';
      return;
    }
    const glossary = results.querySelector('.glossary-popover-templates');
    grantha.chunks.forEach(chunk => {
      if (!chunk.rendered) return;
      const template = document.createElement('template');
      template.innerHTML = chunk.rendered;
      results.insertBefore(template.content, glossary);
    });
    let count = 0;
    results.querySelectorAll('.reader-card').forEach(card => {
      const kind = card.dataset.kind;
      let visible = false;
      card.querySelectorAll('.reader-body > .section-label').forEach(label => {
        const section = labels[label.textContent.trim()];
        if (!section) throw new Error('Unrecognised reader section: ' + label.textContent);
        const keep = sections.includes(section);
        label.hidden = !keep;
        label.nextElementSibling.hidden = !keep;
        visible ||= keep;
      });
      card.hidden = !visible || !(levels[form.elements.level.value] || []).includes(kind) ||
        (kind === 'tippani' && author && card.dataset.author !== author);
      if (!card.hidden) count++;
    });
    results.querySelectorAll('.reader-group').forEach(group => {
      group.hidden = !Array.from(group.querySelectorAll('.reader-card')).some(c => !c.hidden);
    });
    if (!count) {
      output.innerHTML = '<div class="text-center py-5 text-muted border rounded"><i class="bi bi-inbox fs-1 d-block mb-2"></i>No content found for the selected sections and level.</div>';
      return;
    }
    const controls = page.querySelector('.reader-export-controls');
    const header = controls.previousElementSibling;
    header.querySelector('h5').replaceChildren(
      document.createTextNode(count + ' result(s) — '),
      Object.assign(document.createElement('span'), {className:'fw-normal', textContent:grantha.grantha_name})
    );
    output.append(header, controls, results);
    window.applyPhase4RoleFilter?.();
    window.initGlossaryPopovers(output);
    window.initSanskritScripts?.();
    window.initStudyMode?.();
  }
  function submit() {
    const params = new URLSearchParams(new FormData(form));
    history.pushState(null, '', '/reader/' + (params.size ? '?' + params : ''));
    show();
  }
  form.addEventListener('submit', event => { event.preventDefault(); submit(); });
  window.addEventListener('popstate', show);
  show();
})();
