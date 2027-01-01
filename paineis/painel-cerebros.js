// 5o painel: lista vertical de todos os c\u00e9rebros (usa s\u00f3 a moldura do painel de temperatura).
(() => {
  const LISTA = [
    ['opencode', 'opencode', 'OpenCode'],
    ['chatgpt', 'chatgpt', 'ChatGPT'], ['claude', 'claude', 'Claude 1'], ['claude-2', 'claude', 'Claude 2'],
    ['claude-3', 'claude', 'Claude 3'], ['claude-4', 'claude', 'Claude 4'], ['claude-5', 'claude', 'Claude 5'],
    ['gemini', 'gemini', 'Gemini'],
  ];
  const MOLDURA = location.protocol === 'file:' ? '../assets/temperatura/moldura.webp' : '../assets/temperatura/moldura.webp';
  const POS = 'jarvis.painelCerebrosPos';
  const n = document.createElement('div');
  n.id = 'pn-cerebros'; n.hidden = true;
  n.innerHTML = '<img class="pc-moldura" src="' + MOLDURA + '" alt="" draggable="false">' +
    '<div class="pc-titulo">C\u00c9REBRO</div><div class="pc-lista">' +
    LISTA.map(c => '<button type="button" class="pc-it" data-id="' + c[0] + '" data-tipo="' + c[1] + '"><i></i><span>' + c[2] + '</span></button>').join('') +
    '<div class="pc-info">Pronto para a tarefa</div>' +
    '<button type="button" class="pc-ram">Liberar RAM</button></div>';
  document.body.appendChild(n);
  n.addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.classList.contains('pc-ram')) {
      if (window.pywebview && pywebview.api && pywebview.api.liberar_cerebro) pywebview.api.liberar_cerebro();
    } else if (b.classList.contains('sel')) {
      if (window.pywebview && pywebview.api && pywebview.api.abrir_cerebro) pywebview.api.abrir_cerebro();
    }   // 2o clique no ativo abre o painel do cérebro (navegador ou OpenCode)
    else if (window.pywebview && pywebview.api && pywebview.api.selecionar_cerebro) {
      Promise.resolve(pywebview.api.selecionar_cerebro(b.dataset.id)).then(r => {
        if (r && r.ok) {
          n.querySelectorAll(".pc-it").forEach(x => x.classList.toggle("sel", x.dataset.id === r.cerebro));
          n.querySelector(".pc-info").textContent = "Cérebro ativo: " + b.querySelector("span").textContent;
          window.dispatchEvent(new CustomEvent('jarvis-brain-change', {detail:r.cerebro}));
        }
      }).catch(() => {});
    }
  });
  addEventListener('message', e => {
    const d = e.data;
    if (!d || d.__jarvis_cerebro !== 1 || e.source !== parent) return;
    if (d.id) n.querySelectorAll('.pc-it').forEach(b => b.classList.toggle('sel', b.dataset.id === d.id));
    n.querySelector('.pc-info').textContent = d.trabalhando ? 'Trabalhando\u2026' : 'Pronto para a tarefa';
  });
  addEventListener('jarvis-brain-change', e => {
    const id = e.detail;
    if (id) n.querySelectorAll('.pc-it').forEach(b => b.classList.toggle('sel', b.dataset.id === id));
  });

  // Restaura a seleção persistida pelo runtime Python.
  function restaurarCerebro() {
    if (!window.pywebview || !pywebview.api || !pywebview.api.get_cerebro) return;
    Promise.resolve(pywebview.api.get_cerebro()).then(id => {
      if (id) n.querySelectorAll(".pc-it").forEach(b => b.classList.toggle("sel", b.dataset.id === id));
    }).catch(() => {});
  }
  addEventListener("pywebviewready", restaurarCerebro, { once: true });
  setTimeout(restaurarCerebro, 800);

  // Logos: copiadas do painel horizontal (Gemini nao tem logo la: usa um icone de imagem).
  n.querySelectorAll('.pc-it').forEach(b => {
    const tp = b.dataset.tipo, o = document.querySelector('#pn-cerebro .cb-lg-' + (tp === 'chatgpt' ? 'gpt' : tp));
    let s;
    if (o) s = o.cloneNode(true);
    else {
      s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      s.setAttribute('viewBox', '0 0 24 24');
      s.innerHTML = '<path d="M3 5h18v14H3zM5 7v10h14V7zm1 9 4-5 3 3 2-2 3 4z"/>';
    }
    s.setAttribute('class', 'pc-ic');
    b.querySelector('i').replaceWith(s);
  });

  // Mesma entrada e saida do painel horizontal: acompanha o "hidden" dele.
  let tm = 0;
  function sincronizar() {
    const a = document.getElementById('pn-cerebro'), esconder = !a || a.hidden;
    if (esconder === n.hidden) return;
    n.hidden = esconder; clearTimeout(tm); n.classList.remove('ativando');
    if (esconder) return;
    ajustar(); void n.offsetWidth; n.classList.add('ativando');
    tm = setTimeout(() => n.classList.remove('ativando'), 5000);
  }
  const horiz = document.getElementById('pn-cerebro');
  if (horiz) new MutationObserver(sincronizar).observe(horiz, { attributes: true, attributeFilter: ['hidden'] });
  // Posicao sem contar a animacao (transform) do painel vizinho.
  function caixa(el) {
    let left = 0, top = 0;
    for (let e = el; e; e = e.offsetParent) { left += e.offsetLeft; top += e.offsetTop; }
    return { left, top, width: el.offsetWidth };
  }

  // Mesmo tamanho do painel de temperatura, ao lado dele; pode ser arrastado.
  let pos = null, arr = null;
  try { pos = JSON.parse(localStorage.getItem(POS) || 'null'); } catch (e) {}
  function ajustar() {
    sincronizar();
    if (n.hidden || arr) return;
    const t = document.getElementById('pn-temperatura');
    let r = t && t.offsetWidth ? caixa(t) : null;
    try { if (r) localStorage.setItem(POS + '.base', JSON.stringify(r)); else r = JSON.parse(localStorage.getItem(POS + '.base') || 'null'); } catch (e) {}
    const w = r ? r.width : 200;
    n.style.width = w + 'px'; n.style.height = (w * 2) + 'px'; n.style.fontSize = (w / 16) + 'px';
    const x = pos ? pos.x : (r ? r.left - w - 12 : innerWidth - w * 2 - 24);
    const y = pos ? pos.y : (r ? r.top : innerHeight - w * 2 - 24);
    n.style.left = Math.max(0, Math.min(x, innerWidth - w)) + 'px';
    n.style.top = Math.max(0, Math.min(y, innerHeight - w * 2)) + 'px';
    if (window.__recortarPaineis) window.__recortarPaineis();
  }
  n.addEventListener('pointerdown', e => {
    if (e.button !== 0 || e.target.closest('button')) return;
    arr = { dx: e.clientX - n.offsetLeft, dy: e.clientY - n.offsetTop };
    n.setPointerCapture(e.pointerId);
  });
  n.addEventListener('pointermove', e => {
    if (!arr) return;
    const w = n.offsetWidth, h = n.offsetHeight;
    pos = { x: Math.max(0, Math.min(e.clientX - arr.dx, innerWidth - w)),
            y: Math.max(0, Math.min(e.clientY - arr.dy, innerHeight - h)) };
    n.style.left = pos.x + 'px'; n.style.top = pos.y + 'px';
    n.classList.add('arrastando');
    if (window.__recortarPaineis) window.__recortarPaineis();
  });
  const soltar = () => {
    if (!arr) return;
    arr = null;
    n.classList.remove('arrastando');
    try { if (pos) localStorage.setItem(POS, JSON.stringify(pos)); } catch (e) {}
    if (window.__recortarPaineis) window.__recortarPaineis();
  };
  n.addEventListener('pointerup', soltar);
  n.addEventListener('pointercancel', soltar);
  addEventListener('resize', ajustar);
})();

// Paineis escondidos: a escolha vem do menu do orbe (main.js).
(() => {
  const CHAVE = 'jarvis.paineisDesmarcados';
  const IDS = ['pn-cerebro', 'pn-cerebros', 'pn-temperatura', 'pn-sistema', 'pn-cotacoes'];
  window.__paineisOcultar = fora => {
    IDS.forEach(id => { const el = document.getElementById(id); if (el) el.classList.toggle('pn-desmarcado', fora.includes(id)); });
    try { localStorage.setItem(CHAVE, JSON.stringify(fora)); } catch (e) {}
  };
  let salvo = [];
  try { salvo = JSON.parse(localStorage.getItem(CHAVE) || '[]'); } catch (e) {}
  window.__paineisOcultar(salvo);
})();