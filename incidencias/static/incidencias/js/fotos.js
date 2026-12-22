/* Junta las fotos de la cámara y de la galería, y las muestra antes de enviar.
   Sin este archivo, cada botón envía lo último que se eligió con él. */
(function () {
    "use strict";

    document.querySelectorAll(".subir-fotos").forEach((campo) => {
        const maximo = Number(campo.dataset.maximo);
        const [camara, galeria] = campo.querySelectorAll("input[type=file]");
        const lista = campo.querySelector(".previas");
        const aviso = campo.querySelector("[role=status]");
        let fotos = [];

        function mostrar(sobran) {
            // La galería lleva todas; la cámara queda libre para otra foto.
            const paquete = new DataTransfer();
            fotos.forEach((foto) => paquete.items.add(foto));
            galeria.files = paquete.files;
            camara.value = "";

            lista.querySelectorAll("img").forEach((img) => URL.revokeObjectURL(img.src));
            lista.replaceChildren(...fotos.map((foto, i) => {
                const renglon = document.createElement("li");
                const img = document.createElement("img");
                img.src = URL.createObjectURL(foto);
                img.alt = "Foto " + (i + 1);
                const quitar = document.createElement("button");
                quitar.type = "button";
                quitar.textContent = "Quitar";
                quitar.setAttribute("aria-label", "Quitar foto " + (i + 1));
                quitar.addEventListener("click", () => {
                    fotos.splice(i, 1);
                    mostrar(false);
                });
                renglon.append(img, quitar);
                return renglon;
            }));
            aviso.textContent = sobran
                ? "Solo caben " + maximo + " fotos. Las demás no se agregaron."
                : fotos.length ? fotos.length + " de " + maximo + " fotos." : "Hasta " + maximo + " fotos.";
        }

        [camara, galeria].forEach((entrada) => entrada.addEventListener("change", () => {
            // Cancelar en la galería la deja vacía: se conservan las que ya había.
            const todas = fotos.concat([...entrada.files]);
            fotos = todas.slice(0, maximo);
            mostrar(todas.length > maximo);
        }));

        const form = campo.closest("form");
        const enviar = form.querySelector("button[type=submit]");
        const texto = enviar.textContent;
        form.addEventListener("submit", () => {
            if (!fotos.length) return;
            enviar.disabled = true;
            enviar.textContent = "Subiendo fotos…";
        });
        // Al volver con «Atrás», el navegador puede revivir la página ya enviada.
        window.addEventListener("pageshow", () => {
            enviar.disabled = false;
            enviar.textContent = texto;
        });
    });
})();
