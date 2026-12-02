/* Guarda o formulário no aparelho para abrir sem internet. Rede primeiro; sem rede, usa a cópia guardada. */
const CACHE = "superbalanca-formulario-2026-12-02.2";
const ARQUIVOS = ["./", "index.html", "manifest.webmanifest", "icone.svg"];
const espera = (ms) => new Promise((resolver) => setTimeout(resolver, ms));

/* Um arquivo por vez, com até três tentativas: uma falha passageira do armazenamento não derruba a instalação. */
async function guardar(cache, arquivo) {
  for (let tentativa = 1; ; tentativa++) {
    try { return await cache.add(arquivo); } catch (erro) { if (tentativa === 3) throw erro; await espera(500 * tentativa); }
  }
}

self.addEventListener("install", (evento) => {
  evento.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    for (const arquivo of ARQUIVOS) await guardar(cache, arquivo);
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil(
    caches.keys()
      .then((nomes) => Promise.all(nomes.filter((nome) => nome !== CACHE).map((nome) => caches.delete(nome))))
      .then(() => self.clients.claim())
  );
});

/* Só respostas bem-sucedidas substituem a cópia guardada; sem rede e sem cópia, devolve erro de rede. */
self.addEventListener("fetch", (evento) => {
  if (evento.request.method !== "GET" || new URL(evento.request.url).origin !== self.location.origin) return;
  evento.respondWith(
    fetch(evento.request)
      .then((resposta) => {
        if (resposta.ok) {
          const copia = resposta.clone();
          evento.waitUntil(caches.open(CACHE).then((cache) => cache.put(evento.request, copia)).catch(() => {}));
        }
        return resposta;
      })
      .catch(() => caches.match(evento.request, { ignoreSearch: true }).then((guardada) => guardada || Response.error()))
  );
});
