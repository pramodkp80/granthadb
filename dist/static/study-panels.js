(() => {
  const grammarLabel = 'Sanskrit Grammar & Pada Breakdown (व्याकरणम् / ವ್ಯಾಕರಣ)';
  const rawLabels = new Set(['Original Text', 'Transliteration', 'Transliteration (IAST)', 'Kannada Transliteration']);
  const panels = new WeakMap();
  let serial = 0;
  function init() {
    document.querySelectorAll('[data-study-card]').forEach(card => {
      if (panels.has(card)) return;
      const body = card.querySelector('.reader-body') || card;
      const labels = [...body.children].filter(element => element.classList.contains('section-label'));
      if (!labels.length) return;
      const panel = document.createElement('div');
      panel.className = 'study-panel';
      panel.dataset.studyTab = 'meaning';
      const bar = document.createElement('div');
      bar.className = 'study-tab-bar';
      const tabs = document.createElement('div');
      tabs.className = 'study-tabs';
      tabs.setAttribute('role', 'tablist');
      tabs.setAttribute('aria-label', 'Sanskrit study sections');
      const content = document.createElement('div');
      content.className = 'study-panel-sections';
      const id = 'study-panel-' + ++serial;
      content.id = id;
      content.setAttribute('role', 'tabpanel');
      const buttons = [];
      const grammar = body.querySelector('.sanskrit-grammar');
      const counts = {
        sandhi: grammar?.querySelectorAll('.grammar-sandhi > li').length || 0,
        words: grammar?.querySelectorAll('.grammar-table tbody > tr').length || body.querySelectorAll('.word-pill').length,
      };
      for (const [tab, title] of [
        ['meaning', 'Meaning & Anvaya'],
        ['sandhi', `Sandhi (${counts.sandhi})`],
        ['words', `Word Grammar (${counts.words})`],
      ]) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'study-tab';
        button.dataset.studyTabButton = tab;
        button.id = id + '-' + tab;
        button.setAttribute('role', 'tab');
        button.setAttribute('aria-controls', id);
        button.disabled = tab !== 'meaning' && !counts[tab];
        button.textContent = title;
        tabs.append(button);
        buttons.push(button);
      }
      const expand = document.createElement('button');
      expand.type = 'button';
      expand.className = 'btn btn-sm btn-outline-secondary study-expand-all';
      expand.textContent = 'Expand All';
      expand.setAttribute('aria-expanded', 'false');
      expand.setAttribute('aria-controls', id);
      bar.append(tabs, expand);
      panel.append(bar, content);
      const rawSections = [];
      labels.forEach(label => {
        const value = label.nextElementSibling;
        if (!value) return;
        const section = document.createElement('div');
        section.className = 'study-section';
        section.dataset.studySection = label.textContent.trim() === grammarLabel ? 'grammar' :
          label.textContent.trim() === 'Word-by-Word Meanings' ? 'words' : 'meaning';
        if (rawLabels.has(label.textContent.trim())) {
          section.classList.add('study-raw-section');
          section.dataset.rawLabel = label.textContent.trim();
          label.before(section);
          section.append(label, value);
          rawSections.push(section);
        } else {
          content.append(section);
          section.append(label, value);
        }
      });
      if (rawSections.some(section => section.dataset.rawLabel === 'Original Text')) {
        card.classList.add('study-has-original');
      }
      const sourceSwitcher = document.querySelector('.script-switcher');
      if (sourceSwitcher) {
        const local = sourceSwitcher.cloneNode(true);
        local.classList.add('study-card-scripts');
        local.querySelector('[data-script-status]')?.remove();
        local.querySelector('.text-muted')?.remove();
        rawSections[0]?.before(local);
      }
      const controls = [...body.children].find(element => element.classList.contains('study-controls'));
      if (controls) controls.before(panel);
      else body.append(panel);
      function select(tab) {
        panel.dataset.studyTab = tab;
        panel.classList.remove('study-expanded');
        card.classList.remove('study-show-all');
        expand.setAttribute('aria-expanded', 'false');
        buttons.forEach(button => {
          const selected = button.dataset.studyTabButton === tab;
          button.setAttribute('aria-selected', String(selected));
          button.tabIndex = selected ? 0 : -1;
        });
        content.setAttribute('aria-labelledby', id + '-' + tab);
        window.initGlossaryPopovers?.();
      }
      tabs.addEventListener('click', event => {
        const button = event.target.closest('[data-study-tab-button]');
        if (button && !button.disabled) select(button.dataset.studyTabButton);
      });
      tabs.addEventListener('keydown', event => {
        if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
        event.preventDefault();
        const enabled = buttons.filter(button => !button.disabled);
        const current = enabled.indexOf(document.activeElement);
        const index = event.key === 'Home' ? 0 : event.key === 'End' ? enabled.length - 1 :
          (current + (event.key === 'ArrowRight' ? 1 : -1) + enabled.length) % enabled.length;
        select(enabled[index].dataset.studyTabButton);
        enabled[index].focus();
      });
      expand.addEventListener('click', () => {
        const expanded = panel.classList.toggle('study-expanded');
        card.classList.toggle('study-show-all', expanded);
        expand.setAttribute('aria-expanded', String(expanded));
        if (expanded) buttons.forEach(button => button.setAttribute('aria-selected', 'false'));
        else select(panel.dataset.studyTab);
        window.initGlossaryPopovers?.();
      });
      panels.set(card, {panel});
      select('meaning');
    });
    document.querySelectorAll('[data-study-card]').forEach(card => {
      card.classList.toggle('study-recall', Boolean(document.querySelector('[data-study-toggle]')?.checked));
      card.querySelectorAll('.study-section, .study-raw-section').forEach(section => {
        if (section.closest('[data-study-card]') !== card) return;
        const label = section.querySelector('.section-label');
        const value = label?.nextElementSibling;
        section.classList.toggle('study-section-empty', Boolean(
          !label || label.hidden || label.classList.contains('study-concealed') ||
          !value || value.hidden || value.classList.contains('study-concealed')
        ));
      });
    });
    window.initSanskritScripts?.();
  }
  window.initStudyPanels = init;
  init();
})();
