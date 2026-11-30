/* ManutenIA: modelo 3D interativo da fábrica (aba Fábrica).

   - Biblioteca: Three.js local (static/vendor/three); funciona sem internet.
   - Cores: lidas das variáveis CSS do site (--pl-*, --maq-*, --primaria), inclusive no modo escuro.
   - Posições: as mesmas da planta 2D (services/equipamentos.py), convertidas por ESCALA.
   - Cada tipo de máquina é montado com peças simples (caixas e cilindros) em MAQUINAS.
   - Conversa com a página (static/fabrica.js):
       eventos   'fabrica3d:hover' {tag|null}, 'fabrica3d:escolher' {tag}, 'fabrica3d:pronto'
       comandos  window.Fabrica3D.realcar(tag), .marcar(tag), .focar(tag), .filtrar(tags|null),
                 .vistaGeral(), .vistaDeCima(), .situacao(tag, 'ok'|'alerta')
*/
import * as THREE from './vendor/three/three-manutenia.min.js';

const ESCALA = 0.02;                 // 1 unidade da planta = 0,02 unidade da cena (sem escala real)
const CENTRO = { x: 510, y: 360 };   // centro do galpão na planta
const pX = (x) => (x - CENTRO.x) * ESCALA;
const pZ = (y) => (y - CENTRO.y) * ESCALA;
const ALTURA_PAREDE = 0.55;          // paredes baixas: maquete em corte, para ver o interior
const ALTURA_PILAR = 3.2;
const reduzirMovimento = matchMedia('(prefers-reduced-motion: reduce)').matches;

// Papel de cada material -> variável CSS do site (e cor reserva).
const PAPEIS = {
  piso: ['--pl-piso', '#f6f8fa'], sala: ['--pl-sala', '#edf1f5'], corredor: ['--pl-corredor', '#e2e7ed'],
  parede: ['--maq-corpo', '#ffffff'], estrutura: ['--pl-linha', '#9aa7b4'], linha: ['--pl-linha', '#9aa7b4'],
  amarelo: ['--pl-amarelo', '#d9a300'],
  caixa: ['--pl-caixa', '#d6b88f'], corpo: ['--maq-corpo', '#ffffff'], peca: ['--maq-peca', '#e8edf2'],
  metal: ['--maq-metal', '#cdd6df'], tela: ['--maq-tela', '#22303d'], acento: ['--maq-acento', '#e5ab00'],
  aresta: ['--maq-traco', '#4b5967'], destaque: ['--primaria', '#1d5c96'], texto: ['--pl-texto', '#5a6978'],
};
const lerCor = (papel) =>
  getComputedStyle(document.documentElement).getPropertyValue(PAPEIS[papel][0]).trim() || PAPEIS[papel][1];

const mat = {
  piso: new THREE.MeshStandardMaterial({ roughness: 0.95 }),
  sala: new THREE.MeshStandardMaterial({ roughness: 0.95 }),
  corredor: new THREE.MeshStandardMaterial({ roughness: 0.95 }),
  parede: new THREE.MeshStandardMaterial({ roughness: 0.85 }),
  estrutura: new THREE.MeshStandardMaterial({ roughness: 0.5, metalness: 0.2 }),
  linha: new THREE.MeshBasicMaterial(),
  amarelo: new THREE.MeshBasicMaterial(),
  caixa: new THREE.MeshStandardMaterial({ roughness: 0.9 }),
  corpo: new THREE.MeshStandardMaterial({ roughness: 0.6 }),
  peca: new THREE.MeshStandardMaterial({ roughness: 0.65 }),
  metal: new THREE.MeshStandardMaterial({ roughness: 0.4, metalness: 0.35 }),
  tela: new THREE.MeshStandardMaterial({ roughness: 0.35 }),
  acento: new THREE.MeshStandardMaterial({ roughness: 0.55 }),
};
const matAresta = new THREE.LineBasicMaterial({ transparent: true, opacity: 0.3 });
const matFantasma = new THREE.MeshStandardMaterial({ transparent: true, opacity: 0.14, depthWrite: false });
const matContorno = new THREE.LineBasicMaterial();
const textosPiso = [];
const maquinas = new Map();   // tag -> {grupo, base, contorno, rotulo, centro, raio, malhas}
const alvos = [];             // malhas clicáveis
const estado = { hover: null, hoverLista: null, selecionada: null, filtro: null };

