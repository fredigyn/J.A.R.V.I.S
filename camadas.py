# -*- coding: utf-8 -*-
"""Janela "Controle de camadas" do reator; o que for salvo fica guardado no computador."""
import json

import config

SALVO = config.AVATAR_HTML.parent / "camadas_salvas.js"
_janela = None


class _Api:
    def __init__(self, principal, runtime):
        self._p, self._rt = principal, runtime

    def salvar_camadas(self, texto):
        SALVO.write_text('try{localStorage.setItem("nucleo_ia_camadas_foto_v5",%s)}catch(e){}'
                         % json.dumps(str(texto)), encoding="utf-8")
        self._p.evaluate_js("setTimeout(function(){location.reload()},50)")
        return True


def abrir(principal, runtime):
    global _janela
    import webview
    if _janela is not None and _janela in webview.windows:
        _janela.restore()
        _janela.show()
        return
    _janela = webview.create_window("Jarvis - Controle de camadas", url=config.AVATAR_HTML.as_uri() + "#editor",
                                    js_api=_Api(principal, runtime), width=1200, height=800)
    janela = _janela

    def fechar_junto(*_):
        if janela in webview.windows:
            janela.destroy()

    principal.events.closed += fechar_junto
