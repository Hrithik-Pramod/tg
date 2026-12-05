// Tooltips for SVG charts and live counters in the sidebar.
(function () {
  const tip = document.createElement('div');
  tip.className = 'tip';
  document.body.appendChild(tip);
  document.addEventListener('mouseover', (e) => {
    const t = e.target.closest('[data-tip]');
    if (!t) { tip.style.display = 'none'; return; }
    tip.innerHTML = t.getAttribute('data-tip');
    tip.style.display = 'block';
  });
  document.addEventListener('mousemove', (e) => {
    if (tip.style.display === 'block') {
      tip.style.left = (e.clientX + 12) + 'px';
      tip.style.top = (e.clientY - 34) + 'px';
    }
  });

  // live counters + "new order" toast
  let lastId = null;
  const toast = document.getElementById('toast');
  async function poll() {
    try {
      const r = await fetch('/api/counters', { headers: { 'Accept': 'application/json' } });
      if (!r.ok) return;
      const d = await r.json();
      for (const k of ['new_orders', 'open_tickets', 'kyc_pending', 'loc_new']) {
        const el = document.querySelector('[data-count="' + k + '"]');
        if (el) { el.textContent = d[k]; el.setAttribute('data-v', d[k]); }
      }
      if (lastId !== null && d.last_order_id > lastId && toast) {
        toast.innerHTML = '🆕 New order <b>' + d.last_order_code + '</b> · <a href="/orders/' + d.last_order_id + '">open</a>';
        toast.style.display = 'block';
        setTimeout(() => { toast.style.display = 'none'; }, 8000);
      }
      lastId = d.last_order_id;
    } catch (e) { /* offline */ }
  }
  poll();
  setInterval(poll, 8000);
})();
