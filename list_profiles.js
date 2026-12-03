const profileName = document.getElementById('profile-name');
const profileEmail = document.getElementById('profile-email');
const profileBio = document.getElementById('profile-bio');
const profileAvatar = document.getElementById('profile-avatar');
const avatarFallback = document.getElementById('avatar-fallback');
const profileInterests = document.getElementById('profile-interests');
const profileFact = document.getElementById('profile-fact');
const profileMessage = document.getElementById('profile-message');
const logoutButton = document.getElementById('logout-button');
const profileForm = document.getElementById('profile-form');
const profilePage = document.querySelector('.profile-page');
const avatarInput = document.getElementById('avatar-input');
const avatarFileLabel = document.getElementById('avatar-file-label');

const dailyAnswerForm = document.getElementById('daily-answer-form');
const dailyAnswerInput = document.getElementById('daily-answer-input');
const dailyAnswerCounter = document.getElementById('daily-answer-counter');
const dailyAnswerButton = document.getElementById('daily-answer-button');
const dailyMessage = document.getElementById('daily-message');
const dailyFeed = document.getElementById('daily-feed');
const refreshDailyFeedButton = document.getElementById('refresh-daily-feed');
const dailyAnswersList = document.getElementById('daily-answers-list');
const momentForm = document.getElementById('moment-form');
const momentImageInput = document.getElementById('moment-image-input');
const momentCaptionInput = document.getElementById('moment-caption-input');
const momentFileLabel = document.getElementById('moment-file-label');
const momentMessage = document.getElementById('moment-message');
const momentCount = document.getElementById('moment-count');
const momentsGrid = document.getElementById('moments-grid');
const addMomentButton = document.getElementById('add-moment-button');

let currentUser = null;
let avatarData = null;
let momentImageData = null;
let ownMomentCount = 0;
let maxMomentCount = 5;
let loadedDailyDate = null;

function showMessage(element, message, kind = 'error') {
    element.textContent = message;
    element.dataset.kind = kind;
}

function getInitials(name) {
    return name
        .trim()
        .split(/\s+/)
        .slice(0, 2)
        .map((part) => part.charAt(0))
        .join('')
        .toLocaleUpperCase();
}

function renderProfile(user) {
    currentUser = user;
    avatarData = user.avatar || null;
    profileName.textContent = user.name;
    profileEmail.textContent = user.email;
    profileBio.textContent = user.bio || 'Расскажи о себе несколькими словами ✨';
    profileFact.textContent = user.fun_fact || 'Добавь маленький факт, который помогает запомнить тебя.';

    avatarFallback.textContent = getInitials(user.name) || '✦';
    profileAvatar.hidden = !avatarData;
    avatarFallback.hidden = Boolean(avatarData);
    if (avatarData) {
        profileAvatar.src = avatarData;
    } else {
        profileAvatar.removeAttribute('src');
    }

    profileInterests.replaceChildren();
    const interests = (user.interests || '')
        .split(',')
        .map((interest) => interest.trim())
        .filter(Boolean);

    if (interests.length === 0) {
        const emptyMessage = document.createElement('p');
        emptyMessage.className = 'empty-interests';
        emptyMessage.textContent = 'Добавь интересы — так будет проще найти своих ✨';
        profileInterests.append(emptyMessage);
        return;
    }

    interests.forEach((interest) => {
        const chip = document.createElement('span');
        chip.className = 'interest-chip';
        chip.textContent = interest;
        profileInterests.append(chip);
    });
}

