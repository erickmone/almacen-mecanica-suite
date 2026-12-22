/* Ajustes del panel para pantallas angostas. Sin este archivo todo funciona:
   las tablas se deslizan de lado y los filtros se ven completos. */
(function () {
    "use strict";
    const angosta = window.matchMedia("(max-width: 760px)");

    /* Tablas: si no caben, cada renglón se vuelve una tarjeta y cada dato lleva
       el título de su columna. Los mapas de color (.calor) se quedan como tabla. */
    const tablas = [...document.querySelectorAll(".tabla-envoltura > .tabla")]
        .filter((tabla) => tabla.tHead && !tabla.querySelector(".calor"));

    tablas.forEach((tabla) => {
        const titulos = [...tabla.tHead.rows[0].cells].map((th) => th.textContent.trim());
        [...tabla.tBodies].forEach((cuerpo) => [...cuerpo.rows].forEach((fila) => {
            if (fila.cells.length !== titulos.length) return;
            [...fila.cells].forEach((celda, i) => {
                if (titulos[i]) celda.dataset.titulo = titulos[i];
                // En una tarjeta, un dato vacío solo ocupa espacio.
                celda.classList.toggle("sin-dato", i > 0 && ["", "—"].includes(celda.textContent.trim()) && !celda.querySelector("input, button, a"));
                celda.querySelectorAll("input[type=number]:not([aria-label])").forEach((campo) => {
                    const nombre = fila.cells[0].querySelector("strong") || fila.cells[0];
                    campo.setAttribute("aria-label", titulos[i] + ": " + nombre.textContent.trim());
                });
            });
        }));
    });

    function acomodarTablas() {
        tablas.forEach((tabla) => tabla.classList.remove("en-tarjetas"));
        if (!angosta.matches) return;
        tablas
            .filter((tabla) => tabla.parentElement.scrollWidth > tabla.parentElement.clientWidth + 1)
            .forEach((tabla) => tabla.classList.add("en-tarjetas"));
    }

    /* Filtros: con tres campos o más se guardan detrás de un botón. */
    document.querySelectorAll(".filtros-form").forEach((form, i) => {
        const campos = [...form.querySelectorAll("select, input:not([type=hidden])")];
        if (campos.length < 3) return;
        // Las fechas y las listas sin opción vacía siempre traen valor: no cuentan.
        const enUso = campos.filter((c) => (
            c.type !== "date" && c.value && !(c.options && c.options[0].value)
        )).length;
        const boton = document.createElement("button");
        form.id = form.id || "filtros-" + i;
        boton.type = "button";
        boton.className = "boton chico secundario ver-filtros";
        boton.textContent = enUso ? "Filtros (" + enUso + " en uso)" : "Filtros";
        boton.setAttribute("aria-controls", form.id);
        boton.setAttribute("aria-expanded", "false");
        boton.addEventListener("click", () => {
            const abierto = form.classList.toggle("abierto");
            boton.setAttribute("aria-expanded", String(abierto));
        });
        form.before(boton);
        form.classList.add("plegable");
    });

    /* Pestañas: que se vea la de la pantalla actual. */
    const activa = document.querySelector(".pestanas-almacen .activa");
    if (activa) {
        const barra = activa.parentElement;
        barra.scrollLeft = activa.offsetLeft - barra.offsetLeft - (barra.clientWidth - activa.offsetWidth) / 2;
    }

    acomodarTablas();
    let ancho = window.innerWidth;
    window.addEventListener("resize", () => {
        // En el celular, mostrar u ocultar la barra del navegador también avisa.
        if (window.innerWidth === ancho) return;
        ancho = window.innerWidth;
        acomodarTablas();
    });
})();
