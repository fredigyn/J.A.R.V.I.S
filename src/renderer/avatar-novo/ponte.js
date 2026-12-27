(() => {
  const clica = s => { const b = document.querySelector(s); if (b) b.click(); };
  let estadoAtual = '', ultFala = -1e9, ultOuve = -1e9;
  addEventListener('message', e => {
    const d = e.data;
    if (e.source !== parent || !d || !d.__reator) return;
    if (d.cmd === 'toggleExplode') { clica('#explode'); return; }
    if (d.cmd) return;   // transicao de brilho e outros comandos nao mudam o modo/estado
    const alvo = d.modo !== 'normal' ? 'rest' : (['working', 'executing', 'thinking'].includes(d.estado) ? 'working' : 'activated');
    if (alvo !== estadoAtual) { estadoAtual = alvo; clica('button[data-state="' + alvo + '"]'); }
    // volume real da voz, usado pelo sintetizador da camada 4
    const agora = performance.now();
    window.__voz = { v: +d.nivel || 0, em: agora };
    // segura o estado nas pausas entre palavras, para o sintetizador nao piscar
    if (d.estado === 'speaking') ultFala = agora;
    if (d.mic > 0.012) ultOuve = agora;
    const fala = alvo === 'activated' && agora - ultFala < 500;
    const ouve = alvo === 'activated' && !fala && agora - ultOuve < 900;
    const c = document.body.classList;
    if (c.contains('speaking') !== fala) clica('#speech');
    if (c.contains('listening') !== ouve) clica('#listening');
  });
})();