// ---------- peças ----------
function comArestas(m) {
  m.add(new THREE.LineSegments(new THREE.EdgesGeometry(m.geometry, 30), matAresta));
  return m;
}
function malha(geo, material) {
  const m = new THREE.Mesh(geo, material);
  m.castShadow = true;
  m.receiveShadow = true;
  return m;
}
// Caixa apoiada em y (base), centrada em x e z.
function caixa(l, a, p, material, x = 0, y = 0, z = 0, arestas = true) {
  const m = malha(new THREE.BoxGeometry(l, a, p), material);
  m.position.set(x, y + a / 2, z);
  return arestas ? comArestas(m) : m;
}
// Cilindro vertical apoiado em y; deitado (eixo 'x' ou 'z') com o centro em y.
function cilindro(r, h, material, x = 0, y = 0, z = 0, eixo = 'y', lados = 28) {
  const m = malha(new THREE.CylinderGeometry(r, r, h, lados), material);
  if (eixo === 'x') m.rotation.z = Math.PI / 2;
  if (eixo === 'z') m.rotation.x = Math.PI / 2;
  m.position.set(x, eixo === 'y' ? y + h / 2 : y, z);
  return comArestas(m);
}
function grupo(...pecas) {
  const g = new THREE.Group();
  pecas.flat().forEach((p) => g.add(p));
  return g;
}
const repetir = (n, f) => Array.from({ length: n }, (_, i) => f(i));

