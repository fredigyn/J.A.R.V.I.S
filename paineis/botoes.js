// Liga os botões originais do Jarvis ao Python.
(() => {
  const el = id => document.getElementById(id);
  const api = a => window.pywebview && pywebview.api.acao(a);
  const nota = t => { el('vt-nota').textContent = t; el('vt-nota').classList.add('show'); setTimeout(() => { el('vt-nota').textContent = ''; el('vt-nota').classList.remove('show'); }, 3000); };
  const mudo = m => document.body.dataset.muted = String(m);
  let aberto = false;
  addEventListener("pywebviewready", async () => { try { const c = await pywebview.api.get_config_paineis(); aberto = !!c.mic_open; el("vt-mic-aberto").classList.toggle("aberto", aberto); el("vt-mic-aberto").setAttribute("aria-pressed", aberto); mudo(!aberto); } catch (_) {} }, { once: true });
  const soltar = () => { api('soltar'); mudo(!aberto); el('vt-mudo').classList.remove('falando'); };
  el('vt-mudo').onpointerdown = () => { api('segurar'); mudo(false); el('vt-mudo').classList.add('falando'); };
  el('vt-mudo').onpointerup = el('vt-mudo').onpointerleave = soltar;
  el('vt-mic-aberto').onclick = async () => { aberto = await api('aberto'); el('vt-mic-aberto').classList.toggle('aberto', !!aberto); el('vt-mic-aberto').setAttribute('aria-pressed', aberto); mudo(!aberto); };
  el('vt-cancelar').onclick = () => {
    const parar = el('vt-cancelar');
    parar.classList.add('parando');
    const resultado = api('calar');
    Promise.resolve(resultado).finally(() => setTimeout(() => parar.classList.remove('parando'), 450));
  };
  let audio;
  const somCamera = () => {
    audio = audio || new AudioContext();
    if (audio.state === 'suspended') audio.resume();
    const t0 = audio.currentTime;

    // 1) Foco/varredura futurista enquanto a lente gira e fecha (0.00s -> 0.72s)
    const sweep = audio.createOscillator();
    const sweepGain = audio.createGain();
    sweep.type = 'sine';
    sweep.frequency.setValueAtTime(340, t0);
    sweep.frequency.exponentialRampToValueAtTime(1180, t0 + 0.68);
    sweepGain.gain.setValueAtTime(0.0001, t0);
    sweepGain.gain.linearRampToValueAtTime(0.08, t0 + 0.08);
    sweepGain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.72);
    sweep.connect(sweepGain).connect(audio.destination);
    sweep.start(t0);
    sweep.stop(t0 + 0.73);

    // 2) Estalo metálico do obturador sincronizado com o flash (~0.74s)
    [[0.735, 3100, 0.04, 0.55], [0.765, 1650, 0.05, 0.4]].forEach(([quando, freq, dur, ganho]) => {
      const buf = audio.createBuffer(1, Math.floor(audio.sampleRate * dur), audio.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / d.length, 3.2);
      const fonte = audio.createBufferSource();
      const filtro = audio.createBiquadFilter();
      const vol = audio.createGain();
      fonte.buffer = buf;
      filtro.type = 'bandpass';
      filtro.frequency.value = freq;
      filtro.Q.value = 1.4;
      vol.gain.value = ganho;
      fonte.connect(filtro).connect(vol).connect(audio.destination);
      fonte.start(t0 + quando);
    });

    // 3) Pulso curto + confirmação suave tipo HUD (0.74s -> 1.05s)
    const chime = audio.createOscillator();
    const chimeGain = audio.createGain();
    chime.type = 'triangle';
    chime.frequency.setValueAtTime(1046.5, t0 + 0.74);
    chime.frequency.exponentialRampToValueAtTime(1318.5, t0 + 0.86);
    chimeGain.gain.setValueAtTime(0.0001, t0 + 0.74);
    chimeGain.gain.linearRampToValueAtTime(0.09, t0 + 0.755);
    chimeGain.gain.exponentialRampToValueAtTime(0.0001, t0 + 1.05);
    chime.connect(chimeGain).connect(audio.destination);
    chime.start(t0 + 0.74);
    chime.stop(t0 + 1.06);
  };
  el('vt-botao').onclick = async () => {
    const btn = el('vt-botao');
    btn.classList.remove('scan');
    void btn.offsetWidth;
    btn.classList.add('scan');
    setTimeout(() => btn.classList.remove('scan'), 1550);
    somCamera();
    if (!window.pywebview) return;
    nota('Enviando print...');
    const r = await pywebview.api.ver_tela();
    nota(r.mensagem);
  };
  const menu = el('menu-cfg');
  const botaoMenu = el('vt-configuracoes');
  const fecharMenu = () => {
    menu.hidden = true;
    botaoMenu.classList.remove('selecionado');
    botaoMenu.setAttribute('aria-expanded', 'false'); if (window.__recortarPaineis) window.__recortarPaineis();
  };
  botaoMenu.setAttribute('aria-haspopup', 'true');
  botaoMenu.setAttribute('aria-expanded', 'false');
  botaoMenu.onclick = () => {
    menu.hidden = !menu.hidden;
    botaoMenu.classList.toggle('selecionado', !menu.hidden);
    botaoMenu.setAttribute('aria-expanded', String(!menu.hidden)); if (window.__recortarPaineis) window.__recortarPaineis();
  };
  addEventListener('keydown', e => { if (e.key === 'Escape') fecharMenu(); });
  addEventListener('pointerdown', e => {
    if (!menu.hidden && !menu.contains(e.target) && !botaoMenu.contains(e.target)) fecharMenu();
  });
  menu.onclick = async e => {
    const item = e.target.closest('button[data-a]');
    const a = item && item.dataset.a;
    if (!a) return;
    menu.hidden = true;
    botaoMenu.classList.remove('selecionado');
    if (a === 'abrir-config') { const c = el('cfg-painel'); if (c) c.hidden = false; if (window.jarvisConfigCarregar) window.jarvisConfigCarregar(); return; }
    if (a === 'navegador') { if (window.pywebview && pywebview.api && pywebview.api.abrir_cerebro) { const r = await pywebview.api.abrir_cerebro(); if (r && r.mensagem) nota(r.mensagem); } return; }
    api(a);
  };
})();

