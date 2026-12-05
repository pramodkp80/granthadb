
(() => {
  const form = document.querySelector('.search-bar').closest('form');
  const input = form.elements.q;
  const select = form.elements.grantha_id;
  select.removeAttribute('onchange');
  const clear = document.createElement('a');
  clear.href = '/';
  clear.className = 'btn btn-sm btn-outline-secondary';
  clear.innerHTML = '<i class="bi bi-x"></i> Clear';
  form.querySelector('.row').append(clear);
  const initial = form.closest('.row').nextElementSibling;
  const results = document.createElement('div');
  results.className = 'row justify-content-center';
  results.innerHTML = '<div class="col-lg-9"></div>';
  initial.after(results);
  const area = results.firstElementChild;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const excerpt = (value, n) => {
    const chars = Array.from(value || '');
    return esc(chars.slice(0, n).join('')) + (chars.length > n ? '…' : '');
  };
  let index;
  function show() {
    const params = new URLSearchParams(location.search);
    input.value = params.get('q') || '';
    select.value = params.get('grantha_id') || '';
    const q = input.value.trim().toLocaleLowerCase();
    clear.hidden = !q && !select.value;
    initial.hidden = !!q;
    area.innerHTML = '';
    if (!q || !index) return;
    const granthas = new Map(index.granthas.map(g => [g.id, g]));
    const matches = index.shlokas.filter(s => {
      const g = granthas.get(s.grantha_id);
      const text = [g.grantha_name, g.author, g.description, s.shloka_number,
        s.original_text, s.transliteration, s.kannada_transliteration,
        s.english_translation, s.kannada_anuvada, s.overall_summary,
        JSON.stringify(s.word_meanings || [])].join('\n').toLocaleLowerCase();
      return (!select.value || String(s.grantha_id) === select.value) && text.includes(q);
    });
    const books = index.granthas.filter(g =>
      (!select.value || String(g.id) === select.value) &&
      [g.grantha_name, g.author, g.description].join('\n').toLocaleLowerCase().includes(q));
    if (!matches.length && !books.length) {
      area.innerHTML = `<div class="text-center py-5 text-muted"><i class="bi bi-search fs-1 d-block mb-2"></i>No results found for "<strong>${esc(input.value.trim())}</strong>"</div>`;
      return;
    }
    area.innerHTML = (books.length ? `<p class="text-muted small mb-3"><strong>${books.length}</strong> grantha(s) matching "<strong>${esc(input.value.trim())}</strong>"</p>` +
      books.map(g => `<div class="card mb-3 result-card"><div class="card-body"><span class="badge badge-grantha text-white me-2">${esc(g.grantha_name)}</span>
        <a href="/granthas/${g.id}/shlokas/" class="btn btn-sm btn-outline-primary"><i class="bi bi-list-ul me-1"></i>Shlokas</a>
        ${g.author ? `<p class="text-muted small mt-2 mb-0">${esc(g.author)}</p>` : ''}</div></div>`).join('') : '') +
      `<p class="text-muted small mb-3"><strong>${matches.length}</strong> shloka(s) matching "<strong>${esc(input.value.trim())}</strong>"</p>` +
      matches.map(s => `<div class="card mb-3 result-card"><div class="card-body">
        <div class="d-flex justify-content-between align-items-start mb-2"><div>
        <span class="badge badge-grantha text-white me-2">${esc(granthas.get(s.grantha_id).grantha_name)}</span>
        <span class="badge bg-secondary">Shloka #${esc(s.shloka_number)}</span></div>
        <a href="/shlokas/${s.id}/" class="btn btn-sm btn-outline-primary"><i class="bi bi-eye me-1"></i>View</a></div>
        ${s.transliteration ? `<div class="shloka-text small mb-2">${excerpt(s.transliteration, 200)}</div>` : ''}
        ${s.overall_summary ? `<p class="text-muted small mb-0">${excerpt(s.overall_summary, 180)}</p>` : ''}
        </div></div>`).join('');
  }
  function submit() {
    const params = new URLSearchParams();
    if (input.value.trim()) params.set('q', input.value.trim());
    if (select.value) params.set('grantha_id', select.value);
    history.pushState(null, '', '/' + (params.size ? '?' + params : ''));
    show();
  }
  form.addEventListener('submit', event => { event.preventDefault(); submit(); });
  select.addEventListener('change', submit);
  window.addEventListener('popstate', show);
  fetch('/data/search_index.json').then(r => {
    if (!r.ok) throw new Error(`Search index: HTTP ${r.status}`);
    return r.json();
  }).then(data => { index = data; show(); }).catch(error => {
    area.textContent = 'Unable to load the search index. Please reload the page.';
    area.className = 'col-lg-9 alert alert-danger';
    console.error(error);
  });
})();
