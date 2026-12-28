// The menu at the top of every demo page. The modules do not need this file.
const PAGES = [['medallions', 'Medallions'], ['fan', 'Fan and tree'], ['maps', 'Places'], ['routes', 'Journeys'], ['overlays', 'Old maps'], ['scans', 'Scans']];
const here = location.pathname.split('/').at(-2);
const nav = document.createElement('nav');
nav.setAttribute('aria-label', 'Demo pages');
nav.innerHTML = PAGES.map(([folder, name]) => `<a href="../${folder}/demo.html"${folder === here ? ' aria-current="page"' : ''}>${name}</a>`).join('') + '<button type="button" class="theme">Light or dark</button>';
nav.querySelector('button').addEventListener('click', () => {
  const dark = document.documentElement.dataset.theme ? document.documentElement.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  document.documentElement.dataset.theme = dark ? 'light' : 'dark';
});
document.querySelector('main').prepend(nav);
