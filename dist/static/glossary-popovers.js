// Glossary popovers that open on tap/click (iOS Safari never focuses <button> on tap,
// so the 'focus' trigger fails on phones). Only one popover stays open at a time.
(() => {
  const open = new Set();
  function hideAll(except) {
    open.forEach(button => {
      if (button === except) return;
      const popover = bootstrap.Popover.getInstance(button);
      if (popover) popover.hide(); else open.delete(button);
    });
  }
  document.addEventListener('click', event => {
    if (event.target.closest('.glossary-term, .glossary-popover')) return;
    hideAll();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') hideAll();
  });
  window.initGlossaryPopovers = root => {
    root.querySelectorAll('.glossary-term').forEach(button => {
      if (bootstrap.Popover.getInstance(button)) return;
      new bootstrap.Popover(button, {
        trigger: 'click',
        // Side placements cannot shift back into a narrow viewport, so phones use top/bottom.
        placement: () => (window.innerWidth < 576 ? 'bottom' : 'auto'),
        container: 'body',
        html: true,
        customClass: 'glossary-popover',
        fallbackPlacements: ['bottom', 'top'],
        content() {
          const card = button.closest('.reader-card');
          const template = Array.from(card.querySelectorAll('template[data-glossary-content]'))
            .find(t => t.dataset.glossaryContent === button.dataset.glossaryTerm);
          return template ? template.innerHTML : '';
        }
      });
      button.addEventListener('show.bs.popover', () => { hideAll(button); open.add(button); });
      button.addEventListener('hidden.bs.popover', () => open.delete(button));
    });
  };
})();
