(() => {
  const form = document.getElementById('grammar-filters');
  const query = document.getElementById('grammar-query');
  const category = document.getElementById('grammar-category');
  const cards = [...document.querySelectorAll('.grammar-reference')];
  const search = new Map(cards.map(card => [card, card.textContent.normalize('NFC').toLocaleLowerCase()]));
  const params = new URLSearchParams(location.search);
  query.value = params.get('q') || '';
  category.value = params.get('category') || '';
  function filter(updateURL = true) {
    const q = query.value.trim().normalize('NFC').toLocaleLowerCase();
    let count = 0;
    cards.forEach(card => {
      card.hidden = !((!category.value || card.dataset.category === category.value) &&
        (!q || search.get(card).includes(q)));
      if (!card.hidden) count++;
    });
    document.getElementById('grammar-count').textContent = `${count} / ${cards.length} patterns`;
    document.getElementById('grammar-empty').hidden = count !== 0;
    if (updateURL) {
      const url = new URL(location.href);
      for (const [key, value] of [['q', query.value.trim()], ['category', category.value]]) {
        if (value) url.searchParams.set(key, value);
        else url.searchParams.delete(key);
      }
      history.replaceState(null, '', url);
    }
  }
  form.addEventListener('submit', event => { event.preventDefault(); filter(); });
  query.addEventListener('input', () => filter());
  category.addEventListener('change', () => filter());
  filter(false);
})();
