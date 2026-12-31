(() => {
  const el = id => document.getElementById(id);
  const status = text => { const n = el('cfg-status'); if (n) n.textContent = text || ''; };
  async function carregar() {
    if (!window.pywebview || !pywebview.api || !pywebview.api.get_config_paineis) return;
    try {
      const d = await pywebview.api.get_config_paineis();
      el('cfg-brain').value = d.brain || 'opencode';
      el('cfg-mic').checked = !!d.mic_open;
      status('Configurações atuais carregadas.');
    } catch (e) { status('Não foi possível carregar: ' + e.message); }
  }
  window.jarvisConfigCarregar = carregar;
  el('cfg-fechar').addEventListener('click', () => { el('cfg-painel').hidden = true; });
  el('cfg-salvar').addEventListener('click', async () => {
    if (!window.pywebview || !pywebview.api || !pywebview.api.salvar_config_paineis) return status('API Python indisponível.');
    status('Salvando…');
    try {
      const r = await pywebview.api.salvar_config_paineis({
        brain: el('cfg-brain').value,
        mic_open: el('cfg-mic').checked
      });
      status(r && r.mensagem ? r.mensagem : (r && r.ok ? 'Salvo.' : 'Falha ao salvar.'));
    } catch (e) { status('Erro ao salvar: ' + e.message); }
  });
  el('cfg-browser').addEventListener('click', async () => {
    if (!window.pywebview || !pywebview.api || !pywebview.api.abrir_cerebro) return status('API Python indisponível.');
    const r = await pywebview.api.abrir_cerebro();
    status(r && r.mensagem ? r.mensagem : 'Solicitação enviada.');
  });
  addEventListener('pywebviewready', carregar, { once: true });
})();
