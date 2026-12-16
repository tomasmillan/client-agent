const API_URL = location.protocol === 'file:' ? 'http://127.0.0.1:8000' : '';
const TOKEN_KEY = 'agent-clients-token';

const STATUS_LABELS = {
    new: 'Nuevo',
    contacted: 'Contactado',
    discarded: 'Descartado',
};

const authSection = document.getElementById('auth-section');
const appSection = document.getElementById('app-section');
const authForm = document.getElementById('auth-form');
const authTabs = document.querySelectorAll('.auth-tab');
const authButton = document.getElementById('auth-button');
const authStatus = document.getElementById('auth-status');
const registrationCodeField = document.getElementById('registration-code-field');
const userBox = document.getElementById('user-box');
const usernameLabel = document.getElementById('username-label');
const logoutButton = document.getElementById('logout-button');
const newRecoveryButton = document.getElementById('new-recovery-button');
const recoveryCodeField = document.getElementById('recovery-code-field');
const recoveryCodeInput = document.getElementById('recovery-code-input');
const passwordLabel = document.getElementById('password-label');
const passwordInput = document.getElementById('auth-password');
const forgotLink = document.getElementById('forgot-link');
const backToLogin = document.getElementById('back-to-login');
const authTabsContainer = document.getElementById('auth-tabs');
const recoveryPanel = document.getElementById('recovery-panel');
const recoveryCodeDisplay = document.getElementById('recovery-code-display');
const copyRecoveryButton = document.getElementById('copy-recovery-button');
const continueButton = document.getElementById('continue-button');

const searchForm = document.getElementById('search-form');
const searchButton = document.getElementById('search-button');
const statusText = document.getElementById('status');
const eventLog = document.getElementById('event-log');
const prospectList = document.getElementById('prospect-list');
const emptyState = document.getElementById('empty-state');
const prospectTemplate = document.getElementById('prospect-template');
const filterButtons = document.querySelectorAll('.filter');

let authMode = 'login';
let currentFilter = 'new';
let token = readToken();
let pendingUsername = '';

function readToken() {
    try {
        return localStorage.getItem(TOKEN_KEY);
    } catch {
        return null;
    }
}

function saveToken(value) {
    token = value;
    try {
        if (value) localStorage.setItem(TOKEN_KEY, value);
        else localStorage.removeItem(TOKEN_KEY);
    } catch {
        // Si el navegador no deja guardar, la sesión dura hasta recargar la página.
    }
}

async function requestJson(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (token) headers.Authorization = `Bearer ${token}`;

    const response = await fetch(`${API_URL}${path}`, { ...options, headers });
    const data = await response.json();

    if (response.status === 401 && !['/login', '/recover'].includes(path)) {
        saveToken(null);
        showAuth();
    }
    if (!response.ok) {
        throw new Error(typeof data.detail === 'string' ? data.detail : 'Revisá los datos ingresados');
    }
    return data;
}

function showAuth() {
    authSection.hidden = false;
    appSection.hidden = true;
    recoveryPanel.hidden = true;
    userBox.hidden = true;
}

function showRecoveryCode(code, username) {
    pendingUsername = username;
    recoveryCodeDisplay.textContent = code;
    authSection.hidden = true;
    appSection.hidden = true;
    recoveryPanel.hidden = false;
}

function showApp(username) {
    authSection.hidden = true;
    recoveryPanel.hidden = true;
    appSection.hidden = false;
    userBox.hidden = false;
    usernameLabel.textContent = username;
    loadProspects();
}

const AUTH_BUTTON_LABELS = {
    login: 'Entrar',
    register: 'Crear cuenta',
    recover: 'Cambiar contraseña',
};

function setAuthMode(mode) {
    authMode = mode;
    authTabs.forEach((tab) => tab.classList.toggle('active', tab.dataset.mode === mode));
    authTabsContainer.hidden = mode === 'recover';

    registrationCodeField.hidden = mode !== 'register';
    document.getElementById('registration-code').required = mode === 'register';
    recoveryCodeField.hidden = mode !== 'recover';
    recoveryCodeInput.required = mode === 'recover';

    passwordLabel.textContent = mode === 'recover' ? 'Contraseña nueva' : 'Contraseña';
    passwordInput.autocomplete = mode === 'login' ? 'current-password' : 'new-password';
    authButton.textContent = AUTH_BUTTON_LABELS[mode];
    forgotLink.hidden = mode !== 'login';
    backToLogin.hidden = mode !== 'recover';
    authStatus.textContent = '';
}

