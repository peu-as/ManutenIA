/* ManutenIA: aba Fábrica — lista, painel do equipamento e diagnóstico com a IA.
   Sem bibliotecas. Conversa com o modelo 3D (static/fabrica3d.js) por eventos e por window.Fabrica3D.
   - Escolher na lista ou no 3D abre o painel da máquina e rola a tela suavemente até ele.
   - Fresadora: modelos treinados (sensores, relato ou combinado).
   - Demais: sistema especialista, com "Para confirmar" (Sim/Não) que refina o diagnóstico. */
(function () {
  'use strict';

  var rolagem = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth';
  var linhas = Array.prototype.slice.call(document.querySelectorAll('.equip-lista li'));
  var paineis = {};
  document.querySelectorAll('.painel').forEach(function (p) { paineis[p.dataset.tag] = p; });
  var painelVazio = document.getElementById('painel-vazio');
  var nomesClasses = JSON.parse((document.getElementById('nomes-classes') || {}).textContent || '{}');
  var atual = null;

  function f3d(metodo) {
    var args = Array.prototype.slice.call(arguments, 1);
    if (window.Fabrica3D && window.Fabrica3D[metodo]) window.Fabrica3D[metodo].apply(null, args);
  }
  function criar(tag, classe, texto) {
    var el = document.createElement(tag);
    if (classe) el.className = classe;
    if (texto !== undefined && texto !== null) el.textContent = texto;
    return el;
  }
  function linhaDe(tag) {
    return linhas.filter(function (li) { return li.dataset.tag === tag; })[0];
  }

  // ---------- escolher o equipamento ----------
  function abrir(tag, opcoes) {
    opcoes = opcoes || {};
    var painel = paineis[tag];
    if (!painel) return;
    Object.keys(paineis).forEach(function (t) { paineis[t].classList.toggle('ativo', t === tag); });
    painelVazio.hidden = true;
    atual = tag;
    linhas.forEach(function (li) {
      li.querySelector('.equip-linha').classList.toggle('escolhido', li.dataset.tag === tag);
    });
    f3d('marcar', tag);
    if (opcoes.focar !== false) f3d('focar', tag);
    history.replaceState(null, '', location.pathname + location.search + '#painel-' + tag);
    if (opcoes.rolar !== false) {
      painel.scrollIntoView({ behavior: rolagem, block: 'start' });
      painel.focus({ preventScroll: true });
    }
  }

  linhas.forEach(function (li) {
    li.querySelector('.equip-linha').addEventListener('click', function (ev) {
      ev.preventDefault();
      abrir(li.dataset.tag);
    });
    li.addEventListener('mouseenter', function () { f3d('realcar', li.dataset.tag); });
    li.addEventListener('mouseleave', function () { f3d('realcar', null); });
  });
  window.addEventListener('fabrica3d:escolher', function (ev) { abrir(ev.detail.tag, { focar: false }); });
  window.addEventListener('fabrica3d:hover', function (ev) {
    linhas.forEach(function (li) {
      li.querySelector('.equip-linha').classList.toggle('realce', li.dataset.tag === ev.detail.tag);
    });
  });
  window.addEventListener('fabrica3d:pronto', function () {
    if (atual) { f3d('marcar', atual); f3d('focar', atual); }
    filtrar();
  });
  document.querySelectorAll('[data-voltar-planta]').forEach(function (b) {
    b.addEventListener('click', function () {
      document.querySelector('.fabrica-topo').scrollIntoView({ behavior: rolagem, block: 'start' });
    });
  });

  // Endereço com #painel-CP-01 (ou #CP-01): abre o painel ao carregar ou ao clicar na planta 2D.
  function abrirPeloEndereco(rolar) {
    var m = location.hash.match(/^#(?:painel-)?([a-z]{2}-\d{2})$/i);
    if (m) abrir(m[1].toUpperCase(), { rolar: rolar });
  }
  window.addEventListener('hashchange', function () { abrirPeloEndereco(true); });

  // ---------- busca e filtro por setor ----------
  var busca = document.getElementById('busca-equip');
  var chips = Array.prototype.slice.call(document.querySelectorAll('.chips-setor .chip'));
  var grupos = Array.prototype.slice.call(document.querySelectorAll('.grupo-setor'));
  var contagem = document.getElementById('contagem-equip');
  var vazio = document.getElementById('lista-vazia');
  var setorAtivo = '';

  function normalizar(texto) {
    return texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  }
  function filtrar() {
    var termos = normalizar(busca.value).split(/\s+/).filter(Boolean);
    var visiveis = linhas.filter(function (li) {
      var ok = (!setorAtivo || li.dataset.setor === setorAtivo) &&
        termos.every(function (t) { return li.dataset.busca.indexOf(t) !== -1; });
      li.hidden = !ok;
      return ok;
    });
    grupos.forEach(function (g) { g.hidden = !g.querySelector('li:not([hidden])'); });
    var filtrando = termos.length > 0 || setorAtivo !== '';
    f3d('filtrar', filtrando ? visiveis.map(function (li) { return li.dataset.tag; }) : null);
    contagem.textContent = filtrando ? visiveis.length + ' de ' + linhas.length + ' equipamentos'
                                     : linhas.length + ' equipamentos';
    vazio.hidden = visiveis.length > 0;
    var params = new URLSearchParams();
    if (setorAtivo) params.set('setor', setorAtivo);
    if (busca.value.trim()) params.set('busca', busca.value.trim());
    var qs = params.toString();
    history.replaceState(null, '', location.pathname + (qs ? '?' + qs : '') + location.hash);
    return visiveis;
  }
  function escolherSetor(id) {
    setorAtivo = id;
    chips.forEach(function (c) { c.setAttribute('aria-pressed', String(c.dataset.setor === id)); });
    filtrar();
  }
  chips.forEach(function (c) { c.addEventListener('click', function () { escolherSetor(c.dataset.setor); }); });
  busca.addEventListener('input', filtrar);
  busca.addEventListener('keydown', function (ev) {
    if (ev.key !== 'Enter') return;
    var visiveis = filtrar();
    if (visiveis.length === 1) {
      ev.preventDefault();
      abrir(visiveis[0].dataset.tag);
    }
  });
  document.getElementById('limpar-busca').addEventListener('click', function () {
    busca.value = '';
    escolherSetor('');
    busca.focus();
  });

  // ---------- envio para a API ----------
  function enviar(tag, corpo) {
    return fetch('/api/equipamentos/' + encodeURIComponent(tag) + '/diagnostico', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(corpo),
    }).then(function (resposta) {
      return resposta.json().catch(function () { return {}; }).then(function (dados) {
        if (!resposta.ok) {
          throw new Error(typeof dados.detail === 'string' ? dados.detail
            : 'Não foi possível fazer o diagnóstico. Confira os dados e tente de novo.');
        }
        return dados;
      });
    });
  }
  function mostrarErro(saida, mensagem) {
    saida.textContent = '';
    var aviso = criar('div', 'aviso erro');
    aviso.setAttribute('role', 'alert');
    aviso.appendChild(criar('strong', '', 'Não foi possível diagnosticar. '));
    aviso.appendChild(document.createTextNode(mensagem));
    saida.appendChild(aviso);
  }
  function carregando(form, saida, ligado) {
    form.querySelectorAll('button[type=submit]').forEach(function (b) { b.disabled = ligado; });
    if (ligado) {
      saida.textContent = '';
      saida.appendChild(criar('p', 'dica analisando', 'A IA está analisando…'));
    }
  }
  function atualizarSituacao(tag, estado, texto) {
    f3d('situacao', tag, estado);
    var li = linhaDe(tag);
    if (!li) return;
    var ultimo = li.querySelector('.equip-ultimo');
    ultimo.hidden = false;
    ultimo.querySelector('.bolinha').className = 'bolinha ' + estado;
    ultimo.querySelector('span').textContent = texto;
  }

  // ---------- ditado por voz (Chrome e Edge) ----------
  document.querySelectorAll('[data-voz]').forEach(function (botao) {
    botao.addEventListener('click', function () {
      var Reconhecimento = window.SpeechRecognition || window.webkitSpeechRecognition;
      var campo = botao.closest('form').elements.relato;
      if (!Reconhecimento) {
        botao.textContent = 'Ditado indisponível neste navegador';
        return;
      }
      var rec = new Reconhecimento();
      rec.lang = 'pt-BR';
      var original = botao.textContent;
      botao.textContent = 'Ouvindo…';
      rec.onresult = function (ev) {
        campo.value = (campo.value ? campo.value + ' ' : '') + ev.results[0][0].transcript;
      };
      rec.onend = function () { botao.textContent = original; };
      rec.start();
    });
  });

  // ---------- fresadora: modelos treinados ----------
  var TEXTO_ORIGEM = { sensores: 'Resultado pelos sensores', relato: 'Resultado pelo relato',
                       combinado: 'Resultado combinado: sensores + relato' };
  var DICA_NIVEL = { alta: 'O modelo está bem seguro desta resposta.',
                     moderada: 'Há outra opção com chance razoável: confira as barras abaixo.',
                     baixa: 'O modelo está em dúvida. Inspecione a máquina antes de decidir.' };

  function resultadoModelo(dados) {
    var r = dados.resultado;
    var pct = Math.round(r.confianca * 100);
    var nivel = pct >= 80 ? 'alta' : pct >= 50 ? 'moderada' : 'baixa';
    var card = criar('div', 'cartao resultado cor-' + r.classe);

    var topo = criar('div', 'cabecalho-resultado-topo');
    var grupo = criar('div', 'semaforo-grupo');
    grupo.appendChild(criar('span', 'semaforo-ponto semaforo-' + r.classe));
    grupo.appendChild(criar('span', 'origem texto-origem-topo', TEXTO_ORIGEM[dados.modo]));
    topo.appendChild(grupo);
    topo.appendChild(criar('span', 'nivel nivel-' + nivel, 'Confiança: ' + pct + '%'));
    card.appendChild(topo);

    var diag = criar('div', 'diagnostico');
    var medidor = criar('div', 'medidor');
    medidor.style.setProperty('--p', pct);
    medidor.setAttribute('role', 'img');
    medidor.setAttribute('aria-label', 'Confiança de ' + pct + '%');
    var miolo = criar('div');
    miolo.appendChild(criar('strong', '', pct + '%'));
    miolo.appendChild(criar('span', '', 'confiança'));
    medidor.appendChild(miolo);
    diag.appendChild(medidor);
    var texto = criar('div', 'diagnostico-texto');
    texto.appendChild(criar('h2', '', r.nome));
    texto.appendChild(criar('p', 'dica', DICA_NIVEL[nivel]));
    diag.appendChild(texto);
    card.appendChild(diag);

    if (dados.modo === 'combinado' && r.sensores && r.relato) {
      var fontes = criar('div', 'fontes ' + (r.concordam ? 'concordam' : 'discordam'));
      [['📟 Sensores:', r.sensores], ['💬 Relato:', r.relato]].forEach(function (par) {
        var f = criar('div', 'fonte cor-' + par[1].classe);
        f.appendChild(criar('span', '', par[0]));
        f.appendChild(criar('i', 'bolinha'));
        f.appendChild(document.createTextNode(par[1].nome + ' '));
        f.appendChild(criar('b', '', Math.round(par[1].confianca * 100) + '%'));
        fontes.appendChild(f);
      });
      fontes.appendChild(criar('p', '', r.concordam ? '✔ As duas fontes concordam.'
        : '⚠ As fontes discordam: vale inspecionar a máquina antes de decidir.'));
      card.appendChild(fontes);
    }

    var acao = criar('div', 'acao');
    acao.appendChild(criar('span', '', '🔧'));
    var acaoTexto = criar('div');
    acaoTexto.appendChild(criar('strong', '', 'Ação sugerida'));
    acaoTexto.appendChild(criar('p', '', r.acao_sugerida));
    acao.appendChild(acaoTexto);
    card.appendChild(acao);

    card.appendChild(criar('h3', '', 'Chance de cada opção, segundo o modelo'));
    var barras = criar('ul', 'barras');
    Object.keys(r.probabilidades).sort(function (a, b) { return r.probabilidades[b] - r.probabilidades[a]; })
      .forEach(function (classe) {
        var p = r.probabilidades[classe];
        var li = criar('li', 'cor-' + classe + (classe === r.classe ? ' destaque' : ''));
        var rotulo = criar('span', 'rotulo');
        rotulo.appendChild(criar('i', 'bolinha'));
        rotulo.appendChild(document.createTextNode(nomesClasses[classe] || classe));
        li.appendChild(rotulo);
        var trilho = criar('span', 'trilho');
        var barra = criar('span', 'barra');
        barra.style.width = Math.round(p * 100) + '%';
        trilho.appendChild(barra);
        li.appendChild(trilho);
        li.appendChild(criar('span', 'valor', Math.round(p * 100) + '%'));
        barras.appendChild(li);
      });
    card.appendChild(barras);
    card.appendChild(criar('p', 'dica', 'As porcentagens somam 100% e mostram o quanto o modelo acredita em cada ' +
      'opção. Não são a probabilidade real de a máquina falhar.'));
    return card;
  }

  document.querySelectorAll('.form-modelo').forEach(function (form) {
    var tag = form.dataset.tag;
    var saida = paineis[tag].querySelector('.painel-resultado');
    form.querySelectorAll('[data-valores]').forEach(function (b) {
      b.addEventListener('click', function () {
        var valores = JSON.parse(b.dataset.valores);
        Object.keys(valores).forEach(function (campo) {
          if (form.elements[campo]) form.elements[campo].value = valores[campo];
        });
      });
    });
    form.querySelectorAll('[data-relato]').forEach(function (b) {
      b.addEventListener('click', function () { form.elements.relato.value = b.dataset.relato; });
    });
    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      var modo = (ev.submitter && ev.submitter.dataset.modo) || 'sensores';
      var valores = {};
      ['qualidade', 'temp_ar_k', 'temp_processo_k', 'rotacao_rpm', 'torque_nm', 'desgaste_min'].forEach(function (c) {
        if (form.elements[c]) valores[c] = String(form.elements[c].value || '');
      });
      carregando(form, saida, true);
      enviar(tag, { modo: modo, valores: valores, relato: form.elements.relato.value })
        .then(function (dados) {
          saida.textContent = '';
          var card = resultadoModelo(dados);
          saida.appendChild(card);
          var r = dados.resultado;
          atualizarSituacao(tag, r.classe === 'sem_falha' ? 'ok' : 'alerta',
                            r.nome + ' (' + Math.round(r.confianca * 100) + '%)');
          card.scrollIntoView({ behavior: rolagem, block: 'start' });
        })
        .catch(function (erro) { mostrarErro(saida, erro.message); })
        .then(function () { carregando(form, saida, false); });
    });
  });

  // ---------- demais equipamentos: sistema especialista ----------
  function dadosEspecialista(form, ausentes) {
    var variaveis = {};
    form.querySelectorAll('input[type=radio]:checked').forEach(function (r) {
      if (r.name.indexOf('var-') === 0 && r.value) variaveis[r.name.slice(4)] = r.value;
    });
    var sintomas = Array.prototype.map.call(form.querySelectorAll('input[name=sintoma]:checked'),
                                            function (c) { return c.value; });
    return {
      variaveis: variaveis,
      sintomas: sintomas,
      sintomas_ausentes: Object.keys(ausentes).filter(function (s) { return sintomas.indexOf(s) === -1; }),
      relato: form.elements.relato.value,
    };
  }
  function marcarSinal(form, id, ligado) {
    var caixa = form.querySelector('input[name=sintoma][value="' + id + '"]');
    if (caixa) caixa.checked = ligado;
  }
  function marcarLeitura(form, id, estado) {
    var opcao = form.querySelector('input[name="var-' + id + '"][value="' + estado + '"]');
    if (opcao) opcao.checked = true;
  }
  function pintarDescartados(form, ausentes) {
    form.querySelectorAll('.sinal').forEach(function (rotulo) {
      rotulo.classList.toggle('descartado', Boolean(ausentes[rotulo.querySelector('input').value]));
    });
  }

  var MAX_PERGUNTAS = 6;

  function resultadoEspecialista(r, aoResponder) {
    var card = criar('div', 'cartao resultado resultado-especialista ' + (r.sem_indicios ? 'cor-ok' : 'cor-alerta'));
    var topo = criar('div', 'cabecalho-resultado-topo');
    topo.appendChild(criar('span', 'origem texto-origem-topo', 'Resultado do sistema especialista'));
    topo.appendChild(criar('span', 'dica', r.evidencias_informadas + ' evidência(s) informada(s)'));
    card.appendChild(topo);

    if (r.reconhecidos_no_relato.length) {
      var p = criar('p', 'reconhecidos');
      p.appendChild(document.createTextNode('No relato, a IA reconheceu: '));
      p.appendChild(criar('b', '', r.reconhecidos_no_relato.map(function (s) { return s.nome.toLowerCase(); }).join('; ')));
      p.appendChild(document.createTextNode('. Esses sinais foram marcados no formulário.'));
      card.appendChild(p);
    }

    if (r.sem_indicios) {
      card.appendChild(criar('h2', 'hipotese-titulo', 'Nenhuma falha conhecida combina com o que foi informado'));
      card.appendChild(criar('p', '', 'Marque mais leituras ou sinais. Se o problema continuar, registre a ' +
        'ocorrência: ela ajuda a ampliar a base de conhecimento.'));
      return card;
    }

    var principal = r.hipoteses[0];
    card.appendChild(criar('p', 'origem', 'Hipótese principal (maior aderência)'));
    card.appendChild(criar('h2', 'hipotese-titulo', principal.nome));
    card.appendChild(criar('p', 'o-que-e', principal.descricao));

    var lista = criar('ol', 'hipoteses');
    r.hipoteses.forEach(function (h, i) {
      var pct = Math.round(h.aderencia * 100);
      var li = criar('li', 'hipotese' + (i === 0 ? ' primeira' : ''));
      var cab = criar('div', 'hipotese-topo');
      cab.appendChild(criar('strong', '', h.nome));
      cab.appendChild(criar('span', 'valor', pct + '%'));
      li.appendChild(cab);
      var trilho = criar('span', 'trilho');
      var barra = criar('span', 'barra');
      barra.style.width = pct + '%';
      trilho.appendChild(barra);
      li.appendChild(trilho);
      var porque = criar('p', 'porque');
      porque.appendChild(criar('b', '', 'Confirma: '));
      porque.appendChild(document.createTextNode(h.confirmadas.join('; ').toLowerCase() + '.'));
      if (h.contrarias.length) {
        porque.appendChild(criar('b', '', ' Contra: '));
        porque.appendChild(document.createTextNode(h.contrarias.join('; ').toLowerCase() + '.'));
      }
      li.appendChild(porque);
      lista.appendChild(li);
    });
    card.appendChild(lista);
    if (r.descartadas.length) {
      card.appendChild(criar('p', 'dica', 'Descartadas pelas evidências contrárias: ' + r.descartadas.join(', ') + '.'));
    }

    // O que falta verificar nas três primeiras hipóteses: cada resposta pode mudar a ordem.
    // Leitura tem três respostas (abaixo, normal, acima): "não está abaixo" não quer dizer "normal".
    var perguntas = [];
    var porChave = {};
    r.hipoteses.slice(0, 3).forEach(function (h) {
      h.a_verificar.forEach(function (ev) {
        var chave = ev.tipo + ':' + ev.ref;
        if (!porChave[chave]) {
          porChave[chave] = { ev: ev, reforca: [] };
          perguntas.push(porChave[chave]);
        }
        porChave[chave].reforca.push(h.nome.toLowerCase() + (ev.tipo === 'variavel' ? ' (se ' + ev.estado + ')' : ''));
      });
    });
    if (perguntas.length) {
      var conf = criar('div', 'confirmar');
      conf.appendChild(criar('h3', '', 'Para confirmar, verifique'));
      var ul = criar('ul');
      perguntas.slice(0, MAX_PERGUNTAS).forEach(function (p) {
        var item = criar('li');
        var texto = criar('span', 'pergunta', p.ev.tipo === 'sintoma' ? p.ev.nome + '?' : p.ev.nome);
        texto.appendChild(criar('small', '', 'Reforça: ' + p.reforca.join('; ')));
        item.appendChild(texto);
        var botoes = criar('span', 'sim-nao');
        var opcoes = p.ev.tipo === 'sintoma'
          ? [['Sim', true], ['Não', false]]
          : [['Abaixo', 'abaixo'], ['Normal', 'normal'], ['Acima', 'acima']];
        opcoes.forEach(function (par) {
          var b = criar('button', 'chip', par[0]);
          b.type = 'button';
          b.addEventListener('click', function () { aoResponder(p.ev, par[1]); });
          botoes.appendChild(b);
        });
        item.appendChild(botoes);
        ul.appendChild(item);
      });
      conf.appendChild(ul);
      card.appendChild(conf);
    }

    var acao = criar('div', 'acao');
    acao.appendChild(criar('span', '', '🔧'));
    var corpo = criar('div');
    corpo.appendChild(criar('strong', '', 'Ações sugeridas para ' + principal.nome.toLowerCase()));
    var passos = criar('ul', 'checklist-lista');
    principal.acoes.forEach(function (texto) {
      var li = criar('li');
      var rotulo = criar('label');
      var caixa = criar('input', 'checklist-input');
      caixa.type = 'checkbox';
      rotulo.appendChild(caixa);
      rotulo.appendChild(document.createTextNode(' ' + texto));
      li.appendChild(rotulo);
      passos.appendChild(li);
    });
    corpo.appendChild(passos);
    acao.appendChild(corpo);
    card.appendChild(acao);
    if (r.nota_seguranca) {
      var seg = criar('div', 'aviso atencao');
      seg.appendChild(criar('strong', '', 'Segurança: '));
      seg.appendChild(document.createTextNode(r.nota_seguranca));
      card.appendChild(seg);
    }
    card.appendChild(criar('p', 'dica', 'A porcentagem é a aderência: a parte das evidências típicas da falha que ' +
      'foi confirmada, descontadas as negadas. Não é uma probabilidade.'));
    return card;
  }

  document.querySelectorAll('.form-especialista').forEach(function (form) {
    var tag = form.dataset.tag;
    var saida = paineis[tag].querySelector('.painel-resultado');
    var ausentes = {};

    function diagnosticar(rolar) {
      carregando(form, saida, true);
      enviar(tag, dadosEspecialista(form, ausentes))
        .then(function (r) {
          r.reconhecidos_no_relato.forEach(function (s) { marcarSinal(form, s.id, true); });
          saida.textContent = '';
          var card = resultadoEspecialista(r, responder);
          saida.appendChild(card);
          atualizarSituacao(tag, r.sem_indicios ? 'ok' : 'alerta',
                            r.sem_indicios ? 'Sem indícios de falha' : r.hipoteses[0].nome);
          if (rolar) card.scrollIntoView({ behavior: rolagem, block: 'start' });
        })
        .catch(function (erro) { mostrarErro(saida, erro.message); })
        .then(function () { carregando(form, saida, false); });
    }
    // Resposta do técnico ao "Para confirmar": atualiza o formulário e roda de novo.
    // valor: true/false para sinais; 'abaixo', 'normal' ou 'acima' para leituras.
    function responder(ev, valor) {
      if (ev.tipo === 'sintoma') {
        marcarSinal(form, ev.ref, valor);
        if (valor) delete ausentes[ev.ref]; else ausentes[ev.ref] = true;
        pintarDescartados(form, ausentes);
      } else {
        marcarLeitura(form, ev.ref, valor);
      }
      diagnosticar(false);
    }

    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      diagnosticar(true);
    });
    form.addEventListener('change', function (ev) {
      if (ev.target.name === 'sintoma' && ev.target.checked) {
        delete ausentes[ev.target.value];
        pintarDescartados(form, ausentes);
      }
    });
    form.addEventListener('reset', function () {
      ausentes = {};
      setTimeout(function () { pintarDescartados(form, ausentes); saida.textContent = ''; }, 0);
    });
    form.querySelectorAll('[data-simular]').forEach(function (b) {
      b.addEventListener('click', function () {
        form.reset();
        setTimeout(function () {
          JSON.parse(b.dataset.simular).forEach(function (evidencia) {
            var partes = evidencia.split(':');
            if (partes.length === 2) marcarLeitura(form, partes[0], partes[1]);
            else marcarSinal(form, partes[0], true);
          });
        }, 0);
      });
    });
  });

  // ---------- estado inicial ----------
  var inicial = new URLSearchParams(location.search);
  if (inicial.get('busca')) busca.value = inicial.get('busca');
  var setorInicial = inicial.get('setor') || '';
  escolherSetor(chips.some(function (c) { return c.dataset.setor === setorInicial; }) ? setorInicial : '');
  abrirPeloEndereco(true);
})();
