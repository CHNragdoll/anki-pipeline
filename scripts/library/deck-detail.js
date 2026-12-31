/* Native disclosure remains readable without JavaScript. No network or note data. */
(() => {
  const directory = document.querySelector('.deck-directory');
  if (!directory) return;
  if (window.matchMedia('(max-width:760px)').matches) directory.open = false;
  const input = directory.querySelector('input[type=search]');
  if (!input) return;
  input.closest('label').hidden = false;
  const nodes = [...directory.querySelectorAll('li[data-deck-path]')];
  const branches = [...directory.querySelectorAll('li > details')];
  let previous = null;
  const normalize = text => text.normalize('NFKC').trim().toLocaleLowerCase();
  const index = nodes.map(el => normalize(el.dataset.deckPath));
  input.addEventListener('input', () => {
    const terms = normalize(input.value).split(/\s+/).filter(Boolean);
    if (!terms.length) {
      nodes.forEach(node => { node.hidden = false; });
      if (previous) branches.forEach((branch, i) => { branch.open = previous[i]; });
      previous = null;
      directory.querySelector('.dt-no-match').hidden = true;
      return;
    }
    if (!previous) previous = branches.map(branch => branch.open);
    const shown = new Set();
    nodes.forEach((node, i) => {
      if (!terms.every(t => index[i].includes(t))) return;
      for (let entry = node; entry; entry = entry.parentElement.closest('li[data-deck-path]')) shown.add(entry);
    });
    nodes.forEach(node => { node.hidden = !shown.has(node); });
    branches.forEach(branch => { branch.open = shown.has(branch.parentElement); });
    directory.querySelector('.dt-no-match').hidden = shown.size !== 0;
  });
})();