authTabs.forEach((tab) => {
    tab.addEventListener('click', () => setAuthMode(tab.dataset.mode));
});

forgotLink.addEventListener('click', () => setAuthMode('recover'));
backToLogin.addEventListener('click', () => setAuthMode('login'));

authForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    authButton.disabled = true;
    authStatus.textContent = '';

    const username = document.getElementById('auth-username').value.trim();
    const password = passwordInput.value;
    const requests = {
        login: { path: '/login', body: { username, password } },
        register: {
            path: '/register',
            body: { username, password, registration_code: document.getElementById('registration-code').value.trim() },
        },
        recover: {
            path: '/recover',
            body: { username, recovery_code: recoveryCodeInput.value.trim(), new_password: password },
        },
    };
    const { path, body } = requests[authMode];

    try {
        const data = await requestJson(path, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
        saveToken(data.token);
        authForm.reset();
        setAuthMode('login');
        if (data.recovery_code) {
            showRecoveryCode(data.recovery_code, data.username);
        } else {
            showApp(data.username);
        }
    } catch (error) {
        authStatus.textContent = error.message;
    } finally {
        authButton.disabled = false;
    }
});

logoutButton.addEventListener('click', async () => {
    try {
        await requestJson('/logout', { method: 'POST' });
    } catch {
        // Aunque falle, cerramos la sesión en este navegador.
    }
    saveToken(null);
    prospectList.innerHTML = '';
    showAuth();
});

copyRecoveryButton.addEventListener('click', async () => {
    await navigator.clipboard.writeText(recoveryCodeDisplay.textContent);
    flashButton(copyRecoveryButton, '¡Copiado!');
});

continueButton.addEventListener('click', () => {
    recoveryCodeDisplay.textContent = '';
    showApp(pendingUsername || usernameLabel.textContent);
});

newRecoveryButton.addEventListener('click', async () => {
    const confirmed = window.confirm('Se va a generar un código nuevo y el anterior deja de servir. ¿Seguimos?');
    if (!confirmed) return;
    try {
        const data = await requestJson('/recovery-code', { method: 'POST' });
        showRecoveryCode(data.recovery_code, usernameLabel.textContent);
    } catch (error) {
        statusText.textContent = `Error: ${error.message}`;
    }
});

function buildWhatsappLink(link, message) {
    if (!link) return '';
    const base = link.split('?')[0];
    return `${base}?text=${encodeURIComponent(message)}`;
}

function addContactRow(list, label, value, href) {
    if (!value) return;
    const term = document.createElement('dt');
    term.textContent = label;

    const detail = document.createElement('dd');
    if (href) {
        const link = document.createElement('a');
        link.href = href;
        link.textContent = value;
        link.target = '_blank';
        link.rel = 'noopener';
        detail.appendChild(link);
    } else {
        detail.textContent = value;
    }
    list.append(term, detail);
}

function withProtocol(url) {
    return url.startsWith('http') ? url : `https://${url}`;
}

function contactText(prospect) {
    return [
        prospect.name,
        prospect.phone && `Teléfono: ${prospect.phone}`,
        prospect.email && `Email: ${prospect.email}`,
        prospect.instagram && `Instagram: ${prospect.instagram}`,
        prospect.website && `Web: ${prospect.website}`,
        prospect.address && `Dirección: ${prospect.address}`,
    ]
        .filter(Boolean)
        .join('\n');
}

