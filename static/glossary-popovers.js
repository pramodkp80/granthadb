// Glossary popovers for the Reader. Popovers are created lazily on the first tap/click
// (large Granthas have thousands of terms) and use the 'click' trigger because iOS
// Safari never focuses a <button> on tap. Only one popover stays open at a time.
(() => {
  let current = null;
  function hide() {
    if (current) bootstrap.Popover.getInstance(current)?.hide();
    current = null;
  }
  function contentFor(button) {
    const id = button.dataset.glossaryTerm;
    const template = Array.from(document.querySelectorAll('template[data-glossary-content]'))
      .find(t => t.dataset.glossaryContent === id);
    return template ? template.innerHTML : '';
  }
  document.addEventListener('click', event => {
    const button = event.target.closest('.glossary-term');
    if (!button) {
      if (!event.target.closest('.glossary-popover')) hide();
      return;
    }
    event.preventDefault();
    let popover = bootstrap.Popover.getInstance(button);
    if (!popover) {
      popover = new bootstrap.Popover(button, {
        trigger: 'manual',
        // Side placements cannot shift back into a narrow viewport, so phones use top/bottom.
        placement: () => (window.innerWidth < 576 ? 'bottom' : 'auto'),
        fallbackPlacements: ['bottom', 'top'],
        container: 'body',
        html: true,
        customClass: 'glossary-popover',
        content: () => contentFor(button)
      });
    }
    if (current === button) { hide(); return; }
    hide();
    current = button;
    popover.show();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape') hide();
  });
  // Kept for callers that re-render Reader results; disposes popovers of removed buttons.
  window.initGlossaryPopovers = () => {
    if (current && (!document.body.contains(current) || current.closest('.study-concealed, [hidden]'))) hide();
  };
})();
