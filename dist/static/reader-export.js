(() => {
  function selectedRecords() {
    const records = [];
    document.querySelectorAll('#readerResults .reader-group').forEach(group => {
      if (group.hidden) return;
      const heading = group.querySelector('.badge')?.textContent.trim() || '';
      group.querySelectorAll('.reader-card').forEach(card => {
        if (card.hidden || !card.querySelector('.reader-select')?.checked) return;
        const sections = [];
        card.querySelectorAll('.reader-body .section-label').forEach(label => {
          if (label.closest('[data-study-card]') !== card) return;
          const value = label.nextElementSibling;
          if (label.hidden || label.classList.contains('study-concealed') ||
              !value || value.hidden || value.classList.contains('study-concealed')) return;
          const pills = value.querySelectorAll('.word-pill');
          const clone = value.cloneNode(true);
          clone.querySelectorAll('[hidden], .study-concealed').forEach(element => element.remove());
          const text = pills.length
            ? Array.from(pills, pill => pill.textContent.trim()).join('\n')
            : clone.textContent.trim();
          sections.push({label: label.textContent.trim(), text});
        });
        records.push({heading, title: card.querySelector('.reader-card-title').textContent.trim(), sections});
      });
    });
    return records;
  }

  function paragraphs(records) {
    const grantha = document.querySelector('select[name="grantha_id"]');
    const result = [{text: grantha.selectedOptions[0].textContent.trim(), heading: true}];
    let heading = null;
    for (const record of records) {
      if (record.heading !== heading) {
        heading = record.heading;
        result.push({text: heading, heading: true});
      }
      result.push({text: record.title, heading: true});
      for (const section of record.sections) {
        result.push({text: section.label, heading: true}, {text: section.text, heading: false});
      }
    }
    return result;
  }

  function printPdf(records) {
    const frame = document.createElement('iframe');
    frame.title = 'Print selected Reader records';
    frame.style.cssText = 'position:fixed;width:1px;height:1px;left:-10000px;top:0;border:0';
    document.body.append(frame);
    const doc = frame.contentDocument;
    doc.title = 'GranthaDB Reader';
    const style = doc.createElement('style');
    style.textContent = 'body{font-family:Arial,sans-serif;font-size:11pt;line-height:1.5}h2{font-size:15pt}h3{font-size:12pt}p{white-space:pre-wrap;margin:0 0 1em}h2,h3{break-after:avoid}';
    doc.head.append(style);
    for (const item of paragraphs(records)) {
      const element = doc.createElement(item.heading ? 'h3' : 'p');
      element.textContent = item.text;
      doc.body.append(element);
    }
    frame.contentWindow.addEventListener('afterprint', () => frame.remove(), {once: true});
    frame.contentWindow.focus();
    frame.contentWindow.print();
  }

  function xmlText(text) {
    return text.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '\ufffd')
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&apos;');
  }

  function wordDocument(records) {
    const body = paragraphs(records).map(item => {
      const lines = item.text.split(/\r\n|\r|\n/);
      const runs = lines.map((line, index) =>
        (index ? '<w:br/>' : '') + '<w:t xml:space="preserve">' + xmlText(line) + '</w:t>'
      ).join('');
      return '<w:p><w:r>' + (item.heading ? '<w:rPr><w:b/></w:rPr>' : '') +
        runs + '</w:r></w:p>';
    }).join('');
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' +
      '<w:body>' + body + '<w:sectPr/></w:body></w:document>';
  }

  function crc32(bytes) {
    let crc = 0xffffffff;
    for (const byte of bytes) {
      crc ^= byte;
      for (let bit = 0; bit < 8; bit++) crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
    }
    return (crc ^ 0xffffffff) >>> 0;
  }

  function zip(files) {
    const encoder = new TextEncoder();
    const chunks = [];
    const directory = [];
    let offset = 0;
    function header(size) {
      const bytes = new Uint8Array(size);
      return [bytes, new DataView(bytes.buffer)];
    }
    for (const [name, content] of files) {
      const filename = encoder.encode(name);
      const data = encoder.encode(content);
      const crc = crc32(data);
      const [local, l] = header(30);
      l.setUint32(0, 0x04034b50, true);
      l.setUint16(4, 20, true);
      l.setUint16(6, 0x0800, true);
      l.setUint16(12, 0x21, true);
      l.setUint32(14, crc, true);
      l.setUint32(18, data.length, true);
      l.setUint32(22, data.length, true);
      l.setUint16(26, filename.length, true);
      chunks.push(local, filename, data);
      const [central, c] = header(46);
      c.setUint32(0, 0x02014b50, true);
      c.setUint16(4, 20, true);
      c.setUint16(6, 20, true);
      c.setUint16(8, 0x0800, true);
      c.setUint16(14, 0x21, true);
      c.setUint32(16, crc, true);
      c.setUint32(20, data.length, true);
      c.setUint32(24, data.length, true);
      c.setUint16(28, filename.length, true);
      c.setUint32(42, offset, true);
      directory.push(central, filename);
      offset += local.length + filename.length + data.length;
    }
    const size = directory.reduce((sum, part) => sum + part.length, 0);
    const [end, e] = header(22);
    e.setUint32(0, 0x06054b50, true);
    e.setUint16(8, files.length, true);
    e.setUint16(10, files.length, true);
    e.setUint32(12, size, true);
    e.setUint32(16, offset, true);
    return new Blob([...chunks, ...directory, end], {
      type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    });
  }

  function downloadWord(records) {
    const files = [
      ['[Content_Types].xml', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">' +
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>' +
        '<Default Extension="xml" ContentType="application/xml"/>' +
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>' +
        '</Types>'],
      ['_rels/.rels', '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>' +
        '</Relationships>'],
      ['word/document.xml', wordDocument(records)]
    ];
    const url = URL.createObjectURL(zip(files));
    const link = document.createElement('a');
    link.href = url;
    link.download = 'granthadb-reader.docx';
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  function visibleCards(root = document.getElementById('readerResults')) {
    if (!root) return [];
    return Array.from(root.querySelectorAll('.reader-card'))
      .filter(card => !card.hidden && !card.closest('.reader-group')?.hidden);
  }

  function setExpanded(card, expanded) {
    card.querySelector('.reader-body').style.display = expanded ? '' : 'none';
    card.querySelector('.toggle-icon').className =
      'bi toggle-icon ' + (expanded ? 'bi-chevron-up' : 'bi-chevron-down');
  }

  function syncSelection() {
    document.querySelectorAll('#readerResults .reader-group').forEach(group => {
      const box = group.querySelector('.reader-group-select');
      if (!box) return;
      const cards = visibleCards(group);
      const checked = cards.filter(card => card.querySelector('.reader-select').checked).length;
      box.checked = cards.length > 0 && checked === cards.length;
      box.indeterminate = checked > 0 && checked < cards.length;
    });
    const count = visibleCards().filter(card => card.querySelector('.reader-select').checked).length;
    document.querySelectorAll('[data-reader-selection-count]').forEach(badge => {
      badge.textContent = count + ' selected';
    });
  }

  let lastSelected = null;

  document.addEventListener('click', event => {
    const checkbox = event.target.closest('.reader-select');
    if (checkbox) {
      const cards = visibleCards();
      const current = cards.indexOf(checkbox.closest('.reader-card'));
      const previous = cards.indexOf(lastSelected);
      if (event.shiftKey && previous >= 0 && current >= 0) {
        const [start, end] = previous < current ? [previous, current] : [current, previous];
        cards.slice(start, end + 1).forEach(card => {
          card.querySelector('.reader-select').checked = checkbox.checked;
        });
      }
      lastSelected = checkbox.closest('.reader-card');
      syncSelection();
      return;
    }
    const groupBox = event.target.closest('.reader-group-select');
    if (groupBox) {
      visibleCards(groupBox.closest('.reader-group')).forEach(card => {
        card.querySelector('.reader-select').checked = groupBox.checked;
      });
      syncSelection();
      return;
    }
    const groupToggle = event.target.closest('[data-reader-group-toggle]');
    if (groupToggle) {
      visibleCards(groupToggle.closest('.reader-group')).forEach(card => {
        setExpanded(card, groupToggle.dataset.readerGroupToggle === 'expand');
      });
      return;
    }
    const toggle = event.target.closest('[data-reader-toggle]');
    if (toggle) {
      const [action, scope] = toggle.dataset.readerToggle.split('-');
      visibleCards().forEach(card => {
        if (scope === 'all' || card.querySelector('.reader-select').checked) {
          setExpanded(card, action === 'expand');
        }
      });
      return;
    }
    const select = event.target.closest('[data-reader-select]');
    if (select) {
      visibleCards().forEach(card => {
        card.querySelector('.reader-select').checked = select.dataset.readerSelect === 'all';
      });
      lastSelected = null;
      syncSelection();
      return;
    }
    const button = event.target.closest('[data-reader-export]');
    if (!button) return;
    const status = button.closest('.reader-export-controls').querySelector('[data-reader-export-status]');
    status.className = 'small text-danger';
    status.textContent = '';
    const records = selectedRecords();
    if (!records.length) {
      status.textContent = 'Select at least one record, Shloka group, or use Select all to export.';
      return;
    }
    try {
      if (button.dataset.readerExport === 'pdf') printPdf(records);
      else if (button.dataset.readerExport === 'docx') downloadWord(records);
      status.className = 'small text-success';
      status.textContent = 'Exported ' + records.length + ' selected record(s).';
    } catch (error) {
      status.className = 'small text-danger';
      status.textContent = 'Export failed. Please try again.';
      console.error('Reader export failed:', error);
    }
  });
})();