async function updateProspect(id, changes) {
    await requestJson(`/prospects/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(changes),
    });
}

function flashButton(button, text) {
    const original = button.textContent;
    button.textContent = text;
    setTimeout(() => (button.textContent = original), 1500);
}

function renderProspect(prospect) {
    const card = prospectTemplate.content.firstElementChild.cloneNode(true);

    card.querySelector('.prospect-name').textContent = prospect.name;
    card.querySelector('.prospect-meta').textContent = [prospect.category, prospect.zone]
        .filter(Boolean)
        .join(' · ');

    const badge = card.querySelector('.status-badge');
    badge.textContent = STATUS_LABELS[prospect.status];
    badge.classList.add(`status-${prospect.status}`);

    const contactList = card.querySelector('.contact-list');
    addContactRow(contactList, 'Teléfono', prospect.phone, prospect.phone ? `tel:${prospect.phone}` : '');
    addContactRow(contactList, 'Email', prospect.email, prospect.email ? `mailto:${prospect.email}` : '');
    addContactRow(contactList, 'Instagram', prospect.instagram, prospect.instagram ? withProtocol(prospect.instagram) : '');
    addContactRow(contactList, 'Web', prospect.website, prospect.website ? withProtocol(prospect.website) : '');
    addContactRow(contactList, 'Dirección', prospect.address, '');
    if (!contactList.children.length) {
        addContactRow(contactList, 'Contacto', 'No se encontraron datos de contacto', '');
    }

    const signalList = card.querySelector('.signal-list');
    prospect.signals.forEach((signal) => {
        const item = document.createElement('li');
        item.textContent = signal;
        signalList.appendChild(item);
    });

    card.querySelector('.prospect-diagnosis').textContent = prospect.diagnosis;

    const messageInput = card.querySelector('.prospect-message');
    messageInput.value = prospect.message;

    const whatsappButton = card.querySelector('.button-whatsapp');
    const refreshWhatsappLink = () => {
        const link = buildWhatsappLink(prospect.whatsapp_link, messageInput.value);
        if (link) {
            whatsappButton.href = link;
            whatsappButton.classList.remove('disabled');
        } else {
            whatsappButton.removeAttribute('href');
            whatsappButton.classList.add('disabled');
            whatsappButton.textContent = 'Sin teléfono';
        }
    };
    refreshWhatsappLink();

    messageInput.addEventListener('input', refreshWhatsappLink);
    messageInput.addEventListener('change', async () => {
        try {
            await updateProspect(prospect.id, { message: messageInput.value });
            statusText.textContent = 'Mensaje guardado.';
        } catch (error) {
            statusText.textContent = `Error: ${error.message}`;
        }
    });

    const copyButton = card.querySelector('.button-copy');
    copyButton.addEventListener('click', async () => {
        await navigator.clipboard.writeText(messageInput.value);
        flashButton(copyButton, '¡Copiado!');
    });

    const copyContactButton = card.querySelector('.button-copy-contact');
    copyContactButton.addEventListener('click', async () => {
        await navigator.clipboard.writeText(contactText(prospect));
        flashButton(copyContactButton, '¡Copiado!');
    });

    card.querySelector('.button-contacted').addEventListener('click', () => changeStatus(prospect.id, 'contacted'));
    card.querySelector('.button-discard').addEventListener('click', () => changeStatus(prospect.id, 'discarded'));

    return card;
}

async function changeStatus(id, status) {
    try {
        await updateProspect(id, { status });
        await loadProspects();
    } catch (error) {
        statusText.textContent = `Error: ${error.message}`;
    }
}

async function loadProspects() {
    try {
        const query = currentFilter ? `?status=${currentFilter}` : '';
        const prospects = await requestJson(`/prospects${query}`);

        prospectList.innerHTML = '';
        prospects.forEach((prospect) => prospectList.appendChild(renderProspect(prospect)));
        emptyState.hidden = prospects.length > 0;
    } catch (error) {
        statusText.textContent = `Error: ${error.message}`;
    }
}

filterButtons.forEach((button) => {
    button.addEventListener('click', () => {
        filterButtons.forEach((other) => other.classList.remove('active'));
        button.classList.add('active');
        currentFilter = button.dataset.status;
        loadProspects();
    });
});

searchForm.addEventListener('submit', async (event) => {
    event.preventDefault();

    searchButton.disabled = true;
    statusText.textContent = 'El agente está buscando. Puede tardar unos minutos...';
    eventLog.hidden = true;
    eventLog.innerHTML = '';

    try {
        const result = await requestJson('/search', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                category: document.getElementById('category').value.trim(),
                zone: document.getElementById('zone').value.trim(),
                max_prospects: Number(document.getElementById('max-prospects').value),
            }),
            signal: AbortSignal.timeout(600000),
        });

        result.events.forEach((text) => {
            const item = document.createElement('li');
            item.textContent = text;
            eventLog.appendChild(item);
        });
        eventLog.hidden = result.events.length === 0;

        statusText.textContent = `Listo: ${result.saved_ids.length} negocios nuevos guardados.`;
        currentFilter = 'new';
        filterButtons.forEach((button) => button.classList.toggle('active', button.dataset.status === 'new'));
        await loadProspects();
    } catch (error) {
        statusText.textContent = `Error: ${error.message}`;
    } finally {
        searchButton.disabled = false;
    }
});

async function start() {
    if (!token) {
        showAuth();
        return;
    }
    try {
        const user = await requestJson('/me');
        showApp(user.username);
    } catch {
        showAuth();
    }
}

start();
