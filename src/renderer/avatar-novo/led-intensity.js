document.addEventListener("DOMContentLoaded", () => {
  const noPainel = document.documentElement.classList.contains("editor-mode"); // fora do painel so aplica o que foi salvo
  const key = "jarvis-layer-led-intensities-v2";
  const ids = ["layer-1","layer-2","layer-3","layer-4","layer-5","layer-6","layer-7","layer-8","core"];
  let values = {};
  try { values = JSON.parse(localStorage.getItem(key) || "{}") || {}; } catch (_) {}
  const panel = document.getElementById("layerPanel");
  const list = document.getElementById("layerList");
  if (!panel || !list) return;
  const control = document.createElement("div");
  control.style.cssText = "margin-top:10px;padding:10px 11px;border:1px solid #285064;border-radius:9px;background:#0a1b2a;color:#a9efff;font:11px Bahnschrift,'Segoe UI',sans-serif";
  control.innerHTML = '<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:7px"><label for="ledIntensityRange" style="letter-spacing:1px">INTENSIDADE DO LED</label><output id="ledIntensityValue" style="color:#ffca8b;font-weight:700">100%</output></div><input id="ledIntensityRange" type="range" min="0" max="100" step="1" value="100" style="width:100%;accent-color:#55dfff;cursor:pointer"><div style="display:flex;justify-content:space-between;color:#70b9cf;font-size:9px;margin-top:3px"><span>SUAVE</span><span>FORTE</span></div>';
  list.insertAdjacentElement("afterend", control);
  const range = control.querySelector("#ledIntensityRange");
  const output = control.querySelector("#ledIntensityValue");
  const status = document.getElementById("panelStatus");
  let selected = null;
  let pendente = 0;
  function rowId(row) {
    const src = row?.querySelector(".layer-thumb")?.getAttribute("src") || "";
    if (/core-normal\.png/i.test(src)) return "core";
    const m = src.match(/(?:^|\/)([1-8])\.png(?:$|\?)/i);
    return m ? "layer-" + Number(m[1]) : null;
  }
  function targets(id) { return id === "core" ? [...document.querySelectorAll(".core")] : [document.getElementById(id)].filter(Boolean); }
  function apply(id) {
    const amount = Math.max(0, Math.min(100, Number(values[id] ?? 50)));
    const body = document.body;
    const falando = body.classList.contains("speaking") || body.classList.contains("listening");
    let escala = 1; // reducao do reator na tela
    try { if (!noPainel && window.frameElement) escala = new DOMMatrix(window.parent.getComputedStyle(window.frameElement).transform).a || 1; } catch (_) {}
    targets(id).forEach(el => {
      el.style.setProperty("--led-intensity", String(amount / 50));
      // anels 1, 2, 3 e 7 tem pulso proprio de voz; os demais mantem o halo padrao
      const pulsa = false; // so a camada 4 pulsa com a voz
      if (body.classList.contains("transicao-som") || !el.classList.contains("custom-led") || pulsa) { el.style.removeProperty("filter"); return; }
      if (!amount) { el.style.setProperty("filter", "none", "important"); return; }
      const color = getComputedStyle(el).getPropertyValue("--led-color").trim() || "#55dfff";
      const zoom = escala * (parseFloat(el.style.getPropertyValue("--manual-scale")) || 1); // mesmo raio visivel em todas as pecas
      const perto = (3 / zoom).toFixed(1), longe = (9 / zoom).toFixed(1);
      const cor = `color-mix(in srgb, ${color} ${Math.min(100, amount * 2)}%, transparent)`;
      const extra = Math.max(0, amount - 50) / 50; // acima do padrao: mais forte, sem alargar
      let filtro = `brightness(${(1 + 0.4 * extra).toFixed(2)}) drop-shadow(0 0 ${perto}px ${cor}) drop-shadow(0 0 ${longe}px ${cor})`;
      if (extra) filtro += ` drop-shadow(0 0 ${perto}px color-mix(in srgb, ${color} ${Math.round(extra * 100)}%, transparent))`;
      el.style.setProperty("filter", filtro, "important");
    });
  }
  function applyAll() { ids.forEach(apply); }
  function syncSelection() {
    const row = list.querySelector(".layer-row.selected");
    const id = rowId(row);
    selected = id;
    const amount = id ? Math.max(0, Math.min(100, Number(values[id] ?? 50))) : 50;
    range.value = String(amount);
    output.value = amount + "%";
    output.textContent = amount + "%";
    range.disabled = !id;
  }
  range.addEventListener("input", () => {
    if (!selected) return;
    values[selected] = Number(range.value);
    output.value = range.value + "%";
    output.textContent = range.value + "%";
    if (!pendente) pendente = setTimeout(() => { pendente = 0; apply(selected); }, 80); // no maximo ~12 recalculos por segundo ao arrastar
    if (status) status.textContent = "Intensidade do LED: " + range.value + "% â€” clique em SALVAR para guardar.";
  });
  const save = document.getElementById("saveSettings");
  save?.addEventListener("click", () => {
    try { localStorage.setItem(key, JSON.stringify(values)); if (status) status.textContent = "Intensidades dos LEDs salvas."; }
    catch (e) { if (status) status.textContent = "NÃ£o foi possÃ­vel salvar as intensidades."; }
  });
  list.addEventListener("click", () => requestAnimationFrame(syncSelection));
  new MutationObserver(() => { syncSelection(); applyAll(); }).observe(list, {subtree:true,attributes:true,attributeFilter:["class"]});
  new MutationObserver(() => setTimeout(applyAll, 0)).observe(document.body, {attributes:true,attributeFilter:["data-state","class"]});
  const stage = document.getElementById("stage");
  if (stage) new MutationObserver(() => setTimeout(applyAll, 0)).observe(stage, {subtree:true, attributes:true, attributeFilter:["class"]});
  syncSelection();
  applyAll();
  if (noPainel && !selected) list.querySelector(".layer-select")?.click(); // abre com uma peca selecionada, para a barra nao ficar travada
  setTimeout(applyAll, 1500); // recalcula depois que o reator e posicionado
});
