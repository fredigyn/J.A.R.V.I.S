// Liga o Jarvis (avatar-reator.js) ao reator: modo, fala, escuta, trabalho e desmontagem.
(() => {
  if (document.documentElement.classList.contains('editor-mode')) return;
  let atual = null, ultFala = -1e9, ultOuve = -1e9, bootAte = 0, nivel = 0;
  state.soundEnabled = false;                    // os sons do app sao do avatar-orbe.js
  window.getVoiceEnergyLevel = () => nivel;      // volume real da voz no lugar da simulacao

  let flashFeito = false;
  // Clarao em todas as camadas no pico do audio; depois o brilho cai em ondas junto com o som.
  // ONDA: 5 ondas, uma a cada 0,40 s, cada uma mais fraca (um valor a cada 50 ms).
  const ONDA = Array.from({ length: 41 }, (_, i) => (1 - i / 40) * (0.6 + 0.4 * Math.cos(2 * Math.PI * i / 8)));
  function flashGeral() {
    const forca = ONDA;
    const tempo = { duration: (ONDA.length - 1) * 50, easing: 'linear' };
    document.querySelectorAll('.reactor-layer .layer-scale-wrap').forEach(el => el.animate(
      forca.map(f => ({ filter: `brightness(${(1 + 0.56 * f).toFixed(2)}) saturate(${(1 + 0.7 * f).toFixed(2)})` })), tempo));
    const luz = document.createElement('div');
    luz.style.cssText = 'position:fixed;left:50%;top:50%;width:520px;height:520px;margin:-260px 0 0 -260px;border-radius:50%;pointer-events:none;z-index:9999;mix-blend-mode:screen;background:radial-gradient(circle,rgba(235,253,255,.95) 0%,rgba(94,220,255,.7) 28%,rgba(56,189,248,.35) 55%,rgba(56,189,248,0) 72%)';
    document.body.appendChild(luz);
    luz.animate(forca.map(f => ({ opacity: +(f * 0.65).toFixed(3), transform: `scale(${(0.9 + 0.1 * f).toFixed(3)})` })), tempo).onfinish = () => luz.remove();
  }
  // Transicao para o modo trabalhando: vermelho se propaga na ordem inversa da inicializacao.
  let ignicaoTimers = [], ignicaoAnims = [], ignicaoToken = 0;
  function cancelarIgnicaoVermelha() {
    ignicaoToken++;
    ignicaoTimers.forEach(clearTimeout);
    ignicaoTimers = [];
    ignicaoAnims.forEach(a => { try { a.cancel(); } catch (e) {} });
    ignicaoAnims = [];
  }
  function iniciarIgnicaoVermelha() {
    cancelarIgnicaoVermelha();
    const token = ignicaoToken;
    const ordem = ['glass', 'core', 'conduit', 'coils', 'pcb']; // ultima etapa individual removida; chassis entra no brilho final
    ordem.forEach((id, idx) => {
      ignicaoTimers.push(setTimeout(() => {
        if (token !== ignicaoToken) return;
        const camada = layerEls[id];
        const alvo = camada && camada.querySelector('.layer-scale-wrap');
        if (!alvo) return;
        ignicaoAnims.push(alvo.animate([
          { filter: 'hue-rotate(0deg) saturate(1) brightness(1)' },
          { filter: 'hue-rotate(155deg) saturate(1.9) brightness(1.12)' }
        ], { duration: 480, easing: 'ease-in-out', fill: 'forwards' }));
      }, idx * 300));
    });
    // Ao concluir a sequencia individual, entra diretamente no modo vermelho normal.
    ignicaoTimers.push(setTimeout(() => {
      if (token !== ignicaoToken) return;
      cancelarIgnicaoVermelha();
      aplicar('red');
    }, ordem.length * 300));
  }

  function aplicar(modo) {
    cancelarIgnicaoVermelha();
    clearLayerSeq();
    state.mode = modo;
    state.powered = modo !== 'idle';
    render();
  }

  addEventListener('message', e => {
    const d = e.data;
    if (e.source !== parent || !d || !d.__reator) return;
    if (d.cmd === 'toggleExplode') { animateExplodeTo(state.explode < 0.5 ? 1 : 0, false); return; }
    if (d.cmd === 'transicao') {                             // segue o relogio do som de iniciar
      if (!d.ativo || d.t < 1) flashFeito = false;
      else if (d.tipo === 'iniciar' && !flashFeito && d.t >= 3.02) { flashFeito = true; flashGeral(); }
      return;
    }
    if (d.cmd) return;

    const agora = performance.now();
    nivel = Math.max(0, Math.min(1, (+d.nivel || 0) * 2));
    window.__nivelFala = Math.max(0, +d.nivel || 0);   // volume sem corte, para a coluna da fala
    if (d.estado === 'speaking') ultFala = agora;
    if (d.mic > 0.012) ultOuve = agora;

    let alvo = 'working';                                    // ativado (ciano)
    if (d.modo !== 'normal') alvo = 'idle';                  // repouso
    else if (agora - ultFala < 500) alvo = 'speaking';
    else if (d.estado === 'working') alvo = 'red';           // trabalhando (vermelho)
    else if (agora - ultOuve < 900) alvo = 'listening';

    window.__repouso = alvo === 'idle';
    if (atual === null) { atual = alvo; aplicar(alvo); return; }
    if (agora < bootAte && alvo !== 'idle') return;          // deixa a inicializacao terminar
    if (alvo === atual) return;
    const antes = atual;
    atual = alvo;
    bootAte = 0;
    if (alvo === 'idle') { cancelarIgnicaoVermelha(); runShutdownSequence(); return; }  // desliga camada por camada
    if (antes === 'idle') {                                  // liga camada por camada
      atual = 'working';
      bootAte = agora + BOOT_FIM;
      runBootSequence();
      return;
    }
    if (alvo === 'red' && antes !== 'red') { iniciarIgnicaoVermelha(); return; }
    aplicar(alvo);
  });
})();
// Trava as animacoes continuas do reator em 60 quadros/s (a tela e de 165 Hz).
(() => {
  if (document.documentElement.classList.contains('editor-mode')) return;
  const PASSO = 1000 / 60;
  let proximo = 0, antes = performance.now(), ultCheck = 0;
  const cachePausa = new WeakMap();
  // Repouso gira a 40% da velocidade; a mudanca e gradual (mudar a duracao no CSS fazia os aneis saltarem).
  const GIRO = /^(slowSpin|energyStreamSpin|innerRingStreak|eqOrbitSlow)/;
  let ritmo = 1;
  function quadro(agora) {
    requestAnimationFrame(quadro);
    if (agora < proximo - 1) return;
    proximo = Math.max(proximo + PASSO, agora);
    const dt = Math.min(100, agora - antes);
    antes = agora;
    ritmo += ((window.__repouso ? 0.4 : 1) - ritmo) * (1 - Math.exp(-dt / 800));
    const checarEstilo = (agora - ultCheck) > 250;
    if (checarEstilo) ultCheck = agora;
    for (const a of document.getAnimations()) {
      const ef = a.effect;
      if (!a.animationName || !ef || ef.getTiming().iterations !== Infinity) continue;
      let pausado = cachePausa.get(a);
      if (checarEstilo || pausado === undefined) {
        const cs = getComputedStyle(ef.target, ef.pseudoElement || null);
        const nomes = cs.animationName.split(', ');
        const modos = cs.animationPlayState.split(', ');
        const i = Math.max(0, nomes.indexOf(a.animationName));
        pausado = modos[i % modos.length] === 'paused';
        cachePausa.set(a, pausado);
      }
      if (a.playState !== 'paused') a.pause();
      if (!pausado) a.currentTime = (a.currentTime || 0) + dt * a.playbackRate * (GIRO.test(a.animationName) ? ritmo : 1);
    }
  }
  requestAnimationFrame(quadro);
})();