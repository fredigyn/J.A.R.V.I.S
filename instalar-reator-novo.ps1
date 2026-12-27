$ErrorActionPreference = 'Stop'
$r = 'C:\J.A.R.V.I.S\src\renderer'
$orig = 'C:\Users\Frederico\Downloads\reator'
$bk = "C:\J.A.R.V.I.S\backup-reator-antigo-$(Get-Date -Format yyyyMMdd-HHmmss)"
$novo = "$r\avatar-novo"
$utf8 = New-Object Text.UTF8Encoding($false)

New-Item -ItemType Directory $bk, $novo -Force | Out-Null
Copy-Item "$r\avatar-rosto.html", "$r\avatar-rosto.css" $bk
Copy-Item "$orig\layers" $novo -Recurse -Force

$h = [IO.File]::ReadAllText("$orig\jarvis-orb-painel.html", $utf8)
$h = $h.Replace('System.Text.RegularExpressions.MatchEvaluator<body>', '<body>')
# scripts em arquivos separados (evita bloqueio de script embutido)
$script:n = 0
$h = [regex]::Replace($h, '(?s)<script([^>]*)>(.*?)</script>', {
  param($m)
  $script:n++
  [IO.File]::WriteAllText("$novo\s$($script:n).js", $m.Groups[2].Value, $utf8)
  "<script$($m.Groups[1].Value) src=`"s$($script:n).js`"></script>"
})
$css = @'
<style>
html,body{display:block!important;overflow:hidden!important;background:transparent!important}
.layer-panel,.controls,#scrollMode{display:none!important}
#stage.stage{position:fixed!important;left:0!important;top:0!important;width:660px!important;height:660px!important;transform:none!important;margin:0!important}
#stage::after{display:none!important}
</style>
'@
$h = $h.Replace('</head>', "$css<script src=`"ajustes.js`"></script></head>")
$h = $h.Replace('</body>', '<script src="ponte.js"></script></body>')
[IO.File]::WriteAllText("$novo\index.html", $h, $utf8)

[IO.File]::WriteAllText("$novo\ajustes.js", @'
// Ajustes salvos no navegador (camadas, LEDs, rotacao). Cole o JSON exportado no lugar de {}.
const AJUSTES = {};
try { for (const [k, v] of Object.entries(AJUSTES)) localStorage.setItem(k, v); } catch (e) {}
'@, $utf8)

[IO.File]::WriteAllText("$novo\ponte.js", @'
(() => {
  const clica = s => { const b = document.querySelector(s); if (b) b.click(); };
  let estadoAtual = '';
  addEventListener('message', e => {
    const d = e.data;
    if (e.source !== parent || !d || !d.__reator) return;
    const alvo = d.modo !== 'normal' ? 'rest' : (['working', 'executing', 'thinking'].includes(d.estado) ? 'working' : 'activated');
    if (alvo !== estadoAtual) { estadoAtual = alvo; clica('button[data-state="' + alvo + '"]'); }
    const fala = alvo === 'activated' && d.estado === 'speaking';
    const ouve = alvo === 'activated' && !fala && d.mic > 0.012;
    const c = document.body.classList;
    if (c.contains('speaking') !== fala) clica('#speech');
    if (c.contains('listening') !== ouve) clica('#listening');
  });
})();
'@, $utf8)

[IO.File]::WriteAllText("$r\avatar-reator.js", @'
// Novo reator: segue posicao, tamanho e estado controlados pelo avatar-orbe.js
(() => {
  const palco = document.getElementById('reator-palco');
  const quadro = document.getElementById('reator-cena');
  let mic = 0, micEm = 0;
  quadro.src = 'avatar-novo/index.html';
  palco.classList.add('visivel');
  addEventListener('message', e => {
    const d = e.data;
    if (e.source === parent && d && d.__jarvis === 1 && d.cmd === 'listenLevel') { mic = +d.v || 0; micEm = performance.now(); }
  });
  function seguir() {
    const g = window.__orb && window.__orb.geom();
    if (g) {
      const repouso = g.R * 2.6, ativo = 0.54 * Math.min(innerWidth, innerHeight);
      const lado = repouso + (ativo - repouso) * Math.max(0, Math.min(1, g.k));
      quadro.style.left = (g.cx - 330) + 'px';
      quadro.style.top = (g.cy - 330) + 'px';
      quadro.style.transform = 'scale(' + (lado / 660) + ')';
    }
    requestAnimationFrame(seguir);
  }
  seguir();
  setInterval(() => {
    const i = window.__orbModo && window.__orbModo.info();
    if (i) quadro.contentWindow.postMessage({ __reator: 1, modo: i.modo, estado: i.estado, mic: performance.now() - micEm < 400 ? mic : 0 }, '*');
  }, 80);
})();
'@, $utf8)

$a = [IO.File]::ReadAllText("$r\avatar-rosto.html", $utf8)
$a = $a.Replace('<script src="rosto-holo.js"></script>', '<script src="avatar-reator.js"></script>')
[IO.File]::WriteAllText("$r\avatar-rosto.html", $a, $utf8)

Add-Content "$r\avatar-rosto.css" -Encoding UTF8 -Value @'

/* Novo reator: o canvas do orbe fica invisivel, mas continua recebendo cliques e arrasto */
#c { opacity:0 !important; }
#reator-palco { pointer-events:none; }
#reator-cena { inset:auto; width:660px; height:660px; pointer-events:none; transform-origin:50% 50%; }
'@

Move-Item "$r\reactor", "$r\rosto-holo.js" $bk
"OK scripts=$($script:n) backup=$bk"