// ---------- máquinas (W = largura, D = profundidade, em unidades da cena; frente = +z) ----------
const MAQUINAS = {
  fresadora: (W, D) => grupo(
    caixa(W, 0.85, D * 0.92, mat.corpo),
    caixa(W * 0.78, 0.1, D * 0.42, mat.metal, 0, 0.85, D * 0.12),
    caixa(0.55, 0.2, 0.36, mat.peca, 0, 0.95, D * 0.12),
    caixa(W * 0.38, 1.5, D * 0.3, mat.peca, 0, 0.85, -D * 0.3),
    caixa(W * 0.24, 0.5, D * 0.52, mat.corpo, 0, 1.85, -D * 0.06),
    cilindro(0.12, 0.42, mat.metal, 0, 1.43, D * 0.12),
    cilindro(0.05, 0.2, mat.acento, 0, 1.23, D * 0.12),
    caixa(0.42, 0.62, 0.08, mat.peca, W * 0.4, 0.95, D * 0.4),
    caixa(0.32, 0.3, 0.02, mat.tela, W * 0.4, 1.2, D * 0.45, false),
  ),
  torno: (W, D) => grupo(
    caixa(W, 0.8, D * 0.62, mat.corpo, 0, 0, -D * 0.06),
    caixa(W * 0.22, 0.62, D * 0.62, mat.peca, -W * 0.39, 0.8, -D * 0.06),
    cilindro(0.3, 0.16, mat.metal, -W * 0.27, 1.12, -D * 0.06, 'x'),
    cilindro(0.08, W * 0.3, mat.metal, -W * 0.1, 1.12, -D * 0.06, 'x'),
    caixa(0.42, 0.42, 0.5, mat.peca, W * 0.34, 0.8, -D * 0.06),
    cilindro(0.05, 0.24, mat.metal, W * 0.24, 1.12, -D * 0.06, 'x'),
    caixa(0.62, 0.18, 0.64, mat.peca, 0.05, 0.8, D * 0.14),
    cilindro(0.22, 0.2, mat.metal, 0.05, 0.98, D * 0.14, 'y', 6),
    caixa(0.36, 1.3, 0.12, mat.peca, W * 0.45, 0, D * 0.34),
    caixa(0.26, 0.24, 0.02, mat.tela, W * 0.45, 0.95, D * 0.41, false),
  ),
  retificadora: (W, D) => grupo(
    caixa(W, 0.85, D * 0.8, mat.corpo, 0, 0, D * 0.06),
    caixa(W * 0.9, 0.12, D * 0.42, mat.metal, 0, 0.85, D * 0.1),
    caixa(W * 0.6, 0.05, D * 0.34, mat.tela, 0, 0.97, D * 0.1),
    caixa(W * 0.36, 1.55, D * 0.28, mat.peca, 0, 0, -D * 0.34),
    caixa(0.5, 0.42, 0.72, mat.corpo, 0, 1.32, -D * 0.08),
    cilindro(0.3, 0.26, mat.peca, 0, 1.24, D * 0.12, 'x'),
    cilindro(0.25, 0.1, mat.acento, 0, 1.12, D * 0.12, 'x'),
    cilindro(0.16, 0.05, mat.metal, W * 0.42, 0.55, D * 0.47, 'z'),
  ),
  furadeira: (W, D) => grupo(
    caixa(W * 0.7, 0.1, D * 0.82, mat.corpo, 0, 0, D * 0.04),
    cilindro(0.09, 2.05, mat.metal, 0, 0.1, -D * 0.26),
    caixa(0.2, 0.08, 0.42, mat.peca, 0, 0.85, -D * 0.12),
    cilindro(0.38, 0.06, mat.metal, 0, 0.88, D * 0.06),
    caixa(0.5, 0.45, 0.74, mat.corpo, 0, 1.65, -D * 0.08),
    cilindro(0.18, 0.38, mat.peca, 0, 2.1, -D * 0.24),
    cilindro(0.05, 0.34, mat.acento, 0, 1.31, D * 0.06),
    cilindro(0.025, 0.5, mat.metal, 0.33, 1.86, -0.02, 'x', 10),
    cilindro(0.025, 0.5, mat.metal, 0.33, 1.86, -0.02, 'z', 10),
  ),
  serra_fita: (W, D) => grupo(
    caixa(W * 0.47, 0.7, D * 0.38, mat.peca, -W * 0.26, 0, 0),
    repetir(8, (i) => cilindro(0.045, D * 0.38, mat.metal, -W * 0.46 + i * W * 0.057, 0.74, 0, 'z', 12)),
    caixa(W * 0.62, 0.14, 0.14, mat.metal, -W * 0.18, 0.79, 0),
    caixa(W * 0.3, 0.75, D * 0.9, mat.corpo, W * 0.12, 0, 0),
    caixa(0.42, 0.34, D * 0.92, mat.peca, W * 0.12, 1.0, 0),
    cilindro(0.3, 0.36, mat.corpo, W * 0.12, 1.17, -D * 0.3, 'x'),
    cilindro(0.3, 0.36, mat.corpo, W * 0.12, 1.17, D * 0.3, 'x'),
    caixa(0.03, 0.1, D * 0.62, mat.acento, W * 0.12, 0.9, 0),
    caixa(0.12, 0.22, 0.12, mat.metal, W * 0.02, 0.75, -0.15),
    caixa(0.12, 0.22, 0.12, mat.metal, W * 0.02, 0.75, 0.15),
    caixa(0.4, 0.55, 0.28, mat.peca, W * 0.42, 0.75, -D * 0.25),
    caixa(0.26, 0.2, 0.02, mat.tela, W * 0.42, 1.05, -D * 0.25 + 0.15, false),
    caixa(W * 0.2, 0.62, D * 0.32, mat.peca, W * 0.38, 0, D * 0.26),
  ),
  prensa: (W, D) => grupo(
    caixa(1.7, 0.7, 1.6, mat.corpo, -0.15, 0, 0),
    [[-0.77, -0.56], [0.47, -0.56], [-0.77, 0.56], [0.47, 0.56]].map(([x, z]) => cilindro(0.1, 2.05, mat.metal, x, 0.7, z)),
    caixa(1.4, 0.28, 1.3, mat.peca, -0.15, 1.85, 0),
    cilindro(0.12, 0.6, mat.metal, -0.15, 2.13, 0),
    caixa(1.75, 0.45, 1.65, mat.corpo, -0.15, 2.72, 0),
    cilindro(0.32, 0.5, mat.peca, -0.15, 3.17, 0),
    caixa(0.32, 0.9, 0.9, mat.peca, 0.88, 0, -0.35),
    cilindro(0.15, 0.32, mat.corpo, 0.88, 0.9, -0.35),
  ),
  ponte_rolante: (W, D) => grupo(
    caixa(0.42, 0.5, D, mat.corpo, 0, 3.3, 0),
    caixa(0.9, 0.3, 0.34, mat.peca, 0, 3.2, -D / 2 + 0.17),
    caixa(0.9, 0.3, 0.34, mat.peca, 0, 3.2, D / 2 - 0.17),
    caixa(0.72, 0.34, 0.88, mat.peca, 0, 3.8, 0),
    cilindro(0.025, 1.12, mat.metal, 0, 2.2, 0, 'y', 8),
    caixa(0.26, 0.3, 0.26, mat.acento, 0, 1.9, 0),
  ),
  compressor: (W, D) => grupo(
    caixa(1.84, 1.45, 1.44, mat.corpo, -0.56, 0, 0),
    repetir(5, (i) => caixa(0.05, 0.9, 0.02, mat.tela, -1.3 + i * 0.14, 0.3, 0.73, false)),
    cilindro(0.42, 0.05, mat.metal, -0.3, 1.45, 0),
    caixa(0.34, 0.28, 0.02, mat.tela, -0.25, 0.95, 0.73, false),
    cilindro(0.06, 0.62, mat.metal, 0.62, 1.0, 0, 'x', 12),
    cilindro(0.42, 1.62, mat.peca, 1.08, 0.12, 0),
    (() => {
      const domo = malha(new THREE.SphereGeometry(0.42, 28, 12, 0, Math.PI * 2, 0, Math.PI / 2), mat.peca);
      domo.position.set(1.08, 1.74, 0);
      return domo;
    })(),
    cilindro(0.05, 0.18, mat.acento, 1.08, 2.14, 0),
  ),
  bomba: (W, D) => grupo(
    caixa(W, 0.12, D * 0.7, mat.peca),
    caixa(0.9, 0.08, 0.5, mat.peca, -0.5, 0.12, 0),
    cilindro(0.3, 1.1, mat.corpo, -0.5, 0.5, 0, 'x'),
    cilindro(0.27, 0.14, mat.peca, -1.12, 0.5, 0, 'x'),
    caixa(0.26, 0.3, 0.34, mat.acento, 0.2, 0.35, 0),
    cilindro(0.34, 0.32, mat.corpo, 0.62, 0.52, 0, 'x'),
    cilindro(0.12, 0.42, mat.metal, 1.0, 0.52, 0, 'x', 16),
    cilindro(0.1, 0.72, mat.metal, 0.62, 0.86, 0, 'y', 16),
  ),
  esteira: (W, D) => grupo(
    repetir(6, (i) => caixa(0.08, 0.7, D * 0.62, mat.metal, -W / 2 + 0.3 + i * (W - 0.6) / 5, 0, 0)),
    caixa(W, 0.14, D * 0.72, mat.peca, 0, 0.7, 0),
    caixa(W - 0.16, 0.03, D * 0.58, mat.tela, 0, 0.84, 0, false),
    cilindro(0.16, D * 0.6, mat.metal, -W / 2 + 0.08, 0.78, 0, 'z'),
    cilindro(0.16, D * 0.6, mat.metal, W / 2 - 0.08, 0.78, 0, 'z'),
    [-1.9, 0.1, 2.0].map((x) => caixa(0.42, 0.34, 0.4, mat.caixa, x, 0.87, 0)),
    caixa(0.5, 0.36, 0.3, mat.peca, W / 2 - 0.35, 0.3, D * 0.45),
  ),
};

