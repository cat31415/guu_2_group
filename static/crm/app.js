(() => {
  const menu = document.querySelector('.menu-toggle');
  menu?.addEventListener('click', () => {
    const open = document.getElementById('sidebar').classList.toggle('open');
    menu.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('click', (e) => {
    if (menu && !e.target.closest('.sidebar') && !e.target.closest('.menu-toggle')) {
      document.getElementById('sidebar').classList.remove('open');
      menu.setAttribute('aria-expanded', 'false');
    }
  });
  document.querySelectorAll('form[data-confirm]').forEach(form => {
    form.addEventListener('submit', event => {if (!confirm(form.dataset.confirm)) event.preventDefault();});
  });
  const photos = document.querySelector('input[data-max-photos]');
  photos?.addEventListener('change', () => {
    const limit = Number(photos.dataset.maxPhotos);
    photos.setCustomValidity(photos.files.length > limit
      ? 'За один раз можно загрузить не более ' + limit + ' фотографий.' : '');
    photos.reportValidity();
  });
  const form = document.querySelector('[data-form-kind="deal"]');
  if (!form) return;
  const warnings = form.querySelectorAll('[data-open-deals]');
  const showOpenDeals = () => {
    warnings.forEach(el => {el.hidden = el.dataset.openDeals !== form.elements.property.value;});
  };
  form.elements.property.addEventListener('change', showOpenDeals);
  showOpenDeals();
  // Exact integer kopecks, independent of floating point and browser locale.
  const hundredths = (value) => {
    const match = /^(\d+)(?:[.,](\d{1,2}))?$/.exec(value);
    return match ? BigInt(match[1]) * 100n + BigInt((match[2] || '').padEnd(2, '0')) : null;
  };
  const update = () => {
    const amount = hundredths(form.elements.amount.value);
    const rate = hundredths(form.elements.rate.value);
    const out = document.getElementById('commission-preview');
    if (amount === null || rate === null || rate > 10000n) {out.textContent = '—'; return;}
    const kopecks = (amount * rate + 5000n) / 10000n;
    const rubles = (kopecks / 100n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0');
    out.textContent = `${rubles},${(kopecks % 100n).toString().padStart(2, '0')} ₽`;
  };
  form.addEventListener('input', update);
  form.addEventListener('submit', event => {
    if (form.elements.status.value === 'completed' && !confirm('Завершить сделку? Объект будет продан, запланированные события отменены. Завершённую сделку нельзя редактировать.')) event.preventDefault();
  });
  update();
})();
