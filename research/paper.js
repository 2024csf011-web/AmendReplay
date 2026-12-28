(() => {
  const variants = {
    correct: {
      counts: [15, 21, 25],
      label: 'Correct routes out of 32',
      caption: 'R4 matched 10 more labels than the original router. It sent 19 messages for human review, including all seven errors.'
    },
    review: {
      counts: [8, 16, 19],
      label: 'Messages sent for review out of 32',
      caption: 'The study marked 12 messages for review. R4 referred all 12 and seven more, including four cancellations, two edits and one approval.'
    }
  };
  const group = document.querySelector('.switch');
  const controls = group.querySelectorAll('button');
  const figure = document.querySelector('.results');
  const rows = figure.querySelectorAll('.barrow');
  function draw(mode) {
    const data = variants[mode];
    controls.forEach(btn => btn.setAttribute('aria-pressed', String(btn.dataset.mode === mode)));
    figure.setAttribute('aria-label', data.label);
    rows.forEach((row, i) => {
      row.querySelector('i').style.width = data.counts[i] / 32 * 100 + '%';
      row.querySelector('b').textContent = data.counts[i] + ' / 32';
    });
    figure.querySelector('figcaption').textContent = data.caption;
  }
  controls.forEach(btn => btn.addEventListener('click', () => draw(btn.dataset.mode)));
  draw('correct');
  group.hidden = false;

  const copy = document.querySelector('#copy-citation');
  const citation = document.querySelector('#citation');
  const status = document.querySelector('#copied');
  let reset;
  copy.hidden = false;
  copy.addEventListener('click', async () => {
    clearTimeout(reset);
    try {
      await navigator.clipboard.writeText(citation.textContent.trim());
      copy.querySelector('span').textContent = 'Copied';
      status.textContent = 'Citation copied.';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(citation);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      status.textContent = 'Citation selected. Use Ctrl+C or ⌘C to copy.';
    }
    reset = setTimeout(() => {
      status.textContent = '';
      copy.querySelector('span').textContent = 'Copy citation';
    }, 4200);
  });
})();