// ---------- galpão ----------
function parede(x1, y1, x2, y2, espessura) {
  const comprimento = Math.hypot(x2 - x1, y2 - y1) * ESCALA;
  const deitada = y1 === y2;
  return caixa(deitada ? comprimento + espessura : espessura, ALTURA_PAREDE,
               deitada ? espessura : comprimento + espessura, mat.parede, pX((x1 + x2) / 2), 0, pZ((y1 + y2) / 2));
}

function textoNoPiso(texto, x, z, altura, alinhar = 'start', papel = 'texto') {
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  const px = 96;
  const fonte = `700 ${px}px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`;
  ctx.font = fonte;
  canvas.width = Math.ceil(ctx.measureText(texto).width) + 24;
  canvas.height = Math.ceil(px * 1.3);
  const textura = new THREE.CanvasTexture(canvas);
  textura.colorSpace = THREE.SRGBColorSpace;
  textura.anisotropy = 8;
  const largura = (altura * canvas.width) / canvas.height;
  const plano = new THREE.Mesh(new THREE.PlaneGeometry(largura, altura),
                               new THREE.MeshBasicMaterial({ map: textura, transparent: true, depthWrite: false }));
  plano.rotation.x = -Math.PI / 2;
  plano.position.set(alinhar === 'start' ? x + largura / 2 : alinhar === 'end' ? x - largura / 2 : x, 0.014, z);
  plano.renderOrder = 2;
  const redesenhar = () => {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.font = fonte;
    ctx.fillStyle = lerCor(papel);
    ctx.textBaseline = 'middle';
    ctx.fillText(texto, 12, canvas.height / 2);
    textura.needsUpdate = true;
  };
  redesenhar();
  textosPiso.push(redesenhar);
  return plano;
}

function plano(x1, y1, x2, y2, material, altura = 0.004) {
  const m = new THREE.Mesh(new THREE.PlaneGeometry((x2 - x1) * ESCALA, (y2 - y1) * ESCALA), material);
  m.rotation.x = -Math.PI / 2;
  m.position.set(pX((x1 + x2) / 2), altura, pZ((y1 + y2) / 2));
  m.receiveShadow = true;
  return m;
}

