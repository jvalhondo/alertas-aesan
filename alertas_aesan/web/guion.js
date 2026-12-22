// Mejoras opcionales: sin JavaScript, la página se lee entera y los enlaces funcionan igual.
{
  const sinTildes = (texto) => texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const alertas = [...document.querySelectorAll(".alerta")].map((el) => [el, sinTildes(el.textContent)]);
  const casos = document.querySelectorAll(".case");
  const buscador = document.querySelector(".buscar");
  const vacio = document.querySelector("#sin-resultados");
  buscador.hidden = alertas.length === 0;
  const filtrar = () => {
    const palabras = sinTildes(buscador.querySelector("input").value).split(/\s+/).filter(Boolean);
    let visibles = 0;
    for (const [el, texto] of alertas) {
      el.parentElement.hidden = !palabras.every((palabra) => texto.includes(palabra));
      if (!el.parentElement.hidden) visibles++;
    }
    for (const caso of casos) caso.hidden = !caso.querySelector("li:not([hidden])");
    vacio.hidden = visibles > 0 || alertas.length === 0;
  };
  buscador.addEventListener("input", filtrar);
  filtrar();

  const copiar = document.querySelector("#copiar");
  if (navigator.clipboard) {
    copiar.hidden = false;
    copiar.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(document.querySelector("#direccion").textContent);
        copiar.textContent = "Copiada";
      } catch {
        copiar.textContent = "No se pudo copiar";
      }
      setTimeout(() => { copiar.textContent = "Copiar"; }, 2500);
    });
  }
}
