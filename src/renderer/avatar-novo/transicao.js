// Pulso de brilho do reator sincronizado com os sons de iniciar e de voltar ao repouso.
// Recebe do avatar-reator.js o nivel, as faixas e o tempo do som e apenas regula o brilho:
// nenhuma camada muda de rotacao, escala, posicao ou opacidade da imagem.
(() => {
  const body = document.body;
  const vars = ['--som-n', '--som-f', '--som-g', '--som-m', '--som-a', '--som-t'];
  // Coreografia do iniciar (tempos do som em segundos, marcados na forma de onda):
  // 1) cada LED acende e apaga antes do proximo: C6 -> C3 -> C4 -> C1;
  // 2) a partir de TODOS_T os 4 ligam juntos no pico do som (0,50 s) e depois pulsam
  //    com metade do brilho (0,30 s sobe, 0,30 s desce) ate o som terminar.
  // Coreografia do voltar: os LEDs acesos no visual ativado ficam acesos pulsando com o
  // som e apagam um de cada vez na ordem C1 -> C4 -> C3 -> C6 (outro LED aceso entra no
  // lugar de um LED desligado no painel).
  // --som-b* = LED aceso (0..1) no iniciar; --som-p* = pulso de brilho do iniciar (0..1);
  // --som-b = LED aceso (0..1) no voltar.
  const ALVOS = [
    { id: 'layer-6', b: '--som-b6', p: '--som-p6', t: 1.39 },
    { id: 'layer-3', b: '--som-b3', p: '--som-p3', t: 1.66 },
    { id: 'layer-4', b: '--som-b4', p: '--som-p4', t: 2.04 },
    { id: 'layer-1', b: '--som-b1', p: '--som-p1', t: 2.36 }
  ];
  const FLASH_ATAQUE = 0.04;  // subida rapida do flash de cada LED
  const FLASH_SAIDA = 0.14;   // apagada suave no fim do flash
  const FLASH_MAX = 0.36;     // duracao maxima do flash: C6 0,25 s, C3 0,36 s, C4 0,30 s, C1 0,36 s
  const TODOS_T = 2.91;       // no pico do som os 4 LEDs ligam juntos...
  const PICO_DURA = 0.50;     // ...e ficam acesos no pico por 0,50 s
  const PULSO_MEIA = 0.30;    // cada pulso intensifica o brilho 0,30 s e diminui 0,30 s
  const PULSO_TOPO = 0.50;    // pulsos com metade do brilho do pico, ate o som terminar

  // Coreografia do voltar ao repouso (tempos do som em segundos):
  // - 0,40–0,90 s: impacto do som -> os 4 LEDs (C1, C4, C3, C6) ficam acesos,
  //   mesmo que algum esteja desligado no painel.
  // - a partir de 1,0 s: comecam a apagar, um por vez, intervalo de 0,50 s:
  //   C1 (ou substituto) -> C4 -> C3 -> C6.
  const VOLTAR_LIGA_T = 0.40;  // momento em que os 4 LEDs acendem no impacto do som
  const ORDEM_VOLTAR = [
    { id: 'layer-1', t: 1.00 },
    { id: 'layer-4', t: 1.50 },
    { id: 'layer-3', t: 2.00 },
    { id: 'layer-6', t: 2.50 }
  ];
  const APAGA_SUAVE = 0.35;   // duracao da apagada de cada LED (s)

  let ativo = false, tipoAtual = '', tempo = 0;
  const leds = [];
  const alvos = [];
  const glows = new Map();
  const filaVoltar = [];

  const limitar = (v, a, b) => v < a ? a : (v > b ? b : v);

  function limparLeds() {
    while (leds.length) {
      const el = leds.pop();
      el.classList.remove('som-led');
      el.style.removeProperty('--tx-cor');
      el.style.removeProperty('--som-b');
    }
    filaVoltar.length = 0;
  }

  // Guarda as camadas com LED do visual ativo (e a cor de cada uma) para o brilho sobreviver
  // ao estado de repouso enquanto o som de voltar estiver tocando.
  function capturarLeds() {
    limparLeds();
    const vistos = new Set();
    const guardar = (el, corPainel) => {
      if (!el || vistos.has(el.id)) return;
      vistos.add(el.id);
      const cor = corPainel || getComputedStyle(el).getPropertyValue('--led-color').trim();
      if (cor) el.style.setProperty('--tx-cor', cor);
      el.classList.add('som-led');
      el.style.setProperty('--som-b', '1');
      leds.push(el);
    };

    const ligadosNoPainel = new Set();
    document.querySelectorAll('#stage > .layer.custom-led').forEach(el => ligadosNoPainel.add(el.id));

    // 4 camadas da coreografia do voltar: sempre entram, mesmo desligadas no painel.
    for (const item of ORDEM_VOLTAR) {
      const el = document.getElementById(item.id);
      guardar(el, el && getComputedStyle(el).getPropertyValue('--led-color').trim());
    }
    // Outros LEDs acesos no painel: mantidos como som-led para nao sumirem de repente
    // quando o estado troca para repouso; eles apagam no inicio da sequencia.
    document.querySelectorAll('#stage > .layer.custom-led').forEach(el => guardar(el));

    filaVoltar.length = 0;
    for (const item of ORDEM_VOLTAR) {
      const el = document.getElementById(item.id);
      if (!el) continue;
      // Se ja estava aceso no painel, continua aceso desde o inicio;
      // se estava desligado, acende no impacto do som (0,40 s).
      const liga = ligadosNoPainel.has(item.id) ? 0 : VOLTAR_LIGA_T;
      filaVoltar.push({ el, t: item.t, liga });
    }
    for (const el of leds) {
      if (ORDEM_VOLTAR.some(o => o.id === el.id)) continue;
      filaVoltar.push({ el, t: VOLTAR_LIGA_T, liga: 0 }); // extra: ja estava aceso, apaga no impacto
    }
  }

  // Presenca de cada LED no voltar:
  // - antes do impacto (VOLTAR_LIGA_T): sobe suavemente para 1 (os 4 LEDs "ligam");
  // - depois: fica em 1 pulsando com o som ate a sua vez de apagar;
  // - na vez: cai suavemente ate 0 durante APAGA_SUAVE.
  function aplicarVoltar(t) {
    for (const item of filaVoltar) {
      const liga = item.liga ?? 0;
      const acende = liga <= 0 ? 1 : suave((t - (liga - 0.12)) / 0.12); // entrada rapida no impacto
      const apaga = 1 - suave((t - item.t) / APAGA_SUAVE);
      const b = Math.min(acende, apaga);
      item.el.style.setProperty('--som-b', b.toFixed(3));
    }
  }

  // No iniciar os LEDs de C6, C3, C4 e C1 sao controlados um a um pela coreografia,
  // mesmo que algum deles esteja desligado no painel (vale so para a animacao de iniciar).
  // O brilho do iniciar e sempre branco, independente da cor configurada no painel.
  function capturarIniciar() {
    limparAlvos();
    for (const a of ALVOS) {
      const el = document.getElementById(a.id);
      if (!el) continue;
      el.classList.add('iniciar-led');
      const cs = getComputedStyle(el);
      const glow = document.createElement('img');
      glow.src = el.currentSrc || el.getAttribute('src') || '';
      glow.alt = '';
      glow.setAttribute('aria-hidden', 'true');
      glow.className = 'layer iniciar-glow';
      glow.dataset.glowFor = a.id;
      glow.style.setProperty('opacity', '0', 'important');
      glow.style.zIndex = cs.zIndex;
      glow.style.visibility = cs.visibility;
      const ms = el.style.getPropertyValue('--manual-scale');
      if (ms) glow.style.setProperty('--manual-scale', ms);
      el.after(glow);
      glows.set(a.id, glow);
      alvos.push(el);
    }
  }

  function limparAlvos() {
    while (alvos.length) {
      const el = alvos.pop();
      el.classList.remove('iniciar-led');
      if (!el.classList.contains('som-led')) el.style.removeProperty('--tx-cor');
      for (const a of ALVOS) { el.style.removeProperty(a.b); el.style.removeProperty(a.p); }
    }
    glows.forEach(g => g.remove());
    glows.clear();
  }

  // Flash de cada LED: acende rapido, fica aceso e apaga suave ate o fim da sua duracao,
  // que vai ate pouco antes do proximo LED (nunca pisca em menos de ~0,25 s).
  function flash(u, dur) {
    if (u < 0 || u >= dur) return 0;
    const x = limitar(u / FLASH_ATAQUE, 0, 1);
    const ataque = 1 - (1 - x) * (1 - x);
    const s = limitar((dur - u) / FLASH_SAIDA, 0, 1);
    const saida = s * s * (3 - 2 * s);
    return ataque * saida;
  }

  const suave = x => { x = limitar(x, 0, 1); return x * x * (3 - 2 * x); };

  // Fase final (as 4 camadas juntas): em TODOS_T os 4 LEDs ligam no pico e ficam 0,50 s
  // nele; depois o brilho cai para metade (50%) e pulsa ate o som terminar, com cada
  // pulso intensificando o brilho por 0,30 s e diminuindo por 0,30 s.
  function brilhoTodos(t) {
    const t2 = t - TODOS_T;
    if (t2 < 0) return 0;
    if (t2 < PICO_DURA) return 1;
    const u = t2 - PICO_DURA, ciclo = PULSO_MEIA * 2;
    const k = Math.floor(u / ciclo), r = u - k * ciclo;
    if (r < PULSO_MEIA) {                    // diminuindo
      const topo = k === 0 ? 1 : PULSO_TOPO;
      return topo * (1 - suave(r / PULSO_MEIA));
    }
    return PULSO_TOPO * suave((r - PULSO_MEIA) / PULSO_MEIA);   // intensificando
  }

  // Coreografia do iniciar: flash em sequencia (C6 -> C3 -> C4 -> C1) e, a partir de TODOS_T,
  // os 4 LEDs acesos ao mesmo tempo no pico e depois pulsando ate o som terminar.
  function aplicarIniciar(d) {
    const t = +d.t || 0;
    const todos = t >= TODOS_T;
    const vTodos = todos ? brilhoTodos(t) : 0;
    for (let k = 0; k < ALVOS.length; k++) {
      const a = ALVOS[k];
      const glow = glows.get(a.id);
      if (!glow) continue;
      let v = vTodos;
      if (!todos) {
        const proximo = k + 1 < ALVOS.length ? ALVOS[k + 1].t : TODOS_T;
        const dur = Math.min(FLASH_MAX, proximo - a.t - 0.02);
        v = flash(t - a.t, dur);
      }
      glow.style.setProperty('opacity', v.toFixed(3), 'important');
    }
  }

  const observer = new MutationObserver(() => {
    if (!ativo || tipoAtual !== 'voltar') return;
    if (body.dataset.state !== 'activated') return;
    capturarLeds();
  });

  function encerrar() {
    if (!ativo) return;
    ativo = false; tipoAtual = ''; tempo = 0;
    observer.disconnect();
    body.classList.remove('transicao-som');
    body.removeAttribute('data-som-tipo');
    for (const v of vars) body.style.removeProperty(v);
    limparLeds();
    limparAlvos();
  }

  addEventListener('message', e => {
    const d = e.data;
    if (e.source !== parent || !d || d.__reator !== 1 || d.cmd !== 'transicao') return;
    if (!d.ativo) { encerrar(); return; }
    const tipo = d.tipo === 'voltar' ? 'voltar' : 'iniciar';
    const t = +d.t || 0;
    if (!ativo || tipoAtual !== tipo || (tipo === 'iniciar' && t + 0.5 < tempo)) {
      if (ativo) encerrar();
      ativo = true; tipoAtual = tipo; tempo = t;
      body.classList.add('transicao-som');
      body.setAttribute('data-som-tipo', tipoAtual);
      if (tipoAtual === 'voltar') capturarLeds();   // no voltar, captura o visual ativo antes de o modo trocar para repouso
      else capturarIniciar();
      observer.observe(body, { attributes: true, attributeFilter: ['data-state'] });
    }
    tempo = t;
    body.style.setProperty('--som-n', String(+d.n || 0));
    body.style.setProperty('--som-f', String(+d.f || 0));
    body.style.setProperty('--som-g', String(+d.g || 0));
    body.style.setProperty('--som-m', String(+d.m || 0));
    body.style.setProperty('--som-a', String(+d.a || 0));
    body.style.setProperty('--som-t', t.toFixed(3));
    if (tipoAtual === 'iniciar') aplicarIniciar(d);
    else aplicarVoltar(t);
  });
})();
