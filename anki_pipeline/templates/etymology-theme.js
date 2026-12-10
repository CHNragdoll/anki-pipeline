/* Apply an explicit host theme in the sandboxed etymology viewer. */
(() => {
  const rootStyle = document.documentElement;
  let studyScheme = null;
  window.addEventListener('message', event => {
    const { type, scheme } = event.data || {};
    const validScheme = scheme === 'dark' || scheme === 'light';
    if (type === 'cigen:appearance' && event.source === window.top && validScheme) {
      studyScheme = scheme;
      rootStyle.dataset.cigenTheme = scheme;
      return;
    }
    if (event.source !== window.parent || type !== 'cigen:theme') return;
    if (!studyScheme && validScheme) rootStyle.dataset.cigenTheme = scheme;
    else if (!studyScheme && scheme === null) delete rootStyle.dataset.cigenTheme;
  });
})();
