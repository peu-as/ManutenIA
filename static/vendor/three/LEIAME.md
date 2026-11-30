# Three.js local (biblioteca 3D da aba Fábrica)

Cópia local para o app funcionar **sem internet**. Licença MIT (ver `LICENSE.txt`).

- Versão: three 0.187.0
- Conteúdo: núcleo do Three.js + `OrbitControls` (girar/aproximar) + `CSS2DRenderer` (rótulos).
- Como foi gerado (Node.js):

```
npm install three@0.187.0 esbuild
npx esbuild entrada.js --bundle --format=esm --minify --outfile=three-manutenia.min.js
```

com `entrada.js`:

```js
export * from 'three';
export { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
export { CSS2DRenderer, CSS2DObject } from 'three/examples/jsm/renderers/CSS2DRenderer.js';
```