function renderDailyQuestion(data) {
    loadedDailyDate = data.date;
    document.getElementById('daily-question-text').textContent = data.question;
    const date = new Date(`${data.date}T00:00:00Z`);
    document.getElementById('daily-date').textContent = date.toLocaleDateString('ru-RU', {
        day: 'numeric',
        month: 'long',
        timeZone: 'UTC'
    });

    const answered = Boolean(data.my_answer);
    dailyAnswerForm.hidden = answered;
    const myAnswer = document.getElementById('my-daily-answer');
    myAnswer.hidden = !answered;
    if (answered) {
        document.getElementById('my-daily-answer-text').textContent = data.my_answer;
    }

    dailyFeed.hidden = !answered;
    dailyAnswersList.replaceChildren();
    document.getElementById('daily-answer-count').textContent = String(data.answers.length);

    if (data.answers.length === 0) {
        const emptyMessage = document.createElement('p');
        emptyMessage.className = 'empty-feed';
        emptyMessage.textContent = 'Ты первый! Загляни позже — возможно, появятся новые ответы.';
        dailyAnswersList.append(emptyMessage);
        return;
    }

    data.answers.forEach((answer) => {
        const card = document.createElement('article');
        card.className = 'answer-card';
        const name = document.createElement('p');
        name.className = 'answer-name';
        name.textContent = answer.name;
        const text = document.createElement('p');
        text.className = 'answer-text';
        text.textContent = answer.answer;
        card.append(name, text);
        dailyAnswersList.append(card);
    });
}

function updateMomentSubmitButton() {
    addMomentButton.disabled = !momentImageData
        || !momentCaptionInput.value.trim()
        || ownMomentCount >= maxMomentCount;
}

function renderMoments(data) {
    ownMomentCount = data.own_count;
    maxMomentCount = data.max_count;
    momentCount.textContent = `Твои моменты: ${ownMomentCount} / ${maxMomentCount}`;
    momentsGrid.replaceChildren();

    if (data.moments.length === 0) {
        const emptyMessage = document.createElement('p');
        emptyMessage.className = 'empty-moments';
        emptyMessage.textContent = 'Доска пока пустая. Добавь первый момент — пусть здесь начнётся твоя история.';
        momentsGrid.append(emptyMessage);
    }

    data.moments.forEach((moment) => {
        const card = document.createElement('article');
        card.className = 'moment-card';

        const image = document.createElement('img');
        image.className = 'moment-image';
        image.src = moment.image;
        image.alt = moment.caption;
        image.loading = 'lazy';

        const content = document.createElement('div');
        content.className = 'moment-content';
        const author = document.createElement('p');
        author.className = 'moment-author';
        author.textContent = moment.name;
        const caption = document.createElement('p');
        caption.className = 'moment-caption';
        caption.textContent = moment.caption;
        content.append(author, caption);

        if (moment.is_mine) {
            const deleteButton = document.createElement('button');
            deleteButton.className = 'delete-moment-button';
            deleteButton.type = 'button';
            deleteButton.dataset.momentId = String(moment.id);
            deleteButton.textContent = 'Удалить';
            deleteButton.setAttribute('aria-label', `Удалить момент: ${moment.caption}`);
            content.append(deleteButton);
        }

        card.append(image, content);
        momentsGrid.append(card);
    });

    updateMomentSubmitButton();
}

async function loadProfile() {
    try {
        const response = await fetch('/api/me', { credentials: 'same-origin' });
        if (response.status === 401) {
            window.location.replace('/regesteratsiya/index.html');
            return;
        }
        if (!response.ok) {
            throw new Error('Не удалось загрузить данные профиля.');
        }

        const { user } = await response.json();
        renderProfile(user);
    } catch (error) {
        showMessage(profileMessage, error.message || 'Не удалось связаться с сервером.');
    }
}

async function loadDailyQuestion() {
    try {
        const response = await fetch('/api/daily-question', { credentials: 'same-origin' });
        if (!response.ok) {
            throw new Error('Не удалось загрузить вопрос дня.');
        }

        renderDailyQuestion(await response.json());
        return true;
    } catch (error) {
        showMessage(dailyMessage, error.message || 'Не удалось связаться с сервером.');
        return false;
    }
}

