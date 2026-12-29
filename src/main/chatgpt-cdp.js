'use strict';
// Cérebro ChatGPT no Google Chrome dedicado (fora do Electron), controlado por CDP em 127.0.0.1:9222.
// O chatgpt.com deixou de aceitar login no navegador embutido do Electron; então o Jarvis usa uma
// janela real do Chrome com um perfil separado (chrome-perfil), onde o login é feito uma vez e a
// janela/conversa é reaproveitada. Nunca conecta no Chrome pessoal: confere antes se a porta 9222
// pertence ao perfil dedicado.
const fs = require('fs');
const path = require('path');
const { spawn, execFile } = require('child_process');
const { chromium } = require('playwright-core');

const PORTA_CDP = 9222;
const URL_CHATGPT = 'https://chatgpt.com/';
const PERFIL_PADRAO = path.resolve(__dirname, '..', '..', 'chrome-perfil');
const SEL_CAIXAS = ['#prompt-textarea', 'div[contenteditable="true"].ProseMirror', '[contenteditable="true"]', 'textarea'];
const SEL_RESPOSTA = '[data-message-author-role="assistant"]';
const SEL_PARAR = 'button[data-testid="stop-button"], button[aria-label*="Stop" i], button[aria-label*="Parar" i], button[aria-label*="Interromper" i]';
const URL_LOGIN = /^https:\/\/(auth\.openai\.com|chatgpt\.com\/(auth|login|log-in))|accounts\.openai\.com|\/auth\/|\/login/i;

function esperar(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }

function normalizarCaminho(p) {
  const limpo = String(p || '').trim().replace(/^"|"$/g, '');
  return path.resolve(limpo).replace(/[\\/]+$/, '').toLowerCase();
}

// Caminho padrão do Google Chrome instalado no Windows.
function chromePadrao() {
  const candidatos = [
    process.env.CHROME_PATH,
    process.env.ProgramFiles && path.join(process.env.ProgramFiles, 'Google', 'Chrome', 'Application', 'chrome.exe'),
    process.env['ProgramFiles(x86)'] && path.join(process.env['ProgramFiles(x86)'], 'Google', 'Chrome', 'Application', 'chrome.exe'),
    process.env.LOCALAPPDATA && path.join(process.env.LOCALAPPDATA, 'Google', 'Chrome', 'Application', 'chrome.exe')
  ].filter(Boolean);
  return candidatos.find((p) => fs.existsSync(p)) || '';
}

function erroCancelado() {
  const err = new Error('Tarefa cancelada.');
  err.name = 'AbortError';
  return err;
}

