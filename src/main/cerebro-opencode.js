'use strict';
// Cérebro local: executa as tarefas pelo OpenCode (usa o modelo configurado nele, ex.: DeepSeek).
// A sessão "Jarvis" fica guardada nas configurações e é reaproveitada; se expirar, outra é criada.
function criarCerebroOpenCode({ opencode, store, askPermission, log = () => {}, onSession = () => {} }) {
  let fila = Promise.resolve();

  async function novaSessao() {
    const id = await opencode.createSession(store.get('workdir') || '', 'Jarvis');
    store.set({ sessionId: id });
    log('opencode nova sessão', id);
    try { onSession(id); } catch {}
    return id;
  }

  async function sessaoAtual() {
    const id = store.get('sessionId');
    if (id) {
      try { await opencode.messages(id); return id; }
      catch (err) { if (err.status !== 404) throw err; }
    }
    return novaSessao();
  }

  // Última conversa salva no OpenCode, para o painel do cérebro antes de qualquer tarefa nesta execução do Jarvis:
  // tenta a sessão que o Jarvis está usando; se ela não tiver resposta em texto, a sessão usada mais recentemente.
  // Sem servidor no ar, lança erro (o main mostra o aviso de OpenCode indisponível).
  async function conversaAnterior() {
    let sessoes = [];
    try { sessoes = await opencode.listSessions({ allowStart: false }); }
    catch (err) { log('opencode sessões', err.message); throw err; }
    const atual = store.get('sessionId');
    const titulo = (id) => (sessoes.find((s) => s.id === id) || {}).title || '';
    const tentar = async (id) => {
      if (!id) return null;
      try { return await opencode.ultimaConversa(id); }
      catch (err) { if (err.status !== 404) log('opencode conversa', err.message); return null; }
    };
    let conv = await tentar(atual);
    if (conv) return { ...conv, sessionTitle: titulo(atual) };
    for (const s of sessoes.slice(0, 6)) {
      if (s.id === atual) continue;
      conv = await tentar(s.id);
      if (conv) return { ...conv, sessionTitle: s.title || '' };
    }
    return null;
  }

  // Um pedido por vez, como no cérebro web: evita misturar respostas na mesma sessão.
  function pedir(prompt, signal, info, opts = {}) {
    const run = fila.then(async () => {
      const id = await sessaoAtual();
      if (info) info.sessao = id;
      log('opencode pedido', String(prompt).slice(0, 200));
      const resultado = await opencode.prompt(id, String(prompt), { onPermission: askPermission, signal, ...opts });
      const arquivos = await opencode.diff(id).catch(() => []);
      if (arquivos.length) log('opencode arquivos alterados', arquivos.length);
      if (info) info.arquivos = arquivos;
      return resultado;
    });
    fila = run.catch(() => {});
    return run;
  }

  return { pedir, novaSessao, sessaoAtual, conversaAnterior };
}

module.exports = { criarCerebroOpenCode };
