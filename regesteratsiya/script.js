const container = document.getElementById('container');
const registerBtn = document.getElementById('register');
const loginBtn = document.getElementById('login');

registerBtn.addEventListener('click', () => {
    container.classList.add("active");
});

loginBtn.addEventListener('click', () => {
    container.classList.remove("active");
});

async function submitAuthForm(form, endpoint, messageElement) {
    const submitButton = form.querySelector('button[type="submit"]');
    const formData = new FormData(form);
    const data = Object.fromEntries(formData.entries());

    messageElement.textContent = '';
    submitButton.disabled = true;

    try {
        const response = await fetch(endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        });
        const contentType = response.headers.get('content-type') || '';
        if (!contentType.includes('application/json')) {
            throw new Error('Сервер авторизации не запущен. Запустите `py server.py` и откройте http://127.0.0.1:8000.');
        }
        const result = await response.json();

        if (!response.ok) {
            messageElement.textContent = result.error || 'So‘rov bajarilmadi.';
            return;
        }

        window.location.assign('/list_profiles.html');
    } catch (error) {
        messageElement.textContent = error instanceof Error
            ? error.message
            : 'Server bilan bog‘lanib bo‘lmadi. Запустите `py server.py` и откройте http://127.0.0.1:8000.';
    } finally {
        submitButton.disabled = false;
    }
}

document.getElementById('register-form').addEventListener('submit', (event) => {
    event.preventDefault();
    submitAuthForm(
        event.currentTarget,
        '/api/register',
        document.getElementById('register-message')
    );
});

document.getElementById('login-form').addEventListener('submit', (event) => {
    event.preventDefault();
    submitAuthForm(
        event.currentTarget,
        '/api/login',
        document.getElementById('login-message')
    );
});