// Menu "Escolher painéis": marca quais aparecem; a escolha fica salva.
(() => {
  const PAINEIS = [['pn-cotacoes', 'Bitcoin e dólar'], ['pn-sistema', 'Sistema (CPU, RAM e HD)'],
    ['pn-temperatura', 'Temperatura'], ['pn-cerebro', 'Cérebro ativo'], ['pn-cerebros', 'Lista de cérebros']];
  const menu = document.getElementById('menu-cfg'), abrir = document.getElementById('escolher-paineis');
  const lista = document.getElementById('lista-paineis');
  const escondidos = () => { try { return JSON.parse(localStorage.getItem('jarvis.paineisDesmarcados') || '[]'); } catch (e) { return []; } };
  let fora = escondidos();
  const ajustarMenu = () => {
    // Submenu lateral, alinhado ao item; inverte o lado se faltar espaÃ§o Ã  direita.
    if (!lista.hidden) {
      const alvo = abrir.getBoundingClientRect();
      const largura = Math.max(190, lista.offsetWidth || 210);
      const caixaMenu = menu.getBoundingClientRect();
      const ladoDireito = caixaMenu.right + 8;
      const x = ladoDireito + largura <= innerWidth - 6
        ? ladoDireito : Math.max(6, caixaMenu.left - largura - 8);
      lista.style.left = x + 'px';
      lista.style.top = Math.max(6, Math.min(alvo.top, innerHeight - lista.offsetHeight - 6)) + 'px';
    }
    if (window.__recortarPaineis) window.__recortarPaineis();
  };  const desenhar = () => {
    lista.innerHTML = '';
    for (const [id, nome] of PAINEIS) {
      const b = document.createElement('button');
      b.type = 'button';
      b.textContent = (fora.includes(id) ? '☐ ' : '☑ ') + nome;
      b.setAttribute('aria-pressed', String(!fora.includes(id)));
      b.onclick = e => {
        e.stopPropagation();
        fora = fora.includes(id) ? fora.filter(x => x !== id) : [...fora, id];
        window.__paineisOcultar(fora);
        desenhar();
        if (window.__recortarPaineis) window.__recortarPaineis();
      };
      lista.appendChild(b);
    }
  };
  abrir.addEventListener('click', () => {
    lista.hidden = !lista.hidden;
    abrir.setAttribute('aria-expanded', String(!lista.hidden));
    desenhar();
    ajustarMenu();
  });
})();

// Botão sem a imagem: mostra o ícone desenhado, para nunca ficar invisível.
for (const [id, arq] of [['vt-mudo','mudo.png'], ['vt-mic-aberto','mic-aberto.webp'], ['vt-cancelar','cancelar.png'], ['vt-configuracoes','configuracoes.webp']]) {
  const img = new Image();
  img.onerror = () => document.getElementById(id).classList.add('sem-arte');
  img.src = arq;
}
