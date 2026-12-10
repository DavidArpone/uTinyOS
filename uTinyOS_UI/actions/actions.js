
async function loadPage(page, updateHistory = true) {
    try {
        const response = await fetch(`./pages/${page}.html`);

        if (!response.ok) {
            throw new Error("Page not found");
        }

        const html = await response.text();

        document.getElementById("content").innerHTML = html;

        // Actualizar URL
        if (updateHistory) {
            history.pushState({ page }, "", `#${page}`);
        }

        // Marcar elemento activo
        document.querySelectorAll("[data-page]").forEach(link => {
            link.classList.toggle(
                "active",
                link.dataset.page === page
            );
        });

        switch (page) {

            case "home":
                break;

            case "OTA":
                initOTA();
                break;

            case "wifi":
                initWifi();
                break;
        }

    } catch (error) {
        console.error(error);

        document.getElementById("content").innerHTML =
            "<h2>Error loading page</h2>";
    }
}

// Navegación del sidebar
document.querySelectorAll("[data-page]").forEach(link => {
    link.addEventListener("click", event => {
        event.preventDefault();

        loadPage(event.currentTarget.dataset.page);
    });
});

// Botones atrás / adelante
window.addEventListener("popstate", event => {
    const page = event.state?.page || "home";
    loadPage(page, false);
});

// Página inicial
const initialPage = location.hash.substring(1) || "home";
loadPage(initialPage, false);


/////////////////////

function initOTA() {

    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');
    const fileInfo = document.getElementById('fileInfo');
    const uploadBtn = document.getElementById('uploadBtn');
    const progressWrap = document.getElementById('progressWrap');
    const progressBar = document.getElementById('progressBar');
    const statusText = document.getElementById('statusText');

    let selectedFile = null;

    dropZone.addEventListener('click', () => fileInput.click());

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('dragover');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('dragover');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('dragover');

        if (e.dataTransfer.files.length) {
            handleFile(e.dataTransfer.files[0]);
        }
    });

    fileInput.addEventListener('change', () => {
        if (fileInput.files.length) {
            handleFile(fileInput.files[0]);
        }
    });

    function handleFile(file) {

        if (!file.name.toLowerCase().endsWith('.bin')) {
            setStatus('Seleccioná un archivo válido (.bin)', 'status-err');
            uploadBtn.disabled = true;
            selectedFile = null;
            return;
        }

        selectedFile = file;

        const sizeKB = (file.size / 1024).toFixed(1);

        fileInfo.textContent = `${file.name} (${sizeKB} KB)`;

        uploadBtn.disabled = false;

        setStatus('', '');
    }

    function setStatus(msg, cls) {
        statusText.textContent = msg;
        statusText.className = 'status-text ' + cls;
    }

    async function uploadFirmware() {

        if (!selectedFile) return;

        uploadBtn.disabled = true;
        progressWrap.style.display = 'block';
        progressBar.style.width = '0%';

        setStatus('Subiendo firmware al ESP32...', '');

        const xhr = new XMLHttpRequest();

        xhr.open('POST', 'pages/OTA.html', true);
        xhr.setRequestHeader('Content-Type', 'application/octet-stream');

        xhr.upload.onprogress = (e) => {

            if (e.lengthComputable) {

                const pct = Math.round((e.loaded / e.total) * 100);

                progressBar.style.width = pct + '%';

                setStatus(`Subiendo... ${pct}%`, '');
            }
        };

        xhr.onload = () => {

            if (xhr.status === 200) {

                progressBar.style.width = '100%';

                setStatus(
                    'Actualización completada. Reiniciando ESP32...',
                    'status-ok'
                );

            } else {

                setStatus(`Error en la actualización (HTTP ${xhr.status})`, 'status-err');

                uploadBtn.disabled = false;
            }
        };

        xhr.onerror = () => {

            setStatus('Se perdió la conexión con el ESP32', 'status-err');

            uploadBtn.disabled = false;
        };

        xhr.send(selectedFile);
    }

    uploadBtn.addEventListener('click', uploadFirmware);
    
    console.log('OTA initialized');
}