function criarChatGPTCDP({
  chromePath = '',
  userDataDir = '',
  port = PORTA_CDP,
  fetchImpl = fetch,
  execFileImpl = execFile,
  spawnImpl = spawn,
  chromiumImpl = chromium,
  log = () => {},
  tempoRespostaMs = 180000
} = {}) {
  const perfil = path.resolve(userDataDir || PERFIL_PADRAO);
  const cdp = `http://127.0.0.1:${port}`;
  let browser = null;
  let conectando = null;

  async function portaAberta() {
    try {
      const controle = new AbortController();
      const timer = setTimeout(() => controle.abort(), 900);
      try {
        const r = await fetchImpl(cdp + '/json/version', { signal: controle.signal });
        return !!(r && r.ok);
      } finally { clearTimeout(timer); }
    } catch { return false; }
  }

  // Lê a linha de comando do Chrome que está com a porta de depuração aberta (para saber se é o nosso perfil).
  function linhaDeComandoDoChrome() {
    return new Promise((resolve) => {
      const script = `Get-CimInstance Win32_Process -Filter "Name='chrome.exe'" | Where-Object { $_.CommandLine -like '*--remote-debugging-port=${port}*' } | ForEach-Object { $_.CommandLine }`;
      try {
        execFileImpl('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', script], { windowsHide: true, timeout: 5000 }, (_err, stdout) => resolve(String(stdout || '')));
      } catch { resolve(''); }
    });
  }

  // 'nosso' = porta pertence ao perfil dedicado; 'outro' = é outro Chrome; 'desconhecido' = não deu para saber.
  async function donoDaPorta() {
    const saida = (await linhaDeComandoDoChrome()).trim();
    if (!saida) return 'desconhecido';
    const linhas = saida.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const reconhecidas = linhas.filter((l) => /chrome(\.exe)?\b/i.test(l) || /--user-data-dir=/i.test(l) || /\s--\w/.test(l));
    if (!reconhecidas.length) return 'desconhecido';
    const nosso = reconhecidas.some((l) => {
      const m = l.match(/--user-data-dir=(?:"([^"]+)"|(\S+))/i);
      return !!m && normalizarCaminho(m[1] || m[2]) === normalizarCaminho(perfil);
    });
    return nosso ? 'nosso' : 'outro';
  }

  async function conectar() {
    if (browser && browser.isConnected()) return browser;
    if (conectando) return conectando;
    conectando = (async () => {
      let aberta = await portaAberta();
      if (aberta) {
        const dono = await donoDaPorta();
        if (dono === 'outro') throw new Error('A porta 9222 do Chrome está em uso por outro perfil. Feche esse Chrome para o Jarvis abrir o perfil dedicado do ChatGPT.');
      } else {
        const exe = chromePath || chromePadrao();
        if (!exe) throw new Error('Não encontrei o Google Chrome instalado para abrir o ChatGPT.');
        try { fs.mkdirSync(perfil, { recursive: true }); } catch {}
        const args = [
          `--remote-debugging-port=${port}`,
          `--user-data-dir=${perfil}`,
          '--no-first-run',
          '--no-default-browser-check',
          '--start-maximized',
          URL_CHATGPT
        ];
        const filho = spawnImpl(exe, args, { detached: true, stdio: 'ignore' });
        if (filho && typeof filho.unref === 'function') filho.unref();
        const limite = Date.now() + 20000;
        while (Date.now() < limite) {
          if (await portaAberta()) { aberta = true; break; }
          await esperar(300);
        }
        if (!aberta) throw new Error('O Chrome não abriu a porta de controle (9222). Feche o Chrome e tente de novo.');
      }
      const b = await chromiumImpl.connectOverCDP(cdp);
      try { b.on('disconnected', () => { if (browser === b) browser = null; }); } catch {}
      browser = b;
      return b;
    })();
    try { return await conectando; } finally { conectando = null; }
  }

  function urlDaPagina(p) {
    try { return String(p.url() || ''); } catch { return ''; }
  }

  async function acharPagina(b) {
    const contexto = b.contexts()[0];
    if (!contexto) throw new Error('O Chrome abriu sem página para o ChatGPT.');
    const paginas = contexto.pages().filter((p) => { try { return !p.isClosed(); } catch { return true; } });
    let p = paginas.find((x) => /^https:\/\/(chatgpt\.com|chat\.openai\.com)\//i.test(urlDaPagina(x)));
    if (!p) {
      p = paginas[0] || await contexto.newPage();
      if (!/^https:\/\/(chatgpt\.com|chat\.openai\.com)\//i.test(urlDaPagina(p))) {
        try { await p.goto(URL_CHATGPT); } catch {}
      }
    }
    return p;
  }

  // Traz a janela do Chrome para frente e maximiza (via CDP).
  async function focar(b, p) {
    try { await p.bringToFront(); } catch {}
    try {
      const sessao = await b.newBrowserCDPSession();
      try {
        const { targetInfos = [] } = await sessao.send('Target.getTargets');
        const alvo = targetInfos.find((t) => /chatgpt\.com|chat\.openai\.com/i.test(t.url || ''))
          || targetInfos.find((t) => t.type === 'page')
          || targetInfos[0];
        if (alvo && alvo.targetId) {
          const { windowId } = await sessao.send('Browser.getWindowForTarget', { targetId: alvo.targetId });
          await sessao.send('Browser.setWindowBounds', { windowId, bounds: { windowState: 'maximized' } });
        }
      } finally { try { await sessao.detach(); } catch {} }
    } catch (err) { log('chatgpt foco', err.message); }
  }

  // Abre (ou reaproveita) o Chrome dedicado e traz a janela do ChatGPT para frente.
  async function abrir() {
    const b = await conectar();
    const p = await acharPagina(b);
    await focar(b, p);
    return b;
  }

  async function visivel(locator) {
    try { return !!(await locator.isVisible()); } catch { return false; }
  }

  async function contarRespostas(p) {
    try { return await p.locator(SEL_RESPOSTA).count(); } catch { return 0; }
  }

  async function acharCaixa(p) {
    for (const sel of SEL_CAIXAS) {
      const c = p.locator(sel).first();
      if (await visivel(c)) return c;
    }
    return null;
  }

  // Envia o pedido na conversa atual do ChatGPT e devolve o texto da resposta nova.
  async function pedir(texto, signal) {
    const b = await abrir();
    const p = await acharPagina(b);
    if (signal && signal.aborted) throw erroCancelado();
    const prompt = String(texto || '').slice(0, 12000);
    if (!prompt.trim()) throw new Error('Pedido vazio.');

    // Espera a caixa de mensagem (login manual na janela do Chrome, uma vez só).
    const limiteCaixa = Date.now() + 20000;
    let caixa = null;
    while (Date.now() < limiteCaixa) {
      if (signal && signal.aborted) throw erroCancelado();
      if (URL_LOGIN.test(urlDaPagina(p))) throw new Error('O ChatGPT está sem login no Chrome dedicado. Entre na conta na janela aberta e peça de novo.');
      caixa = await acharCaixa(p);
      if (caixa) break;
      await esperar(400);
    }
    if (!caixa) {
      if (URL_LOGIN.test(urlDaPagina(p))) throw new Error('O ChatGPT está sem login no Chrome dedicado. Entre na conta na janela aberta e peça de novo.');
      throw new Error('Não encontrei a caixa de mensagem do ChatGPT no Chrome dedicado. Faça login na janela aberta e tente de novo.');
    }

    const antes = await contarRespostas(p);
    await caixa.fill(prompt);
    await caixa.press('Enter');

    const limite = Date.now() + tempoRespostaMs;
    let estavel = 0;
    let ultimo = '';
    while (Date.now() < limite) {
      if (signal && signal.aborted) {
        try { const parar = p.locator(SEL_PARAR).first(); if (await visivel(parar)) await parar.click(); } catch {}
        try { await p.keyboard.press('Escape'); } catch {}
        throw erroCancelado();
      }
      const parando = await visivel(p.locator(SEL_PARAR).first());
      if (parando) {
        estavel = 0;
      } else {
        const total = await contarRespostas(p);
        if (total > antes) {
          let textoAtual = '';
          try { textoAtual = String(await p.locator(SEL_RESPOSTA).last().innerText() || '').trim(); } catch {}
          if (textoAtual) {
            if (textoAtual === ultimo) estavel++; else { ultimo = textoAtual; estavel = 1; }
            if (estavel >= 2) return ultimo;
          } else {
            estavel = 0;
          }
        }
      }
      await esperar(300);
    }
    throw new Error('O ChatGPT não terminou a resposta a tempo.');
  }

  async function dispose() {
    const b = browser;
    browser = null;
    conectando = null;
    if (b) { try { await b.close(); } catch {} }
  }

  return { abrir, pedir, dispose };
}

module.exports = { criarChatGPTCDP, chromePadrao, PORTA_CDP, PERFIL_PADRAO };