function construirGalpao(dados) {
  const g = new THREE.Group();
  const piso = caixa(940 * ESCALA, 0.12, 640 * ESCALA, mat.piso, 0, -0.12, 0, false);
  piso.castShadow = false;
  g.add(piso);
  dados.setores.filter((s) => s.sala).forEach((s) => g.add(plano(s.x, s.y, s.x + s.largura, s.y + s.altura, mat.sala)));
  g.add(plano(40, 360, 980, 410, mat.corredor, 0.005));
  g.add(plano(46, 364.5, 974, 367.5, mat.amarelo, 0.008), plano(46, 402.5, 974, 405.5, mat.amarelo, 0.008));
  const seta = new THREE.Shape([new THREE.Vector2(0, -7), new THREE.Vector2(11, 0), new THREE.Vector2(0, 7)]);
  for (let x = 190; x < 960; x += 110) {
    const m = new THREE.Mesh(new THREE.ShapeGeometry(seta), mat.linha);
    m.scale.setScalar(ESCALA);
    m.rotation.x = -Math.PI / 2;
    m.position.set(pX(x), 0.009, pZ(385));
    g.add(m);
  }
  // linha tracejada entre corte e usinagem
  for (let y = 50; y < 354; y += 16) g.add(plano(509, y, 511, y + 8, mat.linha, 0.008));

  // paredes externas (com o portão de recebimento e a doca) e divisórias das salas
  [[40, 40, 980, 40], [40, 40, 40, 366], [40, 404, 40, 680], [980, 40, 980, 505], [980, 585, 980, 680],
   [40, 680, 980, 680]].forEach((p) => g.add(parede(...p, 0.2)));
  [[40, 410, 222, 410], [262, 410, 290, 410], [330, 410, 510, 410], [275, 410, 275, 680],
   [510, 410, 510, 680]].forEach((p) => g.add(parede(...p, 0.1)));

  // pilares e caminho de rolamento da ponte rolante
  for (const x of [40, 275, 510, 745, 980]) {
    for (const y of [40, 360, 680]) {
      const vaoDaPonte = x <= 510 && y <= 360;
      g.add(caixa(0.24, vaoDaPonte ? ALTURA_PILAR : ALTURA_PAREDE + 0.12, 0.24, mat.estrutura, pX(x), 0, pZ(y)));
    }
  }
  for (const y of [58, 342]) g.add(caixa(454 * ESCALA, 0.24, 0.2, mat.estrutura, pX(275), 2.96, pZ(y)));
  for (const x of [40, 275, 510]) {
    g.add(caixa(0.16, 0.16, 0.36, mat.estrutura, pX(x), 3.0, pZ(49)));
    g.add(caixa(0.16, 0.16, 0.36, mat.estrutura, pX(x), 3.0, pZ(351)));
  }

  // móveis e estoques (não clicáveis)
  [114, 214, 314].forEach((y) => {
    g.add(caixa(0.1, 1.3, 0.1, mat.metal, pX(62), 0, pZ(y)));
    [0.5, 1.0].forEach((h) => g.add(caixa(0.62, 0.05, 0.08, mat.metal, pX(78), h, pZ(y))));
  });
  [0.55, 1.05].forEach((h) => [72, 80, 88].forEach((x) => g.add(cilindro(0.035, 4.3, mat.metal, pX(x), h + 0.04, pZ(214), 'z', 10))));
  g.add(caixa(1.96, 0.85, 0.76, mat.peca, pX(909), 0, pZ(281)), caixa(0.9, 0.08, 0.5, mat.tela, pX(890), 0.85, pZ(281)));
  g.add(caixa(3.2, 0.85, 0.6, mat.peca, pX(380), 0, pZ(655)), caixa(0.3, 0.2, 0.2, mat.metal, pX(321), 0.85, pZ(652)));
  g.add(caixa(0.6, 1.7, 3.0, mat.peca, pX(487), 0, pZ(531)));
  [[568, 630], [632, 630]].forEach(([x, y]) => g.add(caixa(1.12, 0.14, 0.96, mat.caixa, pX(x), 0, pZ(y))));
  [[555, 620], [580, 620], [557, 642], [632, 630]].forEach(([x, y], i) =>
    g.add(caixa(i === 3 ? 0.88 : 0.42, i === 3 ? 0.62 : 0.34, i === 3 ? 0.72 : 0.36, mat.caixa, pX(x), 0.14, pZ(y))));

  // nomes no piso
  dados.setores.forEach((s) => {
    const nome = document.createElement('span');
    nome.className = 'setor-3d';
    nome.textContent = s.nome;
    const obj = new THREE.CSS2DObject(nome);
    obj.center.set(0, 1);
    obj.position.set(pX(s.x + 14), 0.02, pZ(s.y + s.altura - 12));
    g.add(obj);
  });
  g.add(textoNoPiso('RECEBIMENTO', pX(54), pZ(385), 0.26));
  g.add(textoNoPiso('DOCA', pX(968), pZ(602), 0.3, 'end'));
  return g;
}

