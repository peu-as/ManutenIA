/* ManutenIA: interação da planta da fábrica (aba Fábrica e ficha do equipamento).
   Sem bibliotecas. Sem JavaScript a página continua funcionando: cada máquina é um link.
   - dica ao passar o mouse (ou focar com Tab) sobre uma máquina;
   - realce cruzado entre a planta e a lista;
   - busca por nome/tag e filtro por setor (a planta esmaece o que ficou de fora). */
(function () {
  'use strict';

  var fonte = document.getElementById('dados-equipamentos');
  if (!fonte) return;
  var dados = JSON.parse(fonte.textContent);
  var dica = document.getElementById('planta-dica');
  var maquinas = Array.prototype.slice.call(document.querySelectorAll('.planta .maquina'));
  var linhas = Array.prototype.slice.call(document.querySelectorAll('.equip-lista li'));

  function criar(tag, classe, texto) {
    var el = document.createElement(tag);
    if (classe) el.className = classe;
    if (texto) el.textContent = texto;
    return el;
  }

  // ---------- dica sobre a máquina ----------
  function mostrarDica(maquina) {
    var d = dados[maquina.dataset.tag];
    if (!d || !dica) return;
    dica.textContent = '';
    dica.appendChild(criar('strong', '', d.tag + ' ' + d.nome));
    dica.appendChild(criar('span', '', d.setor));
    dica.appendChild(criar('span', 'ia', 'Diagnóstico por IA: ' + String(d.tipo_ia || '').toLowerCase()));
    if (d.ultimo) {
      var conf = d.ultimo.confianca !== null ? ' (' + d.ultimo.confianca + '%)' : '';
      dica.appendChild(criar('span', '', 'Último diagnóstico: ' + d.ultimo.nome + conf + ' em ' + d.ultimo.quando));
    }
    // Na aba Fábrica (plano B do 3D) o link leva ao painel; na ficha, leva à ficha da outra máquina.
    var paraPainel = d.ia || (maquina.getAttribute('href') || '').charAt(0) === '#';
    dica.appendChild(criar('em', '', paraPainel ? 'Clique para abrir o diagnóstico' : 'Clique para ver a ficha'));
    dica.hidden = false;

    var r = maquina.querySelector('.area').getBoundingClientRect();
    var larg = dica.offsetWidth, alt = dica.offsetHeight;
    var x = Math.min(Math.max(8, r.left + r.width / 2 - larg / 2), window.innerWidth - larg - 8);
    var y = r.top - alt - 10;
    if (y < 8) y = r.bottom + 10;  // sem espaço em cima: mostra embaixo
    dica.style.left = x + 'px';
    dica.style.top = y + 'px';
  }
  function esconderDica() { if (dica) dica.hidden = true; }

  // ---------- realce cruzado planta <-> lista ----------
  function realcar(tag, ligar) {
    maquinas.forEach(function (m) { if (m.dataset.tag === tag) m.classList.toggle('realce', ligar); });
    linhas.forEach(function (li) {
      if (li.dataset.tag === tag) li.querySelector('.equip-linha').classList.toggle('realce', ligar);
    });
  }

  maquinas.forEach(function (m) {
    function entrar() { mostrarDica(m); realcar(m.dataset.tag, true); }
    function sair() { esconderDica(); realcar(m.dataset.tag, false); }
    m.addEventListener('mouseenter', entrar);
    m.addEventListener('mouseleave', sair);
    m.addEventListener('focus', entrar);
    m.addEventListener('blur', sair);
  });
  linhas.forEach(function (li) {
    li.addEventListener('mouseenter', function () { realcar(li.dataset.tag, true); });
    li.addEventListener('mouseleave', function () { realcar(li.dataset.tag, false); });
  });
  window.addEventListener('scroll', esconderDica, { passive: true });

  // Na ficha (planta com rolagem lateral no celular), centraliza o equipamento destacado.
  var destacada = document.querySelector('.planta .maquina.destacada');
  var moldura = destacada && destacada.closest('.planta-moldura');
  if (moldura && moldura.scrollWidth > moldura.clientWidth) {
    var rm = moldura.getBoundingClientRect();
    var ra = destacada.querySelector('.area').getBoundingClientRect();
    moldura.scrollLeft += (ra.left + ra.width / 2) - (rm.left + rm.width / 2);
  }

  // ---------- busca e filtro por setor (só na aba Fábrica) ----------
  var busca = document.getElementById('busca-equip');
  if (!busca) return;
  var chips = Array.prototype.slice.call(document.querySelectorAll('.chips-setor .chip'));
  var grupos = Array.prototype.slice.call(document.querySelectorAll('.grupo-setor'));
  var contagem = document.getElementById('contagem-equip');
  var vazio = document.getElementById('lista-vazia');
  var total = linhas.length;
  var plantaSvg = document.querySelector('.planta');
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
    var tags = visiveis.map(function (li) { return li.dataset.tag; });
    if (plantaSvg) plantaSvg.classList.toggle('filtrando', filtrando);  // esmaece também os móveis
    maquinas.forEach(function (m) {
      m.classList.toggle('esmaecida', filtrando && tags.indexOf(m.dataset.tag) === -1);
    });
    contagem.textContent = filtrando ? visiveis.length + ' de ' + total + ' equipamentos' : total + ' equipamentos';
    vazio.hidden = visiveis.length > 0;

    // Guarda o filtro no endereço: ao voltar de uma ficha, a lista continua filtrada.
    var params = new URLSearchParams();
    if (setorAtivo) params.set('setor', setorAtivo);
    if (busca.value.trim()) params.set('busca', busca.value.trim());
    var qs = params.toString();
    history.replaceState(null, '', location.pathname + (qs ? '?' + qs : ''));
    return visiveis;
  }

  function escolherSetor(id) {
    setorAtivo = id;
    chips.forEach(function (c) { c.setAttribute('aria-pressed', String(c.dataset.setor === id)); });
    filtrar();
  }

  chips.forEach(function (c) {
    c.addEventListener('click', function () { escolherSetor(c.dataset.setor); });
  });
  busca.addEventListener('input', filtrar);
  busca.addEventListener('keydown', function (ev) {
    if (ev.key !== 'Enter') return;
    var visiveis = filtrar();
    if (visiveis.length === 1) {
      ev.preventDefault();
      window.location.href = visiveis[0].querySelector('a').getAttribute('href');
    }
  });
  document.getElementById('limpar-busca').addEventListener('click', function () {
    busca.value = '';
    escolherSetor('');
    busca.focus();
  });

  // Filtro vindo do endereço: /fabrica?setor=usinagem ou /fabrica?busca=compressor
  var inicial = new URLSearchParams(location.search);
  if (inicial.get('busca')) busca.value = inicial.get('busca');
  var setorInicial = inicial.get('setor') || '';
  var setorExiste = chips.some(function (c) { return c.dataset.setor === setorInicial; });
  escolherSetor(setorExiste ? setorInicial : '');
})();
