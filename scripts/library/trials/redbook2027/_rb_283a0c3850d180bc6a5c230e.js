/* Local viewer controls; each original entry owns its tree and examples. */
for (const root of document.querySelectorAll('.etymology')) {
  const prefix = root.querySelector('[data-src]')?.getAttribute('data-src') || '';
  const activate = (element, label, handler) => {
    if (!element) return;
    element.setAttribute('role', 'button');
    element.setAttribute('tabindex', '0');
    element.setAttribute('aria-label', label);
    element.addEventListener('click', event => {
      if (!event.target.closest('a')) handler();
    });
    element.addEventListener('keydown', event => {
      if (event.target === element && (event.key === 'Enter' || event.key === ' ')) {
        event.preventDefault(); handler();
      }
    });
  };
  const parts = [...root.querySelectorAll('.treePart')];
  parts.forEach((part, index) => {
    const button = part.querySelector('.treePartCon');
    const icon = button?.querySelector('.treeIcon');
    if (!icon) return;
    if (index === parts.length - 1) {
      icon.setAttribute('src', prefix + 'min-oval.png');
      return;
    }
    button.setAttribute('aria-expanded', 'true');
    activate(button, '词源树 '+(button.textContent || '').trim(), () => {
      const open = button.getAttribute('aria-expanded') !== 'true';
      button.setAttribute('aria-expanded', String(open));
      icon.setAttribute('src', prefix + (open ? 'tree-close.png' : 'tree-open.png'));
      parts.slice(index + 1).forEach((child, offset) => {
        child.style.display = open ? 'flex' : 'none';
        const next = child.querySelector('.treePartCon');
        if (index + offset + 1 < parts.length - 1) {
          next?.setAttribute('aria-expanded', 'true');
          next?.querySelector('.treeIcon')?.setAttribute('src', prefix + 'tree-close.png');
        }
      });
    });
  });
  for (const section of root.querySelectorAll('.dictSection')) {
    const head = section.querySelector('.sectionHeadDict');
    const content = section.querySelector('.sectionCont');
    const arrow = head?.querySelector('i');
    if (!head || !content || !arrow) continue;
    head.setAttribute('aria-expanded', String(!arrow.classList.contains('activeArrow')));
    activate(head, (head.textContent || '').trim(), () => {
      const open = head.getAttribute('aria-expanded') !== 'true';
      head.setAttribute('aria-expanded', String(open));
      content.style.display = open ? 'block' : 'none';
      arrow.classList.toggle('activeArrow', !open);
    });
  }
  for (const [selector, sentenceClass, activeClass] of [
    ['.derivativeSec .sectionCont', 'derivativeSent', 'activeDeriv'],
    ['.sameRootWord .sectionCont', 'sameRootSent', 'activeSameWord'],
  ]) {
    for (const section of root.querySelectorAll(selector)) {
      const name = section.querySelector('.nameBox');
      const content = section.querySelector('.'+sentenceClass);
      const icon = name?.querySelector('.expandIcon');
      if (!name || !icon) continue;
      if (!content) {icon.setAttribute('src', prefix + 'default-circle.png'); continue;}
      name.setAttribute('aria-expanded', String(content.classList.contains(activeClass)));
      activate(name, (name.textContent || '').trim()+'例句', () => {
        const open = !content.classList.contains(activeClass);
        content.classList.toggle(activeClass, open);
        name.setAttribute('aria-expanded', String(open));
        icon.setAttribute('src', prefix + (open ? 'yellow-open.png' : 'grey-close.png'));
      });
    }
  }
}
