'use strict';

const assert = require('assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const { criarChatGPTCDP } = require('../src/main/chatgpt-cdp');

async function testChatGPTCDP() {
  const perfil = path.join(os.tmpdir(), 'jarvis-chatgpt-cdp-test-' + process.pid);
  let enviado = '';
  let naFrente = 0;
  let conectado = 0;
  let stopChecks = 0;
  const comandosCDP = [];
  const page = {
    url: () => 'https://chatgpt.com/',
    isClosed: () => false,
    bringToFront: async () => { naFrente++; },
    goto: async () => {},
    keyboard: { press: async () => {} },
    locator: (selector) => {
      if (selector === '#prompt-textarea') {
        return {
          first() { return this; },
          isVisible: async () => true,
          fill: async (texto) => { enviado = texto; },
          press: async (tecla) => { assert.strictEqual(tecla, 'Enter'); }
        };
      }
      if (selector === '[data-message-author-role="assistant"]') {
        return {
          count: async () => enviado ? 2 : 1,
          last() { return this; },
          innerText: async () => enviado ? 'Nova resposta simulada do ChatGPT.' : 'Resposta anterior que não pode ser repetida.'
        };
      }
      if (selector.startsWith('button[')) {
        return {
          first() { return this; },
          isVisible: async () => {
            stopChecks++;
            return stopChecks === 1;
          }
        };
      }
      return { first() { return this; }, isVisible: async () => false };
    }
  };
  const context = { pages: () => [page], newPage: async () => page };
  const browser = {
    isConnected: () => true,
    contexts: () => [context],
    on: () => {},
    close: async () => {},
    newBrowserCDPSession: async () => ({
      send: async (method, args) => {
        comandosCDP.push({ method, args });
        if (method === 'Target.getTargets') return { targetInfos: [{ targetId: 'target-jarvis', url: 'https://chatgpt.com/' }] };
        if (method === 'Browser.getWindowForTarget') return { windowId: 77 };
        return {};
      },
      detach: async () => {}
    })
  };

  const cdp = criarChatGPTCDP({
    chromePath: process.execPath,
    userDataDir: perfil,
    fetchImpl: async () => ({ ok: true }),
    execFileImpl: (_exe, _args, _options, callback) => callback(null, '1234'),
    spawnImpl: () => { throw new Error('Não deveria iniciar outro Chrome neste teste.'); },
    chromiumImpl: {
      connectOverCDP: async (url) => {
        assert.strictEqual(url, 'http://127.0.0.1:9222');
        conectado++;
        return browser;
      }
    }
  });

  try {
    await cdp.abrir();
    assert.ok(naFrente >= 1, 'a janela deve ser trazida para frente');
    const resposta = await cdp.pedir('Pesquise algo para mim');
    assert.strictEqual(enviado, 'Pesquise algo para mim');
    assert.strictEqual(resposta, 'Nova resposta simulada do ChatGPT.');
    assert.strictEqual(conectado, 1, 'a conexão CDP deve ser reutilizada');
    const bounds = comandosCDP.find((x) => x.method === 'Browser.setWindowBounds');
    assert.ok(bounds, 'deve maximizar a janela via CDP');
    assert.strictEqual(bounds.args.bounds.windowState, 'maximized');
    console.log('ok  ChatGPT CDP: resposta nova, espera de geração, estabilidade e Chrome maximizado');
  } finally {
    cdp.dispose();
    fs.rmSync(perfil, { recursive: true, force: true });
  }
}

if (require.main === module) {
  testChatGPTCDP().then(() => process.exit(0), (e) => { console.error(e); process.exit(1); });
}

module.exports = { testChatGPTCDP };