// ---------- máquinas na cena ----------
function adicionarMaquina(cena, e) {
  const W = e.largura * ESCALA;
  const D = e.altura * ESCALA;
  const corpo = MAQUINAS[e.tipo](W, D);
  const g = new THREE.Group();
  g.add(corpo);
  g.position.set(pX(e.x + e.largura / 2), 0, pZ(e.y + e.altura / 2));

  const caixaLimite = new THREE.Box3().setFromObject(corpo);
  const tamanho = caixaLimite.getSize(new THREE.Vector3());
  const meio = caixaLimite.getCenter(new THREE.Vector3());

  const base = new THREE.Mesh(new THREE.BoxGeometry(W + 0.36, 0.02, D + 0.36),
                              new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false }));
  base.position.y = 0.012;
  base.renderOrder = 1;
  g.add(base);

  const contorno = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.BoxGeometry(tamanho.x + 0.16, tamanho.y + 0.08, tamanho.z + 0.16)), matContorno);
  contorno.position.copy(meio);
  contorno.visible = false;
  g.add(contorno);

  const rotulo = document.createElement('button');
  rotulo.type = 'button';
  rotulo.className = 'rotulo-3d';
  rotulo.tabIndex = -1;  // pelo teclado, a escolha é feita na lista ao lado
  const led = document.createElement('i');
  led.className = 'bolinha' + (e.situacao ? ' ' + e.situacao.estado : '');
  const tag = document.createElement('b');
  tag.textContent = e.tag;
  const nome = document.createElement('span');
  nome.textContent = e.nome;
  rotulo.append(led, tag, nome);
  if (!e.situacao) led.hidden = true;
  rotulo.addEventListener('click', () => escolher(e.tag));
  rotulo.addEventListener('pointerenter', () => definirHover(e.tag));
  rotulo.addEventListener('pointerleave', () => definirHover(null));
  const objRotulo = new THREE.CSS2DObject(rotulo);
  objRotulo.position.set(meio.x, caixaLimite.max.y + 0.42, meio.z);
  g.add(objRotulo);

  const malhas = [];
  g.traverse((o) => {
    if (o.isMesh && o !== base) {
      o.userData.original = o.material;
      malhas.push(o);
    }
    if (o.isMesh) {
      o.userData.tag = e.tag;
      alvos.push(o);
    }
  });
  cena.add(g);
  maquinas.set(e.tag, {
    grupo: g, base, contorno, rotulo, malhas,
    centro: new THREE.Vector3(g.position.x + meio.x, meio.y, g.position.z + meio.z),
    raio: Math.max(tamanho.x, tamanho.z, 1.2),
  });
}

function atualizarDestaques() {
  const realce = estado.hover || estado.hoverLista;
  maquinas.forEach((m, tag) => {
    const escolhida = tag === estado.selecionada;
    const ativa = escolhida || tag === realce;
    m.base.material.opacity = escolhida ? 0.3 : tag === realce ? 0.18 : 0;
    m.contorno.visible = ativa;
    m.rotulo.classList.toggle('ativo', ativa);
    m.rotulo.classList.toggle('selecionado', escolhida);
  });
}

function aplicarFiltro() {
  maquinas.forEach((m, tag) => {
    const apagada = estado.filtro !== null && !estado.filtro.includes(tag);
    m.malhas.forEach((o) => {
      o.material = apagada ? matFantasma : o.userData.original;
      o.castShadow = !apagada;
      o.children.forEach((filho) => { if (filho.isLineSegments) filho.visible = !apagada; });
    });
    m.rotulo.classList.toggle('apagado', apagada);
  });
}

// ---------- montagem ----------
let renderer, rotulos, camera, controles, cena;
let quadroPedido = false;
let animacao = null;

function pedirQuadro() {
  if (!quadroPedido) {
    quadroPedido = true;
    requestAnimationFrame(quadro);
  }
}