async function loadMoments() {
    try {
        const response = await fetch('/api/moments', { credentials: 'same-origin' });
        if (!response.ok) {
            throw new Error('Не удалось загрузить доску моментов.');
        }

        renderMoments(await response.json());
    } catch (error) {
        showMessage(momentMessage, error.message || 'Не удалось связаться с сервером.');
    }
}

function openEditor() {
    if (!currentUser) {
        return;
    }
    document.getElementById('name-input').value = currentUser.name;
    document.getElementById('bio-input').value = currentUser.bio || '';
    document.getElementById('interests-input').value = currentUser.interests || '';
    document.getElementById('fact-input').value = currentUser.fun_fact || '';
    avatarData = currentUser.avatar || null;
    avatarInput.value = '';
    avatarFileLabel.textContent = 'Добавить фото профиля';
    profileForm.hidden = false;
    profilePage.classList.add('editing');
    document.getElementById('name-input').focus();
    showMessage(profileMessage, '');
}

function closeEditor() {
    avatarData = currentUser ? currentUser.avatar || null : null;
    profileForm.hidden = true;
    profilePage.classList.remove('editing');
}

async function imageFileToDataUrl(file, maxDimension = 640, quality = 0.84) {
    const acceptedTypes = ['image/jpeg', 'image/png', 'image/webp'];
    if (!acceptedTypes.includes(file.type)) {
        throw new Error('Выберите фото в формате JPG, PNG или WebP.');
    }
    if (file.size > 5 * 1024 * 1024) {
        throw new Error('Размер исходного фото не должен превышать 5 МБ.');
    }

    const image = await createImageBitmap(file);
    try {
        const scale = Math.min(1, maxDimension / Math.max(image.width, image.height));
        const canvas = document.createElement('canvas');
        canvas.width = Math.max(1, Math.round(image.width * scale));
        canvas.height = Math.max(1, Math.round(image.height * scale));
        const context = canvas.getContext('2d');
        if (!context) {
            throw new Error('Не удалось обработать фотографию.');
        }
        context.drawImage(image, 0, 0, canvas.width, canvas.height);
        return canvas.toDataURL('image/jpeg', quality);
    } finally {
        image.close();
    }
}

document.getElementById('edit-profile-button').addEventListener('click', openEditor);
document.getElementById('cancel-edit-button').addEventListener('click', closeEditor);
document.getElementById('cancel-edit-action').addEventListener('click', closeEditor);

avatarInput.addEventListener('change', async () => {
    const file = avatarInput.files && avatarInput.files[0];
    if (!file) {
        return;
    }

    try {
        avatarData = await imageFileToDataUrl(file);
        profileAvatar.src = avatarData;
        profileAvatar.hidden = false;
        avatarFallback.hidden = true;
        avatarFileLabel.textContent = file.name;
        showMessage(profileMessage, '');
    } catch (error) {
        avatarInput.value = '';
        showMessage(profileMessage, error.message || 'Не удалось обработать фотографию.');
    }
});

profileForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const saveButton = document.getElementById('save-profile-button');
    saveButton.disabled = true;
    showMessage(profileMessage, '');

    const data = {
        name: document.getElementById('name-input').value,
        bio: document.getElementById('bio-input').value,
        interests: document.getElementById('interests-input').value,
        fun_fact: document.getElementById('fact-input').value,
        avatar: avatarData
    };

    try {
        const response = await fetch('/api/profile', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify(data)
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || 'Не удалось сохранить профиль.');
        }

        renderProfile(result.user);
        closeEditor();
        showMessage(profileMessage, 'Профиль обновлён — теперь он точно про тебя ✨', 'success');
    } catch (error) {
        showMessage(profileMessage, error.message || 'Не удалось связаться с сервером.');
    } finally {
        saveButton.disabled = false;
    }
});

dailyAnswerInput.addEventListener('input', () => {
    dailyAnswerCounter.textContent = `${dailyAnswerInput.value.length} / 200`;
});

dailyAnswerForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    dailyAnswerButton.disabled = true;
    showMessage(dailyMessage, '');
    try {
        const response = await fetch('/api/daily-answer', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ answer: dailyAnswerInput.value })
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || 'Не удалось отправить ответ.');
        }
        renderDailyQuestion(result);
        showMessage(dailyMessage, 'Твой ответ добавлен. Вот что ответили другие сегодня ✨', 'success');
    } catch (error) {
        showMessage(dailyMessage, error.message || 'Не удалось связаться с сервером.');
        if (error.message === 'Ты уже ответил на вопрос дня.') {
            await loadDailyQuestion();
        }
    } finally {
        dailyAnswerButton.disabled = false;
    }
});

refreshDailyFeedButton.addEventListener('click', async () => {
    refreshDailyFeedButton.disabled = true;
    const refreshed = await loadDailyQuestion();
    if (refreshed) {
        showMessage(dailyMessage, 'Ответы обновлены.', 'success');
    }
    refreshDailyFeedButton.disabled = false;
});

momentImageInput.addEventListener('change', async () => {
    const file = momentImageInput.files && momentImageInput.files[0];
    if (!file) {
        return;
    }
    try {
        momentImageData = await imageFileToDataUrl(file, 512, 0.72);
        momentFileLabel.textContent = file.name;
        showMessage(momentMessage, '');
    } catch (error) {
        momentImageInput.value = '';
        momentImageData = null;
        momentFileLabel.textContent = 'Выбрать фото';
        showMessage(momentMessage, error.message || 'Не удалось обработать фотографию.');
    }
    updateMomentSubmitButton();
});

momentCaptionInput.addEventListener('input', updateMomentSubmitButton);

momentForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    addMomentButton.disabled = true;
    showMessage(momentMessage, '');
    try {
        const response = await fetch('/api/moments', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({
                caption: momentCaptionInput.value,
                image: momentImageData
            })
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || 'Не удалось добавить момент.');
        }

        renderMoments(result);
        momentForm.reset();
        momentImageData = null;
        momentFileLabel.textContent = 'Выбрать фото';
        updateMomentSubmitButton();
        showMessage(momentMessage, 'Момент добавлен на общую доску ✨', 'success');
    } catch (error) {
        showMessage(momentMessage, error.message || 'Не удалось связаться с сервером.');
        await loadMoments();
    } finally {
        updateMomentSubmitButton();
    }
});

momentsGrid.addEventListener('click', async (event) => {
    const button = event.target.closest('button[data-moment-id]');
    if (!button) {
        return;
    }

    button.disabled = true;
    showMessage(momentMessage, '');
    try {
        const response = await fetch('/api/moments/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            credentials: 'same-origin',
            body: JSON.stringify({ id: Number(button.dataset.momentId) })
        });
        const result = await response.json();
        if (!response.ok) {
            throw new Error(result.error || 'Не удалось удалить момент.');
        }
        renderMoments(result);
        showMessage(momentMessage, 'Момент удалён.', 'success');
    } catch (error) {
        showMessage(momentMessage, error.message || 'Не удалось связаться с сервером.');
        await loadMoments();
    }
});

logoutButton.addEventListener('click', async () => {
    logoutButton.disabled = true;
    try {
        const response = await fetch('/api/logout', {
            method: 'POST',
            credentials: 'same-origin'
        });
        if (!response.ok) {
            throw new Error('Не удалось выйти из аккаунта.');
        }
        window.location.replace('/regesteratsiya/index.html');
    } catch (error) {
        showMessage(profileMessage, error.message || 'Не удалось связаться с сервером.');
        logoutButton.disabled = false;
    }
});

loadProfile();
loadDailyQuestion();
loadMoments();

window.setInterval(() => {
    if (document.visibilityState !== 'visible') {
        return;
    }

    const utcDate = new Date().toISOString().slice(0, 10);
    if (!dailyFeed.hidden || loadedDailyDate !== utcDate) {
        loadDailyQuestion();
    }
}, 30000);
