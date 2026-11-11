/* Comportamientos pequeños de la interfaz. Todo funciona igual sin
   JavaScript; esto solo agrega comodidad. */
(function () {
    "use strict";

    // Menú de usuario (transición "menu dropdown" de transitions.dev)
    document.querySelectorAll("[data-menu]").forEach(function (menu) {
        var trigger = menu.querySelector("[data-menu-trigger]");
        var panel = menu.querySelector("[data-menu-panel]");
        if (!trigger || !panel) return;

        function open() {
            panel.classList.remove("is-closing");
            panel.classList.add("is-open");
            trigger.setAttribute("aria-expanded", "true");
        }
        function close() {
            if (!panel.classList.contains("is-open")) return;
            panel.classList.remove("is-open");
            panel.classList.add("is-closing");
            trigger.setAttribute("aria-expanded", "false");
            setTimeout(function () { panel.classList.remove("is-closing"); }, 160);
        }
        trigger.addEventListener("click", function (event) {
            event.stopPropagation();
            panel.classList.contains("is-open") ? close() : open();
        });
        document.addEventListener("click", function (event) {
            if (!menu.contains(event.target)) close();
        });
        document.addEventListener("keydown", function (event) {
            if (event.key === "Escape") { close(); trigger.focus(); }
        });
    });

    // Avisos (transición "toast" de transitions.dev): entran, se pueden
    // cerrar y los de éxito se van solos.
    document.querySelectorAll(".toast").forEach(function (toast, index) {
        requestAnimationFrame(function () {
            setTimeout(function () { toast.classList.add("is-open"); }, 60 * index);
        });
        function dismiss() {
            toast.classList.remove("is-open");
            setTimeout(function () { toast.remove(); }, 260);
        }
        var button = toast.querySelector(".toast-close");
        if (button) button.addEventListener("click", dismiss);
        if (toast.classList.contains("toast-success") || toast.classList.contains("toast-info")) {
            setTimeout(dismiss, 6000);
        }
    });

    // Selector de evidencias: muestra los archivos elegidos y avisa antes de
    // enviar si alguno no cumple. El servidor vuelve a validar todo.
    // Selector de evidencias: muestra la lista, permite quitar archivos
    // y suma los que se elijan después (en lugar de reemplazarlos).
    document.querySelectorAll("[data-dropzone]").forEach(function (zone) {
        var input = zone.querySelector("input[type=file]");
        var list = document.querySelector(zone.getAttribute("data-list"));
        var maxBytes = parseInt(zone.getAttribute("data-max-bytes"), 10);
        var maxFiles = parseInt(zone.getAttribute("data-max-files"), 10);
        var allowed = zone.getAttribute("data-allowed").split(",");
        var selected = [];  // archivos elegidos hasta ahora

        function sizeLabel(bytes) {
            if (bytes < 1024 * 1024) return Math.max(1, Math.round(bytes / 1024)) + " KB";
            return (bytes / (1024 * 1024)).toFixed(1) + " MB";
        }

        // Copia la lista "selected" al campo real del formulario
        function sync() {
            var transfer = new DataTransfer();
            selected.forEach(function (file) { transfer.items.add(file); });
            input.files = transfer.files;
        }

        function add(files) {
            Array.prototype.forEach.call(files, function (file) {
                var repeated = selected.some(function (f) {
                    return f.name === file.name && f.size === file.size && f.lastModified === file.lastModified;
                });
                if (!repeated) selected.push(file);
            });
            sync();
            render();
        }

        function render() {
            list.innerHTML = "";
            selected.forEach(function (file, index) {
                var ext = file.name.split(".").pop().toLowerCase();
                var problem = "";
                if (allowed.indexOf(ext) === -1) problem = "Tipo no permitido";
                else if (file.size > maxBytes) problem = "Supera " + sizeLabel(maxBytes);
                else if (index >= maxFiles) problem = "Máximo " + maxFiles + " archivos";

                var item = document.createElement("li");
                if (problem) item.className = "is-invalid";
                var name = document.createElement("span");
                name.className = "name";
                name.textContent = file.name;
                var size = document.createElement("span");
                size.className = "size";
                size.textContent = problem || sizeLabel(file.size);
                var remove = document.createElement("button");
                remove.type = "button";
                remove.className = "file-remove";
                remove.setAttribute("aria-label", "Quitar " + file.name);
                remove.innerHTML = '<svg class="icon icon-sm" aria-hidden="true"><use href="#i-x"></use></svg>';
                remove.addEventListener("click", function () {
                    selected.splice(index, 1);
                    sync();
                    render();
                    input.focus();
                });
                item.appendChild(name);
                item.appendChild(size);
                item.appendChild(remove);
                list.appendChild(item);
            });
        }

        input.addEventListener("change", function () {
            // Al abrir el selector, el navegador reemplaza la lista: se suman
            // los nuevos a los anteriores.
            var nuevos = Array.prototype.slice.call(input.files);
            add(nuevos);
        });
        zone.addEventListener("dragover", function (event) { event.preventDefault(); zone.classList.add("is-over"); });
        zone.addEventListener("dragleave", function () { zone.classList.remove("is-over"); });
        zone.addEventListener("drop", function (event) {
            event.preventDefault();
            zone.classList.remove("is-over");
            add(event.dataTransfer.files);
        });
    });

    // Ventanas de acción del ticket (<dialog> nativo).
    // data-dialog-open="asignar" abre la ventana con id "dialog-asignar".
    document.querySelectorAll("[data-dialog-open]").forEach(function (button) {
        button.addEventListener("click", function () {
            var dialog = document.getElementById("dialog-" + button.getAttribute("data-dialog-open"));
            if (!dialog) return;
            dialog.showModal();
            var first = dialog.querySelector("textarea, select, input:not([type=hidden]):not([type=radio])");
            if (first) first.focus();
        });
    });
    document.querySelectorAll("dialog").forEach(function (dialog) {
        dialog.querySelectorAll("[data-dialog-close]").forEach(function (button) {
            button.addEventListener("click", function () { dialog.close(); });
        });
        // Clic fuera del contenido: cerrar
        dialog.addEventListener("click", function (event) {
            if (event.target === dialog) dialog.close();
        });
        // Si el formulario volvió con errores, se abre de nuevo solo
        if (dialog.hasAttribute("data-open-on-load")) {
            dialog.showModal();
            var invalid = dialog.querySelector("[aria-invalid=true], .field-error input, .field-error textarea, .field-error select");
            if (invalid) invalid.focus();
        }
        // Evita enviar dos veces el mismo formulario
        dialog.querySelectorAll("form").forEach(function (form) {
            form.addEventListener("submit", function () {
                var submit = form.querySelector("[type=submit]");
                if (submit) setTimeout(function () { submit.disabled = true; }, 0);
            });
        });
    });

    // --- Sprint 4 -------------------------------------------------------------------

    // Requisitos de la contraseña: se marcan en verde mientras se escribe.
    // (El servidor vuelve a revisar todo; esto solo ayuda a la persona.)
    var RULES = {
        length: function (v) { return v.length >= 8 && v.length <= 128; },
        upper: function (v) { return /[A-ZÁÉÍÓÚÑ]/.test(v); },
        lower: function (v) { return /[a-záéíóúñ]/.test(v); },
        digit: function (v) { return /\d/.test(v); },
        symbol: function (v) { return /[^A-Za-z0-9ÁÉÍÓÚÑáéíóúñ\s]/.test(v); }
    };
    document.querySelectorAll("[data-rules-for]").forEach(function (list) {
        var input = document.getElementById(list.getAttribute("data-rules-for"));
        if (!input) return;
        function check() {
            list.querySelectorAll("[data-rule]").forEach(function (item) {
                var rule = RULES[item.getAttribute("data-rule")];
                item.classList.toggle("is-met", !!rule && rule(input.value));
            });
        }
        input.addEventListener("input", check);
        check();
    });

    // Mostrar u ocultar la contraseña
    document.querySelectorAll("[data-reveal]").forEach(function (button) {
        var input = document.getElementById(button.getAttribute("data-reveal"));
        button.addEventListener("click", function () {
            var show = input.type === "password";
            input.type = show ? "text" : "password";
            button.textContent = show ? "Ocultar" : "Mostrar";
            button.setAttribute("aria-pressed", show ? "true" : "false");
            button.setAttribute("aria-label", show ? "Ocultar contraseña" : "Mostrar contraseña");
            input.focus();
        });
    });

    // Aviso de mayúsculas activadas
    document.querySelectorAll("[data-caps-for]").forEach(function (note) {
        var input = document.getElementById(note.getAttribute("data-caps-for"));
        function update(event) {
            if (event.getModifierState) note.hidden = !event.getModifierState("CapsLock");
        }
        input.addEventListener("keydown", update);
        input.addEventListener("keyup", update);
        input.addEventListener("blur", function () { note.hidden = true; });
    });

    // Evita enviar dos veces un formulario largo (registro, inicio de sesión…)
    document.querySelectorAll("form[data-busy-form]").forEach(function (form) {
        form.addEventListener("submit", function () {
            var submit = form.querySelector("[type=submit]");
            if (submit) setTimeout(function () { submit.setAttribute("aria-busy", "true"); }, 0);
        });
    });

    // Atajo: la tecla «/» lleva al buscador de folio
    var folio = document.getElementById("folio-search");
    if (folio) {
        document.addEventListener("keydown", function (event) {
            var tag = (event.target.tagName || "").toLowerCase();
            if (event.key === "/" && !event.ctrlKey && !event.metaKey && tag !== "input" && tag !== "textarea" && tag !== "select") {
                event.preventDefault();
                folio.focus();
            }
        });
    }

    // Filtro del seguimiento: todo, solo cambios o solo comentarios
    document.querySelectorAll("[data-track-filter]").forEach(function (group) {
        var track = document.getElementById(group.getAttribute("data-track-filter"));
        group.querySelectorAll("button").forEach(function (button) {
            button.addEventListener("click", function () {
                track.setAttribute("data-show", button.getAttribute("data-show"));
                group.querySelectorAll("button").forEach(function (b) {
                    b.setAttribute("aria-pressed", b === button ? "true" : "false");
                });
            });
        });
    });

    // Imprimir el historial
    document.querySelectorAll("[data-print]").forEach(function (button) {
        button.addEventListener("click", function () { window.print(); });
    });
})();