function quadro(agora) {
  quadroPedido = false;
  let continuar = false;
  if (animacao) {
    const a = animacao;
    const k = Math.min(1, (agora - a.t0) / a.duracao);
    const suave = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
    camera.position.lerpVectors(a.pos0, a.pos1, suave);
    controles.target.lerpVectors(a.alvo0, a.alvo1, suave);
    if (k >= 1) animacao = null;
    continuar = true;
  }
  if (controles.update()) continuar = true;
  renderer.render(cena, camera);
  rotulos.render(cena, camera);
  if (continuar) pedirQuadro();
}

function animarCamera(pos, alvo, duracao = 800) {
  if (reduzirMovimento) {
    camera.position.copy(pos);
    controles.target.copy(alvo);
    controles.update();
    pedirQuadro();
    return;
  }
  animacao = { t0: performance.now(), duracao, pos0: camera.position.clone(), alvo0: controles.target.clone(),
               pos1: pos.clone(), alvo1: alvo.clone() };
  pedirQuadro();
}

const VISTA = { y: 16.5, z: 17.5, alvoZ: -0.7 };
const afastamento = () => Math.max(1, 1.5 / camera.aspect);
function vistaGeral() {
  const k = afastamento();
  animarCamera(new THREE.Vector3(0, VISTA.y * k, VISTA.z * k), new THREE.Vector3(0, 0, VISTA.alvoZ));
}
// Distância para a planta inteira caber vista de cima (galpão de 18,8 x 12,8 unidades).
function alturaDeCima(emPe) {
  const vfov = THREE.MathUtils.degToRad(camera.fov);
  const hfov = 2 * Math.atan(Math.tan(vfov / 2) * camera.aspect);
  const largura = emPe ? 12.8 : 18.8;
  const altura = emPe ? 18.8 : 12.8;
  return 1.08 * Math.max(largura / 2 / Math.tan(hfov / 2), altura / 2 / Math.tan(vfov / 2)) + 3;
}
// Em tela em pé (celular), a planta gira 90° para o comprimento do galpão ocupar a altura da tela.
function posicaoDeCima() {
  const emPe = camera.aspect < 1;
  const h = alturaDeCima(emPe);
  return emPe ? new THREE.Vector3(0.6, h, 0) : new THREE.Vector3(0, h, 0.6);
}
function vistaDeCima() {
  animarCamera(posicaoDeCima(), new THREE.Vector3(0, 0, 0));
}
function focar(tag) {
  const m = maquinas.get(tag);
  if (!m) return;
  const direcao = camera.position.clone().sub(controles.target).normalize();
  if (direcao.y < 0.55) {
    direcao.y = 0.55;
    direcao.normalize();
  }
  const distancia = THREE.MathUtils.clamp(m.raio * 3.4, 11, 20);
  animarCamera(m.centro.clone().add(direcao.multiplyScalar(distancia)), m.centro);
}

function definirHover(tag) {
  if (tag === estado.hover) return;
  estado.hover = tag;
  atualizarDestaques();
  renderer.domElement.style.cursor = tag ? 'pointer' : '';
  window.dispatchEvent(new CustomEvent('fabrica3d:hover', { detail: { tag } }));
  pedirQuadro();
}
function marcar(tag) {
  estado.selecionada = tag;
  atualizarDestaques();
  pedirQuadro();
}
function escolher(tag) {
  marcar(tag);
  focar(tag);
  window.dispatchEvent(new CustomEvent('fabrica3d:escolher', { detail: { tag } }));
}

function temWebGL() {
  try {
    const c = document.createElement('canvas');
    return Boolean(c.getContext('webgl2') || c.getContext('webgl'));
  } catch (erro) {
    return false;
  }
}

