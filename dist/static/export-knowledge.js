
(() => {
  const input = document.querySelector('#knowledge-query');
  const form = input.closest('form');
  const clear = document.createElement('a');
  clear.href = '/knowledge-base/';
  clear.className = 'btn btn-outline-secondary';
  clear.textContent = 'Clear';
  form.querySelector('.input-group').append(clear);
  const wrappers = Array.from(document.querySelectorAll('div[id^="term-"]'));
  const count = form.nextElementSibling;
  const empty = document.createElement('div');
  empty.className = 'text-center py-5 text-muted';
  empty.textContent = 'No reference entries found.';
  form.after(empty);
  let terms;
  function searchable(t) {
    const fields = [t.term, t.script, t.kannada, t.category, ...(t.aliases || [])];
    for (const key of ['definition', 'example', 'grammar']) {
      const value = t[key];
      if (typeof value === 'string') fields.push(value);
      else if (value) fields.push(...Object.values(value).filter(v => typeof v === 'string'));
    }
    for (const s of t.sources || []) fields.push([s.title, s.locator, s.note].join(' '));
    return fields.join(' ').toLocaleLowerCase();
  }
  function show() {
    const params = new URLSearchParams(location.search);
    input.value = params.get('q') || '';
    const q = input.value.trim().toLocaleLowerCase();
    const selected = (params.get('term') || '').trim();
    clear.hidden = !q && !selected;
    let visible = 0;
    wrappers.forEach(wrapper => {
      const id = wrapper.id.slice(5);
      const term = terms.get(id);
      const match = term && (!q || searchable(term).includes(q)) && (!selected || id === selected);
      wrapper.hidden = !match;
      const card = wrapper.querySelector('article');
      card.classList.toggle('border', !!selected && id === selected);
      card.classList.toggle('border-2', !!selected && id === selected);
      card.classList.toggle('border-warning', !!selected && id === selected);
      if (match) visible++;
    });
    count.textContent = `${visible} reference entries`;
    empty.hidden = visible !== 0;
  }
  form.addEventListener('submit', event => {
    event.preventDefault();
    const params = new URLSearchParams();
    if (input.value.trim()) params.set('q', input.value.trim());
    history.pushState(null, '', '/knowledge-base/' + (params.size ? '?' + params : ''));
    show();
  });
  window.addEventListener('popstate', show);
  fetch('/data/glossary.json').then(r => {
    if (!r.ok) throw new Error(`Glossary data: HTTP ${r.status}`);
    return r.json();
  }).then(data => { terms = new Map(data.map(t => [t.id, t])); show(); }).catch(error => {
    empty.hidden = false;
    empty.className = 'alert alert-danger';
    empty.textContent = 'Unable to load the glossary. Please reload the page.';
    console.error(error);
  });
})();
