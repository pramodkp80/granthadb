(() => {
  const buttons = [...document.querySelectorAll('[data-sanskrit-select]')];
  if (!buttons.length) return;
  const key = 'granthadb_script_v1';
  const status = document.querySelector('[data-script-status]');
  const scripts = new Set(['devanagari', 'kannada', 'iast']);
  let selected = 'devanagari';
  try {
    const saved = localStorage.getItem(key);
    if (saved && !scripts.has(saved)) throw new Error('Unknown saved script');
    if (saved) selected = saved;
  } catch (error) {
    status.textContent = 'Script preference could not be read: ' + error.message;
  }
  function init() {
    buttons.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.sanskritSelect === selected)));
    document.querySelectorAll('[data-sanskrit-script]').forEach(span => {
      span.hidden = span.dataset.sanskritScript !== selected;
    });
    window.initGlossaryPopovers?.();
  }
  buttons.forEach(button => button.addEventListener('click', () => {
    selected = button.dataset.sanskritSelect;
    try {
      localStorage.setItem(key, selected);
      status.textContent = '';
    } catch (error) {
      status.textContent = 'This script is shown, but the preference could not be saved: ' + error.message;
    }
    init();
  }));
  window.initSanskritScripts = init;
  init();
})();
