// Novo reator: segue posicao, tamanho e estado controlados pelo avatar-orbe.js
(() => {
  const palco = document.getElementById('reator-palco');
  const quadro = document.getElementById('reator-cena');
  let mic = 0, micEm = 0, reatorExplodido = false, estadoJarvis = 'idle', falaNivel = 0, falaEm = 0, escalaMenu = 1;
  // so mostra o reator depois de carregado e com a janela no tamanho real (evita pixel/reflexo na abertura)
  quadro.style.visibility = 'hidden';
  quadro.addEventListener('load', () => { const mostrar = () => { if (innerWidth > 200 && innerHeight > 200) quadro.style.visibility = ''; else setTimeout(mostrar, 100); }; setTimeout(mostrar, 250); }, { once: true });
  quadro.src = 'avatar-novo/index.html';
  palco.classList.add('visivel');
  addEventListener('message', e => {
    const d = e.data;
    if (e.source === parent && d && d.__jarvis === 1 && d.cmd === 'size') { const nv = +d.v || 5; escalaMenu = ({ 1: 0.2, 2: 0.35, 3: 0.55, 3.5: 0.65, 4: 0.75, 4.5: 0.875, 5: 1, 5.5: 1.125 })[nv] || 1; }
    if (e.source === parent && d && d.__jarvis === 1 && d.cmd === 'state') { estadoJarvis = d.v || 'idle'; }
    if (e.source === parent && d && d.__jarvis === 1 && d.cmd === 'level') { falaNivel = +d.v || 0; falaEm = performance.now(); }
    if (e.source === parent && d && d.__jarvis === 1 && d.cmd === 'listenLevel') { mic = +d.v || 0; micEm = performance.now(); }
    if (e.source === parent && d && d.__jarvis === 1 && d.cmd === 'reatorToggleExplode') { alternar(); }
  });
  // ---- Brilho do reator pulsando junto com os sons de iniciar / voltar ao repouso ----
  const tx = { ativo: false, tipo: '', inicio: 0, ultimo: 0, env: 0, comecou: false, ultimoEnvio: 0, tempo: 0, bandas: [0, 0, 0] };
  let modoVisto = null;
  function txMandar(dados) {
    try { quadro.contentWindow && quadro.contentWindow.postMessage(Object.assign({ __reator: 1, cmd: 'transicao' }, dados), '*'); } catch (err) {}
  }
  function txParar() {
    if (!tx.ativo) return;
    tx.ativo = false; tx.tipo = ''; tx.comecou = false;
    txMandar({ ativo: false });
  }
  function txIniciar(tipo, agora) {
    tx.ativo = true; tx.tipo = tipo; tx.inicio = agora; tx.ultimo = agora; tx.ultimoEnvio = 0; tx.comecou = false;
    tx.env = tipo === 'voltar' ? 0.85 : 0;   // no voltar o brilho sai do visual ativo e passa a seguir o som que se apaga
    tx.tempo = 0;
    tx.bandas[0] = tx.bandas[1] = tx.bandas[2] = 0;
  }
  function txEnviar(agora) {
    if (!tx.ativo) return;
    tx.ultimoEnvio = agora;
    const n = Math.max(0, Math.min(1, tx.env));
    const f = Math.max(0, Math.min(1, Math.pow(n, 0.85) * 1.08));
    txMandar({ ativo: true, tipo: tx.tipo, n: +n.toFixed(3), f: +f.toFixed(3), g: +tx.bandas[0].toFixed(3), m: +tx.bandas[1].toFixed(3), a: +tx.bandas[2].toFixed(3), t: +tx.tempo.toFixed(3) });
  }
  // Chamado antes de avisar o modo ao reator: a troca de estado (ponte.js) obedece a mensagem de modo,
  // entao o brilho ja entra em transicao primeiro.
  function txModo(modo, agora) {
    if (modoVisto === null) {
      modoVisto = modo;
      const s = window.__orb && window.__orb.transicao && window.__orb.transicao();
      if (s && s.ativo && ((modo === 'normal' && s.tipo === 'iniciar') || (modo === 'repouso' && s.tipo === 'voltar'))) {
        txIniciar(s.tipo, agora);
        txEnviar(agora);
      }
      return;
    }
    if (modo === modoVisto) return;
    modoVisto = modo;
    txIniciar(modo === 'normal' ? 'iniciar' : 'voltar', agora);
    txEnviar(agora);
  }
  function txAmostrar(agora) {
    if (!tx.ativo) return;
    const dt = Math.min(0.08, Math.max(0.001, (agora - tx.ultimo) / 1000));
    tx.ultimo = agora;
    const s = window.__orb && window.__orb.transicao && window.__orb.transicao();
    const tocando = !!(s && s.ativo && s.tipo === tx.tipo);
    const kSobe = 1 - Math.exp(-dt / 0.035), kDesce = 1 - Math.exp(-dt / (tx.tipo === 'iniciar' ? 0.09 : 0.16));
    if (tocando) {
      tx.comecou = true;
      tx.tempo = +s.tempo || 0;   // relogio do som: a coreografia do iniciar usa estes segundos
      const nivel = +s.nivel || 0;
      tx.env += (nivel - tx.env) * (nivel > tx.env ? kSobe : kDesce);
      const bd = s.bandas;
      if (bd) {
        const media = (a, b) => { let soma = 0; for (let k = a; k <= b; k++) soma += bd[k]; return soma / (b - a + 1); };
        const alvos = [Math.min(1, media(0, 11) * 1.05), Math.min(1, media(12, 29) * 1.15), Math.min(1, media(30, 47) * 1.35)];
        for (let k = 0; k < 3; k++) tx.bandas[k] += (alvos[k] - tx.bandas[k]) * (alvos[k] > tx.bandas[k] ? kSobe : kDesce);
      }
    } else if (tx.comecou) {   // o som terminou (fim do iniciar ou fade de 6 s do voltar)
      txParar();
      return;
    } else {                   // play() ainda carregando: o brilho de espera cai suave e desiste se o som nao tocar
      tx.env += (0 - tx.env) * kDesce;
      for (let k = 0; k < 3; k++) tx.bandas[k] += (0 - tx.bandas[k]) * kDesce;
      if (agora - tx.inicio > 900 || tx.env < 0.02) { txParar(); return; }
    }
    if (agora - tx.inicio > (tx.tipo === 'iniciar' ? 5400 : 6600)) { txParar(); return; }
    if (agora - tx.ultimoEnvio < (tx.tipo === 'iniciar' ? 16 : 30)) return;   // iniciar ~60 quadros/s (acender e onda); voltar ~30 bastam
    txEnviar(agora);
  }

  const alternar = () => { reatorExplodido = !reatorExplodido; window.__reatorDesmontado = reatorExplodido; try { quadro.contentWindow.postMessage({ __reator: 1, cmd: 'toggleExplode' }, '*'); } catch (err) {} };
  window.__reatorAlternar = alternar;
  let ultX = NaN, ultY = NaN, ultS = NaN;
  function seguir() {
    const g = window.__orb && window.__orb.geom();
    const lado = 0.54 * Math.min(innerWidth, innerHeight) * escalaMenu;
    if (g) {
      // monta e desmonta no mesmo lugar e no mesmo tamanho, sem deslizar
      const x = +(g.cx - 800).toFixed(1), y = +(g.cy - 480).toFixed(1), s = +(lado / 660).toFixed(4);
      if (x !== ultX || y !== ultY || s !== ultS) {
        ultX = x; ultY = y; ultS = s;
        Object.assign(quadro.style, { left: x + 'px', top: y + 'px', width: '', height: '', transform: 'scale(' + s + ')' });
      }
    }
    txAmostrar(performance.now());
    requestAnimationFrame(seguir);
  }
  seguir();
  setInterval(() => {
    const i = window.__orbModo && window.__orbModo.info();
    if (i) {
      const agora = performance.now();
      txModo(i.modo, agora);
      const falando = estadoJarvis === 'speaking' || (performance.now() - falaEm < 350 && falaNivel > 0.015);
      const trabalhando = estadoJarvis === 'executing' || estadoJarvis === 'working';
      const estado = falando ? 'speaking' : (trabalhando ? 'working' : 'idle');
      quadro.contentWindow.postMessage({ __reator: 1, modo: i.modo, estado, mic: performance.now() - micEm < 400 ? mic : 0, nivel: falando ? falaNivel : mic }, '*');
    }
  }, 80);
})();