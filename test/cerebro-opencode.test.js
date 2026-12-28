'use strict';
// Testes do cérebro OpenCode local (ponte -> OpenCode -> servidor falso v2), sem Electron.
const assert = require('assert');
const fs = require('fs');
const http = require('http');
const os = require('os');
const path = require('path');
const { OpenCode } = require('../src/main/opencode');
const { criarCerebroOpenCode } = require('../src/main/cerebro-opencode');
const { createStore } = require('../src/main/settings');
const { CEREBROS, resolverCerebro } = require('../src/main/cerebros');

async function main() {
  // Lista de cérebros: OpenCode entra como 7º cérebro local; id inválido cai no padrão Claude.
  const local = CEREBROS.find((c) => c.id === 'opencode');
  assert(local && local.tipo === 'opencode' && local.local === true && !local.particao, 'OpenCode na lista como cérebro local');
  assert.strictEqual(resolverCerebro('opencode'), 'opencode');
  assert.strictEqual(resolverCerebro('nao-existe'), 'claude');
  console.log('ok  cérebro OpenCode na lista e seleção');

  const seen = { createBodies: [], prompts: [], replies: [], aborts: [], diffs: 0 };
  const state = { messages: [], sessions: [], porSessao: null, pendentes: new Map(), seq: 0, msgSeq: 0, hang: false };

  const server = http.createServer((req, res) => {
    const auth = 'Basic ' + Buffer.from('opencode:segredo').toString('base64');
    if (req.headers.authorization !== auth) { res.writeHead(401); return res.end('{}'); }
    let body = '';
    req.on('data', (c) => (body += c));
    req.on('end', () => {
      const send = (value, code = 200) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(value === undefined ? '' : JSON.stringify(value)); };
      const json = body ? JSON.parse(body) : null;
      const pathname = new URL(req.url, 'http://x').pathname;

      if (pathname === '/api/info' && req.method === 'GET') return send({ version: '2.0.0' });
      if (pathname === '/api/session/active' && req.method === 'GET') return send({ data: [] });
      if (pathname === '/api/session' && req.method === 'GET') return send({ data: state.sessions });
      if (pathname === '/api/session' && req.method === 'POST') {
        seen.createBodies.push(json);
        return send({ data: { id: 'ses_nova' } });
      }

      const m = pathname.match(/^\/api\/session\/([^/]+)(?:\/(message|permission|permission\/[^/]+\/reply|prompt|interrupt|diff))?$/);
      if (!m) return send({ error: 'nao existe' }, 404);
      const sessionId = decodeURIComponent(m[1]);
      const action = m[2] || '';

      if (action === 'message' && req.method === 'GET') {
        if (sessionId === 'ses_velha') return send({ error: 'sessao expirada' }, 404);
        if (state.porSessao && sessionId in state.porSessao) return send({ data: state.porSessao[sessionId] });
        return send({ data: state.messages });
      }
      if (action === 'prompt' && req.method === 'POST') {
        seen.prompts.push({ sessionId, text: json.text });
        if (state.hang) return send({ data: { id: 'turn' + (++state.seq) } });
        const permId = 'perm' + (++state.seq);
        state.pendentes.set(permId, { sessionId, text: json.text });
        return send({ data: { id: 'turn' + state.seq } });
      }
      if (action === 'permission' && req.method === 'GET') {
        const list = [];
        for (const [id, entry] of state.pendentes) {
          if (entry.sessionId === sessionId) list.push({ id, sessionID: sessionId, action: 'bash', resources: [entry.text] });
        }
        return send({ data: list });
      }
      if (/^permission\/[^/]+\/reply$/.test(action) && req.method === 'POST') {
        const permId = decodeURIComponent(action.split('/')[1]);
        seen.replies.push({ sessionId, permId, body: json });
        const entry = state.pendentes.get(permId);
        state.pendentes.delete(permId);
        if (entry) {
          setTimeout(() => {
            state.messages.unshift({
              id: 'msg_' + (++state.msgSeq), type: 'assistant', finish: 'stop',
              content: [{ type: 'text', text: 'Resposta: ' + entry.text }]
            });
          }, 15);
        }
        return send({});
      }
      if (action === 'interrupt' && req.method === 'POST') {
        seen.aborts.push(sessionId);
        return send({});
      }
      if (action === 'diff' && req.method === 'GET') {
        seen.diffs++;
        return send([{ file: 'nota.txt', additions: 2, deletions: 1, status: 'modified' }]);
      }
      return send({ error: 'nao existe' }, 404);
    });
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const url = `http://127.0.0.1:${server.address().port}`;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'jarvis-opencode-'));

  try {
    const store = createStore(path.join(tmp, 'settings.json'));
    const projeto = path.join(tmp, 'projeto');
    store.set({ workdir: projeto, sessionId: 'ses_velha' });
    const opencode = new OpenCode(() => ({ url, password: 'segredo' }));
    const perguntas = [];
    const cerebro = criarCerebroOpenCode({
      opencode, store, log: () => {},
      askPermission: async (req) => { perguntas.push(req); return 'reject'; }
    });
    const opts = { pollMs: 15, timeoutMs: 4000 };

    // 1) Sessão expirada (404) cria outra na pasta configurada; permissão é perguntada e negada; diff é lido.
    const info1 = {};
    const r1 = await cerebro.pedir('primeira tarefa', new AbortController().signal, info1, opts);
    assert.strictEqual(r1, 'Resposta: primeira tarefa');
    assert.strictEqual(info1.sessao, 'ses_nova');
    assert.deepStrictEqual(info1.arquivos, [{ file: 'nota.txt', additions: 2, deletions: 1, status: 'modified' }]);
    assert.strictEqual(store.get('sessionId'), 'ses_nova');
    assert.strictEqual(seen.createBodies.length, 1);
    assert.deepStrictEqual(seen.createBodies[0], { title: 'Jarvis', location: { directory: projeto } });
    assert.strictEqual(perguntas.length, 1);
    assert.strictEqual(perguntas[0].id, 'perm1');
    assert.deepStrictEqual(seen.replies[0], { sessionId: 'ses_nova', permId: 'perm1', body: { decision: 'reject' } });
    assert.strictEqual(seen.diffs, 1);
    console.log('ok  OpenCode: sessão nova, prompt, permissão e diff');

    // 2) A sessão "Jarvis" é reaproveitada no pedido seguinte (não cria outra).
    const info2 = {};
    const r2 = await cerebro.pedir('segunda tarefa', new AbortController().signal, info2, opts);
    assert.strictEqual(r2, 'Resposta: segunda tarefa');
    assert.strictEqual(info2.sessao, 'ses_nova');
    assert.strictEqual(seen.createBodies.length, 1);
    assert.strictEqual(seen.prompts.length, 2);
    assert.deepStrictEqual(seen.prompts[1], { sessionId: 'ses_nova', text: 'segunda tarefa' });
    console.log('ok  OpenCode: sessão reaproveitada');

    // 3) Cancelar (AbortController) interrompe o turno no OpenCode de verdade.
    state.hang = true;
    const controller = new AbortController();
    const cancelando = cerebro.pedir('demorada', controller.signal, {}, opts);
    setTimeout(() => controller.abort(), 40);
    await assert.rejects(cancelando, /Tarefa cancelada/);
    assert.deepStrictEqual(seen.aborts, ['ses_nova']);
    state.hang = false;
    console.log('ok  OpenCode: cancelamento interrompe o turno');

    // 4) "Nova sessão" manual (menu) cria outra e passa a ser a salva.
    store.set({ sessionId: 'ses_velha' });
    const nova = await cerebro.novaSessao();
    assert.strictEqual(nova, 'ses_nova');
    assert.strictEqual(store.get('sessionId'), 'ses_nova');
    assert.strictEqual(seen.createBodies.length, 2);
    console.log('ok  OpenCode: nova sessão manual');

    // 5) Painel antes de qualquer tarefa: lê a última conversa da sessão do Jarvis (ignora raciocínio e pega o pedido certo).
    state.sessions = [
      { id: 'ses_recente', title: 'Conversa recente do OpenCode', time: { updated: 9000 } },
      { id: 'ses_vazia', title: 'Sem resposta', time: { updated: 8000 } },
      { id: 'ses_jarvis', title: 'Sessão do Jarvis', time: { updated: 5000 } }
    ];
    state.porSessao = {
      ses_jarvis: [
        { id: 'a2', type: 'assistant', time: { created: 4200 }, content: [{ type: 'reasoning', text: 'raciocínio interno' }, { type: 'text', text: 'Resposta da sessão do Jarvis' }] },
        { id: 'u2', type: 'user', time: { created: 4000 }, text: 'Pergunta da sessão do Jarvis' },
        { id: 'a1', type: 'assistant', time: { created: 2200 }, content: [{ type: 'text', text: 'Resposta antiga' }] },
        { id: 'u1', type: 'user', time: { created: 2000 }, text: 'Pergunta antiga' }
      ],
      ses_recente: [
        { id: 'r1', type: 'assistant', time: { created: 9100 }, content: [{ type: 'text', text: 'Resposta mais recente do OpenCode' }] },
        { id: 'r0', type: 'user', time: { created: 9000 }, text: 'Pergunta mais recente do OpenCode' }
      ],
      ses_vazia: [
        { id: 'v0', type: 'user', time: { created: 8000 }, text: 'Pergunta sem resposta' }
      ]
    };
    store.set({ sessionId: 'ses_jarvis' });
    let conv = await cerebro.conversaAnterior();
    assert.strictEqual(conv.sessionId, 'ses_jarvis');
    assert.strictEqual(conv.task, 'Pergunta da sessão do Jarvis');
    assert.strictEqual(conv.text, 'Resposta da sessão do Jarvis');
    assert.strictEqual(conv.sessionTitle, 'Sessão do Jarvis');
    console.log('ok  OpenCode: última conversa da sessão do Jarvis');

    // 6) Sessão do Jarvis sem resposta (ou expirada) cai na sessão usada mais recentemente no OpenCode.
    store.set({ sessionId: 'ses_vazia' });
    conv = await cerebro.conversaAnterior();
    assert.strictEqual(conv.sessionId, 'ses_recente');
    assert.strictEqual(conv.task, 'Pergunta mais recente do OpenCode');
    assert.strictEqual(conv.text, 'Resposta mais recente do OpenCode');
    assert.strictEqual(conv.sessionTitle, 'Conversa recente do OpenCode');
    store.set({ sessionId: 'ses_velha' });
    conv = await cerebro.conversaAnterior();
    assert.strictEqual(conv.sessionId, 'ses_recente');
    console.log('ok  OpenCode: última conversa cai na sessão mais recente');

    // 7) Sem nenhuma conversa com resposta em texto, devolve null (o painel mostra o aviso de "sem conversa").
    state.porSessao = { ses_vazia: [{ id: 'v0', type: 'user', text: 'Pergunta sem resposta' }] };
    state.sessions = [{ id: 'ses_vazia', title: 'Sem resposta', time: { updated: 100 } }];
    store.set({ sessionId: 'ses_vazia' });
    conv = await cerebro.conversaAnterior();
    assert.strictEqual(conv, null);
    console.log('ok  OpenCode: sem conversa salva devolve null');
  } finally {
    server.close();
    fs.rmSync(tmp, { recursive: true, force: true });
  }

  // 8) API v1: a última conversa também é lida (pedido + texto, sem partes de raciocínio).
  const v1 = http.createServer((req, res) => {
    const send = (value, code = 200) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(value)); };
    const pathname = new URL(req.url, 'http://x').pathname;
    if (pathname === '/global/health') return send({ healthy: true });
    if (pathname === '/session' && req.method === 'GET') return send([{ id: 'ses_v1', title: 'Sessão v1', time: { updated: 10 } }]);
    if (pathname === '/session/ses_v1/message' && req.method === 'GET') return send([
      { info: { id: 'm1', role: 'user', time: { created: 1 } }, parts: [{ type: 'text', text: 'Pergunta v1' }] },
      { info: { id: 'm2', role: 'assistant', time: { created: 2 } }, parts: [{ type: 'reasoning', text: 'segredo' }, { type: 'text', text: 'Resposta v1' }] }
    ]);
    return send({ error: 'nao existe' }, 404);
  });
  await new Promise((r) => v1.listen(0, '127.0.0.1', r));
  const tmp1 = fs.mkdtempSync(path.join(os.tmpdir(), 'jarvis-opencode-v1-'));
  try {
    const store1 = createStore(path.join(tmp1, 'settings.json'));
    store1.set({ sessionId: 'ses_v1' });
    const oc1 = new OpenCode(() => ({ url: `http://127.0.0.1:${v1.address().port}`, password: '' }));
    const cerebro1 = criarCerebroOpenCode({ opencode: oc1, store: store1, askPermission: async () => 'reject', log: () => {} });
    const conv1 = await cerebro1.conversaAnterior();
    assert.strictEqual(conv1.sessionId, 'ses_v1');
    assert.strictEqual(conv1.sessionTitle, 'Sessão v1');
    assert.strictEqual(conv1.task, 'Pergunta v1');
    assert.strictEqual(conv1.text, 'Resposta v1');
    console.log('ok  OpenCode v1: última conversa lida');
  } finally {
    v1.close();
    fs.rmSync(tmp1, { recursive: true, force: true });
  }
  console.log('\nTodos os testes do cérebro OpenCode passaram.');
}

main().then(() => process.exit(0), (err) => { console.error(err); process.exit(1); });