function iniciar() {
  const visor = document.getElementById('visor-3d');
  const fonte = document.getElementById('dados-cena');
  if (!visor || !fonte) return;
  if (!temWebGL()) {
    visor.classList.add('sem-3d');
    return;
  }
  const dados = JSON.parse(fonte.textContent);
  const palco = visor.querySelector('.visor-palco');

  renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.setClearColor(0x000000, 0);
  palco.appendChild(renderer.domElement);
  rotulos = new THREE.CSS2DRenderer();
  rotulos.domElement.className = 'visor-rotulos';
  palco.appendChild(rotulos.domElement);

  cena = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(36, 1.6, 0.1, 200);
  cena.add(new THREE.HemisphereLight(0xffffff, 0x7d8894, 1.9));
  const sol = new THREE.DirectionalLight(0xffffff, 2.2);
  sol.position.set(-7, 16, 9);
  sol.castShadow = true;
  sol.shadow.mapSize.set(2048, 2048);
  Object.assign(sol.shadow.camera, { left: -13, right: 13, top: 10, bottom: -10, near: 1, far: 45 });
  sol.shadow.bias = -0.0004;
  sol.shadow.normalBias = 0.02;
  cena.add(sol);

  cena.add(construirGalpao(dados));
  dados.equipamentos.forEach((e) => adicionarMaquina(cena, e));

  controles = new THREE.OrbitControls(camera, renderer.domElement);
  controles.enableDamping = true;
  controles.dampingFactor = 0.08;
  controles.minDistance = 4.5;
  controles.maxDistance = 75;
  controles.maxPolarAngle = Math.PI * 0.46;
  controles.screenSpacePanning = false;
  controles.target.set(0, 0, 0.4);
  controles.addEventListener('change', () => {
    const t = controles.target;
    t.x = THREE.MathUtils.clamp(t.x, -10, 10);
    t.z = THREE.MathUtils.clamp(t.z, -7, 7);
    t.y = THREE.MathUtils.clamp(t.y, 0, 3);
    pedirQuadro();
  });

  // mouse: realce ao passar e escolha com um clique (arrastar não conta como clique)
  const raycaster = new THREE.Raycaster();
  const ponteiro = new THREE.Vector2();
  const maquinaSob = (ev) => {
    const r = renderer.domElement.getBoundingClientRect();
    ponteiro.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    raycaster.setFromCamera(ponteiro, camera);
    const acerto = raycaster.intersectObjects(alvos, false)[0];
    return acerto ? acerto.object.userData.tag : null;
  };
  let inicio = null;
  renderer.domElement.addEventListener('pointermove', (ev) => {
    if (ev.pointerType === 'mouse' && !inicio) definirHover(maquinaSob(ev));
  });
  renderer.domElement.addEventListener('pointerleave', () => definirHover(null));
  renderer.domElement.addEventListener('pointerdown', (ev) => {
    inicio = { x: ev.clientX, y: ev.clientY, t: performance.now() };
  });
  renderer.domElement.addEventListener('pointerup', (ev) => {
    if (!inicio) return;
    const parado = Math.hypot(ev.clientX - inicio.x, ev.clientY - inicio.y) < 6 && performance.now() - inicio.t < 600;
    inicio = null;
    if (parado) {
      const tag = maquinaSob(ev);
      if (tag) escolher(tag);
    }
  });

  visor.querySelectorAll('[data-vista]').forEach((botao) =>
    botao.addEventListener('click', () => (botao.dataset.vista === 'cima' ? vistaDeCima() : vistaGeral())));

  const ajustar = () => {
    const w = palco.clientWidth;
    const h = palco.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h);
    rotulos.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    pedirQuadro();
  };
  new ResizeObserver(ajustar).observe(palco);
  ajustar();

  const aplicarPaleta = () => {
    Object.entries(mat).forEach(([papel, m]) => m.color.set(lerCor(papel)));
    matAresta.color.set(lerCor('aresta'));
    matFantasma.color.set(lerCor('linha'));
    matContorno.color.set(lerCor('destaque'));
    maquinas.forEach((m) => m.base.material.color.set(lerCor('destaque')));
    textosPiso.forEach((redesenhar) => redesenhar());
    pedirQuadro();
  };
  aplicarPaleta();
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', aplicarPaleta);

  if (camera.aspect < 1) {
    // tela em pé (celular): começa de cima, onde a planta inteira cabe e fica legível
    camera.position.copy(posicaoDeCima());
    controles.target.set(0, 0, 0);
  } else {
    camera.position.set(0, VISTA.y * afastamento(), VISTA.z * afastamento());
    controles.target.set(0, 0, VISTA.alvoZ);
  }
  controles.update();
  visor.classList.add('com-3d');
  pedirQuadro();

  window.Fabrica3D = {
    realcar(tag) {
      estado.hoverLista = tag;
      atualizarDestaques();
      pedirQuadro();
    },
    marcar,
    focar,
    filtrar(tags) {
      estado.filtro = tags;
      aplicarFiltro();
      pedirQuadro();
    },
    vistaGeral,
    vistaDeCima,
    situacao(tag, estadoNovo) {
      const m = maquinas.get(tag);
      if (!m) return;
      const led = m.rotulo.querySelector('.bolinha');
      led.className = 'bolinha ' + estadoNovo;
      led.hidden = false;
    },
  };
  window.dispatchEvent(new CustomEvent('fabrica3d:pronto'));
}

try {
  iniciar();
} catch (erro) {
  console.error('ManutenIA: não foi possível montar o modelo 3D; mostrando a planta 2D.', erro);
  document.getElementById('visor-3d')?.classList.add('sem-3d');
}
