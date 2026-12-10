
const nav = document.getElementById('nav');
const hamburger = document.getElementById('hamburger');
const toast = document.getElementById('toast');

let toastTimer;

function notify(message) {
    toast.textContent = message;
    toast.classList.add('show');

    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        toast.classList.remove('show');
    }, 4200);
}

// ==============================
// MODAL CONTROLS
// ==============================

function openModal(id) {
    document.querySelectorAll('.backdrop.open').forEach(modal => {
        modal.classList.remove('open');
        modal.setAttribute('aria-hidden', 'true');
    });

    const modal = document.getElementById(id);
    if (!modal) return;

    modal.classList.add('open');
    modal.setAttribute('aria-hidden', 'false');
    document.body.style.overflow = 'hidden';

    setTimeout(() => {
        modal.querySelector('input')?.focus();
    }, 80);
}

function closeModal(modal) {
    if (!modal) return;

    modal.classList.remove('open');
    modal.setAttribute('aria-hidden', 'true');
    document.body.style.overflow = '';
}

document.querySelectorAll('[data-modal]').forEach(button => {
    button.addEventListener('click', () => {
        nav.classList.remove('open');
        hamburger.setAttribute('aria-expanded', 'false');
        openModal(button.dataset.modal + 'Modal');
    });
});

document.querySelectorAll('[data-close]').forEach(button => {
    button.addEventListener('click', () => {
        closeModal(button.closest('.backdrop'));
    });
});

document.querySelectorAll('[data-switch]').forEach(button => {
    button.addEventListener('click', () => {
        openModal(button.dataset.switch);
    });
});

document.querySelectorAll('.backdrop').forEach(modal => {
    modal.addEventListener('click', event => {
        if (event.target === modal) {
            closeModal(modal);
        }
    });
});

document.addEventListener('keydown', event => {
    if (event.key === 'Escape') {
        document.querySelectorAll('.backdrop.open').forEach(closeModal);
    }
});

// ==============================
// MOBILE NAVIGATION
// ==============================

hamburger.addEventListener('click', () => {
    const open = nav.classList.toggle('open');
    hamburger.setAttribute('aria-expanded', String(open));
});

nav.querySelectorAll('a').forEach(link => {
    link.addEventListener('click', () => {
        nav.classList.remove('open');
        hamburger.setAttribute('aria-expanded', 'false');
    });
});

// ==============================
// SHOW / HIDE PASSWORD
// ==============================

document.querySelectorAll('[data-show]').forEach(button => {
    button.addEventListener('click', () => {
        const input = document.getElementById(button.dataset.show);

        if (!input) return;

        input.type = input.type === 'password' ? 'text' : 'password';
        button.textContent = input.type === 'password' ? 'Show' : 'Hide';
    });
});

// ==============================
// LOGIN
// ==============================

const loginForm = document.getElementById('loginForm');

loginForm.addEventListener('submit', async event => {
    event.preventDefault();

    const button = loginForm.querySelector('button[type="submit"]');
    const identifier = document.getElementById('loginId').value.trim();
    const password = document.getElementById('loginPass').value;

    if (!identifier || !password) {
        notify('Please enter your username/email and password.');
        return;
    }

    const formData = new FormData();
    formData.append('username', identifier);
    formData.append('password', password);

    button.disabled = true;
    button.textContent = 'Signing in...';

    try {
        const response = await fetch('/login', {
            method: 'POST',
            body: formData,
            credentials: 'same-origin',
            headers: {
                'Accept': 'application/json'
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            notify(data.error || 'Unable to log in. Please try again.');
            return;
        }

        notify('Login successful! Redirecting...');

        window.location.href = data.redirect || '/dashboard';

    } catch (error) {
        console.error('Login error:', error);
        notify('Unable to connect to TrafficSense. Please check your server.');
    } finally {
        button.disabled = false;
        button.textContent = 'Log in →';
    }
});

// ==============================
// PUBLIC ENFORCER REGISTRATION
// ==============================

const registerForm = document.getElementById('registerForm');

registerForm.addEventListener('submit', async event => {
    event.preventDefault();

    const firstName = document.getElementById('firstName').value.trim();
    const lastName = document.getElementById('lastName').value.trim();
    const email = document.getElementById('regEmail').value.trim();
    const username = document.getElementById('username').value.trim();
    const password = document.getElementById('regPass').value;
    const confirmPassword = document.getElementById('confirmPass').value;
    const office = document.getElementById('office').value.trim();

    const notice = document.getElementById('registerNotice');
    const button = registerForm.querySelector('button[type="submit"]');

    notice.textContent = '';

    if (!firstName || !lastName || !email || !username || !office) {
        notice.textContent = 'Please complete all required fields.';
        return;
    }

    if (password.length < 8) {
        notice.textContent = 'Your password must contain at least 8 characters.';
        return;
    }

    if (password !== confirmPassword) {
        notice.textContent = 'The passwords do not match.';
        document.getElementById('confirmPass').focus();
        return;
    }

    const formData = new FormData();

    formData.append('name', `${firstName} ${lastName}`);
    formData.append('username', username);
    formData.append('email', email);
    formData.append('password', password);
    formData.append('office', office);

    button.disabled = true;
    button.textContent = 'Submitting registration...';

    try {
        const response = await fetch('/api/public/register', {
            method: 'POST',
            body: formData,
            credentials: 'same-origin',
            headers: {
                'Accept': 'application/json'
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            notice.textContent = data.error || 'Registration failed. Please try again.';
            return;
        }

        notice.textContent =
            'Registration submitted successfully! Please check your email and verify your account. Your registration will then wait for administrator approval.';

        notify('Registration submitted! Check your email.');

        registerForm.reset();

    } catch (error) {
        console.error('Registration error:', error);
        notice.textContent =
            'Unable to connect to the TrafficSense server. Please try again later.';
    } finally {
        button.disabled = false;
        button.textContent = 'Submit registration request →';
    }
});

// ==============================
// CONTACT FORM
// ==============================

document.getElementById('contactForm').addEventListener('submit', event => {
    event.preventDefault();

    notify(
        'Contact form preview only. Configure a support email or backend endpoint to send messages.'
    );
});

// ==============================
// CURRENT YEAR
// ==============================

document.getElementById('year').textContent = new Date().getFullYear();
