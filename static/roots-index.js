(() => {
  const query = document.getElementById('root-query');
  const grantha = document.getElementById('root-grantha');
  const cards = [...document.querySelectorAll('.root-card')];
  const params = new URLSearchParams(location.search);
  if (!query.value) query.value = params.get('q') || '';
  if (!grantha.value) grantha.value = params.get('grantha_id') || '';

  function filter(updateUrl = true) {
    const q = query.value.trim().normalize('NFC').toLocaleLowerCase();
    let visible = 0;
    cards.forEach(card => {
      const rootMatches = !q || card.querySelector('.root-heading').textContent
        .normalize('NFC').toLocaleLowerCase().includes(q);
      const occurrenceMatches = [...card.querySelectorAll('.root-occurrence')].filter(row =>
        (!grantha.value || row.dataset.granthaId === grantha.value) &&
        (!q || rootMatches || row.textContent.normalize('NFC').toLocaleLowerCase().includes(q)));
      card.querySelectorAll('.root-occurrence').forEach(row => {
        row.hidden = !occurrenceMatches.includes(row);
      });
      card.hidden = occurrenceMatches.length === 0;
      if (!card.hidden) visible++;
    });
    document.getElementById('root-count').textContent = `${visible} roots`;
    document.getElementById('root-empty').hidden = visible !== 0;
    if (updateUrl) {
      const url = new URL(location.href);
      for (const [key, value] of [['q', query.value.trim()], ['grantha_id', grantha.value]]) {
        if (value) url.searchParams.set(key, value);
        else url.searchParams.delete(key);
      }
      history.replaceState(null, '', url);
    }
  }
  query.addEventListener('input', () => filter());
  grantha.addEventListener('change', () => filter());
  filter(false);
})();
